from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from app.core.exceptions import AudioProcessingError
from app.repositories.channel_conversation import ChannelConversationRepository
from app.repositories.channel_user import ChannelUserRepository
from app.repositories.conversation import ConversationRepository
from app.schemas.channel_messages import VoiceMetadata
from app.services.channel_link_token import ChannelLinkTokenService
from app.services.channel_message import ChannelMessageService
from tests.unit.conftest import add_user

pytestmark = pytest.mark.anyio

NOW = int(datetime.now(UTC).timestamp()) + 60
VOICE = VoiceMetadata(file_id="f", duration=3)


@pytest.fixture
def service(db):
    service = ChannelMessageService(
        db,
        telegram_audio_service=AsyncMock(),
        audio_transcription_service=AsyncMock(),
    )
    service.chat_service = AsyncMock()
    service.chat_service.chat.return_value = (uuid4(), "resposta")
    service.chat_service.get_existing_response.return_value = None
    return service


async def send(
    service: ChannelMessageService,
    message: str | None = "oi",
    *,
    user_id: str = "42",
    chat_id: str = "42",
    channel: str = "telegram",
    message_type: Any = "text",
    voice: VoiceMetadata | None = None,
    date: int = NOW,
    message_id: str = "m1",
):
    return await service.process(
        channel=channel,
        external_user_id=user_id,
        external_chat_id=chat_id,
        external_message_id=message_id,
        message_date=date,
        message_type=message_type,
        message=message,
        voice=voice,
    )


async def linked(db, external_user_id: str = "42", **user_fields: Any):
    user = await add_user(db, **user_fields)
    channel_user = await ChannelUserRepository(db).create(
        user.id, "telegram", external_user_id
    )
    await db.refresh(channel_user)
    return user, channel_user


async def conversation_id_of(db, user) -> Any:
    """A stored conversation, since channel conversations reference real ones."""
    return (await ConversationRepository(db).create(user.id)).id


async def test_rejects_other_channels_and_group_chats(service):
    assert (await send(service, channel="whatsapp")).response == "Canal não suportado."
    response = await send(service, chat_id="-100")
    assert response.response == "Utilize uma conversa privada com o bot."


async def test_inactive_or_missing_user(db, service):
    await linked(db, is_active=False)
    assert (await send(service)).response == "Sua conta está inativa."

    # A channel user whose user is gone (the database cascades the delete, so this
    # only happens when both are read in different moments).
    service.channel_user_service.get_by_external_user = AsyncMock(
        return_value=SimpleNamespace(user_id=uuid4())
    )
    response = await send(service, user_id="77", chat_id="77")
    assert response.response == "Sua conta está inativa."


async def test_start_command(db, service):
    assert (await send(service, "/start")).response.startswith("Solicite")
    assert (await send(service, "/start bad")).response.startswith("Não foi possível")

    user = await add_user(db)
    token = await ChannelLinkTokenService(db).generate(user.id, "telegram")
    response = await send(service, f"/start {token}")
    assert response.response == "Sua conta foi vinculada ao NASC com sucesso."
    assert (await send(service, "/start")).response.startswith("Sua conta já está")


async def test_unlinked_user(service):
    assert (await send(service)).response == "Sua conta não está vinculada ao NASC."
    assert (await send(service, "   ")).response.startswith("Sua conta não está")


async def test_message_older_than_link(db, service):
    await linked(db)
    old = int((datetime.now(UTC) - timedelta(days=1)).timestamp())
    assert (await send(service, date=old)).response.startswith("Mensagem anterior")


async def test_unknown_command(db, service):
    await linked(db)
    assert (await send(service, "/ajuda")).response == "Comando não reconhecido."


async def test_text_creates_conversation_once(db, service):
    user, channel_user = await linked(db)
    conversation_id = await conversation_id_of(db, user)
    service.chat_service.chat.return_value = (conversation_id, "resposta")

    first = await send(service)
    assert (first.conversation_id, first.response) == (conversation_id, "resposta")
    repository = ChannelConversationRepository(db)
    assert await repository.get_conversation_id(channel_user.id, "42") == (
        conversation_id
    )

    await send(service, message_id="m2")
    assert service.chat_service.chat.await_args.kwargs == {
        "user_id": user.id,
        "message": "oi",
        "conversation_id": conversation_id,
        "external_message_id": "m2",
    }


async def test_voice_is_transcribed(db, service):
    user, _ = await linked(db)
    service.chat_service.chat.return_value = (
        await conversation_id_of(db, user),
        "resposta",
    )
    service.telegram_audio_service.download.return_value = b"OggS"
    service.audio_transcription_service.transcribe.return_value = "falado"

    response = await send(service, None, message_type="voice", voice=VOICE)
    assert response.response_type == "voice"
    assert service.chat_service.chat.await_args.kwargs["message"] == "falado"


async def test_voice_returns_existing_response(db, service):
    user, channel_user = await linked(db)
    conversation_id = await conversation_id_of(db, user)
    await ChannelConversationRepository(db).create(
        channel_user.id, "42", conversation_id
    )
    service.chat_service.get_existing_response.return_value = "já respondido"

    response = await send(service, None, message_type="voice", voice=VOICE)
    assert (response.response, response.conversation_id) == (
        "já respondido",
        conversation_id,
    )
    service.chat_service.chat.assert_not_awaited()


async def test_voice_with_existing_conversation_and_no_cached_response(db, service):
    user, channel_user = await linked(db)
    await ChannelConversationRepository(db).create(
        channel_user.id, "42", await conversation_id_of(db, user)
    )
    service.audio_transcription_service.transcribe.return_value = "falado"

    await send(service, None, message_type="voice", voice=VOICE)
    service.chat_service.chat.assert_awaited_once()


async def test_voice_processing_error_is_returned_as_text(db, service):
    await linked(db)
    service.telegram_audio_service.download.side_effect = AudioProcessingError("ruim")

    response = await send(service, None, message_type="voice", voice=VOICE)
    assert (response.response_type, response.response) == ("text", "ruim")


async def test_missing_content_is_an_error(db, service):
    await linked(db)
    with pytest.raises(ValueError, match="Voice metadata"):
        await send(service, None, message_type="voice")
    with pytest.raises(ValueError, match="Message content"):
        await send(service, None)
