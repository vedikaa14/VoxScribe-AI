import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


ROOT_DIR = Path(__file__).resolve().parents[3]
load_dotenv(ROOT_DIR / ".env", override=False)


@dataclass(frozen=True)
class Settings:
    database_url: str = os.getenv(
        "DATABASE_URL",
        "postgresql+psycopg://voxscribe_app:local-only-placeholder@localhost:5432/voxscribe",
    )
    gcs_bucket: str = os.getenv("GCS_BUCKET", "voxscribe-ai-storage")
    max_video_upload_size_mb: int = int(
        os.getenv("MAX_VIDEO_UPLOAD_SIZE_MB", "5120")
    )
    allowed_video_mime_types: tuple[str, ...] = tuple(
        mime_type.strip()
        for mime_type in os.getenv(
            "ALLOWED_VIDEO_MIME_TYPES",
            "video/mp4,video/quicktime,video/x-msvideo,video/x-matroska",
        ).split(",")
        if mime_type.strip()
    )
    gcp_project_id: str = os.getenv("GCP_PROJECT_ID", "voxscribe-ai")
    pubsub_topic: str = os.getenv("PUBSUB_TOPIC", "video-processing")


settings = Settings()