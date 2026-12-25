
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import threading
from unittest.mock import Mock

from sqlalchemy import delete
from sqlalchemy.exc import SQLAlchemyError

import app


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
BACKEND_APP_DIR = REPOSITORY_ROOT / "backend" / "app"

if str(BACKEND_APP_DIR) not in app.__path__:
    app.__path__.append(str(BACKEND_APP_DIR))

from app.database import (
    ProcessingJobAlreadyProcessingError,
    ProcessingJobCompletedError,
    ProcessingJobNotFoundError,
    ProcessingJobVideoMismatchError,
    WorkerDatabaseError,
    claim_processing_job,
    complete_processing_job,
    fail_processing_job,
)
from app.db.models.processing_job import ProcessingJob
from app.db.models.transcript import Transcript
from app.db.models.user import User
from app.db.models.video import Video
from app.db.repositories.user_repository import create_user
from app.db.repositories.video_repository import create_video
from app.db.session import SessionLocal


class WorkerDatabaseValidationTestCase(unittest.TestCase):

    def test_job_not_found(self):
        db = Mock()
        db.execute.return_value.scalar_one_or_none.return_value = None

        from app.database import get_job_and_video

        with self.assertRaises(ProcessingJobNotFoundError):
            get_job_and_video(
                db,
                video_id=42,
                processing_job_id=73,
            )

    def test_completed_job_not_claimable(self):
        from app.database import get_job_and_video

        job = Mock(status="completed", video_id=42)
        video = Mock(id=42)

        db = Mock()
        db.execute.side_effect = [
            Mock(scalar_one_or_none=Mock(return_value=job)),
            Mock(scalar_one_or_none=Mock(return_value=video)),
        ]

        with self.assertRaises(ProcessingJobCompletedError):
            get_job_and_video(
                db,
                video_id=42,
                processing_job_id=73,
            )

    def test_already_processing_job_not_claimable(self):
        from app.database import get_job_and_video

        job = Mock(status="processing", video_id=42)
        video = Mock(id=42)

        db = Mock()
        db.execute.side_effect = [
            Mock(scalar_one_or_none=Mock(return_value=job)),
            Mock(scalar_one_or_none=Mock(return_value=video)),
        ]

        with self.assertRaises(ProcessingJobAlreadyProcessingError):
            get_job_and_video(
                db,
                video_id=42,
                processing_job_id=73,
            )

    def test_video_mismatch(self):
        from app.database import get_job_and_video

        job = Mock(status="pending", video_id=99)

        db = Mock()
        db.execute.return_value.scalar_one_or_none.return_value = job

        with self.assertRaises(ProcessingJobVideoMismatchError):
            get_job_and_video(
                db,
                video_id=42,
                processing_job_id=73,
            )


