from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import create_engine, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.db.models.processing_job import ProcessingJob
from app.db.models.transcript import Transcript
from app.db.models.video import Video


class WorkerDatabaseError(RuntimeError):
    """Raised when worker database operations fail."""


class ProcessingJobNotFoundError(WorkerDatabaseError):
    """Raised when the processing job does not exist."""


class ProcessingJobVideoMismatchError(WorkerDatabaseError):
    """Raised when the processing job belongs to another video."""


class ProcessingJobAlreadyProcessingError(WorkerDatabaseError):
    """Raised when the processing job is already being processed."""


class ProcessingJobCompletedError(WorkerDatabaseError):
    """Raised when the processing job has already completed."""


@dataclass(frozen=True)
class ClaimedProcessingJob:
    job: ProcessingJob
    video: Video


def create_worker_session_factory(database_url: str):
    """Create a pooled SQLAlchemy session factory for the worker."""
    engine = create_engine(database_url, pool_pre_ping=True)
    return sessionmaker(
        bind=engine,
        autocommit=False,
        autoflush=False,
    )


def get_job_and_video(
    db: Session,
    video_id: int,
    processing_job_id: int,
) -> ClaimedProcessingJob:
    """Retrieve and validate the processing job and associated video."""
    job = db.execute(
        select(ProcessingJob).where(ProcessingJob.id == processing_job_id)
    ).scalar_one_or_none()
    if job is None:
        raise ProcessingJobNotFoundError(
            "ProcessingJob was not found"
        )
    if job.video_id != video_id:
        raise ProcessingJobVideoMismatchError(
            "ProcessingJob belongs to a different Video"
        )

    video = db.execute(
        select(Video).where(Video.id == video_id)
    ).scalar_one_or_none()
    if video is None:
        raise WorkerDatabaseError("Video was not found")

    if job.status == "completed":
        raise ProcessingJobCompletedError(
            "ProcessingJob is already completed"
        )
    if job.status == "processing":
        raise ProcessingJobAlreadyProcessingError(
            "ProcessingJob is already processing"
        )
    if job.status != "pending":
        raise WorkerDatabaseError(
            "ProcessingJob is not in a valid claimable state"
        )

    return ClaimedProcessingJob(job=job, video=video)


def claim_processing_job(
    db: Session,
    video_id: int,
    processing_job_id: int,
) -> ClaimedProcessingJob:
    """Atomically claim a pending job and return its job and video."""
    validated = get_job_and_video(
        db,
        video_id,
        processing_job_id,
    )

    statement = (
        update(ProcessingJob)
        .where(
            ProcessingJob.id == processing_job_id,
            ProcessingJob.video_id == video_id,
            ProcessingJob.status == "pending",
        )
        .values(
            status="processing",
            started_at=datetime.now(timezone.utc),
        )
        .returning(ProcessingJob.id)
    )

    try:
        claimed_id = db.execute(statement).scalar_one_or_none()
        db.commit()
    except SQLAlchemyError as error:
        db.rollback()
        raise WorkerDatabaseError(
            "Failed to claim ProcessingJob"
        ) from error

    if claimed_id is None:
        db.expire_all()
        claimed_job = db.get(ProcessingJob, processing_job_id)
        if claimed_job is not None and claimed_job.status == "completed":
            raise ProcessingJobCompletedError(
                "ProcessingJob is already completed"
            )
        raise ProcessingJobAlreadyProcessingError(
            "ProcessingJob is already processing or could not be claimed"
        )

    db.refresh(validated.job)
    db.refresh(validated.video)
    return validated

def complete_processing_job(
    db: Session,
    processing_job_id: int,
    video_id: int,
    transcript_text: str,
    language: str,
) -> bool:
    """Atomically save a transcript and complete its processing job."""

    if not transcript_text or not transcript_text.strip():
        raise ValueError("Transcript text cannot be empty")

    try:
        # Only a currently processing job can be completed.
        completed_job_id = db.execute(
            update(ProcessingJob)
            .where(
                ProcessingJob.id == processing_job_id,
                ProcessingJob.video_id == video_id,
                ProcessingJob.status == "processing",
            )
            .values(
                status="completed",
                completed_at=datetime.now(timezone.utc),
                error_message=None,
            )
            .returning(ProcessingJob.id)
        ).scalar_one_or_none()

        if completed_job_id is None:
            db.rollback()
            return False

        # Insert transcript in the same transaction.
        db.add(
            Transcript(
                job_id=processing_job_id,
                video_id=video_id,
                full_text=transcript_text.strip(),
                language=language,
            )
        )

        db.commit()
        return True

    except SQLAlchemyError as error:
        db.rollback()
        raise WorkerDatabaseError(
            "Failed to save transcript and complete ProcessingJob"
        ) from error


def fail_processing_job(
    db: Session,
    processing_job_id: int,
    video_id: int,
) -> bool:
    """Mark a currently processing job as failed without overwriting completion."""

    try:
        failed_job_id = db.execute(
            update(ProcessingJob)
            .where(
                ProcessingJob.id == processing_job_id,
                ProcessingJob.video_id == video_id,
                ProcessingJob.status == "processing",
            )
            .values(
                status="failed",
                completed_at=datetime.now(timezone.utc),
                error_message="Video processing failed. Please retry.",
            )
            .returning(ProcessingJob.id)
        ).scalar_one_or_none()

        db.commit()
        return failed_job_id is not None

    except SQLAlchemyError as error:
        db.rollback()
        raise WorkerDatabaseError(
            "Failed to update ProcessingJob failure status"
        ) from error