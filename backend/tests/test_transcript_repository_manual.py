from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError

from app.db.models.processing_job import ProcessingJob
from app.db.models.transcript import Transcript
from app.db.models.user import User
from app.db.models.video import Video
from app.db.repositories.processing_job_repository import (
    create_processing_job,
)
from app.db.repositories.transcript_repository import (
    create_transcript,
    get_transcript_by_id,
    get_transcript_by_job_id,
    get_transcripts_by_video_id,
)
from app.db.repositories.user_repository import create_user
from app.db.repositories.video_repository import create_video
from app.db.session import SessionLocal


TEST_FIREBASE_UID = "test_transcript_user_001"
TEST_EMAIL = "test_transcript_user@example.com"
TEST_FILENAME = "test_transcript_video.mp4"
TEST_GCS_URI = "gs://voxscribe-ai-storage/test/test_transcript_video.mp4"
TEST_FULL_TEXT = "This is the first VoxScribe transcript test."
TEST_LANGUAGE = "en"
TEST_SECOND_FULL_TEXT = "This is the second VoxScribe transcript test."


def cleanup_test_data(db) -> None:
    """Delete only the dedicated test transcripts, jobs, video, and user."""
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
                    delete(Transcript).where(
                        Transcript.video_id.in_(video_ids)
                    )
                )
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
        second_job = create_processing_job(db, test_video.id)

        first_transcript = create_transcript(
            db,
            job_id=first_job.id,
            video_id=test_video.id,
            full_text=TEST_FULL_TEXT,
            language=TEST_LANGUAGE,
        )
        if (
            first_transcript.id is not None
            and first_transcript.job_id == first_job.id
            and first_transcript.video_id == test_video.id
            and first_transcript.full_text == TEST_FULL_TEXT
            and first_transcript.language == TEST_LANGUAGE
        ):
            print("PASS create_transcript: first transcript created")
        else:
            raise AssertionError("first transcript details are incorrect")

        retrieved_by_id = get_transcript_by_id(db, first_transcript.id)
        if (
            retrieved_by_id is not None
            and retrieved_by_id.id == first_transcript.id
            and retrieved_by_id.full_text == TEST_FULL_TEXT
            and retrieved_by_id.language == TEST_LANGUAGE
        ):
            print("PASS get_transcript_by_id: first transcript retrieved")
        else:
            raise AssertionError("transcript retrieval by ID failed")

        retrieved_by_job = get_transcript_by_job_id(db, first_job.id)
        if (
            retrieved_by_job is not None
            and retrieved_by_job.id == first_transcript.id
            and retrieved_by_job.job_id == first_job.id
        ):
            print("PASS get_transcript_by_job_id: first transcript retrieved")
        else:
            raise AssertionError("transcript retrieval by job ID failed")

        second_transcript = create_transcript(
            db,
            job_id=second_job.id,
            video_id=test_video.id,
            full_text=TEST_SECOND_FULL_TEXT,
            language=TEST_LANGUAGE,
        )

        video_transcripts = get_transcripts_by_video_id(db, test_video.id)
        transcript_ids = {transcript.id for transcript in video_transcripts}
        if (
            first_transcript.id in transcript_ids
            and second_transcript.id in transcript_ids
        ):
            print("PASS get_transcripts_by_video_id: both transcripts present")
        else:
            raise AssertionError("not both transcripts are present")

        if all(
            earlier.created_at >= later.created_at
            for earlier, later in zip(
                video_transcripts,
                video_transcripts[1:],
            )
        ):
            print("PASS get_transcripts_by_video_id: newest first")
        else:
            raise AssertionError("video transcripts are not newest first")

        if get_transcript_by_id(db, -1) is None:
            print("PASS missing transcript ID: None returned")
        else:
            raise AssertionError("missing transcript ID unexpectedly returned")

        if get_transcript_by_job_id(db, -1) is None:
            print("PASS missing job transcript: None returned")
        else:
            raise AssertionError("missing job transcript unexpectedly returned")

        empty_video_transcripts = get_transcripts_by_video_id(db, -1)
        if empty_video_transcripts == []:
            print("PASS video with no transcripts: empty list returned")
        else:
            raise AssertionError("video with no transcripts returned records")

        try:
            create_transcript(
                db,
                job_id=first_job.id,
                video_id=test_video.id,
                full_text="Duplicate job transcript",
                language=TEST_LANGUAGE,
            )
            raise AssertionError("duplicate job transcript did not raise IntegrityError")
        except IntegrityError:
            print("PASS duplicate job_id: IntegrityError caught")

        usable_transcript = get_transcript_by_job_id(db, first_job.id)
        if usable_transcript is not None:
            print("PASS rollback: database session remains usable")
        else:
            raise AssertionError("session query failed after rollback")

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
