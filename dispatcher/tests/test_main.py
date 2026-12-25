import base64
import json
import unittest
import uuid
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
from google.api_core.exceptions import InvalidArgument, PermissionDenied
from sqlalchemy.exc import SQLAlchemyError

from app.cloudrun import (
    CloudRunConfigurationError,
    CloudRunExecutionError,
)
from app.main import app


class DispatcherEndpointTestCase(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.session = Mock()
        self.session_patcher = patch(
            "app.main.SessionLocal",
            return_value=self.session,
        )
        self.reserve_patcher = patch(
            "app.main.reserve_processing_job_dispatch",
            return_value=uuid.uuid4(),
        )
        self.mark_dispatched_patcher = patch(
            "app.main.mark_processing_job_dispatched",
            return_value=object(),
        )
        self.mark_failed_patcher = patch(
            "app.main.mark_processing_job_dispatch_failed",
            return_value=object(),
        )
        self.session_patcher.start()
        self.reserve_mock = self.reserve_patcher.start()
        self.mark_dispatched_mock = self.mark_dispatched_patcher.start()
        self.mark_failed_mock = self.mark_failed_patcher.start()

    def tearDown(self):
        self.mark_failed_patcher.stop()
        self.mark_dispatched_patcher.stop()
        self.reserve_patcher.stop()
        self.session_patcher.stop()

    @staticmethod
    def make_envelope(payload):
        encoded = base64.b64encode(
            json.dumps(payload).encode("utf-8")
        ).decode("ascii")
        return {"message": {"data": encoded}}

    @patch("app.main.start_cloud_run_job")
    def test_valid_message_starts_job_once(self, mock_start_job):
        mock_start_job.return_value = type(
            "Execution",
            (),
            {"name": "projects/test/executions/123"},
        )()
        envelope = self.make_envelope(
            {
                "video_id": 42,
                "processing_job_id": 73,
                "gcs_uri": "gs://voxscribe-ai-storage/video.mp4",
            }
        )

        response = self.client.post(
            "/pubsub/video-processing",
            json=envelope,
        )

        self.assertEqual(response.status_code, 204)
        mock_start_job.assert_called_once_with(
            video_id=42,
            processing_job_id=73,
        )

    @patch("app.main.start_cloud_run_job")
    def test_invalid_message_is_acknowledged(self, mock_start_job):
        envelope = self.make_envelope(
            {
                "video_id": 42,
            }
        )

        response = self.client.post(
            "/pubsub/video-processing",
            json=envelope,
        )

        self.assertEqual(response.status_code, 204)
        mock_start_job.assert_not_called()

    @patch("app.main.start_cloud_run_job")
    def test_cloud_run_api_failure_is_retryable(self, mock_start_job):
        mock_start_job.side_effect = CloudRunExecutionError(
            "Cloud Run unavailable"
        )
        envelope = self.make_envelope(
            {
                "video_id": 42,
                "processing_job_id": 73,
            }
        )

        response = self.client.post(
            "/pubsub/video-processing",
            json=envelope,
        )

        self.assertEqual(response.status_code, 503)
        mock_start_job.assert_called_once()

    @patch("app.main.start_cloud_run_job")
    def test_missing_configuration_is_retryable(self, mock_start_job):
        mock_start_job.side_effect = CloudRunConfigurationError(
            "Missing required configuration: CLOUD_RUN_JOB_NAME"
        )
        envelope = self.make_envelope(
            {
                "video_id": 42,
                "processing_job_id": 73,
            }
        )

        response = self.client.post(
            "/pubsub/video-processing",
            json=envelope,
        )

        self.assertEqual(response.status_code, 503)
        mock_start_job.assert_called_once()

    def test_malformed_request_json_is_acknowledged(self):
        response = self.client.post(
            "/pubsub/video-processing",
            content=b"{not-json",
            headers={"Content-Type": "application/json"},
        )

        self.assertEqual(response.status_code, 204)

    @patch("app.main.start_cloud_run_job")
    def test_duplicate_delivery_reservation_none_is_acknowledged(
        self,
        mock_start_job,
    ):
        self.reserve_mock.return_value = None
        envelope = self.make_envelope(
            {
                "video_id": 42,
                "processing_job_id": 73,
            }
        )

        response = self.client.post(
            "/pubsub/video-processing",
            json=envelope,
        )

        self.assertEqual(response.status_code, 204)
        mock_start_job.assert_not_called()
        self.session.close.assert_called()

    @patch("app.main.start_cloud_run_job")
    def test_already_dispatched_job_is_acknowledged(
        self,
        mock_start_job,
    ):
        self.reserve_mock.return_value = None
        envelope = self.make_envelope(
            {
                "video_id": 42,
                "processing_job_id": 73,
            }
        )

        response = self.client.post(
            "/pubsub/video-processing",
            json=envelope,
        )

        self.assertEqual(response.status_code, 204)
        mock_start_job.assert_not_called()

    @patch("app.main.start_cloud_run_job")
    def test_confirmed_permanent_rejection_marks_failed(
        self,
        mock_start_job,
    ):
        permanent_error = CloudRunExecutionError(
            "Cloud Run permanently rejected the Job"
        )
        permanent_error.__cause__ = InvalidArgument("invalid Job")
        mock_start_job.side_effect = permanent_error
        envelope = self.make_envelope(
            {
                "video_id": 42,
                "processing_job_id": 73,
            }
        )

        response = self.client.post(
            "/pubsub/video-processing",
            json=envelope,
        )

        self.assertEqual(response.status_code, 204)
        self.mark_failed_mock.assert_called_once()

    @patch("app.main.start_cloud_run_job")
    def test_uncertain_cloud_run_timeout_is_retryable(
        self,
        mock_start_job,
    ):
        mock_start_job.side_effect = CloudRunExecutionError(
            "Cloud Run request timed out"
        )
        envelope = self.make_envelope(
            {
                "video_id": 42,
                "processing_job_id": 73,
            }
        )

        response = self.client.post(
            "/pubsub/video-processing",
            json=envelope,
        )

        self.assertEqual(response.status_code, 503)
        self.mark_failed_mock.assert_not_called()

    @patch("app.main.start_cloud_run_job")
    def test_permission_denied_is_retryable(
        self,
        mock_start_job,
    ):
        permission_error = CloudRunExecutionError(
            "Cloud Run permission was denied"
        )
        permission_error.__cause__ = PermissionDenied(
            "permission denied"
        )
        mock_start_job.side_effect = permission_error
        envelope = self.make_envelope(
            {
                "video_id": 42,
                "processing_job_id": 73,
            }
        )

        response = self.client.post(
            "/pubsub/video-processing",
            json=envelope,
        )

        self.assertEqual(response.status_code, 503)
        self.mark_failed_mock.assert_not_called()

    @patch("app.main.start_cloud_run_job")
    def test_stale_success_update_is_not_overwritten(
        self,
        mock_start_job,
    ):
        mock_start_job.return_value = type(
            "Execution",
            (),
            {"name": "projects/test/executions/123"},
        )()
        self.mark_dispatched_mock.return_value = None
        envelope = self.make_envelope(
            {
                "video_id": 42,
                "processing_job_id": 73,
            }
        )

        response = self.client.post(
            "/pubsub/video-processing",
            json=envelope,
        )

        self.assertEqual(response.status_code, 204)
        self.mark_dispatched_mock.assert_called_once()

    @patch("app.main.start_cloud_run_job")
    def test_stale_failure_update_is_acknowledged(
        self,
        mock_start_job,
    ):
        permanent_error = CloudRunExecutionError(
            "Cloud Run permanently rejected the Job"
        )
        permanent_error.__cause__ = InvalidArgument("invalid Job")
        mock_start_job.side_effect = permanent_error
        self.mark_failed_mock.return_value = None
        envelope = self.make_envelope(
            {
                "video_id": 42,
                "processing_job_id": 73,
            }
        )

        response = self.client.post(
            "/pubsub/video-processing",
            json=envelope,
        )

        self.assertEqual(response.status_code, 204)
        self.mark_failed_mock.assert_called_once()

    @patch("app.main.start_cloud_run_job")
    def test_failed_update_database_exception_is_retryable(
        self,
        mock_start_job,
    ):
        permanent_error = CloudRunExecutionError(
            "Cloud Run permanently rejected the Job"
        )
        permanent_error.__cause__ = InvalidArgument("invalid Job")
        mock_start_job.side_effect = permanent_error
        self.mark_failed_mock.side_effect = SQLAlchemyError(
            "database update unavailable"
        )
        envelope = self.make_envelope(
            {
                "video_id": 42,
                "processing_job_id": 73,
            }
        )

        response = self.client.post(
            "/pubsub/video-processing",
            json=envelope,
        )

        self.assertEqual(response.status_code, 503)

    @patch("app.main.start_cloud_run_job")
    def test_missing_execution_name_is_retryable(
        self,
        mock_start_job,
    ):
        mock_start_job.return_value = type(
            "Execution",
            (),
            {"name": None},
        )()
        envelope = self.make_envelope(
            {
                "video_id": 42,
                "processing_job_id": 73,
            }
        )

        response = self.client.post(
            "/pubsub/video-processing",
            json=envelope,
        )

        self.assertEqual(response.status_code, 503)
        self.mark_dispatched_mock.assert_not_called()

    @patch("app.main.start_cloud_run_job")
    def test_database_connection_failure_is_retryable(
        self,
        mock_start_job,
    ):
        self.reserve_mock.side_effect = SQLAlchemyError(
            "database unavailable"
        )
        envelope = self.make_envelope(
            {
                "video_id": 42,
                "processing_job_id": 73,
            }
        )

        response = self.client.post(
            "/pubsub/video-processing",
            json=envelope,
        )

        self.assertEqual(response.status_code, 503)
        mock_start_job.assert_not_called()
        self.session.close.assert_called()

    @patch("app.main.start_cloud_run_job")
    def test_success_update_repository_failure_is_retryable(
        self,
        mock_start_job,
    ):
        mock_start_job.return_value = type(
            "Execution",
            (),
            {"name": "projects/test/executions/123"},
        )()
        self.mark_dispatched_mock.side_effect = SQLAlchemyError(
            "database update unavailable"
        )
        envelope = self.make_envelope(
            {
                "video_id": 42,
                "processing_job_id": 73,
            }
        )

        response = self.client.post(
            "/pubsub/video-processing",
            json=envelope,
        )

        self.assertEqual(response.status_code, 503)

    def test_session_closed_for_valid_success_path(self):
        with patch(
            "app.main.start_cloud_run_job",
            return_value=type(
                "Execution",
                (),
                {"name": "projects/test/executions/123"},
            )(),
        ):
            envelope = self.make_envelope(
                {
                    "video_id": 42,
                    "processing_job_id": 73,
                }
            )
            response = self.client.post(
                "/pubsub/video-processing",
                json=envelope,
            )

        self.assertEqual(response.status_code, 204)
        self.assertGreaterEqual(self.session.close.call_count, 2)


if __name__ == "__main__":
    unittest.main()
