import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


LOCAL_DATABASE_URL = (
    "postgresql+psycopg://"
    "voxscribe_app:local-only-placeholder@localhost:5432/voxscribe"
)
LOCAL_GCP_PROJECT_ID = "voxscribe-ai"
LOCAL_GCS_BUCKET = "voxscribe-ai-storage"
DEFAULT_WHISPER_MODEL = "base"
SUPPORTED_WHISPER_MODELS = {
    "tiny",
    "tiny.en",
    "base",
    "base.en",
    "small",
    "small.en",
    "medium",
    "medium.en",
    "large",
    "large-v1",
    "large-v2",
    "large-v3",
    "turbo",
}


class WorkerConfigurationError(ValueError):
    """Raised when required worker configuration is missing or invalid."""


@dataclass(frozen=True)
class WorkerSettings:
    database_url: str
    gcp_project_id: str
    gcs_bucket: str
    video_id: int
    processing_job_id: int
    app_env: str
    whisper_model: str


def _parse_positive_id(name: str) -> int:
    value = os.getenv(name)
    if value is None or not value.strip():
        raise WorkerConfigurationError(f"Missing required environment variable: {name}")
    try:
        parsed = int(value)
    except ValueError as error:
        raise WorkerConfigurationError(f"{name} must be a positive integer") from error
    if parsed <= 0:
        raise WorkerConfigurationError(f"{name} must be a positive integer")
    return parsed


def load_worker_settings() -> WorkerSettings:
    """Load worker environment settings while preserving local development defaults."""
    ROOT_DIR = Path(__file__).resolve().parents[2]
    load_dotenv(ROOT_DIR / ".env", override=False)

    app_env = os.getenv("APP_ENV", "local").strip().lower()
    if not app_env:
        app_env = "local"

    database_url = os.getenv("DATABASE_URL")
    gcp_project_id = os.getenv("GCP_PROJECT_ID")
    gcs_bucket = os.getenv("GCS_BUCKET")
    whisper_model = os.getenv("WHISPER_MODEL", DEFAULT_WHISPER_MODEL).strip().lower()
    if whisper_model not in SUPPORTED_WHISPER_MODELS:
        raise WorkerConfigurationError(
            f"WHISPER_MODEL is not supported: {whisper_model}"
        )

    if app_env in {"production", "prod"}:
        if not database_url or not database_url.strip():
            raise WorkerConfigurationError(
                "Missing required environment variable: DATABASE_URL"
            )
        if "local-only-placeholder" in database_url:
            raise WorkerConfigurationError(
                "DATABASE_URL must not use the local placeholder in production"
            )
        if not gcp_project_id or not gcp_project_id.strip():
            raise WorkerConfigurationError(
                "Missing required environment variable: GCP_PROJECT_ID"
            )
        if not gcs_bucket or not gcs_bucket.strip():
            raise WorkerConfigurationError(
                "Missing required environment variable: GCS_BUCKET"
            )
        database_url = database_url.strip()
        gcp_project_id = gcp_project_id.strip()
        gcs_bucket = gcs_bucket.strip()
    else:
        database_url = (
            database_url.strip()
            if database_url and database_url.strip()
            else LOCAL_DATABASE_URL
        )
        gcp_project_id = (
            gcp_project_id.strip()
            if gcp_project_id and gcp_project_id.strip()
            else LOCAL_GCP_PROJECT_ID
        )
        gcs_bucket = (
            gcs_bucket.strip()
            if gcs_bucket and gcs_bucket.strip()
            else LOCAL_GCS_BUCKET
        )

    return WorkerSettings(
        database_url=database_url,
        gcp_project_id=gcp_project_id,
        gcs_bucket=gcs_bucket,
        video_id=_parse_positive_id("VIDEO_ID"),
        processing_job_id=_parse_positive_id("PROCESSING_JOB_ID"),
        app_env=app_env,
        whisper_model=whisper_model,
    )
