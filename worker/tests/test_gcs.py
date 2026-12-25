import unittest
from pathlib import Path
from unittest.mock import Mock

from app.gcs import (
    GCSObjectNotFoundError,
    GCSDownloadError,
    InvalidGCSURIError,
    download_video,
    parse_gcs_uri,
)
from google.api_core.exceptions import GoogleAPICallError, NotFound


class GCSWorkerTestCase(unittest.TestCase):
    def test_parse_valid_gcs_uri(self):
        object_name = parse_gcs_uri(
            "gs://voxscribe-ai-storage/videos/user-1/upload/video.mp4",
            "voxscribe-ai-storage",
        )
        self.assertEqual(
            object_name,
            "videos/user-1/upload/video.mp4",
        )

    def test_invalid_gcs_uri(self):
        for gcs_uri in (
            "https://example.com/video.mp4",
            "gs://other-bucket/video.mp4",
            "gs://voxscribe-ai-storage/videos/../video.mp4",
            "gs://voxscribe-ai-storage/",
        ):
            with self.subTest(gcs_uri=gcs_uri):
                with self.assertRaises(InvalidGCSURIError):
                    parse_gcs_uri(gcs_uri, "voxscribe-ai-storage")

    def test_successful_download_and_temporary_cleanup(self):
        client = Mock()
        bucket = Mock()
        blob = Mock()
        client.bucket.return_value = bucket
        bucket.blob.return_value = blob

        def write_file(destination):
            Path(destination).write_bytes(b"video")

        blob.download_to_filename.side_effect = write_file

        downloaded_path = None
        with download_video(
            "gs://voxscribe-ai-storage/videos/user-1/upload/video.mp4",
            "voxscribe-ai-storage",
            client=client,
        ) as video_path:
            downloaded_path = video_path
            self.assertTrue(video_path.is_file())
            self.assertEqual(video_path.read_bytes(), b"video")

        self.assertFalse(downloaded_path.exists())

    def test_missing_object(self):
        client = Mock()
        bucket = Mock()
        blob = Mock()
        blob.download_to_filename.side_effect = NotFound("missing")
        client.bucket.return_value = bucket
        bucket.blob.return_value = blob

        with self.assertRaises(GCSObjectNotFoundError):
            with download_video(
                "gs://voxscribe-ai-storage/videos/user-1/upload/video.mp4",
                "voxscribe-ai-storage",
                client=client,
            ):
                pass

    def test_download_failure(self):
        client = Mock()
        bucket = Mock()
        blob = Mock()
        blob.download_to_filename.side_effect = GoogleAPICallError(
            "download failed"
        )
        client.bucket.return_value = bucket
        bucket.blob.return_value = blob

        with self.assertRaises(GCSDownloadError):
            with download_video(
                "gs://voxscribe-ai-storage/videos/user-1/upload/video.mp4",
                "voxscribe-ai-storage",
                client=client,
            ):
                pass


if __name__ == "__main__":
    unittest.main()
