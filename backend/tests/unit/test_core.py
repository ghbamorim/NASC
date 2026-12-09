import logging
from datetime import date, timedelta
from types import SimpleNamespace
from typing import Any
from uuid import UUID

import pytest
from pydantic import ValidationError
from sqlalchemy import select

import scripts.bootstrap_admin as bootstrap
from app.core.dependencies import database
from app.core.pool_monitor import PoolMonitor
from app.core.settings import Settings
from app.models.patient_user import PatientRelationship
from app.models.user import User
from app.repositories.conversation import ConversationRepository
from app.schemas.channel_messages import ChannelMessageRequest
from app.schemas.patient import PatientCreate, PatientPatch, PatientResponse
from app.services import chat as chat_module
from app.services.chat import ChatService
from tests.unit.conftest import add_user

TOMORROW = date.today() + timedelta(days=1)


def test_pool_monitor_logs_each_state_change(caplog):
    pool = SimpleNamespace(overflow=lambda: 0)
    monitor = PoolMonitor(pool, max_overflow=2)  # type: ignore[arg-type]
    caplog.set_level(logging.INFO, logger="uvicorn.error")

    for overflow in (0, 1, 1, 2, 0):
        pool.overflow = lambda value=overflow: value
        monitor.check()

    assert [record.getMessage().split()[0] for record in caplog.records] == [
        "DB_POOL_OVERFLOW_STARTED",
        "DB_POOL_OVERFLOW_LIMIT_REACHED",
        "DB_POOL_NORMALIZED",
    ]


def test_settings_accept_a_list_of_api_keys():
    settings = Settings(GEMINI_API_KEY=["a", "b"])  # type: ignore[call-arg]
    assert settings.gemini_api_keys == ["a", "b"]


@pytest.mark.anyio
async def test_get_db_yields_a_transactional_session(sessionmaker, monkeypatch):
    monkeypatch.setattr(database, "SessionLocal", sessionmaker)
    sessions = database.get_db()
    session = await anext(sessions)
    assert session.in_transaction()
    with pytest.raises(StopAsyncIteration):
        await anext(sessions)


def channel_message(**fields: Any) -> dict[str, Any]:
    return {
        "channel": "telegram",
        "external_user_id": "1",
        "external_chat_id": "1",
        "external_message_id": "1",
        "message_date": 1,
        **fields,
    }


@pytest.mark.parametrize(
    "fields",
    [
        {},
        {"message": "oi", "voice": None},
        {"message_type": "voice"},
        {
            "message_type": "voice",
            "voice": {"file_id": "f", "duration": 1},
            "message": "x",
        },
    ],
)
def test_channel_message_type_rules(fields):
    with pytest.raises(ValidationError):
        ChannelMessageRequest(**channel_message(**fields))


def test_patient_schemas_validate_dates_and_nulls():
    with pytest.raises(ValidationError, match="future"):
        PatientCreate(
            name="A", birth_date=TOMORROW, relationship=PatientRelationship.CHILD
        )
    with pytest.raises(ValidationError, match="future"):
        PatientPatch(birth_date=TOMORROW)
    with pytest.raises(ValidationError, match="cannot be null"):
        PatientPatch(name=None)
    assert PatientPatch(birth_date=date(2020, 1, 1)).birth_date == date(2020, 1, 1)


def test_patient_response_age():
    today = date.today()
    born = today.replace(year=today.year - 6)
    patient = PatientResponse(id=UUID(int=1), name="A", birth_date=born)
    assert patient.age == 6


@pytest.mark.anyio
async def test_chat_history_ignores_unknown_roles_and_needs_last_assistant(
    db, monkeypatch
):
    seen: list[Any] = []

    class Pipeline:
        async def run(self, context: Any) -> Any:
            seen.append(context)
            return chat_module.PipelineResult(message="ok", approved=True)

    monkeypatch.setattr(chat_module, "ChatPipeline", Pipeline)
    user = await add_user(db)
    repository = ConversationRepository(db)
    conversation = await repository.create(user.id)
    await repository.add_message(conversation.id, user.id, "system", "nota")  # type: ignore[arg-type]
    await repository.add_message(conversation.id, user.id, "user", "oi")
    db.expunge_all()

    await ChatService(db).chat(user.id, "de novo", conversation.id)
    assert len(seen[0].history) == 1


@pytest.mark.anyio
async def test_bootstrap_admin(sessionmaker, monkeypatch, capsys):
    monkeypatch.setattr(bootstrap, "SessionLocal", sessionmaker)
    answers = {"email": " Admin@Example.com ", "password": "secret"}
    monkeypatch.setattr("builtins.input", lambda _: answers["email"])
    monkeypatch.setattr(bootstrap, "getpass", lambda _: answers["password"])

    await bootstrap.bootstrap_admin()
    assert "created successfully" in capsys.readouterr().out
    async with sessionmaker() as db:
        admin = await db.scalar(select(User))
        assert admin is not None and admin.email == "admin@example.com"
        assert admin.is_admin and admin.is_active

    await bootstrap.bootstrap_admin()
    assert "already exists" in capsys.readouterr().out


@pytest.mark.anyio
async def test_bootstrap_admin_rejects_bad_input(sessionmaker, monkeypatch):
    monkeypatch.setattr(bootstrap, "SessionLocal", sessionmaker)
    monkeypatch.setattr(bootstrap, "getpass", lambda _: "secret")
    async with sessionmaker() as db, db.begin():
        await add_user(db, "taken@example.com")

    monkeypatch.setattr("builtins.input", lambda _: "")
    with pytest.raises(ValueError, match="required"):
        await bootstrap.bootstrap_admin()

    monkeypatch.setattr("builtins.input", lambda _: "taken@example.com")
    with pytest.raises(ValueError, match="already registered"):
        await bootstrap.bootstrap_admin()
