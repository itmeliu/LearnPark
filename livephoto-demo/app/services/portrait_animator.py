"""Open-source CPU Portrait Live Photo Animator (MediaPipe FaceMesh + OpenCV).

Animates a single static portrait photo into a realistic, organic iPhone Live Photo
without requiring any paid LLM or remote video-generation API:
- Uses MediaPipe FaceMesh (Apache 2.0, bundled offline TFLite model, 478 3D landmarks)
  to detect exact eyelids, irises, mouth corners, face oval, and chin.
- Generates smooth, artifact-free dense displacement fields (cv2.remap) for:
  * Natural eye blinks (asymmetric close/open curve + subtle lid crease shading)
  * Gentle natural smiles (mouth corner lift + subtle cheek connection)
  * Head tilt / gentle nod (feathered head-mask pivot around neck base)
  * Micro gaze shift (iris + subtle 2.5D head turn)
  * Soft breeze hair & collar sway (traveling wave outside inner face oval)
  * Calm chest/shoulder breathing + iPhone handheld camera micro-motion
- Gracefully falls back to OpenCV Haar face detection or organic 2.5D handheld camera
  motion when a photo has no visible face (e.g. scenery, pets, back-view portraits).
"""

from __future__ import annotations

import logging
import math
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Tuple

import cv2
import numpy as np

from app.config import settings

logger = logging.getLogger(__name__)

# Try loading MediaPipe FaceMesh (bundled offline model, zero runtime downloads)
_MP_FACE_MESH = None
_MP_AVAILABLE = False
try:
    import mediapipe as mp

    if hasattr(mp, "solutions") and hasattr(mp.solutions, "face_mesh"):
        _MP_FACE_MESH = mp.solutions.face_mesh
        _MP_AVAILABLE = True
        logger.info("MediaPipe FaceMesh loaded successfully (open-source local portrait engine)")
except Exception as exc:
    logger.warning("MediaPipe FaceMesh unavailable, will use OpenCV fallback: %s", exc)


PORTRAIT_STYLES: dict[str, dict[str, str]] = {
    "tilt_smile": {
        "id": "tilt_smile",
        "name": "轻歪头微笑",
        "tagline": "自然眨眼 · 轻微歪头浅笑",
        "badge": "推荐",
    },
    "soft_breeze": {
        "id": "soft_breeze",
        "name": "微风拂面",
        "tagline": "发丝轻飘 · 柔和呼吸氛围",
        "badge": "氛围",
    },
    "turn_gaze": {
        "id": "turn_gaze",
        "name": "转眸看镜头",
        "tagline": "灵动转眸 · 2.5D 微视角",
        "badge": "写真",
    },
    "gentle_nod": {
        "id": "gentle_nod",
        "name": "浅笑轻点头",
        "tagline": "甜美亲和 · 真实日常瞬间",
        "badge": "日常",
    },
    "calm_breath": {
        "id": "calm_breath",
        "name": "静谧呼吸感",
        "tagline": "清冷克制 · 杂志感原相机",
        "badge": "高级",
    },
}


def get_portrait_engine_info() -> dict[str, object]:
    return {
        "mediapipe_available": _MP_AVAILABLE,
        "engine_name": "MediaPipe FaceMesh + OpenCV" if _MP_AVAILABLE else "OpenCV Haar + Motion Engine",
    }


@dataclass
class FaceRig:
    """Normalized facial geometry extracted from MediaPipe (or OpenCV fallback)."""

    detected: bool
    has_landmarks: bool
    face_cx: float
    face_cy: float
    face_w: float
    face_h: float
    chin_x: float
    chin_y: float
    # Eye boxes: (cx, cy, width, height)
    left_eye: Tuple[float, float, float, float]
    right_eye: Tuple[float, float, float, float]
    # Mouth corners & center
    mouth_left: Tuple[float, float]
    mouth_right: Tuple[float, float]
    mouth_center: Tuple[float, float]
    mouth_w: float
    # Full face oval polygon (Nx2 float32) if MediaPipe succeeded
    oval_pts: Optional[np.ndarray] = None


