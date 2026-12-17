"""FFmpeg transition & portrait animation synthesis + Apple Live Photo metadata injection."""

from __future__ import annotations

import logging
import struct
import subprocess
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Tuple

import cv2
import numpy as np
from PIL import Image

from app.config import settings
from app.services.image_utils import apply_demo_watermark, normalize_to_canvas
from app.services.motion_engine import MOTION_STYLES, render_organic_mov, resolve_motion_style
from app.services.mov_livephoto import inject_still_image_time_track
from app.services.portrait_animator import render_portrait_live_mov

logger = logging.getLogger(__name__)

ALLOWED_TRANSITIONS = {k: v["name"] for k, v in MOTION_STYLES.items()}


@dataclass
class LivePhotoResult:
    item_id: str
    base_name: str
    asset_id: str
    jpg_path: Path
    mov_path: Path
    mp4_path: Path
    zip_path: Path
    before_preview_path: Optional[Path]
    after_preview_path: Optional[Path]
    width: int
    height: int
    duration_sec: float
    face_detected: bool = True


def check_binaries() -> dict[str, str]:
    """Return versions of ffmpeg and exiftool or 'missing'."""
    status: dict[str, str] = {}
    for name, binary, args in [
        ("ffmpeg", settings.ffmpeg_bin, ["-version"]),
        ("exiftool", settings.exiftool_bin, ["-ver"]),
    ]:
        try:
            proc = subprocess.run(
                [binary, *args],
                capture_output=True,
                text=True,
                timeout=10,
                check=True,
            )
            first_line = (proc.stdout or proc.stderr).strip().splitlines()[0]
            status[name] = first_line
        except Exception as exc:
            status[name] = f"missing ({exc})"
    return status


def _build_apple_makernote(asset_id: str) -> bytes:
    """Build a minimal valid Apple iOS MakerNote containing tag 0x0011 (ContentIdentifier)."""
    value = asset_id.encode("ascii") + b"\x00"
    header = b"Apple iOS\x00\x00\x01MM"  # 14 bytes (big-endian IFD)
    value_offset = len(header) + 2 + 12 + 4
    ifd = (
        struct.pack(">H", 1)
        + struct.pack(">HHII", 0x0011, 2, len(value), value_offset)
        + struct.pack(">I", 0)
    )
    return header + ifd + value


def _build_apple_livephoto_exif(asset_id: str) -> bytes:
    """Build a complete EXIF APP1 payload with IFD0 (Apple/iPhone) + ExifIFD (Apple MakerNote)."""
    make_bytes = b"Apple\x00"
    model_bytes = b"iPhone\x00"
    makernote = _build_apple_makernote(asset_id)

    tiff_header = b"MM" + struct.pack(">HI", 42, 8)
    make_offset = 50
    model_offset = make_offset + len(make_bytes)
    exif_ifd_offset = model_offset + len(model_bytes)
    if exif_ifd_offset % 2:
        exif_ifd_offset += 1

    makernote_offset = exif_ifd_offset + 18

    ifd0 = (
        struct.pack(">H", 3)
        + struct.pack(">HHII", 0x010F, 2, len(make_bytes), make_offset)
        + struct.pack(">HHII", 0x0110, 2, len(model_bytes), model_offset)
        + struct.pack(">HHII", 0x8769, 4, 1, exif_ifd_offset)
        + struct.pack(">I", 0)
    )

    pad = b"\x00" * (exif_ifd_offset - (model_offset + len(model_bytes)))
    exif_ifd = (
        struct.pack(">H", 1)
        + struct.pack(">HHII", 0x927C, 7, len(makernote), makernote_offset)
        + struct.pack(">I", 0)
    )

    return b"Exif\x00\x00" + tiff_header + ifd0 + make_bytes + model_bytes + pad + exif_ifd + makernote


def _run_cmd(cmd: list[str], label: str) -> str:
    logger.debug("Running %s: %s", label, " ".join(cmd))
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()
        raise RuntimeError(f"{label} failed (code {proc.returncode}): {err[-600:]}")
    return proc.stdout


