from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select

import scripts.seed_patients as seed
from app.models.patient import Patient
from app.models.patient_user import PatientUser
from tests.unit.conftest import add_user

pytestmark = pytest.mark.anyio


async def test_seed_without_admin(sessionmaker, monkeypatch, capsys):
    monkeypatch.setattr(seed, "SessionLocal", sessionmaker)
    await seed.seed_patients()
    assert "No administrator found" in capsys.readouterr().out


async def test_seed_links_patient_to_oldest_admin(sessionmaker, monkeypatch, capsys):
    monkeypatch.setattr(seed, "SessionLocal", sessionmaker)
    async with sessionmaker() as db, db.begin():
        newer = await add_user(db, "newer@example.com", is_admin=True)
        older = await add_user(db, "older@example.com", is_admin=True)
        newer.created_at = datetime(2026, 2, 1, tzinfo=UTC)
        older.created_at = datetime(2026, 1, 1, tzinfo=UTC)

    await seed.seed_patients()
    assert "Created patient" in capsys.readouterr().out
    await seed.seed_patients()
    assert "already exists" in capsys.readouterr().out

    async with sessionmaker() as db:
        assert await db.scalar(select(func.count()).select_from(Patient)) == 1
        links = (await db.scalars(select(PatientUser))).all()
        assert [link.user_id for link in links] == [older.id]
