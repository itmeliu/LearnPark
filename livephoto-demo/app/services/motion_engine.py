"""Organic motion & cinematic light-sweep frame renderer for realistic Live Photos.

Replaces static slideshow fades with natural iPhone-like handheld micro-motion
(sub-pixel affine breathing, subtle camera push-in, gentle handheld sway,
optional feathered light-sweep transition, and ultra-subtle sensor micro-grain)
so generated Live Photos look genuinely alive rather than stiff static images.
"""

from __future__ import annotations

import math
import subprocess
from pathlib import Path
from typing import Tuple

import cv2
import numpy as np

from app.config import settings

MOTION_STYLES: dict[str, dict[str, str]] = {
    "handheld_glow": {
        "name": "手持呼吸微动 · 柔光渐变（推荐）",
        "tag": "最真实",
        "desc": "模拟 iPhone 手持呼吸微动 + 缓慢推近 + 过渡柔光扫过",
    },
    "light_wipe": {
        "name": "手持微动 · 柔光扫描擦除",
        "tag": "强对比",
        "desc": "微动镜头配合羽化柔光带从左到右丝滑切换术前/术后",
    },
    "cinematic_zoom": {
        "name": "电影感微推进 · 丝滑淡入",
        "tag": "高级感",
        "desc": "平稳缓慢推进聚焦面部肤质，无左右晃动",
    },
    "static_fade": {
        "name": "经典静态 · 平滑淡入淡出",
        "tag": "基础版",
        "desc": "画面静止不动，仅做传统透明度淡入淡出",
    },
}

# Backward-compatible aliases
_STYLE_ALIASES = {
    "fade": "handheld_glow",
    "wipeleft": "light_wipe",
    "wiperight": "light_wipe",
}


def resolve_motion_style(style: str) -> str:
    if style in MOTION_STYLES:
        return style
    return _STYLE_ALIASES.get(style, "handheld_glow")


