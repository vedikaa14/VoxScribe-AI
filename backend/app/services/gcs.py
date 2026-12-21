import re
import uuid
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Any
from urllib.parse import urlparse

from google.api_core.exceptions import GoogleAPICallError, NotFound
from google.cloud import storage

from app.core.config import settings


class GCSInputError(ValueError):
    """Raised when upload input is invalid or unsafe."""


class GCSObjectNotFoundError(FileNotFoundError):
    """Raised when an uploaded GCS object cannot be found."""


class GCSServiceError(RuntimeError):
    """Raised when Google Cloud Storage rejects an operation."""


UUID_PATTERN = (
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-"
    r"[0-9a-f]{4}-[0-9a-f]{12}"
)
MIME_TYPE_PATTERN = (
    r"[!#$%&'*+\-.^_`|~0-9A-Za-z]+/"
    r"[!#$%&'*+\-.^_`|~0-9A-Za-z]+"
)


def _is_valid_mime_type(content_type: str) -> bool:
    """Return whether a MIME type has complete type/subtype syntax."""
    return bool(
        isinstance(content_type, str)
        and re.fullmatch(MIME_TYPE_PATTERN, content_type)
    )


def _validate_upload_origin(upload_origin: str) -> str:
    """Return a normalized origin or raise GCSInputError."""
    if not isinstance(upload_origin, str) or not upload_origin.strip():
        raise GCSInputError("upload_origin must not be empty")

    origin = upload_origin.strip()
    if origin.endswith(":"):
        raise GCSInputError("upload_origin has an empty port")

    try:
        parsed = urlparse(origin)
        hostname = parsed.hostname
        port = parsed.port
    except ValueError as error:
        raise GCSInputError("upload_origin is invalid") from error

    if parsed.scheme not in {"http", "https"}:
        raise GCSInputError("upload_origin must use HTTP or HTTPS")
    if not parsed.netloc or hostname is None:
        raise GCSInputError("upload_origin must include a host")
    if any(character.isspace() for character in hostname):
        raise GCSInputError("upload_origin hostname contains whitespace")
    if not re.fullmatch(
        r"[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?",
        hostname,
    ):
        raise GCSInputError("upload_origin hostname contains invalid characters")
    if parsed.username or parsed.password:
        raise GCSInputError("upload_origin must not include credentials")
    if parsed.path:
        raise GCSInputError("upload_origin must not include a path")
    if parsed.query or parsed.fragment:
        raise GCSInputError(
            "upload_origin must not include a query or fragment"
        )

    if parsed.scheme == "http":
        if hostname not in {"localhost", "127.0.0.1"}:
            raise GCSInputError(
                "HTTP upload_origin is only allowed for localhost"
            )

    if port is not None and not (1 <= port <= 65535):
        raise GCSInputError("upload_origin has an invalid port")

    normalized = f"{parsed.scheme}://{hostname}"
    if port is not None:
        normalized += f":{port}"
    return normalized


def _validate_uploaded_object_name(object_name: str) -> str:
    """Validate videos/{user_id}/{upload_uuid}/{filename}."""
    if not object_name or not object_name.strip():
        raise GCSInputError("object_name must not be empty")

    normalized = object_name.strip()
    if "\\" in normalized:
        raise GCSInputError("object_name must not contain backslashes")

    parts = normalized.split("/")
    if len(parts) != 4:
        raise GCSInputError(
            "object_name must follow videos/{user_id}/{upload_uuid}/{filename}"
        )
    if any(part == "" for part in parts):
        raise GCSInputError("object_name must not contain empty path segments")
    if parts[0] != "videos":
        raise GCSInputError("object_name must begin with videos/")
    if "." in parts[1:] or ".." in parts[1:]:
        raise GCSInputError("object_name must not contain traversal segments")

    if not re.fullmatch(UUID_PATTERN, parts[2]):
        raise GCSInputError("object_name must contain a valid upload UUID")

    try:
        uuid.UUID(parts[2])
    except (AttributeError, TypeError, ValueError) as error:
        raise GCSInputError("object_name must contain a valid upload UUID") from error

    if not re.fullmatch(r"[A-Za-z0-9_-]+", parts[1]):
        raise GCSInputError("object_name contains an invalid user ID")
    if not re.fullmatch(r"[A-Za-z0-9._-]+", parts[3]):
        raise GCSInputError("object_name contains an invalid filename")
    if parts[3].strip("._") == "":
        raise GCSInputError("object_name filename must not be empty")

    return normalized


@dataclass(frozen=True)
class ResumableUpload:
    object_name: str
    gcs_uri: str
    session_uri: str


@dataclass(frozen=True)
class UploadedObjectMetadata:
    object_name: str
    gcs_uri: str
    size_bytes: int
    content_type: str


def get_storage_client() -> storage.Client:
    """Create a Google Cloud Storage client using Application Default Credentials."""
    return storage.Client()


def get_video_bucket(
    client: storage.Client | None = None,
) -> Any:
    """Return the configured GCS bucket."""
    storage_client = client or get_storage_client()
    return storage_client.bucket(settings.gcs_bucket)


