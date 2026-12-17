"""Volcengine Ark (Seedance) Image-to-Video REST client using Python stdlib."""

from __future__ import annotations

import base64
import io
import json
import logging
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable

from PIL import Image

from app.config import settings

logger = logging.getLogger(__name__)


class ArkApiError(RuntimeError):
    """Raised when Volcengine Ark video generation fails."""


def _encode_image_data_url(img: Image.Image, max_side: int = 1280) -> str:
    """Resize if overly large and encode RGB image as JPEG data URI."""
    rgb = img.convert("RGB")
    w, h = rgb.size
    if max(w, h) > max_side:
        scale = max_side / float(max(w, h))
        rgb = rgb.resize((max(1, int(round(w * scale))), max(1, int(round(h * scale)))), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    rgb.save(buf, format="JPEG", quality=92, optimize=True)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{b64}"


def _ark_request(method: str, path: str, payload: dict | None = None, timeout: float = 30.0) -> dict:
    if not settings.ark_api_key:
        raise ArkApiError("服务端尚未配置火山方舟 ARK_API_KEY，请联系管理员")

    url = f"{settings.ark_base_url}{path}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {
        "Authorization": f"Bearer {settings.ark_api_key}",
        "Content-Type": "application/json",
    }
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8")
            return json.loads(body) if body else {}
    except urllib.error.HTTPError as exc:
        err_body = ""
        try:
            err_body = exc.read().decode("utf-8", errors="replace")
        except Exception:
            pass
        logger.error("Ark HTTP %s on %s: %s", exc.code, path, err_body[:500])
        msg = _friendly_ark_error(exc.code, err_body)
        raise ArkApiError(msg) from exc
    except Exception as exc:
        logger.error("Ark request error on %s: %s", path, exc)
        raise ArkApiError(f"连接生成服务失败，请稍后重试（{exc}）") from exc


def _friendly_ark_error(code: int, body: str) -> str:
    lower = body.lower()
    if "sensitive" in lower or "audit" in lower or "safety" in lower or "moderation" in lower or "risk" in lower:
        return "图片未通过内容安全审核，已自动退还本次次数，请换一张清晰合规照片重试"
    if code == 401 or code == 403:
        return "生成服务鉴权失败，请联系客服处理（已退还本次次数）"
    if code == 429:
        return "当前生成人数较多，请稍候片刻再试（已退还本次次数）"
    try:
        parsed = json.loads(body)
        err_msg = parsed.get("error", {}).get("message") or parsed.get("message")
        if err_msg:
            return f"生成失败：{err_msg[:180]}"
    except Exception:
        pass
    return f"视频生成服务返回异常（HTTP {code}），已自动退还本次次数"


def _download_file(url: str, dest: Path, timeout: float = 90.0) -> Path:
    req = urllib.request.Request(url, headers={"User-Agent": "LivePhotoCommercial/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp, dest.open("wb") as out:
        while True:
            chunk = resp.read(65536)
            if not chunk:
                break
            out.write(chunk)
    if not dest.exists() or dest.stat().st_size < 1024:
        raise ArkApiError("下载生成视频失败，文件为空")
    return dest


def generate_seedance_video(
    source_img: Image.Image,
    prompt: str,
    dest_mp4: Path,
    *,
    model: str,
    resolution: str = "720p",
    duration: int = 3,
    on_task_created: Callable[[str], None] | None = None,
) -> tuple[str, Path]:
    """Submit an Ark Seedance I2V task, poll until completion, and download the video."""
    duration = max(3, min(10, int(duration)))
    resolution = resolution if resolution in {"480p", "720p", "1080p"} else "720p"

    # Append Seedance inline generation flags
    full_prompt = f"{prompt.strip()} --resolution {resolution} --duration {duration} --watermark false"
    image_data_url = _encode_image_data_url(source_img, max_side=1280)

    payload = {
        "model": model,
        "content": [
            {"type": "text", "text": full_prompt},
            {"type": "image_url", "image_url": {"url": image_data_url}},
        ],
    }

    logger.info("Submitting Ark task: model=%s res=%s dur=%ss", model, resolution, duration)
    created = _ark_request("POST", "/contents/generations/tasks", payload=payload, timeout=45.0)
    ark_task_id = created.get("id")
    if not ark_task_id:
        raise ArkApiError(f"创建视频任务失败：{created}")

    if on_task_created:
        on_task_created(ark_task_id)

    deadline = time.time() + settings.ark_timeout_sec
    poll_interval = max(1.5, settings.ark_poll_interval_sec)

    while time.time() < deadline:
        time.sleep(poll_interval)
        status_resp = _ark_request("GET", f"/contents/generations/tasks/{ark_task_id}", timeout=30.0)
        status = str(status_resp.get("status", "")).lower()
        logger.debug("Ark task %s status=%s", ark_task_id, status)

        if status == "succeeded":
            content = status_resp.get("content") or {}
            video_url = content.get("video_url")
            if not video_url:
                raise ArkApiError("生成完成但未返回视频地址，已自动退还本次次数")
            _download_file(video_url, dest_mp4)
            return ark_task_id, dest_mp4

        if status in {"failed", "cancelled", "canceled", "expired"}:
            err_obj = status_resp.get("error") or {}
            err_msg = err_obj.get("message") or str(err_obj) or f"任务状态：{status}"
            raise ArkApiError(_friendly_ark_error(400, json.dumps({"error": {"message": err_msg}})))

    raise ArkApiError("视频生成超时，已自动退还本次次数，请稍后重试")
