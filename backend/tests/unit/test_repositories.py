from datetime import UTC, date, datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from app.core.exceptions import NotFoundError
from app.core.security import verify_password
from app.repositories.channel_conversation import ChannelConversationRepository
from app.repositories.channel_link_token import ChannelLinkTokenRepository
from app.repositories.channel_user import ChannelUserRepository
from app.repositories.conversation import ConversationRepository
from app.repositories.patient import PatientRepository
from app.repositories.patient_user import PatientUserRepository
from app.repositories.user import UserRepository
from app.schemas.patient import PatientCreate, PatientPatch, PatientUpdate
from app.schemas.user import UserCreate, UserPatch, UserUpdate
from tests.unit.conftest import add_user

pytestmark = pytest.mark.anyio


def patient_data(**fields: Any) -> PatientCreate:
    return PatientCreate(
        **{
            "name": "Benício",
            "birth_date": date(2020, 5, 1),
            "relationship": "child",
            **fields,
        }
    )


async def test_user_repository_crud(db):
    repository = UserRepository(db)
    user = await repository.create(UserCreate(email="a@example.com", password="pw1"))
    assert await verify_password("pw1", user.password_hash)
    assert await repository.get(user.id) is user
    assert await repository.get_by_email("a@example.com") is user
    assert await repository.get_by_email("missing@example.com") is None
    assert await repository.get_all() == [user]

    await repository.update(user.id, UserPatch(is_active=True))
    assert user.is_active and await verify_password("pw1", user.password_hash)

    await repository.update(
        user.id, UserUpdate(email="b@example.com", password="pw2", is_active=False)
    )
    assert user.email == "b@example.com" and not user.is_active
    assert await verify_password("pw2", user.password_hash)

    await repository.delete_user(user.id)
    await db.flush()
    assert await repository.get(user.id) is None


async def test_user_repository_missing_user(db):
    repository = UserRepository(db)
    with pytest.raises(NotFoundError):
        await repository.update(uuid4(), UserPatch(is_active=True))
    with pytest.raises(NotFoundError):
        await repository.delete_user(uuid4())


async def test_patient_repository_crud(db):
    repository = PatientRepository(db)
    patient = await repository.create(patient_data(nickname="Beni"))
    assert await repository.get(patient.id) is patient
    assert await repository.get_all() == [patient]

    await repository.update(patient.id, PatientPatch(nickname="Bê"))
    assert patient.nickname == "Bê" and patient.name == "Benício"

    await repository.update(
        patient.id, PatientUpdate(name="Pedro", birth_date=date(2019, 1, 1))
    )
    assert patient.name == "Pedro" and patient.nickname is None

    await repository.delete_patient(patient.id)
    await db.flush()
    assert await repository.get(patient.id) is None


async def test_patient_repository_missing_patient(db):
    repository = PatientRepository(db)
    with pytest.raises(NotFoundError):
        await repository.update(uuid4(), PatientPatch(nickname="x"))
    with pytest.raises(NotFoundError):
        await repository.delete_patient(uuid4())


async def test_patient_user_repository(db):
    user = await add_user(db)
    patient = await PatientRepository(db).create(patient_data())
    repository = PatientUserRepository(db)

    link = await repository.create(patient.id, user.id, "self")
    assert await repository.get(patient.id, user.id) is link
    assert await repository.get_users_by_patient(patient.id) == [user]
    assert await repository.get_patients_by_user(user.id) == [patient]
    assert await repository.get_user_links(patient.id) == [(user, "self")]
    assert await repository.get_patient_links(user.id) == [(patient, "self")]
    assert await repository.get_self_links(patient.id, uuid4()) == [link]
    assert await repository.get_self_links(uuid4(), user.id) == [link]
    assert await repository.get_self_links(uuid4(), uuid4()) == []

    await repository.delete(link)
    assert await repository.get(patient.id, user.id) is None


async def test_conversation_repository(db):
    user = await add_user(db)
    repository = ConversationRepository(db)
    conversation = await repository.create(user.id)

    first = await repository.add_message(
        conversation.id, user.id, "user", "oi", external_message_id="ext-1"
    )
    second = await repository.add_message(
        conversation.id,
        user.id,
        "assistant",
        "olá",
        response_type="general",
        pipeline_state={"x": {"pending": []}},
    )
    assert (first.sequence, second.sequence) == (1, 2)

    db.expunge_all()
    loaded = await repository.get(conversation.id, user.id)
    assert loaded is not None
    assert [m.content for m in loaded.messages] == ["oi", "olá"]
    assert await repository.get(conversation.id, uuid4()) is None

    existing = await repository.get_existing_response(conversation.id, user.id, "ext-1")
    assert existing is not None and existing.content == "olá"
    assert (
        await repository.get_existing_response(conversation.id, user.id, "other")
        is None
    )

    with pytest.raises(ValueError, match="Conversation not found"):
        await repository.add_message(uuid4(), user.id, "user", "x")


async def test_channel_user_repository(db):
    user = await add_user(db)
    repository = ChannelUserRepository(db)
    channel_user = await repository.create(user.id, "telegram", "42")

    assert await repository.get(channel_user.id) is channel_user
    assert await repository.get_by_user(user.id, "telegram") is channel_user
    assert await repository.get_by_external_user("telegram", "42") is channel_user
    assert await repository.list_by_user(user.id) == [channel_user]

    await repository.delete(channel_user)
    assert await repository.get_by_user(user.id, "telegram") is None


async def test_channel_conversation_repository(db):
    user = await add_user(db)
    channel_user = await ChannelUserRepository(db).create(user.id, "telegram", "42")
    conversation = await ConversationRepository(db).create(user.id)
    repository = ChannelConversationRepository(db)

    await repository.lock("telegram", "42")
    assert await repository.get_conversation_id(channel_user.id, "42") is None
    await repository.create(channel_user.id, "42", conversation.id)
    assert await repository.get_conversation_id(channel_user.id, "42") == (
        conversation.id
    )

    await repository.delete_by_channel_user(channel_user.id)
    assert await repository.get_conversation_id(channel_user.id, "42") is None


async def test_channel_conversation_lock_uses_advisory_lock():
    session = AsyncMock()
    await ChannelConversationRepository(session).lock("telegram", "42")
    statement = str(session.execute.await_args.args[0])
    assert "pg_advisory_xact_lock" in statement


async def test_channel_link_token_repository(db):
    user = await add_user(db)
    repository = ChannelLinkTokenRepository(db)
    now = datetime.now(UTC)
    token = await repository.create(user.id, "telegram", "hash-1", now + timedelta(1))

    assert await repository.get(token.id) is token
    assert await repository.get_by_hash("hash-1") is token
    assert await repository.consume("hash-1", "whatsapp", now) is None

    consumed = await repository.consume("hash-1", "telegram", now)
    assert consumed is not None and consumed.id == token.id
    assert await repository.consume("hash-1", "telegram", now) is None

    pending = await repository.create(user.id, "telegram", "hash-2", now + timedelta(1))
    await repository.revoke_pending(user.id, "telegram", now)
    await db.refresh(pending)
    assert pending.revoked_at is not None
    assert await repository.consume("hash-2", "telegram", now) is None
