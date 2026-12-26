"""Environment-backed settings for the local-first backend."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")


def _project_path(environment_key: str, default_relative: str) -> Path:
	value = os.getenv(environment_key)
	path = Path(value).expanduser() if value else PROJECT_ROOT / default_relative
	if not path.is_absolute():
		path = PROJECT_ROOT / path
	return path.resolve()


STORAGE_ROOT = _project_path("AUTOINSPECT_STORAGE", "storage")
UPLOAD_DIR = STORAGE_ROOT / "uploads"
ANNOTATED_DIR = STORAGE_ROOT / "annotated"
REPORT_DIR = STORAGE_ROOT / "reports"
ANONYMIZED_DIR = STORAGE_ROOT / "anonymized"
DATABASE_URL = os.getenv("DATABASE_URL") or f"sqlite:///{(STORAGE_ROOT / 'autoinspect.db').as_posix()}"
MODEL_WEIGHTS = _project_path("MODEL_WEIGHTS", "models/best.pt")
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "20"))
CONFIDENCE_THRESHOLD = float(os.getenv("CONFIDENCE_THRESHOLD", "0.25"))
IOU_THRESHOLD = float(os.getenv("IOU_THRESHOLD", "0.45"))
VLM_PROVIDER = os.getenv("VLM_PROVIDER", "offline")
VLM_BASE_URL = os.getenv("VLM_BASE_URL", "")
VLM_API_KEY = os.getenv("VLM_API_KEY", "")
VLM_MODEL = os.getenv("VLM_MODEL", "")
VLM_ALLOW_EXTERNAL_IMAGES = os.getenv("VLM_ALLOW_EXTERNAL_IMAGES", "false").lower() == "true"
FRONTEND_ORIGIN = os.getenv("FRONTEND_ORIGIN", "http://localhost:5173")
API_AUTH_MODE = os.getenv("API_AUTH_MODE", "disabled")
API_KEY = os.getenv("API_KEY", "")
RETENTION_UPLOAD_DAYS = int(os.getenv("RETENTION_UPLOAD_DAYS", "30"))
RETENTION_REPORT_DAYS = int(os.getenv("RETENTION_REPORT_DAYS", "90"))
RETENTION_ANONYMIZED_DAYS = int(os.getenv("RETENTION_ANONYMIZED_DAYS", "1"))
