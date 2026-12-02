import asyncio
import logging

from pydantic_ai import BinaryContent
from pydantic_ai.exceptions import (
    FallbackExceptionGroup,
    ModelAPIError,
    UnexpectedModelBehavior,
)

from app.agents.transcription import transcription_agent
from app.core.exceptions import AudioProcessingError
from app.core.settings import settings

logger = logging.getLogger("uvicorn.error")


class AudioTranscriptionService:
    async def transcribe(self, audio: bytes) -> str:
        try:
            async with asyncio.timeout(
                settings.gemini_transcription_timeout_seconds,
            ):
                result = await transcription_agent.run(
                    [
                        BinaryContent(
                            data=audio,
                            media_type="audio/ogg",
                        )
                    ]
                )

        except (
            FallbackExceptionGroup,
            ModelAPIError,
            UnexpectedModelBehavior,
            TimeoutError,
        ) as exc:
            logger.warning(
                "AUDIO_TRANSCRIPTION_FAILED error=%s",
                type(exc).__name__,
            )

            raise AudioProcessingError(
                "Não foi possível transcrever seu áudio no momento. "
                "Por favor, tente novamente ou envie uma mensagem de texto."
            ) from exc

        transcription = result.output.strip()

        if not transcription:
            raise AudioProcessingError(
                "Não foi possível identificar uma fala inteligível no áudio."
            )

        return transcription
