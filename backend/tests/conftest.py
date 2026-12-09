"""Shared by every suite: tests run on PostgreSQL only, in a disposable container.

Nothing from `app` is imported here, because each suite sets its own settings
before the app is imported.
"""

import os
from collections.abc import Iterator
from urllib.parse import urlparse
from uuid import uuid4

import pytest

POSTGRES_IMAGE = "postgres:17"


def pytest_addoption(parser: pytest.Parser) -> None:
    group = parser.getgroup("nasc database")
    group.addoption(
        "--docker-host",
        default=os.getenv("NASC_TEST_DOCKER_HOST"),
        help="Docker daemon for the test database, e.g. ssh://user@192.168.1.9 "
        "(env NASC_TEST_DOCKER_HOST). Default: local Docker.",
    )


@pytest.fixture(scope="session")
def postgres_url(request: pytest.FixtureRequest) -> Iterator[str]:
    """asyncpg URL of an empty PostgreSQL started for this test session."""
    docker_host = request.config.getoption("--docker-host")
    if docker_host:
        os.environ["DOCKER_HOST"] = docker_host
        hostname = urlparse(docker_host).hostname
        if hostname:
            os.environ["TESTCONTAINERS_HOST_OVERRIDE"] = hostname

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
        yield container.get_connection_url()
