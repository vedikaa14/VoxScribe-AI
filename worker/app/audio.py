import shutil
import subprocess
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Iterator


class AudioExtractionError(RuntimeError):
    """Raised when FFmpeg cannot extract usable audio."""


class MissingInputVideoError(AudioExtractionError):
    """Raised when the input video file is missing or empty."""


class MissingAudioStreamError(AudioExtractionError):
    """Raised when FFmpeg reports that the input has no audio stream."""


def _find_ffmpeg(ffmpeg_executable: str = "ffmpeg") -> str:
    resolved = shutil.which(ffmpeg_executable)
    if resolved is None:
        if ffmpeg_executable != "ffmpeg":
            raise AudioExtractionError(
                "FFmpeg executable was not found"
            )
        return "ffmpeg"
    return resolved


@contextmanager
def extract_audio(
    video_path: Path,
    ffmpeg_executable: str = "ffmpeg",
) -> Iterator[Path]:
    """Extract mono 16 kHz PCM WAV audio and clean it up afterward."""
    if not video_path.is_file():
        raise MissingInputVideoError(
            "Input video file does not exist"
        )
    if video_path.stat().st_size <= 0:
        raise MissingInputVideoError(
            "Input video file is empty"
        )

    executable = _find_ffmpeg(ffmpeg_executable)

    with TemporaryDirectory(prefix="voxscribe-audio-") as temp_directory:
        audio_path = Path(temp_directory) / "audio.wav"
        command = [
            executable,
            "-hide_banner",
            "-nostdin",
            "-y",
            "-i",
            str(video_path),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-c:a",
            "pcm_s16le",
            str(audio_path),
        ]

        try:
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                check=False,
                shell=False,
            )
        except OSError as error:
            raise AudioExtractionError(
                "Failed to start FFmpeg"
            ) from error

        if result.returncode != 0:
            stderr = (result.stderr or "").strip()
            lower_stderr = stderr.lower()
            if (
                "does not contain any stream" in lower_stderr
                or "stream map" in lower_stderr
                or "no audio" in lower_stderr
            ):
                raise MissingAudioStreamError(
                    "Input video does not contain a usable audio stream"
                )

            useful_stderr = "\n".join(
                line.strip()
                for line in stderr.splitlines()
                if line.strip()
            )[-2000:]
            if useful_stderr:
                raise AudioExtractionError(
                    f"FFmpeg failed with exit code {result.returncode}: "
                    f"{useful_stderr}"
                )
            raise AudioExtractionError(
                f"FFmpeg failed with exit code {result.returncode}"
            )

        if not audio_path.is_file() or audio_path.stat().st_size <= 0:
            lower_stderr = (result.stderr or "").lower()
            if "audio" in lower_stderr and "stream" in lower_stderr:
                raise MissingAudioStreamError(
                    "Input video does not contain a usable audio stream"
                )
            raise AudioExtractionError(
                "FFmpeg completed but produced no usable WAV audio"
            )

        yield audio_path