def generate_object_name(
    user_id: str | int,
    upload_id: str | uuid.UUID,
    filename: str,
) -> str:
    """Generate a safe video object path under the uploads directory."""
    try:
        normalized_upload_id = str(uuid.UUID(str(upload_id)))
    except (AttributeError, TypeError, ValueError) as error:
        raise GCSInputError("upload_id must be a valid UUID") from error

    safe_user_id = re.sub(
        r"[^A-Za-z0-9_-]",
        "_",
        str(user_id).strip(),
    )
    if not safe_user_id:
        raise GCSInputError("user_id must not be empty")

    basename = PurePosixPath(filename.replace("\\", "/")).name
    basename = re.sub(r"[^A-Za-z0-9._-]", "_", basename).strip("._")
    if not basename:
        raise GCSInputError("filename must contain a usable name")

    return (
        f"videos/{safe_user_id}/{normalized_upload_id}/{basename}"
    )


def create_resumable_upload_session(
    user_id: str | int,
    upload_id: str | uuid.UUID,
    filename: str,
    declared_content_type: str,
    declared_size_bytes: int,
    upload_origin: str,
) -> ResumableUpload:
    """Create a resumable browser upload session and return its upload details."""
    if not _is_valid_mime_type(declared_content_type):
        raise GCSInputError("declared_content_type is not a valid MIME type")

    if declared_content_type not in settings.allowed_video_mime_types:
        raise GCSInputError(
            "declared_content_type is not an allowed video MIME type"
        )

    if (
        isinstance(declared_size_bytes, bool)
        or not isinstance(declared_size_bytes, int)
        or declared_size_bytes <= 0
    ):
        raise GCSInputError("declared_size_bytes must be a positive integer")

    max_size_bytes = settings.max_video_upload_size_mb * 1024 * 1024
    if declared_size_bytes > max_size_bytes:
        raise GCSInputError(
            "declared_size_bytes exceeds the configured maximum"
        )

    normalized_origin = _validate_upload_origin(upload_origin)

    object_name = generate_object_name(user_id, upload_id, filename)

    try:
        bucket = get_video_bucket()
        blob = bucket.blob(object_name)
        session_uri = blob.create_resumable_upload_session(
            content_type=declared_content_type,
            size=declared_size_bytes,
            origin=normalized_origin,
        )
    except GoogleAPICallError as error:
        raise GCSServiceError(
            "Google Cloud Storage failed to create the upload session"
        ) from error
    except Exception as error:
        raise GCSServiceError(
            "Unexpected failure while creating the GCS upload session"
        ) from error

    if not session_uri:
        raise GCSServiceError(
            "Google Cloud Storage did not return a resumable upload session URI"
        )

    gcs_uri = f"gs://{settings.gcs_bucket}/{object_name}"
    return ResumableUpload(
        object_name=object_name,
        gcs_uri=gcs_uri,
        session_uri=session_uri,
    )


def verify_uploaded_object(
    object_name: str,
    expected_content_type: str | None = None,
    expected_size_bytes: int | None = None,
) -> UploadedObjectMetadata:
    """Reload and validate metadata for an uploaded GCS object."""
    normalized_object_name = _validate_uploaded_object_name(object_name)

    if (
        expected_size_bytes is not None
        and (
            isinstance(expected_size_bytes, bool)
            or not isinstance(expected_size_bytes, int)
            or expected_size_bytes <= 0
        )
    ):
        raise GCSInputError(
            "expected_size_bytes must be a positive integer"
        )

    try:
        bucket = get_video_bucket()
        blob = bucket.blob(normalized_object_name)
        blob.reload()
    except NotFound as error:
        raise GCSObjectNotFoundError(
            f"GCS object does not exist: {normalized_object_name}"
        ) from error
    except GoogleAPICallError as error:
        raise GCSServiceError(
            "Google Cloud Storage failed to reload object metadata"
        ) from error
    except Exception as error:
        raise GCSServiceError(
            "Unexpected failure while reading GCS object metadata"
        ) from error

    size_bytes = blob.size
    content_type = blob.content_type

    if (
        isinstance(size_bytes, bool)
        or not isinstance(size_bytes, int)
        or size_bytes <= 0
    ):
        raise GCSInputError("uploaded object size is missing or invalid")

    max_size_bytes = settings.max_video_upload_size_mb * 1024 * 1024
    if size_bytes > max_size_bytes:
        raise GCSInputError(
            "uploaded object exceeds the configured maximum size"
        )

    if expected_size_bytes is not None and size_bytes != expected_size_bytes:
        raise GCSInputError(
            "uploaded object size does not match the declared size"
        )

    if not isinstance(content_type, str) or not content_type.strip():
        raise GCSInputError("uploaded object content type is missing")

    content_type = content_type.strip()
    if not _is_valid_mime_type(content_type):
        raise GCSInputError("uploaded object content type is invalid")

    if content_type not in settings.allowed_video_mime_types:
        raise GCSInputError(
            "uploaded object content type is not an allowed video MIME type"
        )

    if (
        expected_content_type is not None
        and content_type != expected_content_type
    ):
        raise GCSInputError(
            "uploaded content type does not match the declared content type"
        )

    gcs_uri = f"gs://{settings.gcs_bucket}/{normalized_object_name}"
    return UploadedObjectMetadata(
        object_name=normalized_object_name,
        gcs_uri=gcs_uri,
        size_bytes=size_bytes,
        content_type=content_type,
    )