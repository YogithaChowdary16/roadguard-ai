"""Application settings loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _parse_bool(value: str | None, default: bool) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    app_name: str = os.getenv("APP_NAME", "RoadGuard AI Backend")
    app_env: str = os.getenv("APP_ENV", "development")
    host: str = os.getenv("HOST", "0.0.0.0")
    port: int = int(os.getenv("PORT", "8000"))
    cors_origins: tuple[str, ...] = tuple(
        origin.strip()
        for origin in os.getenv("CORS_ORIGINS", "*").split(",")
        if origin.strip()
    )

    yolo_model_path: Path = BASE_DIR / os.getenv(
        "YOLO_MODEL_PATH", "models/road_damage_yolo11n.pt"
    )
    yolo_confidence_threshold: float = float(
        os.getenv("YOLO_CONFIDENCE_THRESHOLD", "0.35")
    )
    yolo_iou_threshold: float = float(os.getenv("YOLO_IOU_THRESHOLD", "0.45"))
    yolo_image_size: int = int(os.getenv("YOLO_IMAGE_SIZE", "640"))
    allow_base_model_pipeline_test: bool = _parse_bool(
        os.getenv("ALLOW_BASE_MODEL_PIPELINE_TEST"), False
    )

    duplicate_radius_meters: float = float(os.getenv("DUPLICATE_RADIUS_METERS", "15.0"))
    duplicate_window_seconds: int = int(os.getenv("DUPLICATE_WINDOW_SECONDS", "600"))

    firebase_credentials_path: str = os.getenv("FIREBASE_CREDENTIALS_PATH", "").strip()
    firebase_credentials_json: str = os.getenv("FIREBASE_CREDENTIALS_JSON", "").strip()
    firebase_storage_bucket: str = os.getenv("FIREBASE_STORAGE_BUCKET", "").strip()
    use_local_store_fallback: bool = _parse_bool(
        os.getenv("USE_LOCAL_STORE_FALLBACK"), True
    )
    local_data_dir: Path = BASE_DIR / os.getenv("LOCAL_DATA_DIR", "data")


settings = Settings()
