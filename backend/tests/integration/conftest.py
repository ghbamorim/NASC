"""Integration tests: real FastAPI app, disposable Postgres (testcontainers), real Gemini.

The app reads settings and creates its DB engine at import time, so every `app.*`
import happens inside fixtures, after the container is up and DATABASE_URL is set.
Gemini settings and keys come from backend/.env.
"""

import os
import sys
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from tests.integration.evals import ChildSeed, MotherFactory

BACKEND_DIR = Path(__file__).resolve().parents[2]
POSTGRES_IMAGE = "postgres:17"
DEFAULT_JUDGE_MODELS = "gemini-3.8-flash,gemini-3.6-flash"


def pytest_addoption(parser: pytest.Parser) -> None:
    group = parser.getgroup("nasc integration")
    group.addoption(
        "--docker-host",
        default=os.getenv("NASC_TEST_DOCKER_HOST"),
        help="Docker daemon for the test database, e.g. ssh://user@192.168.1.9 "
        "(env NASC_TEST_DOCKER_HOST). Default: local Docker.",
    )
    group.addoption(
        "--judge-models",
        default=os.getenv("NASC_TEST_JUDGE_MODELS", DEFAULT_JUDGE_MODELS),
        help="Comma-separated Gemini models that grade responses; the first is "
        "primary, the others are fallbacks (env NASC_TEST_JUDGE_MODELS).",
    )


@pytest.fixture(scope="session")
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(scope="session")
def database_url(request: pytest.FixtureRequest) -> Iterator[str]:
    if "app.core.settings" in sys.modules:
        pytest.fail("app settings were imported before the test database started")

    docker_host = request.config.getoption("--docker-host")
    if docker_host:
        os.environ["DOCKER_HOST"] = docker_host
        hostname = urlparse(docker_host).hostname
        if hostname:
            os.environ["TESTCONTAINERS_HOST_OVERRIDE"] = hostname
    os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")

    from testcontainers.community.postgres import PostgresContainer

    with PostgresContainer(
        POSTGRES_IMAGE,
        username="nasc_test",
        password=uuid4().hex,
        dbname="nasc_test",
        driver="asyncpg",
        # testcontainers defaults to the system `ssh` binary for ssh:// hosts, whose
        # `docker exec` stream never closes on Windows and hangs the readiness check.
        docker_client_kw=(
            {"use_ssh_client": False}
            if docker_host and docker_host.startswith("ssh://")
            else None
        ),
    ) as container:
        url = container.get_connection_url()
        os.environ["DATABASE_URL"] = url
        _run_migrations()
        yield url


def _run_migrations() -> None:
    from alembic import command
    from alembic.config import Config

    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    command.upgrade(config, "head")


@pytest.fixture(scope="session")
async def app(database_url: str) -> AsyncIterator[Any]:
    from app.core.dependencies.database import engine
    from app.main import app as fastapi_app

    yield fastapi_app
    await engine.dispose()


def _client(app: Any) -> AsyncClient:
    return AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver", timeout=600
    )


async def _login(client: AsyncClient, email: str, password: str) -> None:
    response = await client.post("/auth", json={"email": email, "password": password})
    assert response.status_code == 204, response.text


@pytest.fixture(scope="session")
async def admin_client(app: Any) -> AsyncIterator[AsyncClient]:
    from app.core.dependencies.database import SessionLocal
    from app.core.security import hash_password
    from app.models.user import User

    email, password = f"admin-{uuid4().hex[:8]}@nasc.example.com", uuid4().hex
    async with SessionLocal() as db, db.begin():
        db.add(
            User(
                email=email,
                password_hash=await hash_password(password),
                is_admin=True,
                is_active=True,
            )
        )
    async with _client(app) as client:
        await _login(client, email, password)
        yield client


@pytest.fixture
async def mother_factory(
    app: Any, admin_client: AsyncClient
) -> AsyncIterator[MotherFactory]:
    """Create, through the API, a mother linked to the given children; returns her
    authenticated client."""
    clients: list[AsyncClient] = []

    async def create(children: list[ChildSeed]) -> AsyncClient:
        email, password = f"mae-{uuid4().hex[:8]}@nasc.example.com", uuid4().hex
        response = await admin_client.post(
            "/users", json={"email": email, "password": password, "is_active": True}
        )
        assert response.status_code == 201, response.text
        user_id = response.json()["id"]
        for seed in children:
            response = await admin_client.post(
                "/children",
                json={
                    "name": seed.name,
                    "birth_date": seed.birth_date.isoformat(),
                    "nickname": seed.nickname,
                    "sex": seed.sex,
                },
            )
            assert response.status_code == 201, response.text
            child_id = response.json()["id"]
            response = await admin_client.put(f"/children/{child_id}/users/{user_id}")
            assert response.status_code == 204, response.text
        client = _client(app)
        clients.append(client)
        await _login(client, email, password)
        return client

    yield create
    for client in clients:
        await client.aclose()


@pytest.fixture(scope="session")
def judge_model(request: pytest.FixtureRequest, database_url: str) -> Any:
    """Same fallback policy as the app agents: next model on API error or timeout."""
    from pydantic_ai.exceptions import ModelAPIError
    from pydantic_ai.models.fallback import FallbackModel
    from pydantic_ai.models.google import GoogleModel

    from app.core.gemini import provider

    names = [
        name.strip()
        for name in str(request.config.getoption("--judge-models")).split(",")
        if name.strip()
    ]
    if not names:
        pytest.fail("--judge-models must list at least one model")
    primary, *fallbacks = [GoogleModel(name, provider=provider) for name in names]
    if not fallbacks:
        return primary
    return FallbackModel(primary, *fallbacks, fallback_on=(ModelAPIError, TimeoutError))


@pytest.fixture(scope="session")
def judge_settings(database_url: str) -> Any:
    from app.core.settings import settings

    return {"request_timeout": settings.gemini_chat_model_timeout_seconds}
