"""Unit tests never reach real services: settings are overridden before app import.

The database is the session's PostgreSQL container (tests/conftest.py): the schema is
created from the models once, and every table is emptied after each test, so
repositories, services and routers run their real SQL.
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
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

PASSWORD = "unit-test-password"


@pytest.fixture
def anyio_backend():
    return "asyncio"


_schema_created = False


@pytest.fixture
async def sessionmaker(
    postgres_url: str,
) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    from app.models.base import Base

    global _schema_created
    # Each test has its own event loop, so connections are never pooled across tests.
    engine = create_async_engine(postgres_url, poolclass=NullPool)
    if not _schema_created:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        _schema_created = True

    yield async_sessionmaker(engine, expire_on_commit=False)

    tables = ", ".join(f'"{table.name}"' for table in Base.metadata.sorted_tables)
    async with engine.begin() as connection:
        await connection.execute(text(f"TRUNCATE {tables} CASCADE"))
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