def _remux_web_mp4(source_mov: Path, preview_mp4: Path) -> None:
    """Create a browser-compatible H.264 MP4 preview (faststart, video-only) from MOV."""
    _run_cmd(
        [
            settings.ffmpeg_bin,
            "-y",
            "-i", str(source_mov),
            "-map", "0:v:0",
            "-an",
            "-c:v", "copy",
            "-movflags", "+faststart",
            str(preview_mp4),
        ],
        "ffmpeg remux web mp4",
    )


def _fit_even_original(img: Image.Image, max_side: int = 1280) -> Image.Image:
    """Preserve original aspect ratio while capping max dimension and ensuring even width/height."""
    w, h = img.size
    scale = min(1.0, max_side / max(w, h))
    new_w = max(2, int(round(w * scale)) // 2 * 2)
    new_h = max(2, int(round(h * scale)) // 2 * 2)
    if new_w == w and new_h == h:
        return img.copy()
    return img.resize((new_w, new_h), Image.Resampling.LANCZOS)


def _inject_apple_metadata(
    final_jpg: Path,
    final_mov: Path,
    cover_bgr: np.ndarray,
    still_time_sec: float,
) -> str:
    """Write matching Apple Live Photo UUID to JPG & MOV + inject `mebx` timed metadata track."""
    asset_id = str(uuid.uuid4()).upper()
    apple_exif = _build_apple_livephoto_exif(asset_id)

    cover_pil = Image.fromarray(cv2.cvtColor(cover_bgr, cv2.COLOR_BGR2RGB), mode="RGB")
    cover_pil.save(final_jpg, format="JPEG", quality=95, subsampling=2, exif=apple_exif)

    inject_still_image_time_track(final_mov, still_time_sec=still_time_sec)

    exif_mov_cmd = [
        settings.exiftool_bin,
        "-overwrite_original",
        "-api", "QuickTimeUTC",
        f"-Keys:ContentIdentifier={asset_id}",
        "-Keys:Make=Apple",
        "-Keys:Model=iPhone",
        str(final_mov),
    ]
    _run_cmd(exif_mov_cmd, "exiftool mov metadata")
    return asset_id


def synthesize_portrait_live_photo(
    source_img: Image.Image,
    output_dir: Path,
    base_name: str,
    style_id: str = "tilt_smile",
    target_size: Optional[Tuple[int, int]] = None,
    duration_sec: float = 2.8,
    motion_intensity: float = 1.0,
    watermark_enabled: bool | None = None,
    custom_prompt: str = "",
) -> LivePhotoResult:
    """Animate a single portrait photo locally (MediaPipe + OpenCV) into a real Apple Live Photo."""
    from app.services.storage import build_zip_archive

    output_dir.mkdir(parents=True, exist_ok=True)
    use_watermark = settings.enable_watermark if watermark_enabled is None else watermark_enabled

    if target_size is None:
        norm = _fit_even_original(source_img, max_side=1280)
    else:
        norm = normalize_to_canvas(source_img, target_size=target_size, pad_mode="blur")

    if use_watermark and settings.watermark_text:
        norm = apply_demo_watermark(norm, settings.watermark_text)

    width, height = norm.size
    final_jpg = output_dir / f"{base_name}.JPG"
    final_mov = output_dir / f"{base_name}.MOV"
    preview_mp4 = output_dir / f"{base_name}_preview.mp4"
    zip_path = output_dir / f"{base_name}_LivePhoto.zip"

    source_bgr = cv2.cvtColor(np.array(norm), cv2.COLOR_RGB2BGR)

    actual_dur, cover_bgr, face_detected, still_time_sec = render_portrait_live_mov(
        source_bgr=source_bgr,
        output_mov=final_mov,
        style_id=style_id,
        duration_sec=duration_sec,
        intensity=motion_intensity,
        fps=30,
        still_time_ratio=0.15,
        custom_prompt=custom_prompt,
    )

    # Remux web preview MP4 BEFORE injecting mebx track
    _remux_web_mp4(final_mov, preview_mp4)

    # Inject Apple Live Photo UUID + mebx still-image-time aligned to cover_bgr frame
    asset_id = _inject_apple_metadata(final_jpg, final_mov, cover_bgr, still_time_sec)

    build_zip_archive(zip_path, [final_jpg, final_mov])

    return LivePhotoResult(
        item_id=base_name,
        base_name=base_name,
        asset_id=asset_id,
        jpg_path=final_jpg,
        mov_path=final_mov,
        mp4_path=preview_mp4,
        zip_path=zip_path,
        before_preview_path=None,
        after_preview_path=None,
        width=width,
        height=height,
        duration_sec=actual_dur,
        face_detected=face_detected,
    )


def synthesize_live_photo(
    before_img: Image.Image,
    after_img: Image.Image,
    output_dir: Path,
    base_name: str,
    target_size: Tuple[int, int] = (1080, 1440),
    before_dur: float = 0.8,
    transition_dur: float = 0.9,
    after_dur: float = 0.8,
    transition: str = "handheld_glow",
    motion_intensity: float = 1.0,
    watermark_enabled: bool | None = None,
) -> LivePhotoResult:
    """Create paired Apple Live Photo (.JPG cover + .MOV organic transition video) with matching UUID."""
    from app.services.storage import build_zip_archive

    output_dir.mkdir(parents=True, exist_ok=True)
    style = resolve_motion_style(transition)

    before_dur = max(0.3, min(3.0, float(before_dur)))
    transition_dur = max(0.3, min(3.0, float(transition_dur)))
    after_dur = max(0.3, min(3.0, float(after_dur)))

    width, height = target_size
    use_watermark = settings.enable_watermark if watermark_enabled is None else watermark_enabled

    before_norm = normalize_to_canvas(before_img, target_size=target_size, pad_mode="blur")
    after_norm = normalize_to_canvas(after_img, target_size=target_size, pad_mode="blur")

    if use_watermark and settings.watermark_text:
        before_norm = apply_demo_watermark(before_norm, settings.watermark_text)
        after_norm = apply_demo_watermark(after_norm, settings.watermark_text)

    work_before = output_dir / f"_{base_name}_before.jpg"
    work_after = output_dir / f"_{base_name}_after.jpg"
    final_jpg = output_dir / f"{base_name}.JPG"
    final_mov = output_dir / f"{base_name}.MOV"
    preview_mp4 = output_dir / f"{base_name}_preview.mp4"
    zip_path = output_dir / f"{base_name}_LivePhoto.zip"

    before_norm.save(work_before, format="JPEG", quality=93, subsampling=2)
    after_norm.save(work_after, format="JPEG", quality=93, subsampling=2)

    before_bgr = cv2.cvtColor(np.array(before_norm), cv2.COLOR_RGB2BGR)
    after_bgr = cv2.cvtColor(np.array(after_norm), cv2.COLOR_RGB2BGR)

    total_dur, final_cover_bgr = render_organic_mov(
        before_bgr=before_bgr,
        after_bgr=after_bgr,
        output_mov=final_mov,
        before_dur=before_dur,
        transition_dur=transition_dur,
        after_dur=after_dur,
        style=style,
        motion_intensity=motion_intensity,
        fps=30,
    )

    _remux_web_mp4(final_mov, preview_mp4)

    still_time_sec = round(total_dur * 0.5, 3)
    asset_id = _inject_apple_metadata(final_jpg, final_mov, final_cover_bgr, still_time_sec)

    build_zip_archive(zip_path, [final_jpg, final_mov])

    return LivePhotoResult(
        item_id=base_name,
        base_name=base_name,
        asset_id=asset_id,
        jpg_path=final_jpg,
        mov_path=final_mov,
        mp4_path=preview_mp4,
        zip_path=zip_path,
        before_preview_path=work_before,
        after_preview_path=work_after,
        width=width,
        height=height,
        duration_sec=total_dur,
    )
