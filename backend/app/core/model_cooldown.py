"""Fallback queue of (model, API key) pairs.

A pair that fails with 429, 5xx or a timeout goes to the end of the queue until its
cooldown ends. The other pairs keep their order of preference.
"""

import logging
import time

from pydantic_ai.exceptions import ModelAPIError, ModelRequestTimeout
from pydantic_ai.messages import ModelMessage, ModelResponse
from pydantic_ai.models import Model, ModelRequestParameters
from pydantic_ai.models.fallback import FallbackModel
from pydantic_ai.models.wrapper import WrapperModel
from pydantic_ai.settings import ModelSettings

logger = logging.getLogger(__name__)


def should_cool_down(exc: Exception) -> bool:
    if isinstance(exc, TimeoutError | ModelRequestTimeout):
        return True
    # status_code also covers the Google client errors raised by TTS.
    status = getattr(exc, "status_code", None)
    return isinstance(status, int) and (status == 429 or status >= 500)


class CooldownModel(WrapperModel):
    def __init__(self, wrapped: Model, name: str, cooldown_seconds: float) -> None:
        super().__init__(wrapped)
        self.pair_name = name
        self.cooldown_seconds = cooldown_seconds
        self.cooling_until = 0.0

    def is_cooling(self) -> bool:
        return time.monotonic() < self.cooling_until

    async def request(
        self,
        messages: list[ModelMessage],
        model_settings: ModelSettings | None,
        model_request_parameters: ModelRequestParameters,
    ) -> ModelResponse:
        try:
            return await super().request(
                messages, model_settings, model_request_parameters
            )
        except Exception as exc:
            if should_cool_down(exc):
                self.cooling_until = time.monotonic() + self.cooldown_seconds
                logger.warning("MODEL_COOLDOWN %s error=%r", self.pair_name, exc)
            raise


class CooldownFallbackModel(FallbackModel):
    """Tries the pairs in cooldown last."""

    def __init__(self, *models: CooldownModel) -> None:
        super().__init__(*models, fallback_on=(ModelAPIError, TimeoutError))

    @property
    def models(self) -> list[Model]:  # pyright: ignore[reportIncompatibleVariableOverride]
        return sorted(
            self.queue,
            key=lambda model: isinstance(model, CooldownModel) and model.is_cooling(),
        )

    @models.setter
    def models(self, models: list[Model]) -> None:  # pyright: ignore[reportIncompatibleVariableOverride]
        self.queue = models
