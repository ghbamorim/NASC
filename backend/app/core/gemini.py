from functools import cache

from google import genai
from google.genai.types import HttpOptions, HttpRetryOptions
from pydantic_ai import Agent
from pydantic_ai.models.google import GoogleModel
from pydantic_ai.providers.google import GoogleProvider

from app.core.model_cooldown import CooldownFallbackModel, CooldownModel
from app.core.settings import settings

NoneType = type(None)


def _client(api_key: str) -> genai.Client:
    return genai.Client(
        api_key=api_key,
        http_options=HttpOptions(
            retry_options=HttpRetryOptions(attempts=1),
        ),
    )


clients = [_client(api_key) for api_key in settings.gemini_api_keys]
providers = [GoogleProvider(client=item) for item in clients]


@cache
def gemini_model(name: str, key_index: int) -> CooldownModel:
    """One instance per pair, so every agent sees the same cooldown."""
    return CooldownModel(
        GoogleModel(name, provider=providers[key_index]),
        name=f"{name}#key{key_index + 1}",
        cooldown_seconds=settings.gemini_cooldown_seconds,
    )


def create_gemini_agent[DepsT, OutputT](
    models: list[str],
    timeout: int,
    instructions: str,
    deps_type: type[DepsT] = NoneType,
    output_type: type[OutputT] = str,
) -> Agent[DepsT, OutputT]:
    model = CooldownFallbackModel(
        *[
            gemini_model(name, key_index)
            for name in models
            for key_index in range(len(providers))
        ]
    )

    return Agent(
        model,
        model_settings={
            "request_timeout": timeout,
        },
        instructions=instructions,
        deps_type=deps_type,
        output_type=output_type,
    )
