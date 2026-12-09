import subprocess
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import jwt
import pytest

from app.core.security import create_access_token
from app.core.settings import settings
from app.repositories.channel_user import ChannelUserRepository
from app.routers import audio as audio_router
from app.schemas.channel_messages import ChannelMessageResponse
from app.services import channel_message, chat
from tests.unit.conftest import PASSWORD, add_user

pytestmark = pytest.mark.anyio

CHANNEL_HEADERS = {"X-Channel-API-Key": "unit-test-channel-key"}
PATIENT = {"name": "Benício", "birth_date": "2020-05-01"}
NEW_PATIENT = {**PATIENT, "relationship": "child"}


async def test_health_and_frontend(api):
    assert (await api.get("/health")).json() == {"status": "ok"}
    assert (await api.get("/frontend/")).status_code == 200


# Authentication


async def test_login_and_logout(db, api):
    await add_user(db, "a@example.com")
    await add_user(db, "off@example.com", is_active=False)

    response = await api.post(
        "/auth", json={"email": "a@example.com", "password": PASSWORD}
    )
    assert response.status_code == 204
    assert settings.auth_cookie_name in response.cookies

    wrong = {"email": "a@example.com", "password": "wrong"}
    assert (await api.post("/auth", json=wrong)).status_code == 401
    missing = {"email": "x@example.com", "password": PASSWORD}
    assert (await api.post("/auth", json=missing)).status_code == 401
    inactive = {"email": "off@example.com", "password": PASSWORD}
    assert (await api.post("/auth", json=inactive)).status_code == 403

    assert (await api.delete("/auth")).status_code == 204


def token(sub: Any, **claims: Any) -> str:
    now = datetime.now(UTC)
    payload = {"sub": str(sub), "iat": now, "exp": now + timedelta(hours=1), **claims}
    return jwt.encode(
        payload, settings.jwt_secret_key.get_secret_value(), algorithm="HS256"
    )


async def test_authentication_failures(db, api):
    assert (await api.get("/users")).status_code == 401

    for value in ("garbage", token("not-a-uuid"), token(uuid4())):
        api.cookies.set(settings.auth_cookie_name, value)
        assert (await api.get("/users")).status_code == 401

    inactive = await add_user(db, "off@example.com", is_active=False)
    api.cookies.set(settings.auth_cookie_name, create_access_token(inactive.id))
    assert (await api.get("/users")).status_code == 403

    regular = await add_user(db, "user@example.com")
    api.cookies.set(settings.auth_cookie_name, create_access_token(regular.id))
    assert (await api.get("/users")).status_code == 403


# Users


async def test_user_routes(api, admin):
    created = await api.post(
        "/users", json={"email": "u@example.com", "password": "x", "is_active": True}
    )
    assert created.status_code == 201
    user_id = created.json()["id"]

    assert len((await api.get("/users")).json()) == 2
    assert (await api.get(f"/users/{user_id}")).json()["email"] == "u@example.com"

    updated = await api.put(
        f"/users/{user_id}",
        json={"email": "v@example.com", "password": "y", "is_active": True},
    )
    assert updated.json()["email"] == "v@example.com"
    patched = await api.patch(f"/users/{user_id}", json={"is_active": False})
    assert patched.json()["is_active"] is False

    assert (await api.get(f"/users/{user_id}/patients")).json() == []
    assert (await api.delete(f"/users/{user_id}")).status_code == 204
    missing = await api.get(f"/users/{user_id}")
    assert missing.status_code == 404
    assert missing.json() == {"detail": "User not found"}


async def test_validation_errors_are_summarized(api, admin):
    response = await api.post("/users", json={"email": "x"})
    assert response.status_code == 422
    assert set(response.json()["detail"][0]) == {"loc", "msg", "type"}


# Patients


async def test_patient_routes(api, admin):
    missing = await api.post("/patients", json=PATIENT)
    assert missing.status_code == 422
    created = await api.post("/patients", json={**NEW_PATIENT, "nickname": "Beni"})
    assert created.status_code == 201
    patient_id = created.json()["id"]
    # Created without user_id: linked to the logged-in administrator.
    by_admin = (await api.get(f"/users/{admin.id}/patients")).json()
    assert [(p["id"], p["relationship"]) for p in by_admin] == [(patient_id, "child")]

    assert len((await api.get("/patients")).json()) == 1
    assert (await api.get(f"/patients/{patient_id}")).json()["nickname"] == "Beni"
    put = await api.put(f"/patients/{patient_id}", json=PATIENT)
    assert put.json()["nickname"] is None
    patched = await api.patch(f"/patients/{patient_id}", json={"nickname": "Bê"})
    assert patched.json()["nickname"] == "Bê"

    link = f"/patients/{patient_id}/users/{admin.id}"
    assert (await api.put(link)).status_code == 422
    assert (await api.put(link, json={"relationship": "other"})).status_code == 422
    assert (await api.put(link, json={"relationship": "self"})).status_code == 204
    users = (await api.get(f"/patients/{patient_id}/users")).json()
    assert [(u["id"], u["relationship"]) for u in users] == [(str(admin.id), "self")]
    by_user = (await api.get(f"/patients/users/{admin.id}")).json()
    assert [(c["id"], c["relationship"]) for c in by_user] == [(patient_id, "self")]
    assert (await api.delete(link)).status_code == 204

    assert (await api.delete(f"/patients/{patient_id}")).status_code == 204


