from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models.transcript import Transcript


def create_transcript(
    db: Session,
    job_id: int,
    video_id: int,
    full_text: str,
    language: str | None = None,
) -> Transcript:
    """Create and return a transcript, rolling back if the database rejects it."""
    transcript = Transcript(
        job_id=job_id,
        video_id=video_id,
        full_text=full_text,
        language=language,
    )
    db.add(transcript)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise

    db.refresh(transcript)
    return transcript


def get_transcript_by_id(
    db: Session,
    transcript_id: int,
) -> Transcript | None:
    """Return the transcript with the given ID, or None if absent."""
    statement = select(Transcript).where(Transcript.id == transcript_id)
    return db.scalar(statement)


def get_transcript_by_job_id(
    db: Session,
    job_id: int,
) -> Transcript | None:
    """Return the transcript associated with a processing job, if present."""
    statement = select(Transcript).where(Transcript.job_id == job_id)
    return db.scalar(statement)


def get_transcripts_by_video_id(
    db: Session,
    video_id: int,
) -> list[Transcript]:
    """Return a video's transcripts, newest first, or an empty list."""
    statement = (
        select(Transcript)
        .where(Transcript.video_id == video_id)
        .order_by(Transcript.created_at.desc())
    )
    return list(db.scalars(statement).all())
