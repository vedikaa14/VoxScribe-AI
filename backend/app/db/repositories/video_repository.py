from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models.video import Video


def create_video(
    db: Session,
    user_id: int,
    filename: str,
    gcs_uri: str,
) -> Video:
    """Create and return a video, rolling back if the database rejects it."""
    video = Video(
        user_id=user_id,
        filename=filename,
        gcs_uri=gcs_uri,
    )
    db.add(video)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise

    db.refresh(video)
    return video


def get_video_by_id(db: Session, video_id: int) -> Video | None:
    """Return the video with the given ID, or None if it does not exist."""
    statement = select(Video).where(Video.id == video_id)
    return db.scalar(statement)


def get_videos_by_user_id(db: Session, user_id: int) -> list[Video]:
    """Return a user's videos, newest first, or an empty list."""
    statement = (
        select(Video)
        .where(Video.user_id == user_id)
        .order_by(Video.created_at.desc())
    )
    return list(db.scalars(statement).all())
