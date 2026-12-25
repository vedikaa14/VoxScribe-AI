import base64
import json
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import delete
from sqlalchemy.engine import make_url

import app as dispatcher_app


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
BACKEND_APP_DIR = REPOSITORY_ROOT / "backend" / "app"
if str(BACKEND_APP_DIR) not in dispatcher_app.__path__:
    dispatcher_app.__path__.append(str(BACKEND_APP_DIR))

from app.core.config import settings
from app.db.models.processing_job import ProcessingJob
from app.db.models.transcript import Transcript
from app.db.models.user import User
from app.db.models.video import Video
from app.db.repositories.processing_job_repository import create_processing_job
from app.db.repositories.user_repository import create_user
from app.db.repositories.video_repository import create_video
from app.db.session import SessionLocal
from app.main import app


TEST_FIREBASE_UID = "test_dispatcher_integration_001"
TEST_EMAIL = "test_dispatcher_integration@example.com"
TEST_FILENAME = "test_dispatcher_integration.mp4"
TEST_GCS_URI = (
    "gs://voxscribe-ai-storage/test/test_dispatcher_integration.mp4"
)
TEST_EXECUTION_NAME = (
    "projects/test/locations/test/jobs/worker/executions/test"
)


def enforce_local_postgresql_safety() -> None:
    """Refuse to run unless the configured database is the local VoxScribe database."""
    url = make_url(settings.database_url)

    if url.get_backend_name() != "postgresql":
        raise RuntimeError(
            "Refusing test: DATABASE_URL backend must be postgresql"
        )
    if url.database != "voxscribe":
        raise RuntimeError("Refusing test: DATABASE_URL database must be voxscribe")
    if url.host not in {"localhost", "127.0.0.1"}:
        raise RuntimeError(
            "Refusing test: DATABASE_URL host must be localhost or 127.0.0.1"
        )
    if url.port != 5432:
        raise RuntimeError("Refusing test: DATABASE_URL port must be 5432")


