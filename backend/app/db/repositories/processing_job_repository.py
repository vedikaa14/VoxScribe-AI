from datetime import datetime, timedelta, timezone
import uuid

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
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


def reserve_processing_job_dispatch(
    db: Session,
    job_id: int,
    lease_duration_minutes: int,
) -> uuid.UUID | None:
    """Atomically reserve or recover a processing job dispatch attempt."""
    if (
        isinstance(job_id, bool)
        or not isinstance(job_id, int)
        or job_id <= 0
    ):
        return None
    if (
        isinstance(lease_duration_minutes, bool)
        or not isinstance(lease_duration_minutes, int)
        or lease_duration_minutes <= 0
    ):
        raise ValueError("lease_duration_minutes must be a positive integer")

    attempt_id = uuid.uuid4()
    now = datetime.now(timezone.utc)
    stale_before = now - timedelta(minutes=lease_duration_minutes)

    statement = (
        update(ProcessingJob)
        .where(
            ProcessingJob.id == job_id,
            (
                (ProcessingJob.dispatch_status.in_(["not_dispatched", "failed"]))
                | (
                    (ProcessingJob.dispatch_status == "dispatching")
                    & (
                        ProcessingJob.dispatch_started_at.is_not(None)
                        & (ProcessingJob.dispatch_started_at < stale_before)
                    )
                )
            ),
        )
        .values(
            dispatch_status="dispatching",
            dispatch_started_at=now,
            dispatch_attempt_id=attempt_id,
        )
        .returning(ProcessingJob.dispatch_attempt_id)
    )

    try:
        reserved_attempt_id = db.execute(statement).scalar_one_or_none()
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise

    return reserved_attempt_id


def mark_processing_job_dispatched(
    db: Session,
    job_id: int,
    attempt_id: uuid.UUID,
    execution_name: str,
) -> ProcessingJob | None:
    """Mark a dispatch as successful only for the matching attempt."""
    if not execution_name or not execution_name.strip():
        raise ValueError("execution_name must be a non-empty string")

    statement = (
        update(ProcessingJob)
        .where(
            ProcessingJob.id == job_id,
            ProcessingJob.dispatch_attempt_id == attempt_id,
            ProcessingJob.dispatch_status == "dispatching",
        )
        .values(
            dispatch_status="dispatched",
            dispatched_at=datetime.now(timezone.utc),
            cloud_run_execution_name=execution_name.strip(),
        )
        .returning(ProcessingJob.id)
    )

    try:
        updated_job_id = db.execute(statement).scalar_one_or_none()
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise

    if updated_job_id is None:
        return None
    return get_processing_job_by_id(db, job_id)


def mark_processing_job_dispatch_failed(
    db: Session,
    job_id: int,
    attempt_id: uuid.UUID,
) -> ProcessingJob | None:
    """Mark a dispatch attempt failed only for the matching attempt."""
    statement = (
        update(ProcessingJob)
        .where(
            ProcessingJob.id == job_id,
            ProcessingJob.dispatch_attempt_id == attempt_id,
            ProcessingJob.dispatch_status == "dispatching",
        )
        .values(dispatch_status="failed")
        .returning(ProcessingJob.id)
    )

    try:
        updated_job_id = db.execute(statement).scalar_one_or_none()
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise

    if updated_job_id is None:
        return None
    return get_processing_job_by_id(db, job_id)
