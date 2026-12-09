import io
import json
from typing import Any

import handler
import pytest


class FakeClient:
    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []

    def get_secret_value(self, SecretId: str) -> dict[str, str]:
        assert SecretId == "secret-id"
        return {"SecretString": json.dumps({"CHANNEL_API_KEY": "api-key"})}

    def send_message(self, **kwargs: Any) -> None:
        self.sent.append(kwargs)


@pytest.fixture
def env(monkeypatch):
    fake = FakeClient()
    requests: list[Any] = []
    responses: list[dict[str, Any]] = []

    def urlopen(request: Any, timeout: int) -> io.BytesIO:
        requests.append((request, timeout))
        return io.BytesIO(json.dumps(responses.pop(0)).encode())

    monkeypatch.setenv("SECRET_ID", "secret-id")
    monkeypatch.setenv("API_URL", "https://api")
    monkeypatch.setenv("API_TIMEOUT_SECONDS", "30")
    monkeypatch.setenv("OUTBOUND_QUEUE_URL", "https://sqs/outbound")
    monkeypatch.setattr(handler.boto3, "client", lambda service: fake)
    monkeypatch.setattr(handler, "urlopen", urlopen)
    handler.get_channel_api_key.cache_clear()
    return fake, requests, responses


PAYLOAD = {
    "external_chat_id": "42",
    "external_message_id": "7",
    "message_type": "voice",
}


def test_forwards_each_record_and_publishes_the_reply(env):
    client, requests, responses = env
    responses.extend(
        [
            {"response": "olá", "message_type": "text", "response_type": "voice"},
            {"response": "tchau"},
        ]
    )
    records = [{"body": json.dumps(PAYLOAD)}, {"body": json.dumps({**PAYLOAD})}]
    handler.lambda_handler({"Records": records}, None)

    request, timeout = requests[0]
    assert request.full_url == "https://api/channel-messages"
    assert request.get_header("X-channel-api-key") == "api-key"
    assert json.loads(request.data) == PAYLOAD
    assert timeout == 30

    first, second = (json.loads(sent["MessageBody"]) for sent in client.sent)
    assert first == {
        "external_chat_id": "42",
        "message_type": "text",
        "response_type": "voice",
        "response": "olá",
    }
    assert (second["message_type"], second["response_type"]) == ("voice", "text")
    assert client.sent[0]["MessageDeduplicationId"] == "7"


def test_publish_defaults_message_type_to_text(env):
    client, _, _ = env
    handler.publish_response(
        {"external_chat_id": "1", "external_message_id": "2"}, {"response": "x"}
    )
    assert json.loads(client.sent[0]["MessageBody"])["message_type"] == "text"
