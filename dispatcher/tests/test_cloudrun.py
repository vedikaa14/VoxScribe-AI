import os
import unittest
from unittest.mock import Mock, patch

from google.api_core.exceptions import GoogleAPICallError

from app.cloudrun import (
    CloudRunConfigurationError,
    CloudRunExecutionError,
    get_cloud_run_jobs_client,
    start_cloud_run_job,
)


class CloudRunJobsTestCase(unittest.TestCase):
    @patch("app.cloudrun.run_v2.JobsClient")
    def test_get_cloud_run_jobs_client_uses_adc(self, mock_client_class):
        mock_client = Mock()
        mock_client_class.return_value = mock_client

        result = get_cloud_run_jobs_client()

        mock_client_class.assert_called_once_with()
        self.assertIs(result, mock_client)

    @patch.dict(
        os.environ,
        {
            "GCP_PROJECT_ID": "voxscribe-ai",
            "GCP_REGION": "asia-south1",
            "CLOUD_RUN_JOB_NAME": "voxscribe-worker",
        },
        clear=False,
    )
    def test_successful_execution(self):
        client = Mock()
        execution = Mock()
        client.run_job.return_value = execution

        result = start_cloud_run_job(
            video_id=42,
            processing_job_id=73,
            client=client,
        )

        client.run_job.assert_called_once()
        request = client.run_job.call_args.kwargs["request"]
        self.assertEqual(
            request.name,
            "projects/voxscribe-ai/locations/asia-south1/jobs/"
            "voxscribe-worker",
        )
        container_overrides = request.overrides.container_overrides
        self.assertEqual(len(container_overrides), 1)
        environment = {
            variable.name: variable.value
            for variable in container_overrides[0].env
        }
        self.assertEqual(environment["VIDEO_ID"], "42")
        self.assertEqual(environment["PROCESSING_JOB_ID"], "73")
        self.assertIs(result, execution)

    def test_missing_job_name_is_rejected(self):
        environment = os.environ.copy()
        environment["GCP_PROJECT_ID"] = "voxscribe-ai"
        environment["GCP_REGION"] = "asia-south1"
        environment.pop("CLOUD_RUN_JOB_NAME", None)

        with patch.dict(os.environ, environment, clear=True):
            with self.assertRaises(CloudRunConfigurationError) as context:
                start_cloud_run_job(
                    video_id=42,
                    processing_job_id=73,
                    client=Mock(),
                )

        self.assertIn("CLOUD_RUN_JOB_NAME", str(context.exception))

    def test_missing_project_id_is_rejected(self):
        environment = {
            "GCP_REGION": "asia-south1",
            "CLOUD_RUN_JOB_NAME": "voxscribe-worker",
        }

        with patch.dict(os.environ, environment, clear=True):
            with self.assertRaises(CloudRunConfigurationError):
                start_cloud_run_job(
                    video_id=42,
                    processing_job_id=73,
                    client=Mock(),
                )

    def test_google_api_failure_is_wrapped(self):
        environment = {
            "GCP_PROJECT_ID": "voxscribe-ai",
            "GCP_REGION": "asia-south1",
            "CLOUD_RUN_JOB_NAME": "voxscribe-worker",
        }
        client = Mock()
        client.run_job.side_effect = GoogleAPICallError(
            "Cloud Run unavailable"
        )

        with patch.dict(os.environ, environment, clear=True):
            with self.assertRaises(CloudRunExecutionError):
                start_cloud_run_job(
                    video_id=42,
                    processing_job_id=73,
                    client=client,
                )

    def test_unexpected_api_failure_is_wrapped(self):
        environment = {
            "GCP_PROJECT_ID": "voxscribe-ai",
            "GCP_REGION": "asia-south1",
            "CLOUD_RUN_JOB_NAME": "voxscribe-worker",
        }
        client = Mock()
        client.run_job.side_effect = RuntimeError("network failure")

        with patch.dict(os.environ, environment, clear=True):
            with self.assertRaises(CloudRunExecutionError):
                start_cloud_run_job(
                    video_id=42,
                    processing_job_id=73,
                    client=client,
                )


if __name__ == "__main__":
    unittest.main()