def _smoothstep(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return x * x * (3.0 - 2.0 * x)


def _smootherstep(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return x * x * x * (x * (x * 6.0 - 15.0) + 10.0)


def _compute_camera_matrix(
    w: int,
    h: int,
    progress: float,
    style: str,
    intensity: float,
) -> np.ndarray:
    """Compute sub-pixel 2x3 affine matrix for organic handheld motion."""
    cx, cy = w * 0.5, h * 0.46  # Focus slightly above center (portrait face area)

    if style == "static_fade" or intensity <= 0.01:
        return np.array([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]], dtype=np.float32)

    # Ease-in-out progress for natural momentum
    eased = _smoothstep(progress)

    if style == "cinematic_zoom":
        # Clean, steady subtle push-in (1.015 -> 1.065) with zero lateral sway
        scale = 1.015 + 0.048 * intensity * eased
        angle = 0.0
        tx = 0.0
        ty = -h * 0.008 * intensity * eased
    else:
        # Organic handheld breathing + micro figure-8 sway + gentle push-in
        # Start slightly zoomed (1.025) so edges NEVER reveal black borders during micro-tilt/sway
        scale = 1.025 + 0.042 * intensity * eased + 0.005 * intensity * math.sin(progress * math.pi * 2.0)
        angle = 0.38 * intensity * math.sin(progress * math.pi * 1.65)
        tx = w * 0.0065 * intensity * math.sin(progress * math.pi * 2.0)
        ty = h * 0.0055 * intensity * math.sin(progress * math.pi * 1.35 + 0.5) - h * 0.006 * intensity * eased

    mat = cv2.getRotationMatrix2D((cx, cy), angle, scale)
    mat[0, 2] += tx
    mat[1, 2] += ty
    return mat.astype(np.float32)


def _apply_soft_glow_pulse(frame: np.ndarray, strength: float) -> np.ndarray:
    """Add a subtle, pearlescent warm-white skin glow pulse at the peak of transition."""
    if strength <= 0.005:
        return frame
    # Downscale-blur-upscale is 10x faster than full-res GaussianBlur and looks dreamier
    h, w = frame.shape[:2]
    small = cv2.resize(frame, (w // 8, h // 8), interpolation=cv2.INTER_AREA)
    bloom = cv2.GaussianBlur(small, (15, 15), 0)
    bloom = cv2.resize(bloom, (w, h), interpolation=cv2.INTER_LINEAR)
    # Mix subtle luminous lift
    mixed = cv2.addWeighted(frame, 1.0, bloom, 0.22 * strength, 4.0 * strength)
    return mixed


def render_organic_mov(
    before_bgr: np.ndarray,
    after_bgr: np.ndarray,
    output_mov: Path,
    before_dur: float = 0.8,
    transition_dur: float = 0.9,
    after_dur: float = 0.8,
    style: str = "handheld_glow",
    motion_intensity: float = 1.0,
    fps: int = 30,
) -> Tuple[float, np.ndarray]:
    """Render a realistic, sub-pixel animated Before->After MOV video via OpenCV -> FFmpeg pipe.

    Returns (actual_duration_sec, final_cover_bgr) where `final_cover_bgr` matches the
    exact camera framing of the last video frame so iPhone Live Photo settles seamlessly.
    """
    style = resolve_motion_style(style)
    motion_intensity = max(0.0, min(1.8, float(motion_intensity)))

    h, w = before_bgr.shape[:2]
    total_dur = before_dur + transition_dur + after_dur
    total_frames = max(15, int(round(total_dur * fps)))

    # Precompute normalized X coordinates for feathered light-wipe (shape: 1 x W)
    x_norm = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]

    # Pre-generate a small set of subtle sensor-grain patterns for natural camera realism
    # (prevents flat "plastic JPEG" look in H.264 without adding visible noise)
    rng = np.random.default_rng(42)
    grain_bank = [
        rng.normal(0.0, 1.4, size=(h // 2, w // 2, 1)).astype(np.float32)
        for _ in range(8)
    ]

    # Note: omit +faststart so `moov` stays after `mdat`, enabling Apple `mebx` injection
    ffmpeg_cmd = [
        settings.ffmpeg_bin,
        "-y",
        "-f", "rawvideo",
        "-vcodec", "rawvideo",
        "-pix_fmt", "bgr24",
        "-s", f"{w}x{h}",
        "-r", str(fps),
        "-i", "-",
        "-c:v", "libx264",
        "-profile:v", "high",
        "-level", "4.1",
        "-pix_fmt", "yuv420p",
        "-r", str(fps),
        "-crf", "18",
        "-preset", "veryfast",
        "-f", "mov",
        str(output_mov),
    ]

    proc = subprocess.Popen(
        ffmpeg_cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert proc.stdin is not None

    try:
        for i in range(total_frames):
            t = i / fps
            progress = i / max(1, total_frames - 1)

            # Determine transition alpha [0..1]
            if t <= before_dur:
                trans_p = 0.0
            elif t >= before_dur + transition_dur:
                trans_p = 1.0
            else:
                raw_p = (t - before_dur) / max(1e-4, transition_dur)
                trans_p = _smootherstep(raw_p)

            mat = _compute_camera_matrix(w, h, progress, style, motion_intensity)

            # Warp only the frames needed at this timestamp (saves CPU during pure before/after segments)
            if trans_p <= 0.001:
                frame = cv2.warpAffine(
                    before_bgr, mat, (w, h),
                    flags=cv2.INTER_LINEAR,
                    borderMode=cv2.BORDER_REFLECT_101,
                )
            elif trans_p >= 0.999:
                frame = cv2.warpAffine(
                    after_bgr, mat, (w, h),
                    flags=cv2.INTER_LINEAR,
                    borderMode=cv2.BORDER_REFLECT_101,
                )
            else:
                b_warped = cv2.warpAffine(
                    before_bgr, mat, (w, h),
                    flags=cv2.INTER_LINEAR,
                    borderMode=cv2.BORDER_REFLECT_101,
                )
                a_warped = cv2.warpAffine(
                    after_bgr, mat, (w, h),
                    flags=cv2.INTER_LINEAR,
                    borderMode=cv2.BORDER_REFLECT_101,
                )

                if style == "light_wipe":
                    # Feathered left-to-right wipe with soft pearlescent light band along the edge
                    feather = 0.16
                    edge = -feather + trans_p * (1.0 + 2.0 * feather)
                    mask_1d = np.clip((edge - x_norm) / feather, 0.0, 1.0)  # 1 = after, 0 = before
                    # Smooth S-curve on the feather edge
                    mask_1d = mask_1d * mask_1d * (3.0 - 2.0 * mask_1d)

                    # Soft luminous band centered at `edge - feather/2`
                    band_center = edge - feather * 0.5
                    band_1d = np.exp(-((x_norm - band_center) / (feather * 0.38)) ** 2)
                    glow_add = (band_1d * 26.0 * (0.4 + 0.6 * motion_intensity))[:, :, None]

                    m = mask_1d[:, :, None]  # (1, W, 1) broadcasts cleanly over (H, W, 3)
                    blended = b_warped.astype(np.float32) * (1.0 - m) + a_warped.astype(np.float32) * m + glow_add
                    frame = np.clip(blended, 0, 255).astype(np.uint8)
                else:
                    frame = cv2.addWeighted(b_warped, 1.0 - trans_p, a_warped, trans_p, 0.0)
                    if style == "handheld_glow":
                        # Gentle bell-curve glow pulse peaking mid-transition
                        pulse = math.sin(trans_p * math.pi) * (0.5 + 0.5 * min(1.0, motion_intensity))
                        frame = _apply_soft_glow_pulse(frame, pulse)

            # Add ultra-subtle dynamic sensor micro-grain for non-static styles
            if style != "static_fade" and motion_intensity > 0.05:
                g_small = grain_bank[i % len(grain_bank)]
                g_full = cv2.resize(g_small, (w, h), interpolation=cv2.INTER_LINEAR)[:, :, None]
                frame = np.clip(frame.astype(np.float32) + g_full, 0, 255).astype(np.uint8)

            proc.stdin.write(frame.tobytes())

        proc.stdin.close()
        stderr_out = proc.stderr.read().decode("utf-8", errors="ignore") if proc.stderr else ""
        ret = proc.wait(timeout=120)
        if ret != 0:
            raise RuntimeError(f"ffmpeg organic render failed (code {ret}): {stderr_out[-500:]}")
    except Exception:
        proc.kill()
        raise

    final_mat = _compute_camera_matrix(w, h, 1.0, style, motion_intensity)
    final_cover_bgr = cv2.warpAffine(
        after_bgr, final_mat, (w, h),
        flags=cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_REFLECT_101,
    )
    return round(total_frames / fps, 2), final_cover_bgr
