import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from app.transcription import (
    EmptyTranscriptionError,
    MissingAudioFileError,
    WhisperModelLoadError,
    WhisperTranscriptionError,
    load_whisper_model,
    reset_whisper_model_cache,
    transcribe_audio,
)


class WhisperTestCase(unittest.TestCase):
    def setUp(self):
        reset_whisper_model_cache()

    def tearDown(self):
        reset_whisper_model_cache()

    def test_model_is_loaded_once_and_reused(self):
        mock_model = Mock()
        mock_whisper = SimpleNamespace(
            load_model=Mock(return_value=mock_model)
        )

        with patch.dict(
            sys.modules,
            {"whisper": mock_whisper},
        ):
            first = load_whisper_model("base")
            second = load_whisper_model("base")

        self.assertIs(first, mock_model)
        self.assertIs(second, mock_model)
        mock_whisper.load_model.assert_called_once_with("base")

    def test_successful_transcription_and_language(self):
        model = Mock()
        model.transcribe.return_value = {
            "text": "  Hello from VoxScribe.  ",
            "language": "en",
        }

        with tempfile.TemporaryDirectory() as directory:
            audio_path = Path(directory) / "audio.wav"
            audio_path.write_bytes(b"audio")

            result = transcribe_audio(audio_path, model=model)

        self.assertEqual(result.text, "Hello from VoxScribe.")
        self.assertEqual(result.language, "en")
        model.transcribe.assert_called_once()

    def test_empty_transcription(self):
        model = Mock()
        model.transcribe.return_value = {
            "text": "   ",
            "language": "en",
        }

        with tempfile.TemporaryDirectory() as directory:
            audio_path = Path(directory) / "audio.wav"
            audio_path.write_bytes(b"audio")

            with self.assertRaises(EmptyTranscriptionError):
                transcribe_audio(audio_path, model=model)

    def test_missing_audio_file(self):
        with tempfile.TemporaryDirectory() as directory:
            missing_path = Path(directory) / "missing.wav"
            with self.assertRaises(MissingAudioFileError):
                transcribe_audio(missing_path)

    def test_model_loading_failure(self):
        mock_whisper = SimpleNamespace(
            load_model=Mock(side_effect=RuntimeError("load failed"))
        )

        with patch.dict(
            sys.modules,
            {"whisper": mock_whisper},
        ):
            with self.assertRaises(WhisperModelLoadError):
                load_whisper_model("base")

    def test_transcription_failure(self):
        model = Mock()
        model.transcribe.side_effect = RuntimeError("transcribe failed")

        with tempfile.TemporaryDirectory() as directory:
            audio_path = Path(directory) / "audio.wav"
            audio_path.write_bytes(b"audio")

            with self.assertRaises(WhisperTranscriptionError):
                transcribe_audio(audio_path, model=model)

    def test_language_defaults_to_unknown(self):
        model = Mock()
        model.transcribe.return_value = {
            "text": "Transcript text",
        }

        with tempfile.TemporaryDirectory() as directory:
            audio_path = Path(directory) / "audio.wav"
            audio_path.write_bytes(b"audio")

            result = transcribe_audio(audio_path, model=model)

        self.assertEqual(result.language, "unknown")


if __name__ == "__main__":
    unittest.main()
