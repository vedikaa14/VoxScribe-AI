
import logging
from contextlib import closing

from app.audio import AudioExtractionError, extract_audio
from app.config import WorkerConfigurationError, load_worker_settings
from app.database import (
    WorkerDatabaseError,
    claim_processing_job,
    complete_processing_job,
    create_worker_session_factory,
    fail_processing_job,
)
from app.gcs import GCSWorkerError, download_video
from app.transcription import WhisperError, transcribe_audio


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

logger = logging.getLogger(__name__)


def run_worker() -> None:
    """Claim, process, and persist one video transcription."""

    settings = load_worker_settings()
    session_factory = create_worker_session_factory(settings.database_url)

    logger.info("Worker started for processing job %s", settings.processing_job_id)

    with closing(session_factory()) as db:
        claimed = claim_processing_job(
            db,
            video_id=settings.video_id,
            processing_job_id=settings.processing_job_id,
        )

    logger.info("Job %s claimed successfully", claimed.job.id)

    try:
        logger.info("Downloading video from GCS")

        with download_video(
            gcs_uri=claimed.video.gcs_uri,
            bucket_name=settings.gcs_bucket,
        ) as video_path:

            logger.info("Video downloaded successfully")
            logger.info("Extracting audio with FFmpeg")

            with extract_audio(video_path) as audio_path:
                logger.info("Audio extraction completed")
                logger.info("Starting Whisper transcription")

                transcription = transcribe_audio(
                    audio_path,
                    model_name=settings.whisper_model,
                )

                logger.info(
                    "Transcription completed. Language: %s, characters: %s",
                    transcription.language,
                    len(transcription.text),
                )

        logger.info("Saving transcript and completing processing job")

        with closing(session_factory()) as db:
            completed = complete_processing_job(
                db,
                processing_job_id=claimed.job.id,
                video_id=claimed.video.id,
                transcript_text=transcription.text,
                language=transcription.language,
            )

        if not completed:
            raise WorkerDatabaseError(
                "ProcessingJob was no longer eligible for completion"
            )

        logger.info("Job %s completed successfully", claimed.job.id)

    except Exception:
        logger.exception("Processing failed for job %s", claimed.job.id)

        try:
            with closing(session_factory()) as db:
                fail_processing_job(
                    db,
                    processing_job_id=claimed.job.id,
                    video_id=claimed.video.id,
                )

            logger.info("Failure status persisted for job %s", claimed.job.id)

        except Exception:
            logger.exception("Could not persist failure status for job %s", claimed.job.id)

        raise


if __name__ == "__main__":
    try:
        run_worker()
    except (
        WorkerConfigurationError,
        WorkerDatabaseError,
        GCSWorkerError,
        AudioExtractionError,
        WhisperError,
    ) as error:
        raise SystemExit(str(error)) from error
