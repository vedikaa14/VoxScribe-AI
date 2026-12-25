import base64
import binascii
import json
from dataclasses import dataclass
from typing import Any


class PubSubPushError(ValueError):
    """Base exception for invalid Pub/Sub push messages."""


class MalformedPubSubEnvelopeError(PubSubPushError):
    """Raised when the Pub/Sub push envelope has an invalid shape."""


class InvalidPubSubBase64Error(PubSubPushError):
    """Raised when Pub/Sub message data is not valid Base64."""


class InvalidPubSubJsonError(PubSubPushError):
    """Raised when decoded Pub/Sub message data is not valid JSON."""


class InvalidPubSubMessageError(PubSubPushError):
    """Raised when required Pub/Sub message fields are invalid."""


@dataclass(frozen=True)
class ProcessingMessage:
    """Structured processing data decoded from a Pub/Sub push envelope."""

    video_id: int
    processing_job_id: int
    gcs_uri: str | None = None


def _validate_identifier(value: Any, field_name: str) -> int:
    """Validate and return a positive integer identifier."""
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or value <= 0
    ):
        raise InvalidPubSubMessageError(
            f"{field_name} must be a positive integer"
        )
    return value


def parse_pubsub_push_message(envelope: Any) -> ProcessingMessage:
    """Parse and validate a standard Pub/Sub push HTTP envelope."""
    if not isinstance(envelope, dict):
        raise MalformedPubSubEnvelopeError(
            "Pub/Sub push envelope must be a JSON object"
        )

    message = envelope.get("message")
    if not isinstance(message, dict):
        raise MalformedPubSubEnvelopeError(
            "Pub/Sub push envelope must contain a message object"
        )

    encoded_data = message.get("data")
    if not isinstance(encoded_data, str) or not encoded_data:
        raise MalformedPubSubEnvelopeError(
            "Pub/Sub message must contain non-empty Base64 data"
        )

    try:
        decoded_data = base64.b64decode(
            encoded_data,
            validate=True,
        )
    except (binascii.Error, ValueError) as error:
        raise InvalidPubSubBase64Error(
            "Pub/Sub message data contains invalid Base64"
        ) from error

    try:
        payload = json.loads(decoded_data.decode("utf-8"))
    except UnicodeDecodeError as error:
        raise InvalidPubSubJsonError(
            "Decoded Pub/Sub message data is not valid UTF-8"
        ) from error
    except json.JSONDecodeError as error:
        raise InvalidPubSubJsonError(
            "Decoded Pub/Sub message data is not valid JSON"
        ) from error

    if not isinstance(payload, dict):
        raise InvalidPubSubMessageError(
            "Pub/Sub message JSON must be an object"
        )

    if "video_id" not in payload:
        raise InvalidPubSubMessageError("video_id is required")
    if "processing_job_id" not in payload:
        raise InvalidPubSubMessageError("processing_job_id is required")

    video_id = _validate_identifier(payload["video_id"], "video_id")
    processing_job_id = _validate_identifier(
        payload["processing_job_id"],
        "processing_job_id",
    )

    gcs_uri = payload.get("gcs_uri")
    if gcs_uri is not None:
        if not isinstance(gcs_uri, str) or not gcs_uri.strip():
            raise InvalidPubSubMessageError(
                "gcs_uri must be a non-empty gs:// URI"
            )
        gcs_uri = gcs_uri.strip()
        if not gcs_uri.startswith("gs://"):
            raise InvalidPubSubMessageError(
                "gcs_uri must use the gs:// scheme"
            )

    return ProcessingMessage(
        video_id=video_id,
        processing_job_id=processing_job_id,
        gcs_uri=gcs_uri,
    )
