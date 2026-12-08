import pytest
from pydantic_ai import Agent
from pydantic_ai.exceptions import ModelHTTPError, ModelRequestTimeout
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from app.core.model_cooldown import (
    CooldownFallbackModel,
    CooldownModel,
    should_cool_down,
)
from app.core.settings import Settings


def fake(name: str, failures: dict[str, int], calls: list[str]) -> CooldownModel:
    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        calls.append(name)
        if status := failures.get(name):
            raise ModelHTTPError(status, name)
        return ModelResponse(parts=[TextPart(name)])

    return CooldownModel(FunctionModel(respond), name=name, cooldown_seconds=60)


@pytest.fixture
def queue():
    failures: dict[str, int] = {}
    calls: list[str] = []
    models = [fake(name, failures, calls) for name in ("a#1", "a#2", "b#1")]
    return Agent(CooldownFallbackModel(*models)), models, failures, calls


@pytest.mark.anyio
@pytest.mark.parametrize("status", [429, 503])
async def test_failed_pair_goes_to_the_end_of_the_queue(queue, status):
    agent, _, failures, calls = queue
    failures["a#1"] = status
    assert (await agent.run("oi")).output == "a#2"

    failures.clear()
    calls.clear()
    assert (await agent.run("oi")).output == "a#2"
    assert calls == ["a#2"]


@pytest.mark.anyio
async def test_pair_returns_to_its_place_after_cooldown(queue):
    agent, models, failures, _ = queue
    failures["a#1"] = 503
    await agent.run("oi")
    failures.clear()
    models[0].cooling_until = 0
    assert (await agent.run("oi")).output == "a#1"


def test_timeout_cools_down():
    assert should_cool_down(ModelRequestTimeout("a", 60))
    assert should_cool_down(TimeoutError())


@pytest.mark.anyio
async def test_client_error_does_not_cool_down(queue):
    agent, models, failures, _ = queue
    failures["a#1"] = 400
    assert (await agent.run("oi")).output == "a#2"
    assert not models[0].is_cooling()


@pytest.mark.parametrize(
    ("value", "expected"),
    [("k1", ["k1"]), ('["k1", "k2"]', ["k1", "k2"])],
)
def test_api_key_accepts_one_key_or_an_array(monkeypatch, value, expected):
    monkeypatch.setenv("GEMINI_API_KEY", value)
    assert Settings().gemini_api_keys == expected  # type: ignore[call-arg]
