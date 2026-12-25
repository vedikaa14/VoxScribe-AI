import re
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Iterator
from urllib.parse import urlsplit

from google.api_core.exceptions import GoogleAPICallError, NotFound
from google.cloud import storage


class GCSWorkerError(RuntimeError):
    """Base exception for worker GCS operations."""


class InvalidGCSURIError(GCSWorkerError):
    """Raised when a video GCS URI is invalid or unsafe."""


class GCSObjectNotFoundError(GCSWorkerError):
    """Raised when a video object does not exist in GCS."""


class GCSDownloadError(GCSWorkerError):
    """Raised when GCS video download fails."""


def get_storage_client() -> storage.Client:
    """Create a Google Cloud Storage client using Application Default Credentials."""
    return storage.Client()


def parse_gcs_uri(gcs_uri: str, bucket_name: str) -> str:
    """Validate a gs:// URI and return its object name."""
    if not isinstance(gcs_uri, str) or not gcs_uri.strip():
        raise InvalidGCSURIError("Video GCS URI is missing")
    if "\\" in gcs_uri:
        raise InvalidGCSURIError("Video GCS URI contains an unsafe separator")

    parsed = urlsplit(gcs_uri.strip())
    if parsed.scheme != "gs" or not parsed.netloc:
        raise InvalidGCSURIError("Video GCS URI must use gs://<bucket>/<object>")
    if parsed.netloc != bucket_name:
        raise InvalidGCSURIError("Video GCS URI belongs to a different bucket")
    if parsed.query or parsed.fragment:
        raise InvalidGCSURIError("Video GCS URI must not contain query or fragment data")

    object_name = parsed.path.lstrip("/")
    if not object_name:
        raise InvalidGCSURIError("Video GCS URI has no object name")
    if any(segment in {"", ".", ".."} for segment in object_name.split("/")):
        raise InvalidGCSURIError("Video GCS URI contains an unsafe object path")
    if not re.search(r"[^/]", object_name):
        raise InvalidGCSURIError("Video GCS URI has no usable object name")

    return object_name


@contextmanager
def download_video(
    gcs_uri: str,
    bucket_name: str,
    client: storage.Client | None = None,
) -> Iterator[Path]:
    """Download a video to a temporary directory and always clean it up."""
    object_name = parse_gcs_uri(gcs_uri, bucket_name)
    basename = object_name.rsplit("/", 1)[-1]
    safe_basename = re.sub(r"[^A-Za-z0-9._-]", "_", basename).strip("._")
    if not safe_basename:
        raise InvalidGCSURIError("Video GCS URI has no usable filename")

    storage_client = client or get_storage_client()

    with TemporaryDirectory(prefix="voxscribe-worker-") as temp_directory:
        destination = Path(temp_directory) / safe_basename
        try:
            bucket = storage_client.bucket(bucket_name)
            blob = bucket.blob(object_name)
            blob.download_to_filename(str(destination))
        except NotFound as error:
            raise GCSObjectNotFoundError(
                "Video object was not found in GCS"
            ) from error
        except GoogleAPICallError as error:
            raise GCSDownloadError(
                "GCS failed to download the video"
            ) from error
        except Exception as error:
            raise GCSDownloadError(
                "Unexpected failure while downloading the video"
            ) from error

        if not destination.is_file() or destination.stat().st_size <= 0:
            raise GCSDownloadError(
                "Downloaded video file is missing or empty"
            )

        yield destination