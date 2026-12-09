import io
import json
from email.message import Message
from typing import Any

import handler
import pytest


class FakeClient:
    def get_secret_value(self, SecretId: str) -> dict[str, str]:
        assert SecretId == "secret-id"
        secrets = {"TELEGRAM_BOT_TOKEN": "bot-token", "CHANNEL_API_KEY": "api-key"}
        return {"SecretString": json.dumps(secrets)}


class FakeResponse(io.BytesIO):
    def __init__(self, body: bytes, content_type: str = "application/json") -> None:
        super().__init__(body)
        self.headers = Message()
        self.headers["Content-Type"] = content_type


class Telegram:
    """Records requests and answers them in order."""

    def __init__(self) -> None:
        self.requests: list[Any] = []
        self.responses: list[Any] = []

    def __call__(self, request: Any, timeout: int) -> FakeResponse:
        self.requests.append(request)
        response = self.responses.pop(0) if self.responses else {"ok": True}
        if isinstance(response, Exception):
            raise response
        if isinstance(response, FakeResponse):
            return response
        return FakeResponse(json.dumps(response).encode())

    def urls(self) -> list[str]:
        return [request.full_url.rsplit("/", 1)[-1] for request in self.requests]


@pytest.fixture
def telegram(monkeypatch) -> Telegram:
    fake = Telegram()
    monkeypatch.setenv("SECRET_ID", "secret-id")
    monkeypatch.setenv("API_URL", "https://api")
    monkeypatch.setenv("API_TIMEOUT_SECONDS", "30")
    monkeypatch.setattr(handler.boto3, "client", lambda service: FakeClient())
    monkeypatch.setattr(handler, "urlopen", fake)
    handler.get_secrets.cache_clear()
    return fake


def ogg() -> FakeResponse:
    return FakeResponse(b"OggS-audio", "audio/ogg")


def record(response_type: str, response: str = "olá") -> dict:
    body = {
        "external_chat_id": "42",
        "response_type": response_type,
        "response": response,
    }
    return {"Records": [{"body": json.dumps(body)}]}


def test_text_length_counts_utf16_units():
    assert handler.telegram_text_length("a😀") == 3


def test_split_message_keeps_whole_text_when_no_char_exceeds_limit(monkeypatch):
    # Defensive branch: the measured length says "too long" but no character does.
    monkeypatch.setattr(handler, "telegram_text_length", lambda text: 11 * len(text))
    monkeypatch.setattr(handler, "MAX_MESSAGE_LENGTH", 10)
    assert handler.split_message("abc") == ["abc"]


def test_split_message_prefers_newlines_then_spaces(monkeypatch):
    monkeypatch.setattr(handler, "MAX_MESSAGE_LENGTH", 10)
    assert handler.split_message("") == []
    assert handler.split_message("curta") == ["curta"]
    assert handler.split_message("abc\ndefghijkl") == ["abc\n", "defghijkl"]
    assert handler.split_message("abc defghijkl") == ["abc ", "defghijkl"]
    assert handler.split_message("abcdefghijklm") == ["abcdefghij", "klm"]
    assert handler.split_message("😀" * 6) == ["😀" * 5, "😀"]


def test_text_response_is_sent_in_parts(telegram, monkeypatch):
    monkeypatch.setattr(handler, "MAX_MESSAGE_LENGTH", 5)
    handler.lambda_handler(record("text", "um dois"), None)

    assert telegram.urls() == ["sendMessage", "sendMessage"]
    first = telegram.requests[0]
    assert "botbot-token" in first.full_url
    assert json.loads(first.data) == {"chat_id": "42", "text": "um "}


def test_failed_telegram_send_raises(telegram):
    telegram.responses = [{"ok": False}]
    with pytest.raises(RuntimeError, match="Telegram message"):
        handler.send_message("42", "oi")


def test_voice_response_with_caption(telegram):
    telegram.responses = [ogg()]
    handler.lambda_handler(record("voice"), None)

    synthesis, voice = telegram.requests
    assert synthesis.full_url == "https://api/audio/synthesize"
    assert synthesis.get_header("X-channel-api-key") == "api-key"
    assert telegram.urls() == ["synthesize", "sendVoice"]
    assert b'name="caption"' in voice.data and b"OggS-audio" in voice.data


def test_long_voice_response_is_sent_without_caption_and_as_text(telegram, monkeypatch):
    monkeypatch.setattr(handler, "MAX_CAPTION_LENGTH", 2)
    telegram.responses = [ogg()]
    handler.send_voice_response("42", "olá")

    assert telegram.urls() == ["synthesize", "sendVoice", "sendMessage"]
    assert b'name="caption"' not in telegram.requests[1].data


@pytest.mark.parametrize(
    "synthesis",
    [
        FakeResponse(b"OggS", "audio/mpeg"),
        FakeResponse(b"RIFF", "audio/ogg"),
        OSError("down"),
    ],
)
def test_voice_falls_back_to_text_when_synthesis_fails(telegram, synthesis):
    telegram.responses = [synthesis]
    handler.send_voice_response("42", "olá")
    assert telegram.urls() == ["synthesize", "sendMessage"]


def test_failed_voice_send_raises(telegram):
    telegram.responses = [{"ok": False}]
    with pytest.raises(RuntimeError, match="voice message"):
        handler.send_voice("42", b"OggS")


def test_unsupported_response_type(telegram):
    with pytest.raises(ValueError, match="Unsupported response type"):
        handler.lambda_handler(record("video"), None)
