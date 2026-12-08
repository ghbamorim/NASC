import asyncio
import base64
import logging

from google.genai._gaos.lib.compat_errors import APIError
from google.genai._gaos.types.interactions.interaction import Interaction

from app.core.gemini import clients
from app.core.settings import settings

logger = logging.getLogger(__name__)


class GeminiTTSClient:
    async def synthesize(self, text: str) -> bytes:
        last_error: Exception | None = None

        for model in settings.gemini_tts_models:
            try:
                async with asyncio.timeout(settings.gemini_tts_model_timeout_seconds):
                    interaction = await clients[0].aio.interactions.create(
                        api_version="v1beta",
                        model=model,
                        input=text,
                        stream=False,
                        response_format={"type": "audio"},
                        generation_config={
                            "speech_config": [
                                {"voice": settings.gemini_tts_voice},
                            ]
                        },
                    )

                    if not isinstance(interaction, Interaction):
                        raise TypeError("Unexpected streaming response.")

                    output = interaction.output_audio

                    if output is None or not output.data:
                        raise ValueError("No audio generated.")

                    return base64.b64decode(output.data, validate=True)

            except (APIError, TimeoutError, ValueError) as exc:
                last_error = exc

                logger.warning(
                    "Audio synthesis failed for model %s: %s",
                    model,
                    type(exc).__name__,
                )

        if isinstance(last_error, TimeoutError):
            raise TimeoutError("Audio synthesis timed out.") from last_error

        raise RuntimeError("All audio synthesis models failed.") from last_error


gemini_tts_client = GeminiTTSClient()
