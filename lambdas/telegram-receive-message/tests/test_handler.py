import base64
import json
from typing import Any

import handler
import pytest

SECRET = "webhook-secret"


class FakeClient:
    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []

    def get_secret_value(self, SecretId: str) -> dict[str, str]:
        assert SecretId == "secret-id"
        return {"SecretString": json.dumps({"TELEGRAM_WEBHOOK_SECRET": SECRET})}

    def send_message(self, **kwargs: Any) -> None:
        self.sent.append(kwargs)


@pytest.fixture
def client(monkeypatch) -> FakeClient:
    fake = FakeClient()
    monkeypatch.setenv("SECRET_ID", "secret-id")
    monkeypatch.setenv("INBOUND_QUEUE_URL", "https://sqs/inbound")
    monkeypatch.setattr(handler.boto3, "client", lambda service: fake)
    handler.get_webhook_secret.cache_clear()
    return fake


def event(update: Any, token: str = SECRET, *, encode: bool = False) -> dict:
    body = update if isinstance(update, str) else json.dumps(update)
    if encode:
        body = base64.b64encode(body.encode()).decode()
    return {
        "headers": {"X-Telegram-Bot-Api-Secret-Token": token},
        "body": body,
        "isBase64Encoded": encode,
    }


def update(**message: Any) -> dict:
    base = {
        "chat": {"id": 42, "type": "private"},
        "from": {"id": 42, "is_bot": False},
        "date": 1700000000,
        "text": "oi",
    }
    return {"update_id": 7, "message": {**base, **message}}


def test_rejects_wrong_or_missing_secret(client):
    assert handler.lambda_handler(event(update(), "wrong"), None) == {"statusCode": 401}
    assert handler.lambda_handler({}, None) == {"statusCode": 401}
    assert client.sent == []


def test_publishes_text_message(client):
    result = handler.lambda_handler(event(update(), encode=True), None)
    assert result == {"statusCode": 200}
    [sent] = client.sent
    assert sent["QueueUrl"] == "https://sqs/inbound"
    assert (sent["MessageGroupId"], sent["MessageDeduplicationId"]) == ("42", "7")
    assert json.loads(sent["MessageBody"]) == {
        "channel": "telegram",
        "external_user_id": "42",
        "external_chat_id": "42",
        "external_message_id": "7",
        "message_date": 1700000000,
        "message_type": "text",
        "message": "oi",
    }


@pytest.mark.parametrize(
    ("voice", "expected"),
    [
        ({"file_id": "f", "duration": 3}, {"file_id": "f", "duration": 3}),
        (
            {"file_id": "f", "duration": 3, "mime_type": "audio/ogg", "file_size": 9},
            {"file_id": "f", "duration": 3, "mime_type": "audio/ogg", "file_size": 9},
        ),
    ],
)
def test_publishes_voice_message(client, voice, expected):
    handler.lambda_handler(event(update(text=None, voice=voice)), None)
    body = json.loads(client.sent[0]["MessageBody"])
    assert body["message_type"] == "voice"
    assert body["voice"] == expected


@pytest.mark.parametrize(
    "payload",
    [
        {"update_id": 1},
        update(chat={"id": 1, "type": "group"}),
        update(**{"from": None}),
        update(**{"from": {"id": 1, "is_bot": True}}),
        update(text=None),
    ],
)
def test_ignores_updates_without_a_private_human_message(client, payload):
    assert handler.lambda_handler(event(payload), None) == {"statusCode": 200}
    assert client.sent == []


@pytest.mark.parametrize(
    "body", ["not json", "[1, 2]", json.dumps({"message": {"text": "x"}})]
)
def test_rejects_malformed_updates(client, body):
    assert handler.lambda_handler(event(body), None) == {"statusCode": 400}
    assert client.sent == []
