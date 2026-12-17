"""Image normalization, EXIF orientation handling, and optional demo watermarking."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Tuple

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

ALLOWED_RESOLUTIONS: dict[str, Tuple[int, int]] = {
    "1080x1440": (1080, 1440),
    "1080x1920": (1080, 1920),
    "1080x1080": (1080, 1080),
    "720x960": (720, 960),
}

_FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
]


def load_image_rgb(source: bytes | Path) -> Image.Image:
    """Load an image from bytes or path, fix EXIF orientation, and convert to RGB."""
    if isinstance(source, Path):
        img = Image.open(source)
    else:
        img = Image.open(io.BytesIO(source))
    img = ImageOps.exif_transpose(img)
    if img.mode != "RGB":
        img = img.convert("RGB")
    return img


def normalize_to_canvas(
    img: Image.Image,
    target_size: Tuple[int, int] = (1080, 1440),
    pad_mode: str = "blur",
) -> Image.Image:
    """Resize image proportionally to fit target_size without distortion, padding edges."""
    target_w, target_h = target_size
    src_w, src_h = img.size

    if src_w == target_w and src_h == target_h:
        return img.copy()

    scale = min(target_w / src_w, target_h / src_h)
    new_w = max(1, int(round(src_w * scale)))
    new_h = max(1, int(round(src_h * scale)))
    resized = img.resize((new_w, new_h), Image.Resampling.LANCZOS)

    if new_w == target_w and new_h == target_h:
        return resized

    if pad_mode == "blur":
        # Soft blurred background fill prevents harsh black bars on mismatched aspect ratios
        cover_scale = max(target_w / src_w, target_h / src_h)
        bg_w = max(target_w, int(round(src_w * cover_scale)))
        bg_h = max(target_h, int(round(src_h * cover_scale)))
        bg = img.resize((bg_w, bg_h), Image.Resampling.BILINEAR)
        left = (bg_w - target_w) // 2
        top = (bg_h - target_h) // 2
        bg = bg.crop((left, top, left + target_w, top + target_h))
        bg = bg.filter(ImageFilter.GaussianBlur(radius=32))
        # Subtle darkening so foreground portrait pops cleanly
        overlay = Image.new("RGB", (target_w, target_h), (18, 18, 22))
        canvas = Image.blend(bg, overlay, alpha=0.25)
    else:
        canvas = Image.new("RGB", (target_w, target_h), (16, 16, 20))

    offset_x = (target_w - new_w) // 2
    offset_y = (target_h - new_h) // 2
    canvas.paste(resized, (offset_x, offset_y))
    return canvas


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in _FONT_CANDIDATES:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def _ascii_safe_watermark(text: str) -> str:
    """Fallback to ASCII if text has non-ASCII characters and no CJK font is installed."""
    if all(ord(ch) < 128 for ch in text):
        return text
    # DejaVu / Liberation fonts do not include CJK glyphs; avoid tofu boxes
    ascii_part = "".join(ch for ch in text if ord(ch) < 128).strip(" ·|-_")
    return ascii_part if len(ascii_part) >= 4 else "LIVE PHOTO DEMO PREVIEW"


def apply_demo_watermark(img: Image.Image, text: str) -> Image.Image:
    """Apply a clean, non-intrusive demo watermark (corner pill + faint center mark)."""
    safe_text = _ascii_safe_watermark(text)
    base = img.convert("RGBA")
    w, h = base.size

    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # 1. Subtle diagonal watermark across center
    diag_font = _load_font(max(24, w // 26))
    bbox = draw.textbbox((0, 0), safe_text, font=diag_font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]

    txt_layer = Image.new("RGBA", (tw + 40, th + 40), (0, 0, 0, 0))
    txt_draw = ImageDraw.Draw(txt_layer)
    txt_draw.text((20, 20), safe_text, font=diag_font, fill=(255, 255, 255, 42))
    rotated = txt_layer.rotate(24, expand=True, resample=Image.Resampling.BICUBIC)
    rx = (w - rotated.width) // 2
    ry = (h - rotated.height) // 2
    overlay.alpha_composite(rotated, dest=(rx, ry))

    # 2. Crisp bottom-right pill badge
    badge_font = _load_font(max(16, w // 52))
    bb = draw.textbbox((0, 0), safe_text, font=badge_font)
    bw, bh = bb[2] - bb[0], bb[3] - bb[1]
    pad_x, pad_y = 18, 10
    margin = max(20, w // 36)
    x2 = w - margin
    y2 = h - margin
    x1 = x2 - bw - pad_x * 2
    y1 = y2 - bh - pad_y * 2
    draw.rounded_rectangle(
        [x1, y1, x2, y2],
        radius=12,
        fill=(15, 15, 20, 128),
        outline=(255, 255, 255, 65),
        width=1,
    )
    draw.text(
        (x1 + pad_x, y1 + pad_y - bb[1]),
        safe_text,
        font=badge_font,
        fill=(255, 255, 255, 215),
    )

    return Image.alpha_composite(base, overlay).convert("RGB")