class DispatcherPostgreSQLIntegrationTestCase(unittest.TestCase):
    def setUp(self):
        enforce_local_postgresql_safety()

        self.db = SessionLocal()
        self.test_user = None
        self.test_video = None
        self.test_job = None
        self.test_user_id = None
        self.test_video_id = None
        self.test_job_id = None
        self.client = TestClient(app)

        existing_user = self.db.query(User).filter(
            (User.firebase_uid == TEST_FIREBASE_UID)
            | (User.email == TEST_EMAIL)
        ).first()
        if existing_user is not None:
            self.db.close()
            self.db = None
            raise AssertionError(
                "Dedicated test UID or email already exists; refusing setup"
            )

        try:
            self.test_user = create_user(
                self.db,
                firebase_uid=TEST_FIREBASE_UID,
                email=TEST_EMAIL,
            )
            self.test_user_id = self.test_user.id

            self.test_video = create_video(
                self.db,
                user_id=self.test_user_id,
                filename=TEST_FILENAME,
                gcs_uri=TEST_GCS_URI,
            )
            self.test_video_id = self.test_video.id

            self.test_job = create_processing_job(
                self.db,
                video_id=self.test_video_id,
            )
            self.test_job_id = self.test_job.id
        except Exception:
            try:
                self.cleanup_test_data_safely(self.db)
            except Exception:
                self.db.rollback()
            finally:
                try:
                    self.db.close()
                finally:
                    self.db = None
            raise

    def tearDown(self):
        try:
            cleanup_db = SessionLocal()
            try:
                self.cleanup_test_data_safely(cleanup_db)
            finally:
                cleanup_db.close()
        finally:
            if self.db is not None:
                self.db.close()

    def cleanup_test_data_safely(self, db):
        """Delete only IDs successfully created and recorded by this test run."""
        db.rollback()

        try:
            if self.test_job_id is not None:
                test_job = db.get(ProcessingJob, self.test_job_id)
                if test_job is not None:
                    if test_job.video_id != self.test_video_id:
                        raise AssertionError(
                            "Refusing cleanup: processing job ID belongs to unexpected video"
                        )

                    transcript_count = db.query(Transcript).filter(
                        Transcript.job_id == test_job.id,
                    ).count()
                    if transcript_count:
                        raise AssertionError(
                            "Refusing cleanup: transcript found for test processing job"
                        )

                    db.execute(
                        delete(ProcessingJob).where(
                            ProcessingJob.id == test_job.id,
                            ProcessingJob.video_id == self.test_video_id,
                        )
                    )

            if self.test_video_id is not None:
                test_video = db.get(Video, self.test_video_id)
                if test_video is not None:
                    if test_video.user_id != self.test_user_id:
                        raise AssertionError(
                            "Refusing cleanup: video ID has unexpected owner"
                        )
                    if (
                        test_video.filename != TEST_FILENAME
                        or test_video.gcs_uri != TEST_GCS_URI
                    ):
                        raise AssertionError(
                            "Refusing cleanup: video ID has unexpected identity"
                        )

                    unexpected_jobs = db.query(ProcessingJob).filter(
                        ProcessingJob.video_id == test_video.id,
                    ).all()
                    if unexpected_jobs:
                        raise AssertionError(
                            "Refusing cleanup: unexpected processing jobs remain for test video"
                        )

                    db.execute(
                        delete(Video).where(
                            Video.id == test_video.id,
                            Video.user_id == self.test_user_id,
                            Video.filename == TEST_FILENAME,
                            Video.gcs_uri == TEST_GCS_URI,
                        )
                    )

            if self.test_user_id is not None:
                test_user = db.get(User, self.test_user_id)
                if test_user is not None:
                    if (
                        test_user.firebase_uid != TEST_FIREBASE_UID
                        or test_user.email != TEST_EMAIL
                    ):
                        raise AssertionError(
                            "Refusing cleanup: user ID has unexpected identity"
                        )

                    remaining_videos = db.query(Video).filter(
                        Video.user_id == test_user.id,
                    ).all()
                    if remaining_videos:
                        raise AssertionError(
                            "Refusing cleanup: unexpected videos remain for test user"
                        )

                    db.execute(
                        delete(User).where(
                            User.id == test_user.id,
                            User.firebase_uid == TEST_FIREBASE_UID,
                            User.email == TEST_EMAIL,
                        )
                    )

            db.commit()
        except Exception:
            db.rollback()
            raise

    def make_envelope(self):
        payload = {
            "video_id": self.test_video_id,
            "processing_job_id": self.test_job_id,
            "gcs_uri": TEST_GCS_URI,
        }
        encoded = base64.b64encode(
            json.dumps(payload).encode("utf-8")
        ).decode("ascii")
        return {"message": {"data": encoded}}

    @patch("app.main.start_cloud_run_job")
    def test_successful_dispatch_and_duplicate_delivery(
        self,
        mock_start_job,
    ):
        mock_start_job.return_value = type(
            "Execution",
            (),
            {"name": TEST_EXECUTION_NAME},
        )()
        envelope = self.make_envelope()

        first_response = self.client.post(
            "/pubsub/video-processing",
            json=envelope,
        )

        self.assertEqual(first_response.status_code, 204)
        mock_start_job.assert_called_once_with(
            video_id=self.test_video_id,
            processing_job_id=self.test_job_id,
        )

        verify_db = SessionLocal()
        try:
            persisted_job = verify_db.get(
                ProcessingJob,
                self.test_job_id,
            )
            self.assertIsNotNone(persisted_job)
            self.assertEqual(
                persisted_job.dispatch_status,
                "dispatched",
            )
            self.assertIsNotNone(persisted_job.dispatched_at)
            self.assertIsNotNone(persisted_job.dispatch_attempt_id)
            self.assertEqual(
                persisted_job.cloud_run_execution_name,
                TEST_EXECUTION_NAME,
            )
        finally:
            verify_db.close()

        second_response = self.client.post(
            "/pubsub/video-processing",
            json=envelope,
        )

        self.assertEqual(second_response.status_code, 204)
        mock_start_job.assert_called_once()


if __name__ == "__main__":
    unittest.main()
