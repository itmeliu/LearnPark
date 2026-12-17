"""AI Medical Aesthetics After-Image Generator Service.

Architecture Note:
------------------
This module isolates the "single-image before -> after beauty generation" step
behind `BaseBeautyGenerator`.
- In the current CPU Demo phase, `DemoFilterGenerator` uses lightweight OpenCV +
  Pillow edge-preserving skin enhancement filters to simulate preset treatments.
- For production with a GPU server, switch `AI_PROVIDER=comfyui` and implement
  the workflow dispatch inside `ComfyUIGenerator.generate()` without touching
  the FastAPI endpoints, frontend UI, or Live Photo synthesis pipeline.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Dict

import cv2
import numpy as np
from PIL import Image, ImageEnhance

from app.config import settings


@dataclass(frozen=True)
class BeautyPreset:
    id: str
    name: str
    subtitle: str
    description: str


BEAUTY_PRESETS: Dict[str, BeautyPreset] = {
    "hydrafacial": BeautyPreset(
        id="hydrafacial",
        name="水光嫩肤",
        subtitle="HydraFacial Glow",
        description="柔焦磨皮 + 透亮水光提气色，保留五官细节",
    ),
    "brightening": BeautyPreset(
        id="brightening",
        name="祛斑提亮",
        subtitle="Spot & Radiance",
        description="淡化局部暗沉与瑕疵，整体肤色均匀净透",
    ),
    "contouring": BeautyPreset(
        id="contouring",
        name="轮廓微调",
        subtitle="Contour Sculpt",
        description="强化光影立体感与面部微对比，打造精致轮廓感",
    ),
    "anti_aging": BeautyPreset(
        id="anti_aging",
        name="紧致抗衰",
        subtitle="Firming Lift",
        description="柔化细纹阴影 + 暖调健康气色 + 眼唇清晰度提升",
    ),
}


class BaseBeautyGenerator(ABC):
    """Abstract interface for generating an aesthetic 'after' photo from a 'before' photo."""

    @abstractmethod
    def generate(self, before_image: Image.Image, preset_id: str) -> Image.Image:
        """Return a newly generated RGB Pillow Image representing the 'after' result."""
        raise NotImplementedError


class DemoFilterGenerator(BaseBeautyGenerator):
    """CPU-friendly OpenCV/Pillow beauty filter placeholder for the Web Demo."""

    def generate(self, before_image: Image.Image, preset_id: str) -> Image.Image:
        if preset_id not in BEAUTY_PRESETS:
            preset_id = "hydrafacial"

        rgb = np.array(before_image.convert("RGB"), dtype=np.uint8)
        bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)

        if preset_id == "hydrafacial":
            out_bgr = self._preset_hydrafacial(bgr)
        elif preset_id == "brightening":
            out_bgr = self._preset_brightening(bgr)
        elif preset_id == "contouring":
            out_bgr = self._preset_contouring(bgr)
        elif preset_id == "anti_aging":
            out_bgr = self._preset_anti_aging(bgr)
        else:
            out_bgr = self._preset_hydrafacial(bgr)

        out_rgb = cv2.cvtColor(out_bgr, cv2.COLOR_BGR2RGB)
        return Image.fromarray(out_rgb, mode="RGB")

    @staticmethod
    def _skin_mask(bgr: np.ndarray) -> np.ndarray:
        """Soft skin-region probability mask in YCrCb space (0..1 float32)."""
        ycrcb = cv2.cvtColor(bgr, cv2.COLOR_BGR2YCrCb)
        lower = np.array([0, 132, 77], dtype=np.uint8)
        upper = np.array([255, 175, 130], dtype=np.uint8)
        raw = cv2.inRange(ycrcb, lower, upper).astype(np.float32) / 255.0
        # Feather mask edges so transitions are invisible
        soft = cv2.GaussianBlur(raw, (31, 31), 0)
        return soft[:, :, None]

    @staticmethod
    def _unsharp_mask(bgr: np.ndarray, amount: float = 0.35, sigma: float = 1.5) -> np.ndarray:
        blurred = cv2.GaussianBlur(bgr, (0, 0), sigma)
        sharpened = cv2.addWeighted(bgr, 1.0 + amount, blurred, -amount, 0)
        return np.clip(sharpened, 0, 255).astype(np.uint8)

    def _preset_hydrafacial(self, bgr: np.ndarray) -> np.ndarray:
        """Dewy, hydrated glow with edge-preserving skin smoothing."""
        mask = self._skin_mask(bgr)
        smooth = cv2.bilateralFilter(bgr, d=9, sigmaColor=55, sigmaSpace=55)
        smooth = cv2.bilateralFilter(smooth, d=7, sigmaColor=40, sigmaSpace=40)

        # Blend smoothed skin with original (keep hair, eyes, background sharp)
        blended = (bgr.astype(np.float32) * (1.0 - 0.72 * mask) + smooth.astype(np.float32) * (0.72 * mask))

        # Lift luminance & add subtle dewy glow in LAB space
        lab = cv2.cvtColor(np.clip(blended, 0, 255).astype(np.uint8), cv2.COLOR_BGR2LAB).astype(np.float32)
        l_ch, a_ch, b_ch = cv2.split(lab)
        l_ch = np.clip(l_ch * 1.07 + 6.0 * mask[:, :, 0], 0, 255)
        # Slight rosy freshness
        a_ch = np.clip(a_ch + 2.5 * mask[:, :, 0], 0, 255)
        b_ch = np.clip(b_ch - 2.0 * mask[:, :, 0], 0, 255)
        res = cv2.cvtColor(cv2.merge([l_ch, a_ch, b_ch]).astype(np.uint8), cv2.COLOR_LAB2BGR)

        # Soft dreamy highlight bloom
        bloom = cv2.GaussianBlur(res, (0, 0), 12)
        res = cv2.addWeighted(res, 0.90, bloom, 0.10, 0)
        return self._unsharp_mask(res, amount=0.25, sigma=1.2)

    def _preset_brightening(self, bgr: np.ndarray) -> np.ndarray:
        """Spot-softening and luminous tone evening."""
        mask = self._skin_mask(bgr)
        # Median + bilateral suppresses small spots/freckles while preserving contours
        denoise = cv2.medianBlur(bgr, 5)
        smooth = cv2.bilateralFilter(denoise, d=11, sigmaColor=65, sigmaSpace=65)
        blended = bgr.astype(np.float32) * (1.0 - 0.78 * mask) + smooth.astype(np.float32) * (0.78 * mask)

        # Brighten & reduce yellow dullness in LAB
        lab = cv2.cvtColor(np.clip(blended, 0, 255).astype(np.uint8), cv2.COLOR_BGR2LAB).astype(np.float32)
        l_ch, a_ch, b_ch = cv2.split(lab)
        # Gentle gamma lift on skin
        l_norm = l_ch / 255.0
        l_lifted = np.power(np.clip(l_norm, 1e-4, 1.0), 0.86) * 255.0
        l_ch = l_ch * (1.0 - 0.85 * mask[:, :, 0]) + l_lifted * (0.85 * mask[:, :, 0])
        b_ch = np.clip(b_ch - 5.5 * mask[:, :, 0], 0, 255)
        res = cv2.cvtColor(cv2.merge([l_ch, a_ch, b_ch]).astype(np.uint8), cv2.COLOR_LAB2BGR)

        return self._unsharp_mask(res, amount=0.30, sigma=1.1)

    def _preset_contouring(self, bgr: np.ndarray) -> np.ndarray:
        """Refined facial sculpting feel via smooth skin + studio micro-contrast."""
        mask = self._skin_mask(bgr)
        smooth = cv2.bilateralFilter(bgr, d=9, sigmaColor=50, sigmaSpace=50)
        blended = bgr.astype(np.float32) * (1.0 - 0.65 * mask) + smooth.astype(np.float32) * (0.65 * mask)
        base = np.clip(blended, 0, 255).astype(np.uint8)

        # Local contrast enhancement (CLAHE on luminance)
        lab = cv2.cvtColor(base, cv2.COLOR_BGR2LAB)
        l_ch, a_ch, b_ch = cv2.split(lab)
        clahe = cv2.createCLAHE(clipLimit=1.8, tileGridSize=(8, 8))
        l_clahe = clahe.apply(l_ch)
        l_mix = cv2.addWeighted(l_ch, 0.55, l_clahe, 0.45, 4)
        res = cv2.cvtColor(cv2.merge([l_mix, a_ch, b_ch]), cv2.COLOR_LAB2BGR)

        # Subtle studio lighting vignette to emphasize center facial structure
        h, w = res.shape[:2]
        y_grid, x_grid = np.ogrid[:h, :w]
        cy, cx = h * 0.46, w * 0.5
        dist = np.sqrt(((x_grid - cx) / (w * 0.65)) ** 2 + ((y_grid - cy) / (h * 0.65)) ** 2)
        vignette = np.clip(1.0 - 0.14 * np.power(dist, 2.0), 0.84, 1.03).astype(np.float32)
        res = np.clip(res.astype(np.float32) * vignette[:, :, None], 0, 255).astype(np.uint8)

        return self._unsharp_mask(res, amount=0.40, sigma=1.3)

    def _preset_anti_aging(self, bgr: np.ndarray) -> np.ndarray:
        """Soften fine lines & under-eye shadows while keeping eyes/lips crisp."""
        mask = self._skin_mask(bgr)
        smooth = cv2.bilateralFilter(bgr, d=11, sigmaColor=70, sigmaSpace=70)
        blended = bgr.astype(np.float32) * (1.0 - 0.70 * mask) + smooth.astype(np.float32) * (0.70 * mask)

        # Lift shadows gently & add healthy warmth
        pil_img = Image.fromarray(cv2.cvtColor(np.clip(blended, 0, 255).astype(np.uint8), cv2.COLOR_BGR2RGB))
        pil_img = ImageEnhance.Brightness(pil_img).enhance(1.06)
        pil_img = ImageEnhance.Color(pil_img).enhance(1.08)
        pil_img = ImageEnhance.Contrast(pil_img).enhance(1.04)

        res = cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)
        return self._unsharp_mask(res, amount=0.35, sigma=1.2)


class ComfyUIGenerator(BaseBeautyGenerator):
    """Reserved production hook for remote GPU ComfyUI API integration.

    To enable in production:
    1. Set `AI_PROVIDER=comfyui` and `COMFYUI_API_URL=http://<gpu-host>:8188`
    2. Upload `before_image` to `{COMFYUI_API_URL}/upload/image`
    3. Dispatch preset-specific workflow JSON to `{COMFYUI_API_URL}/prompt`
    4. Poll `{COMFYUI_API_URL}/history/{prompt_id}` and fetch output via `/view`
    """

    def __init__(self, api_url: str, api_key: str = "") -> None:
        self.api_url = api_url.rstrip("/")
        self.api_key = api_key

    def generate(self, before_image: Image.Image, preset_id: str) -> Image.Image:
        if not self.api_url:
            raise RuntimeError(
                "COMFYUI_API_URL is not configured. Set AI_PROVIDER=demo_filter for CPU demo mode."
            )
        raise NotImplementedError(
            f"ComfyUIGenerator hook is reserved for GPU deployment (target: {self.api_url}, preset: {preset_id})."
        )


def get_ai_generator() -> BaseBeautyGenerator:
    """Factory returning the configured AI beauty generator backend."""
    if settings.ai_provider.lower() == "comfyui":
        return ComfyUIGenerator(
            api_url=settings.comfyui_api_url,
            api_key=settings.comfyui_api_key,
        )
    return DemoFilterGenerator()