class WorkerAtomicClaimIntegrationTestCase(unittest.TestCase):

    TEST_UID = "test_worker_claim_001"
    TEST_EMAIL = "test_worker_claim@example.com"
    TEST_FILENAME = "test_worker_claim.mp4"
    TEST_GCS_URI = "gs://voxscribe-ai-storage/test/test_worker_claim.mp4"

    def setUp(self):
        self.db = SessionLocal()
        self.cleanup_test_data()

        self.user = create_user(
            self.db,
            firebase_uid=self.TEST_UID,
            email=self.TEST_EMAIL,
        )

        self.video = create_video(
            self.db,
            user_id=self.user.id,
            filename=self.TEST_FILENAME,
            gcs_uri=self.TEST_GCS_URI,
        )

        self.job = ProcessingJob(
            video_id=self.video.id,
            status="pending",
        )

        self.db.add(self.job)
        self.db.commit()
        self.db.refresh(self.job)

    def tearDown(self):
        self.cleanup_test_data()
        self.db.close()

    def cleanup_test_data(self):
        self.db.rollback()

        test_user = self.db.query(User).filter(
            User.firebase_uid == self.TEST_UID,
            User.email == self.TEST_EMAIL,
        ).one_or_none()

        if test_user is None:
            self.db.commit()
            return

        test_videos = self.db.query(Video).filter(
            Video.user_id == test_user.id,
            Video.filename == self.TEST_FILENAME,
            Video.gcs_uri == self.TEST_GCS_URI,
        ).all()

        video_ids = [video.id for video in test_videos]

        if video_ids:
            # Delete transcripts before their processing jobs.
            self.db.execute(
                delete(Transcript).where(
                    Transcript.video_id.in_(video_ids)
                )
            )

            self.db.execute(
                delete(ProcessingJob).where(
                    ProcessingJob.video_id.in_(video_ids)
                )
            )

            self.db.execute(
                delete(Video).where(
                    Video.id.in_(video_ids)
                )
            )

        self.db.execute(
            delete(User).where(
                User.id == test_user.id,
                User.firebase_uid == self.TEST_UID,
                User.email == self.TEST_EMAIL,
            )
        )

        self.db.commit()

    # Existing atomic claim tests

    def test_successful_atomic_claim(self):
        claimed = claim_processing_job(
            self.db,
            video_id=self.video.id,
            processing_job_id=self.job.id,
        )

        self.assertEqual(claimed.job.status, "processing")
        self.assertIsNotNone(claimed.job.started_at)

    def test_concurrent_claim_attempts(self):
        barrier = threading.Barrier(2)

        def attempt_claim():
            db = SessionLocal()

            try:
                barrier.wait(timeout=5)

                try:
                    return claim_processing_job(
                        db,
                        video_id=self.video.id,
                        processing_job_id=self.job.id,
                    )
                except ProcessingJobAlreadyProcessingError:
                    return None

            finally:
                db.close()

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(
                executor.map(
                    lambda _: attempt_claim(),
                    range(2),
                )
            )

        self.assertEqual(
            sum(result is not None for result in results),
            1,
        )

    def test_completed_job_not_claimed(self):
        self.job.status = "completed"
        self.db.commit()

        with self.assertRaises(ProcessingJobCompletedError):
            claim_processing_job(
                self.db,
                video_id=self.video.id,
                processing_job_id=self.job.id,
            )

    def test_database_claim_failure_rolls_back(self):
        db = Mock()

        job = Mock(status="pending", video_id=self.video.id)
        video = Mock(id=self.video.id)

        db.execute.side_effect = [
            Mock(scalar_one_or_none=Mock(return_value=job)),
            Mock(scalar_one_or_none=Mock(return_value=video)),
            SQLAlchemyError("database failure"),
        ]

        with self.assertRaises(WorkerDatabaseError):
            claim_processing_job(
                db,
                video_id=self.video.id,
                processing_job_id=self.job.id,
            )

        db.rollback.assert_called_once_with()

    # Stage 5: transcript persistence tests

    def test_successful_transcript_persistence(self):
        self.job.status = "processing"
        self.db.commit()

        result = complete_processing_job(
            self.db,
            processing_job_id=self.job.id,
            video_id=self.video.id,
            transcript_text="Hello from VoxScribe",
            language="en",
        )

        self.assertTrue(result)

        self.db.refresh(self.job)

        transcript = self.db.query(Transcript).filter_by(
            job_id=self.job.id
        ).one()

        self.assertEqual(self.job.status, "completed")
        self.assertIsNotNone(self.job.completed_at)
        self.assertIsNone(self.job.error_message)

        self.assertEqual(
            transcript.full_text,
            "Hello from VoxScribe",
        )
        self.assertEqual(transcript.language, "en")

    def test_transcript_failure_rolls_back_completion(self):
        self.job.status = "processing"

        # Insert an existing transcript to trigger the unique job_id constraint.
        self.db.add(
            Transcript(
                job_id=self.job.id,
                video_id=self.video.id,
                full_text="Existing transcript",
                language="en",
            )
        )

        self.db.commit()

        with self.assertRaises(WorkerDatabaseError):
            complete_processing_job(
                self.db,
                processing_job_id=self.job.id,
                video_id=self.video.id,
                transcript_text="Duplicate transcript",
                language="en",
            )

        self.db.refresh(self.job)

        self.assertEqual(self.job.status, "processing")

        transcript_count = self.db.query(Transcript).filter_by(
            job_id=self.job.id
        ).count()

        self.assertEqual(transcript_count, 1)

    def test_failure_status_update(self):
        self.job.status = "processing"
        self.db.commit()

        result = fail_processing_job(
            self.db,
            processing_job_id=self.job.id,
            video_id=self.video.id,
        )

        self.assertTrue(result)

        self.db.refresh(self.job)

        self.assertEqual(self.job.status, "failed")
        self.assertIsNotNone(self.job.completed_at)
        self.assertIsNotNone(self.job.error_message)

    def test_failure_does_not_overwrite_completed_job(self):
        self.job.status = "completed"
        self.db.commit()

        result = fail_processing_job(
            self.db,
            processing_job_id=self.job.id,
            video_id=self.video.id,
        )

        self.assertFalse(result)

        self.db.refresh(self.job)

        self.assertEqual(self.job.status, "completed")

    def test_duplicate_completion_does_not_create_duplicate_transcript(self):
        self.job.status = "processing"
        self.db.commit()

        first_result = complete_processing_job(
            self.db,
            processing_job_id=self.job.id,
            video_id=self.video.id,
            transcript_text="Original transcript",
            language="en",
        )

        second_result = complete_processing_job(
            self.db,
            processing_job_id=self.job.id,
            video_id=self.video.id,
            transcript_text="Duplicate transcript",
            language="en",
        )

        self.assertTrue(first_result)
        self.assertFalse(second_result)

        transcript_count = self.db.query(Transcript).filter_by(
            job_id=self.job.id
        ).count()

        self.assertEqual(transcript_count, 1)


if __name__ == "__main__":
    unittest.main()