# MediaPipe 468/478 landmark index groups
_LEFT_EYE_UPPER = [159, 158, 157, 160, 161]
_LEFT_EYE_LOWER = [145, 144, 153, 154, 163]
_LEFT_EYE_CORNERS = (33, 133)

_RIGHT_EYE_UPPER = [386, 385, 384, 387, 388]
_RIGHT_EYE_LOWER = [374, 373, 380, 381, 390]
_RIGHT_EYE_CORNERS = (362, 263)

_FACE_OVAL_INDICES = [
    10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288,
    397, 365, 379, 378, 400, 377, 152, 148, 176, 149, 150, 136,
    172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109,
]


def _detect_face_rig(bgr: np.ndarray) -> FaceRig:
    """Detect facial landmarks using MediaPipe FaceMesh, with OpenCV Haar fallback."""
    h, w = bgr.shape[:2]

    if _MP_AVAILABLE and _MP_FACE_MESH is not None:
        try:
            rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
            with _MP_FACE_MESH.FaceMesh(
                static_image_mode=True,
                max_num_faces=1,
                refine_landmarks=True,
                min_detection_confidence=0.35,
            ) as mesh:
                res = mesh.process(rgb)
                if res.multi_face_landmarks:
                    lms = res.multi_face_landmarks[0].landmark

                    def pt(idx: int) -> Tuple[float, float]:
                        return (lms[idx].x * w, lms[idx].y * h)

                    oval = np.array([pt(i) for i in _FACE_OVAL_INDICES], dtype=np.float32)
                    min_x, min_y = oval.min(axis=0)
                    max_x, max_y = oval.max(axis=0)
                    fw = max(10.0, float(max_x - min_x))
                    fh = max(10.0, float(max_y - min_y))
                    fcx = float((min_x + max_x) * 0.5)
                    fcy = float((min_y + max_y) * 0.5)
                    chin_x, chin_y = pt(152)

                    def eye_geom(upper_ids: list[int], lower_ids: list[int], corners: tuple[int, int]):
                        c1, c2 = pt(corners[0]), pt(corners[1])
                        ew = max(4.0, math.hypot(c2[0] - c1[0], c2[1] - c1[1]))
                        up_pts = np.array([pt(i) for i in upper_ids], dtype=np.float32)
                        lo_pts = np.array([pt(i) for i in lower_ids], dtype=np.float32)
                        cx = float((c1[0] + c2[0]) * 0.5)
                        cy = float((up_pts[:, 1].mean() + lo_pts[:, 1].mean()) * 0.5)
                        eh = max(3.0, float(abs(lo_pts[:, 1].mean() - up_pts[:, 1].mean())))
                        return (cx, cy, ew, eh)

                    left_eye = eye_geom(_LEFT_EYE_UPPER, _LEFT_EYE_LOWER, _LEFT_EYE_CORNERS)
                    right_eye = eye_geom(_RIGHT_EYE_UPPER, _RIGHT_EYE_LOWER, _RIGHT_EYE_CORNERS)

                    ml = pt(61)
                    mr = pt(291)
                    mc_up = pt(13)
                    mc_lo = pt(14)
                    mc = ((mc_up[0] + mc_lo[0]) * 0.5, (mc_up[1] + mc_lo[1]) * 0.5)
                    mw = max(8.0, math.hypot(mr[0] - ml[0], mr[1] - ml[1]))

                    return FaceRig(
                        detected=True,
                        has_landmarks=True,
                        face_cx=fcx,
                        face_cy=fcy,
                        face_w=fw,
                        face_h=fh,
                        chin_x=chin_x,
                        chin_y=chin_y,
                        left_eye=left_eye,
                        right_eye=right_eye,
                        mouth_left=ml,
                        mouth_right=mr,
                        mouth_center=mc,
                        mouth_w=mw,
                        oval_pts=oval,
                    )
        except Exception as exc:
            logger.warning("MediaPipe face detection failed, falling back to Haar: %s", exc)

    # OpenCV Haar Cascade fallback (always available offline)
    try:
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        detector = cv2.CascadeClassifier(cascade_path)
        faces = detector.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=4, minSize=(60, 60))
        if len(faces) > 0:
            x, y, fw, fh = max(faces, key=lambda r: r[2] * r[3])
            fcx = float(x + fw * 0.5)
            fcy = float(y + fh * 0.5)
            return FaceRig(
                detected=True,
                has_landmarks=False,
                face_cx=fcx,
                face_cy=fcy,
                face_w=float(fw),
                face_h=float(fh),
                chin_x=fcx,
                chin_y=float(y + fh * 0.96),
                left_eye=(fcx - fw * 0.19, fcy - fh * 0.12, fw * 0.20, fh * 0.08),
                right_eye=(fcx + fw * 0.19, fcy - fh * 0.12, fw * 0.20, fh * 0.08),
                mouth_left=(fcx - fw * 0.17, fcy + fh * 0.24),
                mouth_right=(fcx + fw * 0.17, fcy + fh * 0.24),
                mouth_center=(fcx, fcy + fh * 0.24),
                mouth_w=float(fw * 0.34),
                oval_pts=None,
            )
    except Exception as exc:
        logger.debug("Haar face fallback failed: %s", exc)

    # Generic fallback (no face detected — still renders natural iPhone handheld motion + breeze)
    return FaceRig(
        detected=False,
        has_landmarks=False,
        face_cx=w * 0.5,
        face_cy=h * 0.44,
        face_w=w * 0.35,
        face_h=h * 0.30,
        chin_x=w * 0.5,
        chin_y=h * 0.58,
        left_eye=(w * 0.42, h * 0.40, w * 0.08, h * 0.03),
        right_eye=(w * 0.58, h * 0.40, w * 0.08, h * 0.03),
        mouth_left=(w * 0.44, h * 0.50),
        mouth_right=(w * 0.56, h * 0.50),
        mouth_center=(w * 0.50, h * 0.50),
        mouth_w=w * 0.12,
        oval_pts=None,
    )


