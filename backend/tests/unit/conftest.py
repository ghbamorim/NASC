"""Unit tests never reach real services: settings are overridden before app import."""

import os

import pytest

os.environ.update(
    {
        "DATABASE_URL": "postgresql+asyncpg://unit:unit@localhost:1/unit",
        "JWT_SECRET_KEY": "unit-test-secret",
        "CHANNEL_API_KEY": "unit-test-channel-key",
        "TELEGRAM_BOT_TOKEN": "unit-test-token",
        "TELEGRAM_BOT_USERNAME": "unit_test_bot",
        "GEMINI_API_KEY": "unit-test-key",
        "GEMINI_CHAT_MODELS": '["unit-test-model"]',
        "GEMINI_TRANSCRIPTION_MODELS": '["unit-test-model"]',
        "GEMINI_TTS_MODELS": '["unit-test-model"]',
        "GEMINI_TTS_VOICE": "unit-test-voice",
    }
)


@pytest.fixture
def anyio_backend():
    return "asyncio"
