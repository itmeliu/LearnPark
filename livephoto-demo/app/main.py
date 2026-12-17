"""FastAPI PC Studio Live Photo Generator (100% Local Open-Source Engine: MediaPipe + OpenCV + FFmpeg + ExifTool)."""

from __future__ import annotations

import asyncio
import logging
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, List, Optional, Tuple

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.services.ai_generator import BEAUTY_PRESETS, get_ai_generator
from app.services.image_utils import ALLOWED_RESOLUTIONS, load_image_rgb
from app.services.livephoto import (
    LivePhotoResult,
    check_binaries,
    synthesize_live_photo,
    synthesize_portrait_live_photo,
)
from app.services.motion_engine import MOTION_STYLES
from app.services.portrait_animator import PORTRAIT_STYLES, get_portrait_engine_info
from app.services.storage import (
    build_zip_archive,
    cleanup_expired_tasks,
    create_task_dir,
    ensure_data_dir,
    get_task_dir,
    sanitize_stem,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("livephoto")

STATIC_DIR = Path(__file__).resolve().parent / "static"
SAMPLES_DIR = STATIC_DIR / "samples"


async def _cleanup_loop() -> None:
    interval = max(60, settings.cleanup_interval_minutes * 60)
    while True:
        await asyncio.sleep(interval)
        try:
            await run_in_threadpool(cleanup_expired_tasks)
        except Exception as exc:
            logger.warning("Periodic cleanup failed: %s", exc)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_data_dir()
    binaries = check_binaries()
    engine_info = get_portrait_engine_info()
    logger.info(
        "LivePhoto PC Studio starting | engine=%s | binaries=%s",
        engine_info["engine_name"],
        binaries,
    )
    cleanup_task = asyncio.create_task(_cleanup_loop())
    try:
        yield
    finally:
        cleanup_task.cancel()
        try:
            await cleanup_task
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title="轻动实况 Studio · 本地开源 Live Photo 生成工作台",
    version="3.0.0",
    lifespan=lifespan,
)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def _parse_resolution(res_key: str, allow_original: bool = True) -> Optional[Tuple[int, int]]:
    if allow_original and res_key == "original":
        return None
    return ALLOWED_RESOLUTIONS.get(res_key, (1080, 1440))


def _serialize_item(task_id: str, res: LivePhotoResult, label: str, mode: str) -> dict[str, Any]:
    base = f"api/tasks/{task_id}/file"
    return {
        "item_id": res.item_id,
        "label": label,
        "mode": mode,
        "asset_id": res.asset_id,
        "width": res.width,
        "height": res.height,
        "duration_sec": res.duration_sec,
        "face_detected": res.face_detected,
        "jpg_name": res.jpg_path.name,
        "mov_name": res.mov_path.name,
        "jpg_url": f"{base}/{res.jpg_path.name}",
        "mov_url": f"{base}/{res.mov_path.name}",
        "mp4_url": f"{base}/{res.mp4_path.name}",
        "zip_url": f"{base}/{res.zip_path.name}",
        "before_url": f"{base}/{res.before_preview_path.name}" if res.before_preview_path else "",
        "after_url": f"{base}/{res.after_preview_path.name}" if res.after_preview_path else "",
    }


async def _read_upload_image(upload: UploadFile) -> tuple[Any, str]:
    raw = await upload.read()
    max_bytes = settings.max_file_size_mb * 1024 * 1024
    if not raw:
        raise HTTPException(status_code=400, detail=f"文件 {upload.filename or ''} 为空")
    if len(raw) > max_bytes:
        raise HTTPException(
            status_code=400,
            detail=f"文件 {upload.filename or ''} 超过 {settings.max_file_size_mb}MB 限制",
        )
    try:
        img = load_image_rgb(raw)
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail=f"无法解析图片 {upload.filename or ''}，请上传 JPG / PNG / WebP 格式",
        ) from exc
    return img, upload.filename or "photo.jpg"


# ---------------------------------------------------------------------------
# Pages & Metadata
# ---------------------------------------------------------------------------


