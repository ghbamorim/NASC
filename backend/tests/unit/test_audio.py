import base64
import io
import subprocess
import wave
from types import SimpleNamespace
from typing import Any, Self

import httpx
import pytest
from google.genai._gaos.lib.compat_errors import APIError
from google.genai._gaos.types.interactions.interaction import Interaction
from telegram.error import BadRequest

from app.clients import gemini_tts
from app.clients.gemini_tts import GeminiTTSClient
from app.core.exceptions import AudioProcessingError
from app.core.settings import settings
from app.schemas.channel_messages import VoiceMetadata
from app.services import audio_synthesis, audio_transcription, telegram_audio
from app.services.audio_synthesis import AudioSynthesisService
from app.services.audio_transcription import AudioTranscriptionService
from app.services.telegram_audio import TelegramAudioService

pytestmark = pytest.mark.anyio


def wav(frames: int = 24000) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(24000)
        file.writeframes(b"\0\0" * frames)
    return buffer.getvalue()


# Gemini TTS client


class FakeInteractions:
    def __init__(self, outcome: Any) -> None:
        self.outcome = outcome
        self.calls = 0

    async def create(self, **_: Any) -> Any:
        self.calls += 1
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


def tts_clients(monkeypatch, *outcomes: Any) -> list[FakeInteractions]:
    fakes = [FakeInteractions(outcome) for outcome in outcomes]
    monkeypatch.setattr(
        gemini_tts,
        "clients",
        [SimpleNamespace(aio=SimpleNamespace(interactions=f)) for f in fakes],
    )
    return fakes


def interaction(data: str | None) -> Interaction:
    audio = None if data is None else SimpleNamespace(data=data)
    return Interaction.model_construct(output_audio=audio)


def api_error(status: int) -> APIError:
    error = APIError("failed", httpx.Request("POST", "http://x"), body=None)
    error.status_code = status  # type: ignore[attr-defined]
    return error


async def test_tts_returns_first_successful_audio(monkeypatch):
    encoded = base64.b64encode(b"RIFF").decode()
    failing, working = tts_clients(monkeypatch, api_error(429), interaction(encoded))
    client = GeminiTTSClient()

    assert await client.synthesize("oi") == b"RIFF"
    assert ("unit-test-model", 0) in client.cooling_until

    # The cooling pair now goes last.
    assert await client.synthesize("oi") == b"RIFF"
    assert (failing.calls, working.calls) == (1, 2)


async def test_tts_fails_when_every_pair_fails(monkeypatch):
    tts_clients(monkeypatch, api_error(400), interaction(None))
    client = GeminiTTSClient()
    with pytest.raises(RuntimeError, match="All audio synthesis models failed"):
        await client.synthesize("oi")
    assert client.cooling_until == {}


async def test_tts_timeout_is_reported(monkeypatch):
    tts_clients(monkeypatch, TimeoutError())
    with pytest.raises(TimeoutError, match="timed out"):
        await GeminiTTSClient().synthesize("oi")


async def test_tts_rejects_streaming_response(monkeypatch):
    tts_clients(monkeypatch, object())
    with pytest.raises(TypeError):
        await GeminiTTSClient().synthesize("oi")


# Audio synthesis


@pytest.fixture
def synthesis(monkeypatch):
    state = SimpleNamespace(
        wav=wav(), result=subprocess.CompletedProcess([], 0, b"OggS-audio", b"")
    )

    async def synthesize(_: str) -> bytes:
        return state.wav

    monkeypatch.setattr(audio_synthesis.gemini_tts_client, "synthesize", synthesize)
    monkeypatch.setattr(
        audio_synthesis.subprocess, "run", lambda *_, **__: state.result
    )
    return state


async def test_synthesis_converts_to_ogg(synthesis):
    assert await AudioSynthesisService().synthesize("oi") == b"OggS-audio"


@pytest.mark.parametrize(
    ("frames", "max_seconds", "message"),
    [(0, 300, "empty"), (24000 * 3, 2, "maximum duration")],
)
async def test_synthesis_validates_duration(
    synthesis, monkeypatch, frames, max_seconds, message
):
    synthesis.wav = wav(frames)
    monkeypatch.setattr(settings, "audio_synthesis_max_duration_seconds", max_seconds)
    with pytest.raises(ValueError, match=message):
        await AudioSynthesisService().synthesize("oi")


