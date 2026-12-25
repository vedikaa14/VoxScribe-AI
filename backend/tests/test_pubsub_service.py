import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from google.api_core.exceptions import DeadlineExceeded

from app.services.pubsub import (
    ProcessingMessage,
    PubSubInputError,
    PubSubPublishError,
    get_pubsub_publisher_client,
    get_video_processing_topic_path,
    publish_processing_message,
)


class PubSubServiceTestCase(unittest.TestCase):
    @patch("app.services.pubsub.pubsub_v1.PublisherClient")
    def test_get_pubsub_publisher_client_uses_adc(
        self,
        mock_client_class,
    ):
        mock_client = Mock()
        mock_client_class.return_value = mock_client

        result = get_pubsub_publisher_client()

        mock_client_class.assert_called_once_with()
        self.assertIs(result, mock_client)

    def test_get_video_processing_topic_path(self):
        publisher = Mock()
        publisher.topic_path.return_value = (
            "projects/voxscribe-ai/topics/video-processing"
        )

        with patch(
            "app.services.pubsub.settings",
            SimpleNamespace(
                gcp_project_id="voxscribe-ai",
                pubsub_topic="video-processing",
            ),
        ):
            topic_path = get_video_processing_topic_path(publisher)

        publisher.topic_path.assert_called_once_with(
            "voxscribe-ai",
            "video-processing",
        )
        self.assertEqual(
            topic_path,
            "projects/voxscribe-ai/topics/video-processing",
        )

    def test_successful_message_publishing(self):
        publisher = Mock()
        publisher.topic_path.return_value = (
            "projects/voxscribe-ai/topics/video-processing"
        )
        future = Mock()
        future.result.return_value = "published-message-123"
        publisher.publish.return_value = future

        with patch(
            "app.services.pubsub.settings",
            SimpleNamespace(
                gcp_project_id="voxscribe-ai",
                pubsub_topic="video-processing",
            ),
        ):
            message_id = publish_processing_message(
                video_id=42,
                processing_job_id=73,
                gcs_uri="gs://voxscribe-ai-storage/videos/user-1/upload/video.mp4",
                publisher=publisher,
            )

        publisher.topic_path.assert_called_once_with(
            "voxscribe-ai",
            "video-processing",
        )
        publisher.publish.assert_called_once()
        topic_path, payload = publisher.publish.call_args.args
        self.assertEqual(
            topic_path,
            "projects/voxscribe-ai/topics/video-processing",
        )
        self.assertIsInstance(payload, bytes)
        self.assertEqual(
            json.loads(payload.decode("utf-8")),
            {
                "video_id": 42,
                "processing_job_id": 73,
                "gcs_uri": (
                    "gs://voxscribe-ai-storage/"
                    "videos/user-1/upload/video.mp4"
                ),
            },
        )
        future.result.assert_called_once_with(timeout=30)
        self.assertEqual(message_id, "published-message-123")

    def test_processing_message_without_gcs_uri_omits_field(self):
        message = ProcessingMessage(
            video_id=42,
            processing_job_id=73,
        )

        self.assertEqual(
            message.to_dict(),
            {
                "video_id": 42,
                "processing_job_id": 73,
            },
        )

    def test_publish_failure_is_wrapped(self):
        publisher = Mock()
        publisher.topic_path.return_value = (
            "projects/voxscribe-ai/topics/video-processing"
        )
        future = Mock()
        future.result.side_effect = DeadlineExceeded("Pub/Sub unavailable")
        publisher.publish.return_value = future

        with patch(
            "app.services.pubsub.settings",
            SimpleNamespace(
                gcp_project_id="voxscribe-ai",
                pubsub_topic="video-processing",
            ),
        ):
            with self.assertRaises(PubSubPublishError):
                publish_processing_message(
                    video_id=42,
                    processing_job_id=73,
                    publisher=publisher,
                )

    def test_invalid_video_id_is_rejected(self):
        for invalid_video_id in (0, -1, True, "42"):
            with self.subTest(video_id=invalid_video_id):
                with self.assertRaises(PubSubInputError):
                    publish_processing_message(
                        video_id=invalid_video_id,
                        processing_job_id=73,
                    )

    def test_invalid_processing_job_id_is_rejected(self):
        for invalid_job_id in (0, -1, True, "73"):
            with self.subTest(processing_job_id=invalid_job_id):
                with self.assertRaises(PubSubInputError):
                    publish_processing_message(
                        video_id=42,
                        processing_job_id=invalid_job_id,
                    )

    def test_invalid_gcs_uri_is_rejected(self):
        invalid_uris = ("", "   ", "https://example.com/video.mp4", 123)

        for invalid_uri in invalid_uris:
            with self.subTest(gcs_uri=invalid_uri):
                with self.assertRaises(PubSubInputError):
                    publish_processing_message(
                        video_id=42,
                        processing_job_id=73,
                        gcs_uri=invalid_uri,
                    )

    def test_invalid_message_id_is_rejected(self):
        publisher = Mock()
        publisher.topic_path.return_value = (
            "projects/voxscribe-ai/topics/video-processing"
        )
        future = Mock()
        future.result.return_value = ""
        publisher.publish.return_value = future

        with patch(
            "app.services.pubsub.settings",
            SimpleNamespace(
                gcp_project_id="voxscribe-ai",
                pubsub_topic="video-processing",
            ),
        ):
            with self.assertRaises(PubSubPublishError):
                publish_processing_message(
                    video_id=42,
                    processing_job_id=73,
                    publisher=publisher,
                )


if __name__ == "__main__":
    unittest.main()
