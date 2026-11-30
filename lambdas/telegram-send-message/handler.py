import json
import logging
import os
from functools import lru_cache
from http.client import HTTPException
from urllib.request import Request, urlopen
from uuid import uuid4

import boto3
from botocore.exceptions import BotoCoreError, ClientError

logger = logging.getLogger(__name__)

MAX_MESSAGE_LENGTH = 4096
MAX_CAPTION_LENGTH = 1024


@lru_cache(maxsize=1)
def get_secrets() -> dict[str, str]:
    client = boto3.client("secretsmanager")

    result = client.get_secret_value(SecretId=os.environ["SECRET_ID"])

    return json.loads(result["SecretString"])


def get_telegram_token() -> str:
    return get_secrets()["TELEGRAM_BOT_TOKEN"]


def get_channel_api_key() -> str:
    return get_secrets()["CHANNEL_API_KEY"]


def telegram_text_length(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


def split_message(message: str) -> list[str]:
    parts: list[str] = []

    while telegram_text_length(message) > MAX_MESSAGE_LENGTH:
        limit = 0
        length = 0

        for char in message:
            length += 2 if ord(char) > 0xFFFF else 1

            if length > MAX_MESSAGE_LENGTH:
                break

            limit += 1

        split_at = message.rfind("\n", 0, limit)

        if split_at <= 0:
            split_at = message.rfind(" ", 0, limit)

        split_at = split_at + 1 if split_at > 0 else limit

        parts.append(message[:split_at])
        message = message[split_at:]

    if message:
        parts.append(message)

    return parts


def send_message(chat_id: str, message: str) -> None:
    token = get_telegram_token()
    url = f"https://api.telegram.org/bot{token}/sendMessage"

    parts = split_message(message)

    for index, part in enumerate(parts, start=1):
        payload = json.dumps(
            {
                "chat_id": chat_id,
                "text": part,
            }
        ).encode("utf-8")

        request = Request(
            url,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        with urlopen(request, timeout=10) as response:
            result = json.load(response)

            if not result.get("ok"):
                raise RuntimeError("Failed to send Telegram message")

        logger.info(
            "Telegram text delivered: part %s/%s.",
            index,
            len(parts),
        )


def synthesize_audio(text: str) -> bytes:
    request = Request(
        url=f"{os.environ['API_URL']}/audio/synthesize",
        data=json.dumps({"text": text}).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "X-Channel-API-Key": get_channel_api_key(),
            "Accept": "audio/ogg",
        },
        method="POST",
    )

    with urlopen(
        request,
        timeout=int(os.environ["API_TIMEOUT_SECONDS"]),
    ) as response:
        if response.headers.get_content_type() != "audio/ogg":
            raise ValueError("Invalid audio content type.")

        audio = response.read()

        if not audio.startswith(b"OggS"):
            raise ValueError("Invalid OGG audio.")

        return audio


def send_voice(
    chat_id: str,
    audio: bytes,
    caption: str | None = None,
) -> None:
    token = get_telegram_token()
    url = f"https://api.telegram.org/bot{token}/sendVoice"

    boundary = uuid4().hex
    body = bytearray()

    fields = {"chat_id": chat_id}

    if caption is not None:
        fields["caption"] = caption

    for name, value in fields.items():
        body.extend(
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{name}"\r\n'
                f"\r\n{value}\r\n"
            ).encode()
        )

    body.extend(
        (
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="voice"; '
            'filename="response.ogg"\r\n'
            "Content-Type: audio/ogg\r\n\r\n"
        ).encode()
    )

    body.extend(audio)
    body.extend(f"\r\n--{boundary}--\r\n".encode())

    request = Request(
        url,
        data=bytes(body),
        headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
        method="POST",
    )

    with urlopen(request, timeout=10) as response:
        result = json.load(response)

        if not result.get("ok"):
            raise RuntimeError("Failed to send Telegram voice message")

        logger.info("Telegram voice delivered.")


def send_voice_response(chat_id: str, message: str) -> None:
    try:
        audio = synthesize_audio(message)
    except (
        OSError,
        HTTPException,
        ValueError,
        BotoCoreError,
        ClientError,
    ) as exc:
        logger.warning(
            "Audio synthesis failed: %s. Falling back to text.",
            type(exc).__name__,
        )

        send_message(chat_id, message)
        return

    if telegram_text_length(message) <= MAX_CAPTION_LENGTH:
        send_voice(
            chat_id=chat_id,
            audio=audio,
            caption=message,
        )
    else:
        send_voice(
            chat_id=chat_id,
            audio=audio,
        )

        send_message(chat_id, message)


def lambda_handler(event, _):
    for record in event["Records"]:
        payload = json.loads(record["body"])

        response_type = payload.get("response_type", "text")
        chat_id = payload["external_chat_id"]
        message = payload["response"]

        match response_type:
            case "text":
                send_message(chat_id, message)

            case "voice":
                send_voice_response(chat_id, message)

            case _:
                raise ValueError(f"Unsupported response type: {response_type}")
