"""Integration tests: real FastAPI app, disposable Postgres (testcontainers), real Gemini.

The app reads settings and creates its DB engine at import time, so every `app.*`
import happens inside fixtures, after the container is up and DATABASE_URL is set.
Settings come from backend/.env.test, so tests never share Gemini quota with dev.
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

from tests.integration.evals import MotherFactory, PatientSeed

BACKEND_DIR = Path(__file__).resolve().parents[2]
os.environ["NASC_ENV_FILE"] = ".env.test"
POSTGRES_IMAGE = "postgres:17"


def pytest_addoption(parser: pytest.Parser) -> None:
    group = parser.getgroup("nasc integration")
    group.addoption(
        "--docker-host",
        default=os.getenv("NASC_TEST_DOCKER_HOST"),
        help="Docker daemon for the test database, e.g. ssh://user@192.168.1.9 "
        "(env NASC_TEST_DOCKER_HOST). Default: local Docker.",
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
    """Create, through the API, a mother linked to the given patients; returns her
    authenticated client."""
    clients: list[AsyncClient] = []

    async def create(patients: list[PatientSeed]) -> AsyncClient:
        email, password = f"mae-{uuid4().hex[:8]}@nasc.example.com", uuid4().hex
        response = await admin_client.post(
            "/users", json={"email": email, "password": password, "is_active": True}
        )
        assert response.status_code == 201, response.text
        user_id = response.json()["id"]
        for seed in patients:
            response = await admin_client.post(
                "/patients",
                json={
                    "name": seed.name,
                    "birth_date": seed.birth_date.isoformat(),
                    "nickname": seed.nickname,
                    "sex": seed.sex,
                },
            )
            assert response.status_code == 201, response.text
            patient_id = response.json()["id"]
            response = await admin_client.put(f"/patients/{patient_id}/users/{user_id}")
            assert response.status_code == 204, response.text
        client = _client(app)
        clients.append(client)
        await _login(client, email, password)
        return client

    yield create
    for client in clients:
        await client.aclose()


@pytest.fixture(scope="session")
def judge_model(database_url: str) -> Any:
    """Same models, queue and cooldowns as the app agents."""
    from app.core.gemini import gemini_model, providers
    from app.core.model_cooldown import CooldownFallbackModel
    from app.core.settings import settings

    return CooldownFallbackModel(
        *[
            gemini_model(name, key)
            for name in settings.gemini_chat_models
            for key in range(len(providers))
        ]
    )


@pytest.fixture(scope="session")
def judge_settings(database_url: str) -> Any:
    from app.core.settings import settings

    return {"request_timeout": settings.gemini_chat_model_timeout_seconds}
