import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any


SUPPORTED_WHISPER_MODELS = {
    "tiny",
    "tiny.en",
    "base",
    "base.en",
    "small",
    "small.en",
    "medium",
    "medium.en",
    "large",
    "large-v1",
    "large-v2",
    "large-v3",
    "turbo",
}


class WhisperError(RuntimeError):
    """Base exception for Whisper transcription failures."""


class MissingAudioFileError(WhisperError):
    """Raised when the extracted audio file is missing or empty."""


class InvalidAudioFileError(WhisperError):
    """Raised when the audio file is not a usable WAV file."""


class WhisperModelLoadError(WhisperError):
    """Raised when an OpenAI Whisper model cannot be loaded."""


class WhisperTranscriptionError(WhisperError):
    """Raised when Whisper fails to transcribe audio."""


class EmptyTranscriptionError(WhisperError):
    """Raised when Whisper returns no transcript text."""


@dataclass(frozen=True)
class TranscriptionResult:
    text: str
    language: str


_model_cache: dict[str, Any] = {}
_model_cache_lock = threading.Lock()


def reset_whisper_model_cache() -> None:
    """Clear the process-local Whisper model cache."""
    with _model_cache_lock:
        _model_cache.clear()


def load_whisper_model(model_name: str = "base") -> Any:
    """Load one Whisper model once per process and reuse it."""
    normalized_name = model_name.strip().lower()
    if normalized_name not in SUPPORTED_WHISPER_MODELS:
        raise WhisperModelLoadError(
            "WHISPER_MODEL is not supported"
        )

    with _model_cache_lock:
        cached_model = _model_cache.get(normalized_name)
        if cached_model is not None:
            return cached_model

        try:
            import whisper
        except ImportError as error:
            raise WhisperModelLoadError(
                "OpenAI Whisper is not installed"
            ) from error

        try:
            model = whisper.load_model(normalized_name)
        except Exception as error:
            raise WhisperModelLoadError(
                "Failed to load the Whisper model"
            ) from error

        if model is None:
            raise WhisperModelLoadError(
                "Whisper returned no loaded model"
            )

        _model_cache[normalized_name] = model
        return model


def transcribe_audio(
    audio_path: Path,
    model_name: str = "base",
    model: Any | None = None,
) -> TranscriptionResult:
    """Transcribe a WAV audio file and return text and detected language."""
    if not audio_path.is_file():
        raise MissingAudioFileError(
            "Extracted audio file does not exist"
        )
    if audio_path.stat().st_size <= 0:
        raise InvalidAudioFileError(
            "Extracted audio file is empty"
        )

    if model is None:
        loaded_model = load_whisper_model(model_name)
    else:
        loaded_model = model

    try:
        result = loaded_model.transcribe(str(audio_path))
    except Exception as error:
        raise WhisperTranscriptionError(
            "Whisper failed to transcribe the audio"
        ) from error

    if not isinstance(result, dict):
        raise WhisperTranscriptionError(
            "Whisper returned an invalid transcription result"
        )

    text = result.get("text")
    if not isinstance(text, str) or not text.strip():
        raise EmptyTranscriptionError(
            "Whisper returned an empty transcription"
        )

    language = result.get("language")
    if not isinstance(language, str) or not language.strip():
        language = "unknown"

    return TranscriptionResult(
        text=text.strip(),
        language=language.strip().lower(),
    )