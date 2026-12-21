from sqlalchemy import delete

from app.db.models.processing_job import ProcessingJob
from app.db.models.user import User
from app.db.models.video import Video
from app.db.repositories.processing_job_repository import (
    create_processing_job,
    get_processing_job_by_id,
    get_processing_jobs_by_video_id,
    update_processing_job_status,
)
from app.db.repositories.user_repository import create_user
from app.db.repositories.video_repository import create_video
from app.db.session import SessionLocal


TEST_FIREBASE_UID = "test_job_user_001"
TEST_EMAIL = "test_job_user@example.com"
TEST_FILENAME = "test_job_video.mp4"
TEST_GCS_URI = "gs://voxscribe-ai-storage/test/test_job_video.mp4"
TEST_ERROR_MESSAGE = "Test transcription failure"


def cleanup_test_data(db) -> None:
    """Delete only the dedicated test jobs, video, and user."""
    db.rollback()

    try:
        test_user = db.query(User).filter(
            User.firebase_uid == TEST_FIREBASE_UID,
            User.email == TEST_EMAIL,
        ).one_or_none()

        if test_user is not None:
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
                db.execute(
                    delete(Video).where(
                        Video.id.in_(video_ids)
                    )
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


def main() -> None:
    db = SessionLocal()

    try:
        cleanup_test_data(db)
        print("PASS cleanup: no previous dedicated test data remains")

        test_user = create_user(
            db,
            firebase_uid=TEST_FIREBASE_UID,
            email=TEST_EMAIL,
        )
        print("PASS create_user: test user created")

        test_video = create_video(
            db,
            user_id=test_user.id,
            filename=TEST_FILENAME,
            gcs_uri=TEST_GCS_URI,
        )
        print("PASS create_video: test video created")

        first_job = create_processing_job(db, test_video.id)
        if first_job.video_id == test_video.id and first_job.status == "pending":
            print("PASS create_processing_job: first job is pending")
        else:
            raise AssertionError("first job details are incorrect")

        retrieved_job = get_processing_job_by_id(db, first_job.id)
        if (
            retrieved_job is not None
            and retrieved_job.id == first_job.id
            and retrieved_job.video_id == test_video.id
            and retrieved_job.status == "pending"
        ):
            print("PASS get_processing_job_by_id: first job retrieved")
        else:
            raise AssertionError("retrieved first job details are incorrect")

        video_jobs = get_processing_jobs_by_video_id(db, test_video.id)
        if any(job.id == first_job.id for job in video_jobs):
            print("PASS get_processing_jobs_by_video_id: first job present")
        else:
            raise AssertionError("first job missing from video job list")

        first_job = update_processing_job_status(
            db,
            first_job.id,
            "processing",
        )
        if (
            first_job is not None
            and first_job.started_at is not None
        ):
            print("PASS update_processing_job_status: processing started")
        else:
            raise AssertionError("processing job started_at was not populated")

        first_job = update_processing_job_status(
            db,
            first_job.id,
            "failed",
            error_message=TEST_ERROR_MESSAGE,
        )
        if (
            first_job is not None
            and first_job.completed_at is not None
            and first_job.error_message == TEST_ERROR_MESSAGE
        ):
            print("PASS update_processing_job_status: failed job completed")
        else:
            raise AssertionError("failed job completion details are incorrect")

        second_job = create_processing_job(db, test_video.id)

        second_job = update_processing_job_status(
            db,
            second_job.id,
            "processing",
        )
        if (
            second_job is not None
            and second_job.started_at is not None
        ):
            print("PASS second job: processing started")
        else:
            raise AssertionError("second processing job started_at is missing")

        second_job = update_processing_job_status(
            db,
            second_job.id,
            "completed",
        )
        if (
            second_job is not None
            and second_job.completed_at is not None
        ):
            print("PASS second job: completed timestamp populated")
        else:
            raise AssertionError("second completed job timestamp is missing")

        video_jobs = get_processing_jobs_by_video_id(db, test_video.id)
        job_ids = {job.id for job in video_jobs}
        if first_job.id in job_ids and second_job.id in job_ids:
            print("PASS get_processing_jobs_by_video_id: both jobs present")
        else:
            raise AssertionError("not both processing jobs are present")

        nonexistent_job = get_processing_job_by_id(db, -1)
        if nonexistent_job is None:
            print("PASS nonexistent job: None returned")
        else:
            raise AssertionError("nonexistent job unexpectedly returned")

        nonexistent_video_jobs = get_processing_jobs_by_video_id(db, -1)
        if nonexistent_video_jobs == []:
            print("PASS nonexistent video: empty list returned")
        else:
            raise AssertionError("nonexistent video returned processing jobs")

    except Exception as error:
        db.rollback()
        print(f"FAIL test: unexpected error: {type(error).__name__}")
        raise

    finally:
        try:
            cleanup_test_data(db)
            print("PASS cleanup: dedicated test data removed")
        except Exception as error:
            db.rollback()
            print(f"FAIL cleanup: unexpected error: {type(error).__name__}")
            raise
        finally:
            db.close()
            print("PASS session: database session closed")


if __name__ == "__main__":
    main()
