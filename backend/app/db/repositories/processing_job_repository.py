from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models.processing_job import ProcessingJob


def create_processing_job(db: Session, video_id: int) -> ProcessingJob:
    """Create and return a pending processing job."""
    processing_job = ProcessingJob(
        video_id=video_id,
        status="pending",
    )
    db.add(processing_job)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise

    db.refresh(processing_job)
    return processing_job


def get_processing_job_by_id(
    db: Session,
    job_id: int,
) -> ProcessingJob | None:
    """Return the processing job with the given ID, or None if absent."""
    statement = select(ProcessingJob).where(ProcessingJob.id == job_id)
    return db.scalar(statement)


def get_processing_jobs_by_video_id(
    db: Session,
    video_id: int,
) -> list[ProcessingJob]:
    """Return a video's processing jobs, newest first, or an empty list."""
    statement = (
        select(ProcessingJob)
        .where(ProcessingJob.video_id == video_id)
        .order_by(ProcessingJob.created_at.desc())
    )
    return list(db.scalars(statement).all())


def update_processing_job_status(
    db: Session,
    job_id: int,
    status: str,
    error_message: str | None = None,
) -> ProcessingJob | None:
    """Update a processing job's status and timestamps."""
    processing_job = get_processing_job_by_id(db, job_id)
    if processing_job is None:
        return None

    processing_job.status = status

    if status == "processing":
        processing_job.started_at = datetime.now(timezone.utc)
    elif status in {"completed", "failed"}:
        processing_job.completed_at = datetime.now(timezone.utc)

    if error_message is not None:
        processing_job.error_message = error_message

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise

    db.refresh(processing_job)
    return processing_job
