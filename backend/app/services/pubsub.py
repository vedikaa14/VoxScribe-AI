import json
from dataclasses import asdict, dataclass

from google.api_core.exceptions import GoogleAPICallError
from google.cloud import pubsub_v1

from app.core.config import settings


class PubSubInputError(ValueError):
    """Raised when processing message data is invalid."""


class PubSubPublishError(RuntimeError):
    """Raised when a Pub/Sub message cannot be published."""


@dataclass(frozen=True)
class ProcessingMessage:
    """Identifiers sent to the video-processing Pub/Sub topic."""

    video_id: int
    processing_job_id: int
    gcs_uri: str | None = None

    def to_dict(self) -> dict[str, int | str]:
        """Convert the message to a JSON-ready dictionary."""
        payload = asdict(self)
        if self.gcs_uri is None:
            payload.pop("gcs_uri")
        return payload


def get_pubsub_publisher_client() -> pubsub_v1.PublisherClient:
    """Create a Pub/Sub publisher using Application Default Credentials."""
    return pubsub_v1.PublisherClient()


def get_video_processing_topic_path(
    publisher: pubsub_v1.PublisherClient | None = None,
) -> str:
    """Return the fully qualified video-processing topic path."""
    pubsub_publisher = publisher or get_pubsub_publisher_client()
    return pubsub_publisher.topic_path(
        settings.gcp_project_id,
        settings.pubsub_topic,
    )


def publish_processing_message(
    video_id: int,
    processing_job_id: int,
    gcs_uri: str | None = None,
    publisher: pubsub_v1.PublisherClient | None = None,
) -> str:
    """Publish a video-processing message and return its Pub/Sub message ID."""
    if (
        isinstance(video_id, bool)
        or not isinstance(video_id, int)
        or video_id <= 0
    ):
        raise PubSubInputError("video_id must be a positive integer")

    if (
        isinstance(processing_job_id, bool)
        or not isinstance(processing_job_id, int)
        or processing_job_id <= 0
    ):
        raise PubSubInputError("processing_job_id must be a positive integer")

    if gcs_uri is not None:
        if not isinstance(gcs_uri, str) or not gcs_uri.strip():
            raise PubSubInputError("gcs_uri must be a non-empty string")
        if not gcs_uri.startswith("gs://"):
            raise PubSubInputError("gcs_uri must use the gs:// scheme")

    message = ProcessingMessage(
        video_id=video_id,
        processing_job_id=processing_job_id,
        gcs_uri=gcs_uri,
    )

    try:
        pubsub_publisher = publisher or get_pubsub_publisher_client()
        topic_path = pubsub_publisher.topic_path(
            settings.gcp_project_id,
            settings.pubsub_topic,
        )
        payload = json.dumps(
            message.to_dict(),
            separators=(",", ":"),
        ).encode("utf-8")
        publish_future = pubsub_publisher.publish(topic_path, payload)
        message_id = publish_future.result(timeout=30)
    except GoogleAPICallError as error:
        raise PubSubPublishError(
            "Google Cloud Pub/Sub failed to publish the processing message"
        ) from error
    except TimeoutError as error:
        raise PubSubPublishError(
            "Timed out while publishing the processing message"
        ) from error
    except Exception as error:
        raise PubSubPublishError(
            "Unexpected failure while publishing the processing message"
        ) from error

    if not isinstance(message_id, str) or not message_id:
        raise PubSubPublishError("Pub/Sub returned an invalid message ID")
    return message_id