async def test_synthesis_conversion_failures(synthesis, monkeypatch):
    synthesis.result = subprocess.CompletedProcess([], 1, b"", b"boom")
    with pytest.raises(RuntimeError, match="boom"):
        await AudioSynthesisService().synthesize("oi")

    synthesis.result = subprocess.CompletedProcess([], 0, b"not-ogg", b"")
    with pytest.raises(ValueError, match="Invalid OGG"):
        await AudioSynthesisService().synthesize("oi")

    synthesis.result = subprocess.CompletedProcess([], 0, b"OggS-big", b"")
    monkeypatch.setattr(settings, "audio_synthesis_max_file_size_bytes", 3)
    with pytest.raises(ValueError, match="maximum file size"):
        await AudioSynthesisService().synthesize("oi")


# Audio transcription


@pytest.mark.parametrize("output", [" texto ", "   "])
async def test_transcription(monkeypatch, output):
    async def run(*_: Any, **__: Any) -> Any:
        return SimpleNamespace(output=output)

    monkeypatch.setattr(audio_transcription.transcription_agent, "run", run)
    if output.strip():
        assert await AudioTranscriptionService().transcribe(b"OggS") == "texto"
    else:
        with pytest.raises(AudioProcessingError):
            await AudioTranscriptionService().transcribe(b"OggS")


# Telegram audio download


class FakeBot:
    file: Any = None

    def __init__(self, token: str) -> None:
        assert token == settings.telegram_bot_token

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_: object) -> None:
        return None

    async def get_file(self, file_id: str) -> Any:
        if isinstance(FakeBot.file, Exception):
            raise FakeBot.file
        return FakeBot.file


@pytest.fixture
def telegram(monkeypatch):
    real_client = httpx.AsyncClient
    state = SimpleNamespace(handler=lambda request: httpx.Response(200, content=b"ok"))

    def client(**kwargs: Any) -> httpx.AsyncClient:
        transport = httpx.MockTransport(lambda request: state.handler(request))
        return real_client(transport=transport, **kwargs)

    monkeypatch.setattr(telegram_audio.httpx, "AsyncClient", client)
    monkeypatch.setattr(telegram_audio, "Bot", FakeBot)
    FakeBot.file = SimpleNamespace(file_size=10, file_path="https://t.me/file.ogg")
    return state


VOICE = VoiceMetadata(file_id="f", duration=3, mime_type="audio/ogg", file_size=10)


async def test_download_returns_audio(telegram):
    assert await TelegramAudioService().download(VOICE) == b"ok"


@pytest.mark.parametrize(
    ("voice", "message"),
    [
        (VoiceMetadata(file_id="f", duration=10_000), "duração"),
        (VoiceMetadata(file_id="f", duration=3, mime_type="audio/mp3"), "Formato"),
        (VoiceMetadata(file_id="f", duration=3, file_size=10**9), "tamanho"),
    ],
)
async def test_download_validates_metadata(telegram, voice, message):
    with pytest.raises(AudioProcessingError, match=message):
        await TelegramAudioService().download(voice)


@pytest.mark.parametrize(
    ("file", "message"),
    [
        (BadRequest("gone"), "recuperar"),
        (SimpleNamespace(file_size=None, file_path="x"), "determinar"),
        (SimpleNamespace(file_size=10**9, file_path="x"), "tamanho"),
        (SimpleNamespace(file_size=10, file_path=None), "localizar"),
    ],
)
async def test_download_validates_telegram_file(telegram, file, message):
    FakeBot.file = file
    with pytest.raises(AudioProcessingError, match=message):
        await TelegramAudioService().download(VOICE)


async def test_download_file_errors(telegram):
    service = TelegramAudioService()

    telegram.handler = lambda request: httpx.Response(404)
    with pytest.raises(AudioProcessingError, match="recuperar"):
        await service._download_file("https://t.me/f", 100)

    telegram.handler = lambda request: httpx.Response(500)
    with pytest.raises(RuntimeError, match="HTTP 500"):
        await service._download_file("https://t.me/f", 100)

    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    telegram.handler = refuse
    with pytest.raises(RuntimeError, match="ConnectError"):
        await service._download_file("https://t.me/f", 100)

    telegram.handler = lambda request: httpx.Response(200, content=b"x" * 10)
    with pytest.raises(AudioProcessingError, match="tamanho"):
        await service._download_file("https://t.me/f", 5)

    telegram.handler = lambda request: httpx.Response(200, content=b"")
    with pytest.raises(AudioProcessingError, match="vazio"):
        await service._download_file("https://t.me/f", 5)
