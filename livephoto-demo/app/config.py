"""Application configuration loaded from environment variables and optional .env file."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _load_dotenv() -> None:
    """Load simple KEY=VALUE pairs from project-root .env if present (without overriding real env)."""
    root_dir = Path(__file__).resolve().parent.parent
    env_path = root_dir / ".env"
    if not env_path.exists():
        return
    try:
        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value
    except OSError:
        pass


_load_dotenv()


def _env_bool(key: str, default: bool) -> bool:
    raw = os.getenv(key)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DATA_ROOT = ROOT_DIR / "data"


@dataclass(frozen=True)
class Settings:
    host: str = os.getenv("HOST", "0.0.0.0")
    port: int = int(os.getenv("PORT", "8080"))

    # Storage & cleanup
    data_dir: Path = Path(os.getenv("DATA_DIR", str(DEFAULT_DATA_ROOT / "tasks")))
    db_path: Path = Path(os.getenv("DB_PATH", str(DEFAULT_DATA_ROOT / "livephoto.db")))
    retention_hours: float = float(os.getenv("RETENTION_HOURS", "12.0"))
    cleanup_interval_minutes: int = int(os.getenv("CLEANUP_INTERVAL_MINUTES", "30"))

    # Batch & upload limits
    max_batch_size: int = int(os.getenv("MAX_BATCH_SIZE", "10"))
    max_file_size_mb: int = int(os.getenv("MAX_FILE_SIZE_MB", "20"))
    enable_watermark: bool = _env_bool("ENABLE_WATERMARK", False)
    watermark_text: str = os.getenv("WATERMARK_TEXT", "AURALIVE STUDIO PREVIEW")

    # Local beauty / optional future ComfyUI hook
    ai_provider: str = os.getenv("AI_PROVIDER", "demo_filter")
    comfyui_api_url: str = os.getenv("COMFYUI_API_URL", "")
    comfyui_api_key: str = os.getenv("COMFYUI_API_KEY", "")

    # Branding
    app_name: str = os.getenv("APP_NAME", "轻动实况 Studio")

    # Binary paths
    ffmpeg_bin: str = os.getenv("FFMPEG_BIN", "ffmpeg")
    exiftool_bin: str = os.getenv("EXIFTOOL_BIN", "exiftool")


settings = Settings()
