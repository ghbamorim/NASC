import asyncio
import io
import subprocess
import wave

from app.clients.gemini_tts import gemini_tts_client
from app.core.settings import settings


class AudioSynthesisService:
    async def synthesize(self, text: str) -> bytes:
        async with asyncio.timeout(settings.gemini_tts_timeout_seconds):
            wav_audio = await gemini_tts_client.synthesize(text)

        self._validate_duration(wav_audio)

        ogg_audio = await self._convert_to_ogg(wav_audio)

        if len(ogg_audio) > settings.audio_synthesis_max_file_size_bytes:
            raise ValueError("Audio exceeds maximum file size.")

        return ogg_audio

    def _validate_duration(self, audio: bytes) -> None:
        with wave.open(io.BytesIO(audio), "rb") as wav:
            duration = wav.getnframes() / wav.getframerate()

        if duration <= 0:
            raise ValueError("Audio is empty.")

        if duration > settings.audio_synthesis_max_duration_seconds:
            raise ValueError("Audio exceeds maximum duration.")

    async def _convert_to_ogg(self, audio: bytes) -> bytes:
        result = await asyncio.to_thread(
            subprocess.run,
            [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                "pipe:0",
                "-c:a",
                "libopus",
                "-b:a",
                "32k",
                "-ac",
                "1",
                "-f",
                "ogg",
                "pipe:1",
            ],
            input=audio,
            capture_output=True,
            timeout=settings.audio_conversion_timeout_seconds,
        )

        if result.returncode != 0 or not result.stdout:
            raise RuntimeError(
                f"Audio conversion failed: {result.stderr.decode(errors='replace')}"
            )
        if not result.stdout.startswith(b"OggS"):
            raise ValueError("Invalid OGG audio.")
        return result.stdout


audio_synthesis_service = AudioSynthesisService()
