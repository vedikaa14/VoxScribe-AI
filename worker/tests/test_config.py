import os
import unittest
from unittest.mock import patch

import app

from app.config import (
    LOCAL_DATABASE_URL,
    WorkerConfigurationError,
    load_worker_settings,
)


class WorkerConfigurationTestCase(unittest.TestCase):
    def setUp(self):
        self.environment = os.environ.copy()
        os.environ.pop("APP_ENV", None)
        os.environ.pop("DATABASE_URL", None)
        os.environ.pop("GCP_PROJECT_ID", None)
        os.environ.pop("GCS_BUCKET", None)
        os.environ.pop("VIDEO_ID", None)
        os.environ.pop("PROCESSING_JOB_ID", None)

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self.environment)

    def test_missing_video_id(self):
        os.environ["PROCESSING_JOB_ID"] = "73"
        with self.assertRaises(WorkerConfigurationError):
            load_worker_settings()

    def test_missing_processing_job_id(self):
        os.environ["VIDEO_ID"] = "42"
        with self.assertRaises(WorkerConfigurationError):
            load_worker_settings()

    def test_invalid_ids(self):
        os.environ["VIDEO_ID"] = "0"
        os.environ["PROCESSING_JOB_ID"] = "abc"
        with self.assertRaises(WorkerConfigurationError):
            load_worker_settings()

    def test_local_defaults(self):
        os.environ["VIDEO_ID"] = "42"
        os.environ["PROCESSING_JOB_ID"] = "73"

        settings = load_worker_settings()

        self.assertEqual(settings.database_url, LOCAL_DATABASE_URL)
        self.assertEqual(settings.gcp_project_id, "voxscribe-ai")
        self.assertEqual(settings.gcs_bucket, "voxscribe-ai-storage")
        self.assertEqual(settings.app_env, "local")
        self.assertEqual(settings.whisper_model, "base")

    def test_whisper_model_override(self):
        os.environ["VIDEO_ID"] = "42"
        os.environ["PROCESSING_JOB_ID"] = "73"
        os.environ["WHISPER_MODEL"] = "small"

        settings = load_worker_settings()

        self.assertEqual(settings.whisper_model, "small")

    def test_invalid_whisper_model(self):
        os.environ["VIDEO_ID"] = "42"
        os.environ["PROCESSING_JOB_ID"] = "73"
        os.environ["WHISPER_MODEL"] = "unsupported-model"

        with self.assertRaises(WorkerConfigurationError):
            load_worker_settings()

    def test_production_requires_database_url(self):
        os.environ["APP_ENV"] = "production"
        os.environ["GCP_PROJECT_ID"] = "voxscribe-ai"
        os.environ["GCS_BUCKET"] = "voxscribe-ai-storage"
        os.environ["VIDEO_ID"] = "42"
        os.environ["PROCESSING_JOB_ID"] = "73"

        with self.assertRaises(WorkerConfigurationError):
            load_worker_settings()

    def test_production_rejects_local_placeholder_database_url(self):
        os.environ["APP_ENV"] = "production"
        os.environ["GCP_PROJECT_ID"] = "voxscribe-ai"
        os.environ["GCS_BUCKET"] = "voxscribe-ai-storage"
        os.environ["DATABASE_URL"] = LOCAL_DATABASE_URL
        os.environ["VIDEO_ID"] = "42"
        os.environ["PROCESSING_JOB_ID"] = "73"

        with self.assertRaises(WorkerConfigurationError):
            load_worker_settings()

    def test_production_requires_gcp_project_id(self):
        os.environ["APP_ENV"] = "production"
        os.environ["GCS_BUCKET"] = "voxscribe-ai-storage"
        os.environ["DATABASE_URL"] = (
            "postgresql+psycopg://user:password@localhost:5432/voxscribe"
        )
        os.environ["VIDEO_ID"] = "42"
        os.environ["PROCESSING_JOB_ID"] = "73"

        with self.assertRaises(WorkerConfigurationError):
            load_worker_settings()

    def test_production_requires_gcs_bucket(self):
        os.environ["APP_ENV"] = "production"
        os.environ["GCP_PROJECT_ID"] = "voxscribe-ai"
        os.environ["DATABASE_URL"] = (
            "postgresql+psycopg://user:password@localhost:5432/voxscribe"
        )
        os.environ["VIDEO_ID"] = "42"
        os.environ["PROCESSING_JOB_ID"] = "73"

        with self.assertRaises(WorkerConfigurationError):
            load_worker_settings()


if __name__ == "__main__":
    unittest.main()
