"""Task storage, ZIP packaging, and scheduled expired-file cleanup."""

from __future__ import annotations

import logging
import re
import shutil
import time
import zipfile
from pathlib import Path
from typing import Iterable

from app.config import settings

logger = logging.getLogger(__name__)

_SAFE_NAME_RE = re.compile(r"[^a-zA-Z0-9_\-\u4e00-\u9fff]+")


def ensure_data_dir() -> Path:
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    return settings.data_dir


def sanitize_stem(filename: str, fallback: str) -> str:
    stem = Path(filename).stem if filename else ""
    cleaned = _SAFE_NAME_RE.sub("_", stem).strip("_")
    return cleaned[:48] if cleaned else fallback


def create_task_dir(task_id: str) -> Path:
    task_dir = ensure_data_dir() / task_id
    task_dir.mkdir(parents=True, exist_ok=True)
    return task_dir


def get_task_dir(task_id: str) -> Path:
    # Prevent path traversal
    if not re.fullmatch(r"[a-zA-Z0-9_-]{6,64}", task_id):
        raise ValueError("Invalid task ID")
    return ensure_data_dir() / task_id


def build_zip_archive(zip_path: Path, file_paths: Iterable[Path]) -> Path:
    """Package given files into a ZIP archive using flat filenames."""
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_STORED) as zf:
        # ZIP_STORED is ideal for already-compressed JPG/MOV (faster + lower CPU)
        for path in file_paths:
            if path.exists() and path.is_file():
                zf.write(path, arcname=path.name)
    return zip_path


def cleanup_expired_tasks() -> int:
    """Delete task directories older than settings.retention_hours."""
    root = ensure_data_dir()
    cutoff = time.time() - settings.retention_hours * 3600.0
    removed = 0
    for entry in root.iterdir():
        if not entry.is_dir():
            continue
        try:
            mtime = entry.stat().st_mtime
            if mtime < cutoff:
                shutil.rmtree(entry, ignore_errors=True)
                removed += 1
        except OSError as exc:
            logger.warning("Failed checking/removing expired dir %s: %s", entry, exc)
    if removed:
        logger.info("Cleaned up %d expired task directories (retention=%.1fh)", removed, settings.retention_hours)
    return removed
