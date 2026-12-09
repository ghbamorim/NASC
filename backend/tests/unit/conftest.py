"""Unit tests never reach real services: settings are overridden before app import.

The database is an in-memory SQLite with stand-ins for the PostgreSQL advisory-lock
functions, so repositories, services and routers run their real SQL.
"""

import os
from collections.abc import AsyncIterator
from typing import Any

import pytest

os.environ.update(
    {
        "NASC_ENV_FILE": ".env.unit-tests-do-not-create",
        "DATABASE_URL": "postgresql+asyncpg://unit:unit@localhost:1/unit",
        "JWT_SECRET_KEY": "unit-test-secret-with-at-least-32-bytes",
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

from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import StaticPool

PASSWORD = "unit-test-password"


@pytest.fixture
def anyio_backend():
    return "asyncio"


def utc_datetimes(target: Any, *_: Any) -> None:
    """SQLite drops time zones; restore UTC on load like PostgreSQL returns it."""
    from datetime import UTC, datetime

    from sqlalchemy import inspect
    from sqlalchemy.orm.attributes import set_committed_value

    state = inspect(target)
    for attribute in state.mapper.column_attrs:
        value = state.dict.get(attribute.key)
        if isinstance(value, datetime) and value.tzinfo is None:
            set_committed_value(target, attribute.key, value.replace(tzinfo=UTC))


@pytest.fixture(scope="session", autouse=True)
def sqlite_returns_utc() -> None:
    from app.models.base import Base

    event.listen(Base, "load", utc_datetimes, propagate=True)
    event.listen(Base, "refresh", utc_datetimes, propagate=True)


@pytest.fixture
async def sessionmaker() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    from app.models.base import Base

    engine = create_async_engine(
        "sqlite+aiosqlite://",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine.sync_engine, "connect")
    def register_postgres_functions(connection: Any, _: Any) -> None:
        connection.create_function("pg_advisory_xact_lock", 1, lambda _: None)
        connection.create_function("hashtextextended", 2, lambda *_: 0)

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


@pytest.fixture
async def db(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    async with sessionmaker() as session:
        yield session


async def add_user(
    db: AsyncSession,
    email: str = "user@example.com",
    *,
    is_active: bool = True,
    is_admin: bool = False,
) -> Any:
    from app.core.security import hash_password
    from app.models.user import User

    user = User(
        email=email,
        password_hash=await hash_password(PASSWORD),
        is_active=is_active,
        is_admin=is_admin,
    )
    db.add(user)
    await db.flush()
    return user


@pytest.fixture
async def api(db: AsyncSession) -> AsyncIterator[AsyncClient]:
    """The real app, with every request sharing the test session."""
    from app.core.dependencies.database import get_db
    from app.main import app

    async def override_db() -> AsyncIterator[AsyncSession]:
        yield db
        await db.flush()  # what the real dependency's commit would write

    app.dependency_overrides[get_db] = override_db
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        yield client
    app.dependency_overrides.clear()


@pytest.fixture
async def admin(db: AsyncSession, api: AsyncClient) -> Any:
    """An active administrator whose session cookie is set on `api`."""
    from app.core.security import create_access_token
    from app.core.settings import settings

    user = await add_user(db, "admin@example.com", is_admin=True)
    api.cookies.set(settings.auth_cookie_name, create_access_token(user.id))
    return user