async def test_nickname_conflict_returns_409(api, admin):
    first = await api.post("/patients", json={**NEW_PATIENT, "nickname": "Beni"})
    assert first.status_code == 201
    second = await api.post("/patients", json={**NEW_PATIENT, "nickname": "beni"})
    assert second.status_code == 409


async def test_patient_created_for_another_user(api, admin, db):
    user = await add_user(db, "caregiver@example.com")
    body = {**NEW_PATIENT, "user_id": str(user.id), "relationship": "ward"}
    created = (await api.post("/patients", json=body)).json()
    linked = (await api.get(f"/users/{user.id}/patients")).json()
    assert [(p["id"], p["relationship"]) for p in linked] == [(created["id"], "ward")]
    assert (await api.get(f"/users/{admin.id}/patients")).json() == []


# Channel users


async def test_channel_user_routes(db, api, admin):
    user = await add_user(db, "parent@example.com")
    base = f"/users/{user.id}/channels"

    link = await api.post(f"{base}/telegram/link")
    assert link.status_code == 201
    assert link.headers["Cache-Control"] == "no-store"
    assert link.json()["link"].startswith("https://t.me/unit_test_bot?start=")

    assert (await api.delete(f"{base}/telegram/token")).status_code == 204
    assert (await api.get(base)).json() == []
    assert (await api.delete(f"{base}/telegram")).status_code == 409

    await ChannelUserRepository(db).create(user.id, "telegram", "42")
    assert len((await api.get(base)).json()) == 1
    assert (await api.post(f"{base}/telegram/link")).status_code == 409
    assert (await api.delete(f"{base}/telegram")).status_code == 204


# Chat


async def test_chat_route(db, api, monkeypatch):
    user = await add_user(db)
    api.cookies.set(settings.auth_cookie_name, create_access_token(user.id))
    conversation_id = uuid4()

    async def reply(self: Any, **kwargs: Any) -> Any:
        if kwargs["conversation_id"] is not None:
            raise ValueError("Conversation not found")
        return conversation_id, "olá"

    monkeypatch.setattr(chat.ChatService, "chat", reply)
    response = await api.post("/chat", json={"message": "oi"})
    assert response.json() == {
        "conversation_id": str(conversation_id),
        "response": "olá",
    }

    missing = await api.post(
        "/chat", json={"message": "oi", "conversation_id": str(uuid4())}
    )
    assert missing.status_code == 404


# Channel messages


async def test_channel_message_route(api, monkeypatch):
    async def process(self: Any, **kwargs: Any) -> ChannelMessageResponse:
        return ChannelMessageResponse(response=kwargs["message"])

    monkeypatch.setattr(channel_message.ChannelMessageService, "process", process)
    body = {
        "channel": "telegram",
        "external_user_id": "42",
        "external_chat_id": "42",
        "external_message_id": "1",
        "message_date": 1,
        "message": "oi",
    }
    assert (await api.post("/channel-messages", json=body)).status_code == 401
    response = await api.post("/channel-messages", json=body, headers=CHANNEL_HEADERS)
    assert response.json()["response"] == "oi"


# Audio


@pytest.mark.parametrize(
    ("outcome", "status"),
    [
        (b"OggS", 200),
        (TimeoutError(), 504),
        (subprocess.TimeoutExpired("ffmpeg", 1), 504),
        (RuntimeError("x"), 502),
    ],
)
async def test_audio_route(api, monkeypatch, outcome, status):
    async def synthesize(_: str) -> bytes:
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(audio_router.audio_synthesis_service, "synthesize", synthesize)
    response = await api.post(
        "/audio/synthesize", json={"text": "oi"}, headers=CHANNEL_HEADERS
    )
    assert response.status_code == status
    if status == 200:
        assert response.headers["content-type"] == "audio/ogg"
