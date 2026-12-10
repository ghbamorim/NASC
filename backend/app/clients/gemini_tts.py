import asyncio
import base64
import logging
import time

from google.genai._gaos.lib.compat_errors import APIError
from google.genai._gaos.types.interactions.interaction import Interaction

from app.core.gemini import clients
from app.core.model_cooldown import should_cool_down
from app.core.settings import settings

logger = logging.getLogger(__name__)


class GeminiTTSClient:
    def __init__(self) -> None:
        self.cooling_until: dict[tuple[str, int], float] = {}

    async def synthesize(self, text: str) -> bytes:
        last_error: Exception | None = None

        pairs = []
        for model in settings.gemini_tts_models:
            for key_index in range(len(clients)):
                pairs.append((model, key_index))
        # Same queue as the agents: pairs in cooldown go last.
        pairs.sort(key=lambda pair: self.cooling_until.get(pair, 0) > time.monotonic())

        for model, key_index in pairs:
            try:
                async with asyncio.timeout(settings.gemini_tts_model_timeout_seconds):
                    interaction = await clients[key_index].aio.interactions.create(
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
                if should_cool_down(exc):
                    self.cooling_until[(model, key_index)] = (
                        time.monotonic() + settings.gemini_cooldown_seconds
                    )

                logger.warning(
                    "Audio synthesis failed for model %s: %s",
                    model,
                    type(exc).__name__,
                )

        if isinstance(last_error, TimeoutError):
            raise TimeoutError("Audio synthesis timed out.") from last_error

        raise RuntimeError("All audio synthesis models failed.") from last_error


gemini_tts_client = GeminiTTSClient()