@app.get("/", response_class=HTMLResponse)
async def index() -> HTMLResponse:
    return HTMLResponse((STATIC_DIR / "index.html").read_text(encoding="utf-8"))


@app.get("/api/health")
async def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "binaries": check_binaries(),
        "engine": get_portrait_engine_info(),
    }


@app.get("/api/config")
async def get_config() -> dict[str, Any]:
    samples = []
    if SAMPLES_DIR.exists():
        for idx, p in enumerate(sorted(SAMPLES_DIR.glob("*.jpg")), start=1):
            samples.append({"id": f"sample_{idx}", "name": f"示例人像 {idx}", "url": f"static/samples/{p.name}"})

    return {
        "app_name": settings.app_name,
        "max_batch_size": settings.max_batch_size,
        "max_file_size_mb": settings.max_file_size_mb,
        "retention_hours": settings.retention_hours,
        "enable_watermark": settings.enable_watermark,
        "engine": get_portrait_engine_info(),
        "binaries": check_binaries(),
        "portrait_styles": list(PORTRAIT_STYLES.values()),
        "motion_styles": [
            {"id": k, "name": v["name"], "tag": v["tag"], "desc": v["desc"]}
            for k, v in MOTION_STYLES.items()
        ],
        "beauty_presets": [
            {
                "id": p.id,
                "name": p.name,
                "subtitle": p.subtitle,
                "description": p.description,
            }
            for p in BEAUTY_PRESETS.values()
        ],
        "resolutions": [
            {"id": "original", "label": "保持原图比例（推荐）"},
            {"id": "1080x1440", "label": "1080 × 1440（3:4 小红书竖屏）"},
            {"id": "1080x1920", "label": "1080 × 1920（9:16 抖音全屏）"},
            {"id": "1080x1080", "label": "1080 × 1080（1:1 方形）"},
            {"id": "720x960", "label": "720 × 960（极速轻量）"},
        ],
        "samples": samples,
    }


# ---------------------------------------------------------------------------
# Mode 1: Open-Source Portrait Animation Live Photo (MediaPipe + OpenCV)
# ---------------------------------------------------------------------------


@app.post("/api/generate/portrait")
async def generate_portrait_livephotos(
    images: List[UploadFile] = File(...),
    style_id: str = Form("tilt_smile"),
    custom_prompt: str = Form(""),
    resolution: str = Form("original"),
    duration_sec: float = Form(2.8),
    motion_intensity: float = Form(1.0),
    watermark: bool = Form(False),
) -> dict[str, Any]:
    if not images:
        raise HTTPException(status_code=400, detail="请至少上传一张照片")
    if len(images) > settings.max_batch_size:
        raise HTTPException(status_code=400, detail=f"单次最多批量处理 {settings.max_batch_size} 张图片")

    loaded = [await _read_upload_image(f) for f in images]
    target_size = _parse_resolution(resolution, allow_original=True)
    task_id = f"pt_{uuid.uuid4().hex[:10]}"
    task_dir = create_task_dir(task_id)

    def _run_batch() -> tuple[list[dict[str, Any]], Optional[str]]:
        items: list[dict[str, Any]] = []
        all_files: list[Path] = []
        clean_prompt = (custom_prompt or "").strip()[:300]
        style_name = PORTRAIT_STYLES.get(style_id, PORTRAIT_STYLES["tilt_smile"])["name"]
        label_suffix = f"自定义提示词" if clean_prompt else style_name

        for idx, (img, filename) in enumerate(loaded, start=1):
            stem = sanitize_stem(filename, f"IMG_{idx:02d}")
            base_name = f"{stem}_{idx:02d}"
            res = synthesize_portrait_live_photo(
                source_img=img,
                output_dir=task_dir,
                base_name=base_name,
                style_id=style_id,
                target_size=target_size,
                duration_sec=duration_sec,
                motion_intensity=motion_intensity,
                watermark_enabled=watermark,
                custom_prompt=clean_prompt,
            )
            items.append(_serialize_item(task_id, res, f"{stem} · {label_suffix}", "portrait"))
            all_files.extend([res.jpg_path, res.mov_path])

        batch_zip_url = None
        if len(items) > 1:
            batch_zip = task_dir / f"LivePhoto_Batch_{task_id}.zip"
            build_zip_archive(batch_zip, all_files)
            batch_zip_url = f"api/tasks/{task_id}/file/{batch_zip.name}"
        elif len(items) == 1:
            batch_zip_url = items[0]["zip_url"]

        return items, batch_zip_url

    try:
        items, batch_zip_url = await run_in_threadpool(_run_batch)
    except Exception as exc:
        logger.exception("Portrait batch generation failed")
        raise HTTPException(status_code=500, detail=f"实况图生成失败：{exc}") from exc

    return {
        "task_id": task_id,
        "mode": "portrait",
        "count": len(items),
        "items": items,
        "batch_zip_url": batch_zip_url,
    }


