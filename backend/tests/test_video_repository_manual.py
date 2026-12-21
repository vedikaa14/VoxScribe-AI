from sqlalchemy import delete

from app.db.models.user import User
from app.db.models.video import Video
from app.db.repositories.user_repository import (
    create_user,
)
from app.db.repositories.video_repository import (
    create_video,
    get_video_by_id,
    get_videos_by_user_id,
)
from app.db.session import SessionLocal


TEST_FIREBASE_UID = "test_video_user_001"
TEST_EMAIL = "test_video_user@example.com"
TEST_FILENAME = "test_video.mp4"
TEST_GCS_URI = "gs://voxscribe-ai-storage/test/test_video.mp4"


def cleanup_test_data(db) -> None:
    """Delete only the dedicated test videos and test user."""
    db.rollback()

    try:
        test_user = db.query(User).filter(
            User.firebase_uid == TEST_FIREBASE_UID,
            User.email == TEST_EMAIL,
        ).one_or_none()

        if test_user is not None:
            db.execute(
                delete(Video).where(
                    Video.user_id == test_user.id,
                    Video.filename == TEST_FILENAME,
                    Video.gcs_uri == TEST_GCS_URI,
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
        print("PASS cleanup: dedicated test data removed")

        try:
            test_user = create_user(
                db,
                firebase_uid=TEST_FIREBASE_UID,
                email=TEST_EMAIL,
            )
            print("PASS create_user: test user created")
        except Exception as error:
            print(f"FAIL create_user: unexpected error: {type(error).__name__}")
            raise

        try:
            created_video = create_video(
                db,
                user_id=test_user.id,
                filename=TEST_FILENAME,
                gcs_uri=TEST_GCS_URI,
            )
            if (
                created_video.user_id == test_user.id
                and created_video.filename == TEST_FILENAME
                and created_video.gcs_uri == TEST_GCS_URI
            ):
                print("PASS create_video: video created with expected details")
            else:
                print("FAIL create_video: returned video details are incorrect")
                raise AssertionError("created video details do not match")
        except Exception as error:
            if isinstance(error, AssertionError):
                raise
            print(f"FAIL create_video: unexpected error: {type(error).__name__}")
            raise

        try:
            retrieved_video = get_video_by_id(db, created_video.id)
            if (
                retrieved_video is not None
                and retrieved_video.id == created_video.id
                and retrieved_video.user_id == test_user.id
                and retrieved_video.filename == TEST_FILENAME
                and retrieved_video.gcs_uri == TEST_GCS_URI
            ):
                print("PASS get_video_by_id: video retrieved correctly")
            else:
                print("FAIL get_video_by_id: video details are incorrect")
                raise AssertionError("retrieved video details do not match")
        except AssertionError:
            raise
        except Exception as error:
            print(
                "FAIL get_video_by_id: "
                f"unexpected error: {type(error).__name__}"
            )
            raise

        try:
            user_videos = get_videos_by_user_id(db, test_user.id)
            if any(video.id == created_video.id for video in user_videos):
                print("PASS get_videos_by_user_id: created video is present")
            else:
                print(
                    "FAIL get_videos_by_user_id: "
                    "created video was not present"
                )
                raise AssertionError("created video missing from user videos")
        except AssertionError:
            raise
        except Exception as error:
            print(
                "FAIL get_videos_by_user_id: "
                f"unexpected error: {type(error).__name__}"
            )
            raise

        nonexistent_video_id = -1
        nonexistent_video = get_video_by_id(db, nonexistent_video_id)
        if nonexistent_video is None:
            print("PASS nonexistent video: None returned")
        else:
            print("FAIL nonexistent video: a video was unexpectedly returned")
            raise AssertionError("get_video_by_id returned an existing video")

        empty_user_id = -1
        empty_videos = get_videos_by_user_id(db, empty_user_id)
        if empty_videos == []:
            print("PASS empty user videos: empty list returned")
        else:
            print("FAIL empty user videos: non-empty list returned")
            raise AssertionError("get_videos_by_user_id returned unexpected videos")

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
