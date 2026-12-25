import logging
import os
from typing import Any

from fastapi import FastAPI, Request, Response
from sqlalchemy.exc import SQLAlchemyError

from app.cloudrun import (
    CloudRunConfigurationError,
    CloudRunExecutionError,
    start_cloud_run_job,
)
from app.pubsub import (
    PubSubPushError,
    parse_pubsub_push_message,
)
from google.api_core.exceptions import (
    InvalidArgument,
    NotFound,
)


from app.core.config import settings


def _validate_production_database_url() -> None:
    app_env = os.getenv("APP_ENV", "local").strip().lower()
    if app_env not in {"production", "prod"}:
        return

    database_url = os.getenv("DATABASE_URL")
    if not database_url or not database_url.strip():
        raise RuntimeError(
            "DATABASE_URL is required when APP_ENV is production"
        )
    if "local-only-placeholder" in database_url:
        raise RuntimeError(
            "DATABASE_URL must not use the local placeholder in production"
        )


_validate_production_database_url()

from app.db.models import ProcessingJob, Transcript, User, Video
from app.db.repositories.processing_job_repository import (
    mark_processing_job_dispatched,
    mark_processing_job_dispatch_failed,
    reserve_processing_job_dispatch,
)
from app.db.session import SessionLocal


logger = logging.getLogger("voxscribe.dispatcher")

# Deployment authentication: require Cloud Run IAM and configure the Pub/Sub
# push subscription with an OIDC identity and the dispatcher audience.
app = FastAPI(
    title="VoxScribe Dispatcher",
)


def _get_lease_duration_minutes() -> int:
    value = os.getenv("DISPATCH_LEASE_DURATION_MINUTES", "10")
    try:
        lease_duration = int(value)
    except (TypeError, ValueError):
        raise CloudRunConfigurationError(
            "DISPATCH_LEASE_DURATION_MINUTES must be a positive integer"
        )
    if lease_duration <= 0:
        raise CloudRunConfigurationError(
            "DISPATCH_LEASE_DURATION_MINUTES must be a positive integer"
        )
    return lease_duration


def _is_confirmed_permanent_rejection(error: Exception) -> bool:
    cause = error.__cause__
    return isinstance(
        cause,
        (InvalidArgument, NotFound),
    )


@app.post("/pubsub/video-processing", status_code=204)
async def receive_video_processing(
    request: Request,
) -> Response:
    """Receive a Pub/Sub push envelope and start the Cloud Run worker Job."""
    try:
        envelope: Any = await request.json()
    except Exception:
        logger.warning(
            "Acknowledged invalid Pub/Sub push request: malformed JSON"
        )
        return Response(status_code=204)

    try:
        message = parse_pubsub_push_message(envelope)
    except PubSubPushError as error:
        logger.warning(
            "Acknowledged invalid Pub/Sub message: %s",
            str(error),
        )
        return Response(status_code=204)

    try:
        lease_duration = _get_lease_duration_minutes()
    except CloudRunConfigurationError as error:
        logger.error(
            "Dispatcher configuration error: %s",
            str(error),
        )
        return Response(status_code=503)

    reservation_session = None
    try:
        reservation_session = SessionLocal()
        attempt_id = reserve_processing_job_dispatch(
            reservation_session,
            message.processing_job_id,
            lease_duration,
        )
    except (SQLAlchemyError, ValueError) as error:
        logger.error(
            "Database dispatch reservation failed: %s",
            type(error).__name__,
        )
        return Response(status_code=503)
    finally:
        if reservation_session is not None:
            reservation_session.close()

    if attempt_id is None:
        return Response(status_code=204)

    try:
        execution = start_cloud_run_job(
            video_id=message.video_id,
            processing_job_id=message.processing_job_id,
        )
    except CloudRunConfigurationError as error:
        logger.error(
            "Cloud Run dispatch configuration error: %s",
            str(error),
        )
        return Response(status_code=503)
    except CloudRunExecutionError as error:
        logger.error(
            "Cloud Run execution request failed: %s",
            str(error),
        )
        if _is_confirmed_permanent_rejection(error):
            failed_session = None
            try:
                failed_session = SessionLocal()
                failed_job = mark_processing_job_dispatch_failed(
                    failed_session,
                    message.processing_job_id,
                    attempt_id,
                )
            except (SQLAlchemyError, ValueError) as update_error:
                logger.error(
                    "Database dispatch failure update failed: %s",
                    type(update_error).__name__,
                )
                return Response(status_code=503)
            finally:
                if failed_session is not None:
                    failed_session.close()
            if failed_job is None:
                logger.warning(
                    "Permanent dispatch failure update was stale"
                )
                return Response(status_code=204)
            return Response(status_code=204)
        return Response(status_code=503)
    except Exception as error:
        logger.error(
            "Cloud Run execution request failed: %s",
            type(error).__name__,
        )
        return Response(status_code=503)

    execution_name = getattr(execution, "name", None)
    if not isinstance(execution_name, str) or not execution_name.strip():
        logger.error(
            "Cloud Run execution accepted no usable execution name"
        )
        return Response(status_code=503)

    update_session = None
    try:
        update_session = SessionLocal()
        updated_job = mark_processing_job_dispatched(
            update_session,
            message.processing_job_id,
            attempt_id,
            execution_name,
        )
    except (SQLAlchemyError, ValueError) as error:
        logger.error(
            "Database dispatch success update failed: %s",
            type(error).__name__,
        )
        return Response(status_code=503)
    finally:
        if update_session is not None:
            update_session.close()

    if updated_job is None:
        logger.warning(
            "Dispatch success update was stale; no database overwrite occurred"
        )

    return Response(status_code=204)