# ---------------------------------------------------------------------------
# Mode 2: Dual-Photo Before/After Comparison Live Photo
# ---------------------------------------------------------------------------


@app.post("/api/generate/compare")
async def generate_compare_livephotos(
    before_images: List[UploadFile] = File(...),
    after_images: List[UploadFile] = File(...),
    transition: str = Form("handheld_glow"),
    resolution: str = Form("1080x1440"),
    before_dur: float = Form(0.8),
    transition_dur: float = Form(0.9),
    after_dur: float = Form(0.8),
    motion_intensity: float = Form(1.0),
    watermark: bool = Form(False),
) -> dict[str, Any]:
    if not before_images or not after_images:
        raise HTTPException(status_code=400, detail="请同时上传「变化前」和「变化后」照片")
    if len(before_images) != len(after_images):
        raise HTTPException(
            status_code=400,
            detail=f"前后图数量不匹配（前 {len(before_images)} 张，后 {len(after_images)} 张），请保持一一对应",
        )
    if len(before_images) > settings.max_batch_size:
        raise HTTPException(status_code=400, detail=f"单次最多批量合成 {settings.max_batch_size} 组")

    before_loaded = [await _read_upload_image(f) for f in before_images]
    after_loaded = [await _read_upload_image(f) for f in after_images]
    target_size = _parse_resolution(resolution, allow_original=False) or (1080, 1440)
    task_id = f"cmp_{uuid.uuid4().hex[:10]}"
    task_dir = create_task_dir(task_id)

    def _run_batch() -> tuple[list[dict[str, Any]], Optional[str]]:
        items: list[dict[str, Any]] = []
        all_files: list[Path] = []
        for idx, ((b_img, b_name), (a_img, _a_name)) in enumerate(zip(before_loaded, after_loaded), start=1):
            stem = sanitize_stem(b_name, f"PAIR_{idx:02d}")
            base_name = f"{stem}_compare_{idx:02d}"
            res = synthesize_live_photo(
                before_img=b_img,
                after_img=a_img,
                output_dir=task_dir,
                base_name=base_name,
                target_size=target_size,
                before_dur=before_dur,
                transition_dur=transition_dur,
                after_dur=after_dur,
                transition=transition,
                motion_intensity=motion_intensity,
                watermark_enabled=watermark,
            )
            items.append(_serialize_item(task_id, res, f"对比组 #{idx} · {stem}", "compare"))
            all_files.extend([res.jpg_path, res.mov_path])

        batch_zip_url = None
        if len(items) > 1:
            batch_zip = task_dir / f"LivePhoto_Compare_{task_id}.zip"
            build_zip_archive(batch_zip, all_files)
            batch_zip_url = f"api/tasks/{task_id}/file/{batch_zip.name}"
        elif len(items) == 1:
            batch_zip_url = items[0]["zip_url"]

        return items, batch_zip_url

    try:
        items, batch_zip_url = await run_in_threadpool(_run_batch)
    except Exception as exc:
        logger.exception("Compare batch generation failed")
        raise HTTPException(status_code=500, detail=f"双图对比实况合成失败：{exc}") from exc

    return {
        "task_id": task_id,
        "mode": "compare",
        "count": len(items),
        "items": items,
        "batch_zip_url": batch_zip_url,
    }


