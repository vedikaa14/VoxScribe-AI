import unittest
import uuid
from types import SimpleNamespace
from unittest.mock import Mock, patch

from google.api_core.exceptions import GoogleAPICallError, NotFound

from app.services.gcs import (
    GCSInputError,
    GCSObjectNotFoundError,
    GCSServiceError,
    create_resumable_upload_session,
    generate_object_name,
    get_storage_client,
    get_video_bucket,
    verify_uploaded_object,
)


class GCSServicesTestCase(unittest.TestCase):
    @patch("app.services.gcs.storage.Client")
    def test_get_storage_client_uses_application_default_credentials(
        self,
        mock_client_class,
    ):
        mock_client = Mock()
        mock_client_class.return_value = mock_client

        result = get_storage_client()

        mock_client_class.assert_called_once_with()
        self.assertIs(result, mock_client)

    @patch("app.services.gcs.get_storage_client")
    def test_get_video_bucket_uses_configured_bucket(self, mock_get_client):
        mock_client = Mock()
        mock_bucket = Mock()
        mock_client.bucket.return_value = mock_bucket
        mock_get_client.return_value = mock_client

        with patch(
            "app.services.gcs.settings",
            SimpleNamespace(gcs_bucket="voxscribe-ai-storage"),
        ):
            result = get_video_bucket()

        mock_client.bucket.assert_called_once_with("voxscribe-ai-storage")
        self.assertIs(result, mock_bucket)

    def test_generate_object_name_is_safe_and_unique(self):
        upload_id = uuid.UUID("11111111-1111-4111-8111-111111111111")

        object_name = generate_object_name(
            "user/one",
            upload_id,
            "../../unsafe video.mp4",
        )

        self.assertEqual(
            object_name,
            "videos/user_one/11111111-1111-4111-8111-111111111111/"
            "unsafe_video.mp4",
        )

    def test_generate_object_name_rejects_invalid_uuid(self):
        with self.assertRaisesRegex(
            GCSInputError,
            "valid UUID",
        ):
            generate_object_name("user-1", "not-a-uuid", "video.mp4")

    @patch("app.services.gcs.get_video_bucket")
    def test_create_resumable_upload_session(self, mock_get_bucket):
        upload_id = uuid.UUID("22222222-2222-4222-8222-222222222222")
        mock_bucket = Mock()
        mock_blob = Mock()
        mock_blob.create_resumable_upload_session.return_value = (
            "https://upload-session.example.test/session"
        )
        mock_bucket.blob.return_value = mock_blob
        mock_get_bucket.return_value = mock_bucket

        result = create_resumable_upload_session(
            user_id="user-1",
            upload_id=upload_id,
            filename="video.mp4",
            declared_content_type="video/mp4",
            declared_size_bytes=1024,
            upload_origin="http://localhost:3000",
        )

        self.assertTrue(result.object_name.startswith("videos/user-1/"))
        self.assertEqual(
            result.gcs_uri,
            f"gs://voxscribe-ai-storage/{result.object_name}",
        )
        self.assertEqual(
            result.session_uri,
            "https://upload-session.example.test/session",
        )
        mock_blob.create_resumable_upload_session.assert_called_once_with(
            content_type="video/mp4",
            size=1024,
            origin="http://localhost:3000",
        )

    @patch("app.services.gcs.get_video_bucket")
    def test_create_resumable_upload_rejects_disallowed_mime(
        self,
        mock_get_bucket,
    ):
        with self.assertRaisesRegex(GCSInputError, "MIME type"):
            create_resumable_upload_session(
                user_id="user-1",
                upload_id=uuid.uuid4(),
                filename="video.txt",
                declared_content_type="text/plain",
                declared_size_bytes=1024,
                upload_origin="http://localhost:3000",
            )

        mock_get_bucket.assert_not_called()

    @patch("app.services.gcs.get_video_bucket")
    def test_create_resumable_upload_rejects_oversized_file(
        self,
        mock_get_bucket,
    ):
        with patch(
            "app.services.gcs.settings",
            SimpleNamespace(
                gcs_bucket="voxscribe-ai-storage",
                max_video_upload_size_mb=1,
                allowed_video_mime_types=("video/mp4",),
            ),
        ):
            with self.assertRaisesRegex(
                GCSInputError,
                "exceeds",
            ):
                create_resumable_upload_session(
                    user_id="user-1",
                    upload_id=uuid.uuid4(),
                    filename="video.mp4",
                    declared_content_type="video/mp4",
                    declared_size_bytes=1024 * 1024 + 1,
                    upload_origin="http://localhost:3000",
                )

        mock_get_bucket.assert_not_called()

    @patch("app.services.gcs.get_video_bucket")
    def test_create_resumable_upload_accepts_https_and_localhost(
        self,
        mock_get_bucket,
    ):
        mock_bucket = Mock()
        mock_blob = Mock()
        mock_blob.create_resumable_upload_session.return_value = "session"
        mock_bucket.blob.return_value = mock_blob
        mock_get_bucket.return_value = mock_bucket

        for origin in (
            "https://voxscribe.example.com",
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ):
            with self.subTest(origin=origin):
                create_resumable_upload_session(
                    user_id="user-1",
                    upload_id=uuid.uuid4(),
                    filename="video.mp4",
                    declared_content_type="video/mp4",
                    declared_size_bytes=1024,
                    upload_origin=origin,
                )

    @patch("app.services.gcs.get_video_bucket")
    def test_create_resumable_upload_rejects_invalid_origins(
        self,
        mock_get_bucket,
    ):
        invalid_origins = (
            "ftp://example.com",
            "http://example.com",
            "https://example.com/",
            "https://example.com/video",
            "https://example.com?next=1",
            "https://example.com#fragment",
            "https://user:password@example.com",
            "not-a-url",
        )

        for origin in invalid_origins:
            with self.subTest(origin=origin):
                with self.assertRaises(GCSInputError):
                    create_resumable_upload_session(
                        user_id="user-1",
                        upload_id=uuid.uuid4(),
                        filename="video.mp4",
                        declared_content_type="video/mp4",
                        declared_size_bytes=1024,
                        upload_origin=origin,
                    )

        mock_get_bucket.assert_not_called()

    @patch("app.services.gcs.get_video_bucket")
    def test_create_resumable_upload_wraps_gcs_api_failure(
        self,
        mock_get_bucket,
    ):
        mock_bucket = Mock()
        mock_blob = Mock()
        mock_blob.create_resumable_upload_session.side_effect = (
            GoogleAPICallError("GCS unavailable")
        )
        mock_bucket.blob.return_value = mock_blob
        mock_get_bucket.return_value = mock_bucket

        with self.assertRaises(GCSServiceError):
            create_resumable_upload_session(
                user_id="user-1",
                upload_id=uuid.uuid4(),
                filename="video.mp4",
                declared_content_type="video/mp4",
                declared_size_bytes=1024,
                upload_origin="https://example.com",
            )

    @patch("app.services.gcs.get_video_bucket")
    def test_verify_uploaded_object_returns_metadata(self, mock_get_bucket):
        mock_bucket = Mock()
        mock_blob = Mock()
        mock_blob.size = 2048
        mock_blob.content_type = "video/mp4"
        mock_bucket.blob.return_value = mock_blob
        mock_get_bucket.return_value = mock_bucket

        result = verify_uploaded_object(
            "videos/user-1/11111111-1111-4111-8111-111111111111/video.mp4",
            expected_content_type="video/mp4",
            expected_size_bytes=2048,
        )

        mock_blob.reload.assert_called_once_with()
        self.assertEqual(result.size_bytes, 2048)
        self.assertEqual(result.content_type, "video/mp4")
        self.assertEqual(
            result.gcs_uri,
            "gs://voxscribe-ai-storage/"
            "videos/user-1/11111111-1111-4111-8111-111111111111/video.mp4",
        )

    @patch("app.services.gcs.get_video_bucket")
    def test_verify_uploaded_object_missing(self, mock_get_bucket):
        mock_bucket = Mock()
        mock_blob = Mock()
        mock_blob.reload.side_effect = NotFound("missing")
        mock_bucket.blob.return_value = mock_blob
        mock_get_bucket.return_value = mock_bucket

        with self.assertRaises(GCSObjectNotFoundError):
            verify_uploaded_object(
                "videos/user-1/11111111-1111-4111-8111-111111111111/"
                "video.mp4"
            )

    @patch("app.services.gcs.get_video_bucket")
    def test_verify_uploaded_object_rejects_invalid_paths(
        self,
        mock_get_bucket,
    ):
        invalid_paths = (
            "other/user-1/11111111-1111-4111-8111-111111111111/video.mp4",
            "videos//11111111-1111-4111-8111-111111111111/video.mp4",
            "videos/user-1/not-a-uuid/video.mp4",
            "videos/user-1/11111111-1111-4111-8111-111111111111/../video.mp4",
            "videos\\user-1\\11111111-1111-4111-8111-111111111111\\video.mp4",
            "videos/user-1/11111111-1111-4111-8111-111111111111/video.mp4/extra",
        )

        for object_name in invalid_paths:
            with self.subTest(object_name=object_name):
                with self.assertRaises(GCSInputError):
                    verify_uploaded_object(object_name)

        mock_get_bucket.assert_not_called()

    @patch("app.services.gcs.get_video_bucket")
    def test_verify_uploaded_object_rejects_actual_size_mismatch(
        self,
        mock_get_bucket,
    ):
        mock_bucket = Mock()
        mock_blob = Mock()
        mock_blob.size = 2048
        mock_blob.content_type = "video/mp4"
        mock_bucket.blob.return_value = mock_blob
        mock_get_bucket.return_value = mock_bucket

        with self.assertRaisesRegex(GCSInputError, "does not match"):
            verify_uploaded_object(
                "videos/user-1/11111111-1111-4111-8111-111111111111/"
                "video.mp4",
                expected_size_bytes=1024,
            )

    @patch("app.services.gcs.get_video_bucket")
    def test_verify_uploaded_object_rejects_missing_content_type(
        self,
        mock_get_bucket,
    ):
        mock_bucket = Mock()
        mock_blob = Mock()
        mock_blob.size = 2048
        mock_blob.content_type = None
        mock_bucket.blob.return_value = mock_blob
        mock_get_bucket.return_value = mock_bucket

        with self.assertRaisesRegex(GCSInputError, "missing"):
            verify_uploaded_object(
                "videos/user-1/11111111-1111-4111-8111-111111111111/"
                "video.mp4"
            )

    @patch("app.services.gcs.get_video_bucket")
    def test_verify_uploaded_object_rejects_disallowed_content_type(
        self,
        mock_get_bucket,
    ):
        mock_bucket = Mock()
        mock_blob = Mock()
        mock_blob.size = 2048
        mock_blob.content_type = "text/plain"
        mock_bucket.blob.return_value = mock_blob
        mock_get_bucket.return_value = mock_bucket

        with self.assertRaisesRegex(GCSInputError, "not an allowed"):
            verify_uploaded_object(
                "videos/user-1/11111111-1111-4111-8111-111111111111/"
                "video.mp4"
            )

    @patch("app.services.gcs.get_video_bucket")
    def test_verify_uploaded_object_rejects_invalid_content_type(
        self,
        mock_get_bucket,
    ):
        mock_bucket = Mock()
        mock_blob = Mock()
        mock_blob.size = 2048
        mock_blob.content_type = "not a MIME type"
        mock_bucket.blob.return_value = mock_blob
        mock_get_bucket.return_value = mock_bucket

        with self.assertRaisesRegex(GCSInputError, "invalid"):
            verify_uploaded_object(
                "videos/user-1/11111111-1111-4111-8111-111111111111/"
                "video.mp4"
            )

    @patch("app.services.gcs.get_video_bucket")
    def test_verify_uploaded_object_rejects_oversized_file(
        self,
        mock_get_bucket,
    ):
        mock_bucket = Mock()
        mock_blob = Mock()
        mock_blob.size = 1024 * 1024 + 1
        mock_blob.content_type = "video/mp4"
        mock_bucket.blob.return_value = mock_blob
        mock_get_bucket.return_value = mock_bucket

        with patch(
            "app.services.gcs.settings",
            SimpleNamespace(
                gcs_bucket="voxscribe-ai-storage",
                max_video_upload_size_mb=1,
                allowed_video_mime_types=("video/mp4",),
            ),
        ):
            with self.assertRaisesRegex(GCSInputError, "exceeds"):
                verify_uploaded_object(
                    "videos/user-1/"
                    "11111111-1111-4111-8111-111111111111/"
                    "video.mp4"
                )

    @patch("app.services.gcs.get_video_bucket")
    def test_verify_uploaded_object_wraps_gcs_failure(
        self,
        mock_get_bucket,
    ):
        mock_bucket = Mock()
        mock_blob = Mock()
        mock_blob.reload.side_effect = RuntimeError("network failure")
        mock_bucket.blob.return_value = mock_blob
        mock_get_bucket.return_value = mock_bucket

        with self.assertRaises(GCSServiceError):
            verify_uploaded_object(
                "videos/user-1/"
                "11111111-1111-4111-8111-111111111111/"
                "video.mp4"
            )


if __name__ == "__main__":
    unittest.main()