def _smoothstep(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return x * x * (3.0 - 2.0 * x)


def _blink_curve(t: float, center_t: float, close_dur: float = 0.11, open_dur: float = 0.17) -> float:
    """Realistic asymmetric human blink curve (fast close, smooth open)."""
    dt = t - center_t
    if dt < -close_dur or dt > open_dur:
        return 0.0
    if dt <= 0.0:
        u = 1.0 + dt / close_dur  # 0 -> 1
        return math.sin(u * math.pi * 0.5) ** 2
    u = 1.0 - dt / open_dur  # 1 -> 0
    return _smoothstep(u)


def _build_masks(gh: int, gw: int, scale: float, rig: FaceRig) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Precompute soft feathered masks at coarse grid resolution (gh x gw):
    - head_mask: covers face + hair (for gentle head tilt / nod)
    - hair_breeze_mask: halo around hair & collar, excluding inner face (for breeze sway)
    - chest_mask: smooth region below chin (for calm breathing)
    """
    yy, xx = np.mgrid[0:gh, 0:gw].astype(np.float32)
    fx = xx / scale
    fy = yy / scale

    # Inner face ellipse (protected from hair breeze)
    inner_dx = (fx - rig.face_cx) / max(10.0, rig.face_w * 0.52)
    inner_dy = (fy - rig.face_cy) / max(10.0, rig.face_h * 0.56)
    inner_face = np.exp(-1.6 * (inner_dx * inner_dx + inner_dy * inner_dy))

    # Head + hair ellipse (centered slightly higher to include hair crown)
    head_cy = rig.face_cy - rig.face_h * 0.12
    head_dx = (fx - rig.face_cx) / max(10.0, rig.face_w * 0.92)
    head_dy = (fy - head_cy) / max(10.0, rig.face_h * 0.95)
    head_dist2 = head_dx * head_dx + head_dy * head_dy
    head_mask = np.clip(1.0 - np.clip((head_dist2 - 0.55) / 0.85, 0.0, 1.0), 0.0, 1.0)
    head_mask = head_mask * head_mask * (3.0 - 2.0 * head_mask)

    # Hair & shoulder halo mask for breeze (outer head/shoulder ring minus inner face)
    halo_dx = (fx - rig.face_cx) / max(10.0, rig.face_w * 1.35)
    halo_dy = (fy - (rig.face_cy + rig.face_h * 0.08)) / max(10.0, rig.face_h * 1.35)
    halo = np.exp(-0.9 * (halo_dx * halo_dx + halo_dy * halo_dy))
    hair_breeze_mask = np.clip(halo * (1.0 - inner_face * 0.95), 0.0, 1.0)

    # Chest / shoulder mask below chin for natural breathing
    chest_dy = (fy - (rig.chin_y + rig.face_h * 0.35)) / max(10.0, rig.face_h * 0.75)
    chest_dx = (fx - rig.face_cx) / max(10.0, rig.face_w * 1.65)
    below_chin = np.clip((fy - rig.chin_y) / max(8.0, rig.face_h * 0.25), 0.0, 1.0)
    chest_mask = below_chin * np.exp(-0.7 * (chest_dx * chest_dx + chest_dy * chest_dy))

    return head_mask.astype(np.float32), hair_breeze_mask.astype(np.float32), chest_mask.astype(np.float32)


def render_portrait_live_mov(
    source_bgr: np.ndarray,
    output_mov: Path,
    style_id: str = "tilt_smile",
    duration_sec: float = 2.8,
    intensity: float = 1.0,
    fps: int = 30,
    still_time_ratio: float = 0.15,
    custom_prompt: str = "",
) -> Tuple[float, np.ndarray, bool, float]:
    """Render an animated portrait MOV via local MediaPipe + OpenCV displacement fields -> FFmpeg.

    Returns (actual_duration_sec, cover_bgr, face_detected, still_time_sec).
    Cover frame is captured at the exact frame matching `still_time_sec` so iPhone
    Live Photo settles with zero framing jump.
    """
    if style_id not in PORTRAIT_STYLES:
        style_id = "tilt_smile"

    duration_sec = max(1.8, min(4.5, float(duration_sec)))
    intensity = max(0.3, min(1.6, float(intensity)))
    prompt_text = (custom_prompt or "").strip().lower()
    if prompt_text:
        if any(k in prompt_text for k in ("轻微", "微微", "轻柔", "克制", "缓慢", "gentle", "subtle")):
            intensity = max(0.35, intensity * 0.72)
        elif any(k in prompt_text for k in ("明显", "大幅", "生动", "强烈", "strong", "vivid")):
            intensity = min(1.6, intensity * 1.25)
    h, w = source_bgr.shape[:2]
    total_frames = max(30, int(round(duration_sec * fps)))

    rig = _detect_face_rig(source_bgr)
    logger.info(
        "Portrait render start | style=%s | size=%dx%d | dur=%.2fs | face_detected=%s | landmarks=%s",
        style_id, w, h, duration_sec, rig.detected, rig.has_landmarks,
    )

    # Coarse displacement grid (1/4 resolution) -> smooth & fast on CPU
    grid_scale = 0.25
    gw = max(32, int(round(w * grid_scale)))
    gh = max(32, int(round(h * grid_scale)))
    yy_g, xx_g = np.mgrid[0:gh, 0:gw].astype(np.float32)
    fx_g = xx_g / grid_scale
    fy_g = yy_g / grid_scale

    head_mask, hair_breeze_mask, chest_mask = _build_masks(gh, gw, grid_scale, rig)

    # Full-res identity coordinate grids (reused every frame)
    base_y, base_x = np.mgrid[0:h, 0:w].astype(np.float32)

    # Precompute eye & mouth Gaussian kernels on the coarse grid
    def _eye_kernel(eye: Tuple[float, float, float, float]) -> tuple[np.ndarray, float]:
        ecx, ecy, ew, eh = eye
        rx = max(4.0, ew * 0.56)
        ry = max(3.0, eh * 1.35)
        # Bias slightly above eye center so upper eyelid sweeps down smoothly
        k = np.exp(-(((fx_g - ecx) / rx) ** 2 + ((fy_g - (ecy - eh * 0.15)) / ry) ** 2))
        return k.astype(np.float32), eh

    left_eye_k, left_eh = _eye_kernel(rig.left_eye)
    right_eye_k, right_eh = _eye_kernel(rig.right_eye)

    # Tighter iris kernels for subtle gaze shift
    def _iris_kernel(eye: Tuple[float, float, float, float]) -> np.ndarray:
        ecx, ecy, ew, eh = eye
        rx = max(3.0, ew * 0.28)
        ry = max(2.5, eh * 0.65)
        return np.exp(-(((fx_g - ecx) / rx) ** 2 + ((fy_g - ecy) / ry) ** 2)).astype(np.float32)

    left_iris_k = _iris_kernel(rig.left_eye)
    right_iris_k = _iris_kernel(rig.right_eye)

    # Mouth corner kernels for natural smile
    smile_r = max(8.0, rig.mouth_w * 0.42)
    ml_x, ml_y = rig.mouth_left
    mr_x, mr_y = rig.mouth_right
    ml_k = np.exp(-(((fx_g - ml_x) / smile_r) ** 2 + ((fy_g - ml_y) / (smile_r * 0.85)) ** 2)).astype(np.float32)
    mr_k = np.exp(-(((fx_g - mr_x) / smile_r) ** 2 + ((fy_g - mr_y) / (smile_r * 0.85)) ** 2)).astype(np.float32)

    # Subtle cheek lift kernels (above mouth corners, below eyes)
    cheek_r = max(10.0, rig.face_w * 0.22)
    lc_k = np.exp(-(((fx_g - (ml_x - rig.mouth_w * 0.18)) / cheek_r) ** 2 + ((fy_g - (ml_y - rig.face_h * 0.14)) / cheek_r) ** 2)).astype(np.float32)
    rc_k = np.exp(-(((fx_g - (mr_x + rig.mouth_w * 0.18)) / cheek_r) ** 2 + ((fy_g - (mr_y - rig.face_h * 0.14)) / cheek_r) ** 2)).astype(np.float32)

    # Neck pivot for head tilt/nod
    pivot_x = rig.chin_x
    pivot_y = rig.chin_y + rig.face_h * 0.28
    rel_x = fx_g - pivot_x
    rel_y = fy_g - pivot_y

    # Subtle sensor micro-grain bank for authentic iPhone Live Photo feel
    rng = np.random.default_rng(108)
    grain_bank = [
        rng.normal(0.0, 1.15, size=(h // 2, w // 2, 1)).astype(np.float32)
        for _ in range(8)
    ]

    # Note: omit +faststart so `moov` stays after `mdat` for Apple `mebx` injection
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

    cover_bgr: Optional[np.ndarray] = None
    still_ratio = max(0.0, min(0.85, float(still_time_ratio)))
    cover_frame_idx = min(total_frames - 1, max(0, int(round(total_frames * still_ratio))))
    still_time_sec = round(cover_frame_idx / fps, 3)

    try:
        for i in range(total_frames):
            t = i / fps
            p = i / max(1, total_frames - 1)  # 0..1
            eased = _smoothstep(p)
            # Smooth bell wave (0 -> 1 -> 0) for organic gestures that return cleanly
            bell = math.sin(p * math.pi)
            soft_wave = math.sin(p * math.pi * 2.0)

            dx_g = np.zeros((gh, gw), dtype=np.float32)
            dy_g = np.zeros((gh, gw), dtype=np.float32)

            # 1. Determine facial & motion parameters
            blink = 0.0
            smile = 0.0
            head_tilt_deg = 0.0
            head_nod_px = 0.0
            head_turn_px = 0.0
            gaze_shift_px = 0.0
            breeze_amp = 0.0
            breath_px = rig.face_h * 0.006 * intensity * math.sin(p * math.pi * 2.0)

            if prompt_text:
                # Strict custom-prompt mode: start from zero and apply ONLY what the prompt requests
                if any(k in prompt_text for k in ("眨两次", "连眨", "眨两下", "double blink")):
                    blink = max(_blink_curve(t, duration_sec * 0.28), _blink_curve(t, duration_sec * 0.68))
                elif any(k in prompt_text for k in ("不眨眼", "不要眨眼", "no blink")):
                    blink = 0.0
                elif any(k in prompt_text for k in ("眨眼", "blink")):
                    blink = _blink_curve(t, duration_sec * 0.40)

                if any(k in prompt_text for k in ("不笑", "不要笑", "无表情", "高冷", "冷艳", "no smile")):
                    smile = 0.0
                elif any(k in prompt_text for k in ("大笑", "灿烂", "开心")):
                    smile = 1.05 * intensity * bell
                elif any(k in prompt_text for k in ("微笑", "浅笑", "笑", "smile")):
                    smile = 0.85 * intensity * bell

                if any(k in prompt_text for k in ("不歪头", "不要歪头")):
                    head_tilt_deg = 0.0
                elif any(k in prompt_text for k in ("左歪", "向左", "left tilt")):
                    head_tilt_deg = -2.1 * intensity * math.sin(p * math.pi * 0.92)
                elif any(k in prompt_text for k in ("右歪", "向右", "right tilt")):
                    head_tilt_deg = 2.1 * intensity * math.sin(p * math.pi * 0.92)
                elif any(k in prompt_text for k in ("歪头", "tilt")):
                    head_tilt_deg = 1.95 * intensity * math.sin(p * math.pi * 0.92)

                if any(k in prompt_text for k in ("点头", "nod")):
                    head_nod_px = rig.face_h * 0.025 * intensity * math.sin(p * math.pi * 1.15)

                if any(k in prompt_text for k in ("转眸", "转头", "看镜头", "回眸", "turn", "gaze")):
                    head_turn_px = rig.face_w * 0.026 * intensity * math.sin(p * math.pi * 0.85)
                    gaze_shift_px = rig.left_eye[2] * 0.12 * intensity * _smoothstep(min(1.0, p / 0.55))

                if any(k in prompt_text for k in ("微风", "吹风", "发丝", "飘动", "breeze", "wind")):
                    breeze_amp = max(2.4, rig.face_w * 0.024) * intensity

                if any(k in prompt_text for k in ("呼吸", "静谧", "breath")):
                    breath_px = rig.face_h * 0.016 * intensity * math.sin(p * math.pi * 2.0)
            else:
                if style_id == "tilt_smile":
                    blink = _blink_curve(t, duration_sec * 0.38)
                    smile = 0.85 * intensity * _smoothstep(min(1.0, p / 0.62)) * (1.0 - 0.15 * max(0.0, (p - 0.75) / 0.25))
                    head_tilt_deg = 1.9 * intensity * math.sin(p * math.pi * 0.92)
                elif style_id == "soft_breeze":
                    blink = _blink_curve(t, duration_sec * 0.52)
                    smile = 0.45 * intensity * bell
                    breeze_amp = max(2.2, rig.face_w * 0.022) * intensity
                    head_tilt_deg = 0.65 * intensity * math.sin(p * math.pi * 1.4)
                elif style_id == "turn_gaze":
                    blink = _blink_curve(t, duration_sec * 0.42)
                    smile = 0.35 * intensity * eased
                    head_turn_px = rig.face_w * 0.024 * intensity * math.sin(p * math.pi * 0.85)
                    gaze_shift_px = rig.left_eye[2] * 0.11 * intensity * _smoothstep(min(1.0, p / 0.55))
                    head_tilt_deg = -0.9 * intensity * bell
                elif style_id == "gentle_nod":
                    blink = _blink_curve(t, duration_sec * 0.34)
                    smile = 0.90 * intensity * bell
                    head_nod_px = rig.face_h * 0.024 * intensity * math.sin(p * math.pi * 1.15)
                    head_tilt_deg = 0.75 * intensity * math.sin(p * math.pi)
                elif style_id == "calm_breath":
                    blink = _blink_curve(t, duration_sec * 0.48, close_dur=0.14, open_dur=0.22)
                    smile = 0.18 * intensity * bell
                    breath_px = rig.face_h * 0.015 * intensity * math.sin(p * math.pi * 2.0)
                    head_nod_px = -rig.face_h * 0.008 * intensity * bell  # subtle chin lift

            # 2. Apply facial deformations when a face is detected
            if rig.detected:
                # 2a. Head tilt & nod (pivoted at neck base, feathered by head_mask)
                if abs(head_tilt_deg) > 0.01 or abs(head_nod_px) > 0.01 or abs(head_turn_px) > 0.01:
                    rad = math.radians(-head_tilt_deg)  # inverse mapping angle
                    c_a, s_a = math.cos(rad), math.sin(rad)
                    rot_dx = (rel_x * c_a - rel_y * s_a) - rel_x
                    rot_dy = (rel_x * s_a + rel_y * c_a) - rel_y
                    dx_g += (rot_dx - head_turn_px) * head_mask
                    dy_g += (rot_dy - head_nod_px) * head_mask

                # 2b. Natural eye blink (only when accurate landmarks or reliable eyes exist)
                if blink > 0.01 and rig.has_landmarks:
                    # Reverse-mapping: negative dy samples from above -> pulls upper eyelid downward
                    dy_g -= (blink * left_eh * 1.18) * left_eye_k
                    dy_g -= (blink * right_eh * 1.18) * right_eye_k

                # 2c. Subtle iris gaze shift
                if abs(gaze_shift_px) > 0.05 and rig.has_landmarks:
                    dx_g -= gaze_shift_px * (left_iris_k + right_iris_k)

                # 2d. Gentle natural smile (mouth corners lift + subtle cheek lift)
                if smile > 0.01 and rig.has_landmarks:
                    s_dx = rig.mouth_w * 0.042 * smile
                    s_dy = rig.mouth_w * 0.046 * smile
                    # Reverse-mapping: to move left corner left & up, sample slightly right & down
                    dx_g += s_dx * ml_k - s_dx * mr_k
                    dy_g += s_dy * (ml_k + mr_k)
                    # Subtle cheek lift
                    dy_g += (s_dy * 0.35) * (lc_k + rc_k)

                # 2e. Chest/shoulder breathing
                if abs(breath_px) > 0.05:
                    dy_g += breath_px * chest_mask

            # 3. Hair & collar breeze wave (works even with subtle fallback on non-portraits)
            if breeze_amp > 0.05:
                phase = fy_g * (2.0 * math.pi / max(60.0, rig.face_h * 0.9)) - t * 3.8
                wave_x = np.sin(phase) * breeze_amp + np.cos(phase * 0.6 + fx_g * 0.015) * (breeze_amp * 0.45)
                wave_y = np.cos(phase * 0.8) * (breeze_amp * 0.25)
                b_mask = hair_breeze_mask if rig.detected else np.full((gh, gw), 0.35, dtype=np.float32)
                dx_g += wave_x * b_mask
                dy_g += wave_y * b_mask

            # 4. Upsample displacement field to full resolution & remap
            dx_full = cv2.resize(dx_g, (w, h), interpolation=cv2.INTER_LINEAR)
            dy_full = cv2.resize(dy_g, (w, h), interpolation=cv2.INTER_LINEAR)
            map_x = base_x + dx_full
            map_y = base_y + dy_full

            frame = cv2.remap(
                source_bgr,
                map_x,
                map_y,
                interpolation=cv2.INTER_LINEAR,
                borderMode=cv2.BORDER_REFLECT_101,
            )

            # 5. Subtle upper-eyelid crease shading at peak blink for realism
            if blink > 0.45 and rig.has_landmarks:
                shade_alpha = (blink - 0.45) / 0.55 * 0.14
                eye_shade_g = np.clip(left_eye_k + right_eye_k, 0.0, 1.0)
                eye_shade = cv2.resize(eye_shade_g, (w, h), interpolation=cv2.INTER_LINEAR)[:, :, None]
                frame = np.clip(frame.astype(np.float32) * (1.0 - shade_alpha * eye_shade), 0, 255).astype(np.uint8)

            # 6. Organic iPhone handheld breathing camera matrix
            cx, cy = rig.face_cx if rig.detected else w * 0.5, rig.face_cy if rig.detected else h * 0.45
            if style_id == "calm_breath":
                cam_scale = 1.018 + 0.032 * intensity * eased
                cam_angle = 0.14 * intensity * math.sin(p * math.pi * 1.4)
                cam_tx = w * 0.0025 * intensity * soft_wave
                cam_ty = -h * 0.004 * intensity * eased
            else:
                cam_scale = 1.022 + 0.028 * intensity * eased + 0.004 * intensity * soft_wave
                cam_angle = 0.28 * intensity * math.sin(p * math.pi * 1.5)
                cam_tx = w * 0.0045 * intensity * soft_wave
                cam_ty = h * 0.0035 * intensity * math.sin(p * math.pi * 1.3 + 0.4)

            mat = cv2.getRotationMatrix2D((cx, cy), cam_angle, cam_scale)
            mat[0, 2] += cam_tx
            mat[1, 2] += cam_ty
            frame = cv2.warpAffine(
                frame,
                mat.astype(np.float32),
                (w, h),
                flags=cv2.INTER_LINEAR,
                borderMode=cv2.BORDER_REFLECT_101,
            )

            # 7. Subtle warm ambient light breathing for soft_breeze
            if style_id == "soft_breeze":
                lift = 1.0 + 0.025 * intensity * math.sin(p * math.pi)
                frame = np.clip(frame.astype(np.float32) * lift, 0, 255).astype(np.uint8)

            # 8. Ultra-subtle sensor micro-grain (authentic iPhone Live Photo texture)
            g_small = grain_bank[i % len(grain_bank)]
            g_full = cv2.resize(g_small, (w, h), interpolation=cv2.INTER_LINEAR)[:, :, None]
            frame = np.clip(frame.astype(np.float32) + g_full, 0, 255).astype(np.uint8)

            if i == cover_frame_idx:
                cover_bgr = frame.copy()

            proc.stdin.write(frame.tobytes())

        proc.stdin.close()
        stderr_out = proc.stderr.read().decode("utf-8", errors="ignore") if proc.stderr else ""
        ret = proc.wait(timeout=120)
        if ret != 0:
            raise RuntimeError(f"ffmpeg portrait render failed (code {ret}): {stderr_out[-500:]}")
    except Exception:
        proc.kill()
        raise

    assert cover_bgr is not None
    return round(total_frames / fps, 2), cover_bgr, rig.detected, still_time_sec
