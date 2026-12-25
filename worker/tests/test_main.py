from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import MagicMock, patch

from app.main import run_worker


class TestRunWorker(TestCase):

    def setUp(self):
        self.settings = SimpleNamespace(
            database_url="postgresql://test",
            processing_job_id=128,
            video_id=136,
            gcs_bucket="test-bucket",
            whisper_model="base",
        )

        self.claimed = SimpleNamespace(
            job=SimpleNamespace(id=128),
            video=SimpleNamespace(
                id=136,
                gcs_uri="gs://test-bucket/sample.mp4",
            ),
        )

        self.session_factory = MagicMock()
        self.session = MagicMock()
        self.session_factory.return_value = self.session

        self.patches = [
            patch("app.main.load_worker_settings", return_value=self.settings),
            patch(
                "app.main.create_worker_session_factory",
                return_value=self.session_factory,
            ),
            patch("app.main.claim_processing_job", return_value=self.claimed),
            patch("app.main.complete_processing_job", return_value=True),
            patch("app.main.fail_processing_job"),
            patch("app.main.download_video"),
            patch("app.main.extract_audio"),
            patch(
                "app.main.transcribe_audio",
                return_value=SimpleNamespace(
                    text="Test transcript",
                    language="en",
                ),
            ),
        ]

        self.mocks = [p.start() for p in self.patches]

        (
            self.load_settings,
            self.create_session_factory,
            self.claim_job,
            self.complete_job,
            self.fail_job,
            self.download,
            self.extract,
            self.transcribe,
        ) = self.mocks

        self.download.return_value.__enter__.return_value = "video.mp4"
        self.extract.return_value.__enter__.return_value = "audio.wav"

    def tearDown(self):
        for p in self.patches:
            p.stop()

    def test_successful_processing(self):
        run_worker()

        self.claim_job.assert_called_once()
        self.transcribe.assert_called_once()
        self.complete_job.assert_called_once()
        self.fail_job.assert_not_called()

    def test_download_failure_marks_job_failed(self):
        self.download.side_effect = RuntimeError("GCS unavailable")

        with self.assertRaisesRegex(RuntimeError, "GCS unavailable"):
            run_worker()

        self.fail_job.assert_called_once()

    def test_transcription_failure_marks_job_failed(self):
        self.transcribe.side_effect = RuntimeError("Whisper failed")

        with self.assertRaisesRegex(RuntimeError, "Whisper failed"):
            run_worker()

        self.fail_job.assert_called_once()

    def test_completion_failure_attempts_failure_persistence(self):
        self.complete_job.side_effect = RuntimeError("Database completion failed")

        with self.assertRaisesRegex(RuntimeError, "Database completion failed"):
            run_worker()

        self.fail_job.assert_called_once()

    def test_failure_persistence_error_does_not_hide_original_error(self):
        self.download.side_effect = RuntimeError("Original processing error")
        self.fail_job.side_effect = RuntimeError("Failure update error")

        with self.assertRaisesRegex(RuntimeError, "Original processing error"):
            run_worker()

        self.fail_job.assert_called_once()


if __name__ == "__main__":
    import unittest
    unittest.main()
