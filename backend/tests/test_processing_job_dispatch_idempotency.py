import unittest
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

from sqlalchemy import delete
from sqlalchemy.exc import SQLAlchemyError

from app.db.models.processing_job import ProcessingJob
from app.db.models.user import User
from app.db.models.video import Video
from app.db.repositories.processing_job_repository import (
    mark_processing_job_dispatched,
    mark_processing_job_dispatch_failed,
    reserve_processing_job_dispatch,
)
from app.db.repositories.user_repository import create_user
from app.db.repositories.video_repository import create_video
from app.db.session import SessionLocal


TEST_FIREBASE_UID = "test_dispatch_user_001"
TEST_EMAIL = "test_dispatch_user@example.com"
TEST_FILENAME = "test_dispatch_video.mp4"
TEST_GCS_URI = "gs://voxscribe-ai-storage/test/test_dispatch_video.mp4"


def cleanup_test_data(db) -> None:
    db.rollback()
    test_user = db.query(User).filter(
        User.firebase_uid == TEST_FIREBASE_UID,
        User.email == TEST_EMAIL,
    ).one_or_none()
    if test_user is None:
        db.commit()
        return

    test_videos = db.query(Video).filter(
        Video.user_id == test_user.id,
        Video.filename == TEST_FILENAME,
        Video.gcs_uri == TEST_GCS_URI,
    ).all()
    video_ids = [video.id for video in test_videos]
    if video_ids:
        db.execute(
            delete(ProcessingJob).where(
                ProcessingJob.video_id.in_(video_ids)
            )
        )
        db.execute(delete(Video).where(Video.id.in_(video_ids)))
    db.execute(
        delete(User).where(
            User.id == test_user.id,
            User.firebase_uid == TEST_FIREBASE_UID,
            User.email == TEST_EMAIL,
        )
    )
    db.commit()


class ProcessingJobDispatchIdempotencyTestCase(unittest.TestCase):
    def setUp(self):
        self.db = SessionLocal()
        cleanup_test_data(self.db)
        self.test_user = create_user(
            self.db,
            firebase_uid=TEST_FIREBASE_UID,
            email=TEST_EMAIL,
        )
        self.test_video = create_video(
            self.db,
            user_id=self.test_user.id,
            filename=TEST_FILENAME,
            gcs_uri=TEST_GCS_URI,
        )
        self.job = ProcessingJob(
            video_id=self.test_video.id,
        )
        self.db.add(self.job)
        self.db.commit()
        self.db.refresh(self.job)

    def tearDown(self):
        cleanup_test_data(self.db)
        self.db.close()

    def test_default_dispatch_status(self):
        self.assertEqual(self.job.dispatch_status, "not_dispatched")
        self.assertIsNone(self.job.dispatch_attempt_id)

    def test_first_reservation_succeeds(self):
        attempt_id = reserve_processing_job_dispatch(
            self.db,
            self.job.id,
            lease_duration_minutes=10,
        )
        self.assertIsInstance(attempt_id, uuid.UUID)

    def test_second_active_reservation_fails(self):
        first_attempt = reserve_processing_job_dispatch(
            self.db,
            self.job.id,
            lease_duration_minutes=10,
        )
        second_db = SessionLocal()
        try:
            second_attempt = reserve_processing_job_dispatch(
                second_db,
                self.job.id,
                lease_duration_minutes=10,
            )
            self.assertIsNotNone(first_attempt)
            self.assertIsNone(second_attempt)
        finally:
            second_db.close()

    def test_dispatched_job_cannot_be_reserved_again(self):
        attempt_id = reserve_processing_job_dispatch(
            self.db,
            self.job.id,
            lease_duration_minutes=10,
        )
        marked = mark_processing_job_dispatched(
            self.db,
            self.job.id,
            attempt_id,
            "projects/test/locations/test/jobs/worker/executions/test",
        )
        self.assertIsNotNone(marked)
        reserved_again = reserve_processing_job_dispatch(
            self.db,
            self.job.id,
            lease_duration_minutes=10,
        )
        self.assertIsNone(reserved_again)

    def test_failed_dispatch_can_be_retried(self):
        attempt_id = reserve_processing_job_dispatch(
            self.db,
            self.job.id,
            lease_duration_minutes=10,
        )
        marked_failed = mark_processing_job_dispatch_failed(
            self.db,
            self.job.id,
            attempt_id,
        )
        self.assertIsNotNone(marked_failed)
        retry_attempt = reserve_processing_job_dispatch(
            self.db,
            self.job.id,
            lease_duration_minutes=10,
        )
        self.assertIsInstance(retry_attempt, uuid.UUID)

    def test_expired_dispatching_lease_can_be_recovered(self):
        first_attempt = reserve_processing_job_dispatch(
            self.db,
            self.job.id,
            lease_duration_minutes=10,
        )
        self.job.dispatch_started_at = (
            datetime.now(timezone.utc) - timedelta(minutes=11)
        )
        self.db.commit()

        recovered_attempt = reserve_processing_job_dispatch(
            self.db,
            self.job.id,
            lease_duration_minutes=10,
        )
        self.assertIsNotNone(first_attempt)
        self.assertIsInstance(recovered_attempt, uuid.UUID)
        self.assertNotEqual(recovered_attempt, first_attempt)

    def test_old_attempt_cannot_overwrite_new_attempt(self):
        old_attempt = reserve_processing_job_dispatch(
            self.db,
            self.job.id,
            lease_duration_minutes=10,
        )
        self.job.dispatch_started_at = (
            datetime.now(timezone.utc) - timedelta(minutes=11)
        )
        self.db.commit()
        new_attempt = reserve_processing_job_dispatch(
            self.db,
            self.job.id,
            lease_duration_minutes=10,
        )
        marked = mark_processing_job_dispatched(
            self.db,
            self.job.id,
            old_attempt,
            "old-execution",
        )
        self.assertIsNone(marked)

        marked_new = mark_processing_job_dispatched(
            self.db,
            self.job.id,
            new_attempt,
            "new-execution",
        )
        self.assertIsNotNone(marked_new)
        self.assertEqual(
            marked_new.cloud_run_execution_name,
            "new-execution",
        )

    def test_successful_dispatch_stores_metadata(self):
        attempt_id = reserve_processing_job_dispatch(
            self.db,
            self.job.id,
            lease_duration_minutes=10,
        )
        marked = mark_processing_job_dispatched(
            self.db,
            self.job.id,
            attempt_id,
            "projects/test/locations/test/jobs/worker/executions/test",
        )
        self.assertIsNotNone(marked)
        self.assertEqual(marked.dispatch_status, "dispatched")
        self.assertIsNotNone(marked.dispatched_at)
        self.assertEqual(
            marked.cloud_run_execution_name,
            "projects/test/locations/test/jobs/worker/executions/test",
        )

    def test_invalid_job_id_returns_none(self):
        attempt_id = reserve_processing_job_dispatch(
            self.db,
            -1,
            lease_duration_minutes=10,
        )
        self.assertIsNone(attempt_id)

    def test_transaction_rolls_back_on_database_error(self):
        mock_db = Mock()
        mock_db.execute.side_effect = SQLAlchemyError("database failure")

        with self.assertRaises(SQLAlchemyError):
            reserve_processing_job_dispatch(
                mock_db,
                self.job.id,
                lease_duration_minutes=10,
            )

        mock_db.rollback.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()