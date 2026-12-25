import os

from google.api_core.exceptions import GoogleAPICallError
from google.cloud import run_v2


class CloudRunConfigurationError(ValueError):
    """Raised when required Cloud Run Job configuration is missing or invalid."""


class CloudRunExecutionError(RuntimeError):
    """Raised when Google Cloud Run cannot accept a Job execution request."""


def get_cloud_run_jobs_client() -> run_v2.JobsClient:
    """Create a Cloud Run Jobs client using Application Default Credentials."""
    return run_v2.JobsClient()


def _get_required_config(name: str) -> str:
    value = os.getenv(name)
    if not isinstance(value, str) or not value.strip():
        raise CloudRunConfigurationError(
            f"Missing required configuration: {name}"
        )
    return value.strip()


def start_cloud_run_job(
    video_id: int | str,
    processing_job_id: int | str,
    client: run_v2.JobsClient | None = None,
) -> run_v2.Execution:
    """Start an existing Cloud Run Job and return the accepted execution."""
    project_id = _get_required_config("GCP_PROJECT_ID")
    region = _get_required_config("GCP_REGION")
    job_name = _get_required_config("CLOUD_RUN_JOB_NAME")

    if isinstance(video_id, bool) or video_id is None:
        raise ValueError("video_id must be a non-empty identifier")
    if isinstance(processing_job_id, bool) or processing_job_id is None:
        raise ValueError(
            "processing_job_id must be a non-empty identifier"
        )

    video_id_text = str(video_id).strip()
    processing_job_id_text = str(processing_job_id).strip()
    if not video_id_text or not processing_job_id_text:
        raise ValueError(
            "video_id and processing_job_id must be non-empty identifiers"
        )

    job_path = run_v2.JobsClient.job_path(
        project_id,
        region,
        job_name,
    )

    overrides = run_v2.RunJobRequest.Overrides(
        container_overrides=[
            run_v2.RunJobRequest.Overrides.ContainerOverride(
                env=[
                    run_v2.EnvVar(
                        name="VIDEO_ID",
                        value=video_id_text,
                    ),
                    run_v2.EnvVar(
                        name="PROCESSING_JOB_ID",
                        value=processing_job_id_text,
                    ),
                ]
            )
        ]
    )
    request = run_v2.RunJobRequest(
        name=job_path,
        overrides=overrides,
    )

    jobs_client = client or get_cloud_run_jobs_client()

    try:
        execution = jobs_client.run_job(request=request)
    except GoogleAPICallError as error:
        raise CloudRunExecutionError(
            "Google Cloud Run API failed to start the processing Job"
        ) from error
    except Exception as error:
        raise CloudRunExecutionError(
            "Unexpected failure while starting the Cloud Run processing Job"
        ) from error

    return execution