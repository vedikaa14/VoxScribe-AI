import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.audio import (
    AudioExtractionError,
    MissingAudioStreamError,
    MissingInputVideoError,
    extract_audio,
)


class AudioExtractionTestCase(unittest.TestCase):
    def test_successful_extraction(self):
        with tempfile.TemporaryDirectory() as directory:
            video_path = Path(directory) / "video.mp4"
            video_path.write_bytes(b"video")

            def fake_run(command, **kwargs):
                output_path = Path(command[-1])
                output_path.write_bytes(b"audio")
                return subprocess.CompletedProcess(
                    command,
                    0,
                    stdout="",
                    stderr="",
                )

            with patch(
                "app.audio.subprocess.run",
                side_effect=fake_run,
            ):
                with extract_audio(video_path) as audio_path:
                    self.assertTrue(audio_path.is_file())
                    self.assertEqual(audio_path.read_bytes(), b"audio")

    def test_missing_input_file(self):
        with tempfile.TemporaryDirectory() as directory:
            missing_path = Path(directory) / "missing.mp4"
            with self.assertRaises(MissingInputVideoError):
                with extract_audio(missing_path):
                    pass

    def test_empty_input_file(self):
        with tempfile.TemporaryDirectory() as directory:
            video_path = Path(directory) / "empty.mp4"
            video_path.write_bytes(b"")

            with self.assertRaises(MissingInputVideoError):
                with extract_audio(video_path):
                    pass

    def test_ffmpeg_non_zero_exit(self):
        with tempfile.TemporaryDirectory() as directory:
            video_path = Path(directory) / "video.mp4"
            video_path.write_bytes(b"video")

            with patch(
                "app.audio.subprocess.run",
                return_value=subprocess.CompletedProcess(
                    ["ffmpeg"],
                    1,
                    stdout="",
                    stderr="Invalid data found",
                ),
            ):
                with self.assertRaises(AudioExtractionError):
                    with extract_audio(video_path):
                        pass

    def test_missing_audio_stream(self):
        with tempfile.TemporaryDirectory() as directory:
            video_path = Path(directory) / "video.mp4"
            video_path.write_bytes(b"video")

            with patch(
                "app.audio.subprocess.run",
                return_value=subprocess.CompletedProcess(
                    ["ffmpeg"],
                    1,
                    stdout="",
                    stderr="Stream map '0:a' matches no streams",
                ),
            ):
                with self.assertRaises(MissingAudioStreamError):
                    with extract_audio(video_path):
                        pass

    def test_temporary_audio_cleanup(self):
        with tempfile.TemporaryDirectory() as directory:
            video_path = Path(directory) / "video.mp4"
            video_path.write_bytes(b"video")
            captured_audio_path = None

            def fake_run(command, **kwargs):
                output_path = Path(command[-1])
                output_path.write_bytes(b"audio")
                return subprocess.CompletedProcess(
                    command,
                    0,
                    stdout="",
                    stderr="",
                )

            with patch(
                "app.audio.subprocess.run",
                side_effect=fake_run,
            ):
                with extract_audio(video_path) as audio_path:
                    captured_audio_path = audio_path
                    self.assertTrue(audio_path.is_file())

            self.assertFalse(captured_audio_path.exists())


if __name__ == "__main__":
    unittest.main()