# ---------------------------------------------------------------------------
# Mode 3: Single-Photo Local Beauty Before->After Live Photo
# ---------------------------------------------------------------------------


@app.post("/api/generate/beauty")
async def generate_beauty_livephotos(
    images: List[UploadFile] = File(...),
    preset_id: str = Form("hydrafacial"),
    transition: str = Form("handheld_glow"),
    resolution: str = Form("1080x1440"),
    before_dur: float = Form(0.8),
    transition_dur: float = Form(0.9),
    after_dur: float = Form(0.8),
    motion_intensity: float = Form(1.0),
    watermark: bool = Form(False),
) -> dict[str, Any]:
    if not images:
        raise HTTPException(status_code=400, detail="请至少上传一张人像照片")
    if len(images) > settings.max_batch_size:
        raise HTTPException(status_code=400, detail=f"单次最多批量处理 {settings.max_batch_size} 张图片")

    loaded = [await _read_upload_image(f) for f in images]
    target_size = _parse_resolution(resolution, allow_original=False) or (1080, 1440)
    task_id = f"bty_{uuid.uuid4().hex[:10]}"
    task_dir = create_task_dir(task_id)

    def _run_batch() -> tuple[list[dict[str, Any]], Optional[str]]:
        generator = get_ai_generator()
        preset = BEAUTY_PRESETS.get(preset_id, BEAUTY_PRESETS["hydrafacial"])
        items: list[dict[str, Any]] = []
        all_files: list[Path] = []

        for idx, (img, filename) in enumerate(loaded, start=1):
            stem = sanitize_stem(filename, f"BEAUTY_{idx:02d}")
            base_name = f"{stem}_{preset.id}_{idx:02d}"
            after_img = generator.generate(img, preset.id)
            res = synthesize_live_photo(
                before_img=img,
                after_img=after_img,
                output_dir=task_dir,
                base_name=base_name,
                target_size=target_size,
                before_dur=before_dur,
                transition_dur=transition_dur,
                after_dur=after_dur,
                transition=transition,
                motion_intensity=motion_intensity,
                watermark_enabled=watermark,
            )
            items.append(_serialize_item(task_id, res, f"{stem} · {preset.name}", "beauty"))
            all_files.extend([res.jpg_path, res.mov_path])

        batch_zip_url = None
        if len(items) > 1:
            batch_zip = task_dir / f"LivePhoto_Beauty_{task_id}.zip"
            build_zip_archive(batch_zip, all_files)
            batch_zip_url = f"api/tasks/{task_id}/file/{batch_zip.name}"
        elif len(items) == 1:
            batch_zip_url = items[0]["zip_url"]

        return items, batch_zip_url

    try:
        items, batch_zip_url = await run_in_threadpool(_run_batch)
    except Exception as exc:
        logger.exception("Beauty batch generation failed")
        raise HTTPException(status_code=500, detail=f"美颜对比实况生成失败：{exc}") from exc

    return {
        "task_id": task_id,
        "mode": "beauty",
        "count": len(items),
        "items": items,
        "batch_zip_url": batch_zip_url,
    }


# ---------------------------------------------------------------------------
# File Download / Preview
# ---------------------------------------------------------------------------


@app.get("/api/tasks/{task_id}/file/{filename}")
async def serve_task_file(
    task_id: str,
    filename: str,
    download: int = Query(0),
) -> FileResponse:
    if "/" in filename or "\\" in filename or ".." in filename:
        raise HTTPException(status_code=400, detail="非法文件名")
    try:
        task_dir = get_task_dir(task_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    target = task_dir / filename
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail="文件已过期或不存在")

    ext = target.suffix.lower()
    media_type = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".mov": "video/quicktime",
        ".mp4": "video/mp4",
        ".zip": "application/zip",
    }.get(ext, "application/octet-stream")

    headers = {}
    if download or ext in {".zip", ".mov"}:
        headers["Content-Disposition"] = f'attachment; filename="{target.name}"'
    return FileResponse(path=target, media_type=media_type, headers=headers)
