from uuid import uuid4

import pytest
from sqlalchemy import func, select

import scripts.seed_clinical_conditions as seed
from app.models.clinical_condition import ClinicalCondition, ConditionCategory

pytestmark = pytest.mark.anyio

BASE = "/clinical-conditions"
CATEGORIES = f"{BASE}/categories"


async def add_category(api, slug: str = "neurodevelopmental") -> dict:
    response = await api.post(CATEGORIES, json={"slug": slug, "name": "Neuro"})
    assert response.status_code == 201
    return response.json()


def condition(category_id: str, **changes) -> dict:
    return {
        "system": "CID-10",
        "code": " f84.0 ",
        "name": "Autismo infantil",
        "abbreviation": "TEA",
        "category_id": category_id,
        "guidance": "Reference text for the model.",
        **changes,
    }


async def test_category_crud(api, admin):
    category = await add_category(api)
    url = f"{CATEGORIES}/{category['id']}"

    assert [c["slug"] for c in (await api.get(CATEGORIES)).json()] == [
        "neurodevelopmental"
    ]
    assert (await api.get(url)).json()["name"] == "Neuro"

    updated = await api.put(url, json={"slug": "neuro", "name": "Neurodesenvolvimento"})
    assert updated.json()["slug"] == "neuro"

    assert (await api.delete(url)).status_code == 204
    assert (await api.get(url)).status_code == 404


async def test_category_conflicts(api, admin):
    first = await add_category(api, "anxiety")
    second = await add_category(api, "mood")

    duplicate = await api.post(CATEGORIES, json={"slug": "anxiety", "name": "X"})
    assert duplicate.status_code == 409
    taken = await api.put(
        f"{CATEGORIES}/{second['id']}", json={"slug": "anxiety", "name": "X"}
    )
    assert taken.status_code == 409

    await api.post(BASE, json=condition(first["id"]))
    in_use = await api.delete(f"{CATEGORIES}/{first['id']}")
    assert in_use.status_code == 409


async def test_condition_crud(api, admin):
    category = await add_category(api)
    created = await api.post(BASE, json=condition(category["id"]))
    assert created.status_code == 201
    body = created.json()
    url = f"{BASE}/{body['id']}"
    assert (body["system"], body["code"], body["is_active"]) == (
        "CID-10",
        "F84.0",
        True,
    )

    assert [c["code"] for c in (await api.get(BASE)).json()] == ["F84.0"]
    assert (await api.get(url)).json()["name"] == "Autismo infantil"

    put = await api.put(url, json=condition(category["id"], code="F84.5"))
    assert put.json()["code"] == "F84.5"

    patched = await api.patch(url, json={"is_active": False})
    assert patched.json()["is_active"] is False
    assert patched.json()["code"] == "F84.5"

    assert (await api.delete(url)).status_code == 204
    assert (await api.get(url)).status_code == 404


async def test_same_condition_in_each_system(api, admin):
    category = await add_category(api)
    cid10 = await api.post(BASE, json=condition(category["id"]))
    cid11 = await api.post(
        BASE, json=condition(category["id"], system="CID-11", code="6A02.0")
    )
    assert cid10.status_code == cid11.status_code == 201

    duplicate = await api.post(BASE, json=condition(category["id"], code="F84.0"))
    assert duplicate.status_code == 409
    assert "CID-10 F84.0" in duplicate.json()["detail"]

    moved = await api.patch(
        f"{BASE}/{cid11.json()['id']}", json={"system": "CID-10", "code": "F84.0"}
    )
    assert moved.status_code == 409

    # A row keeps its own code without conflict.
    own = await api.put(f"{BASE}/{cid10.json()['id']}", json=condition(category["id"]))
    assert own.status_code == 200


async def test_condition_requires_existing_category(api, admin):
    category = await add_category(api)
    missing = str(uuid4())
    assert (await api.post(BASE, json=condition(missing))).status_code == 404

    created = (await api.post(BASE, json=condition(category["id"]))).json()
    patch = await api.patch(f"{BASE}/{created['id']}", json={"category_id": missing})
    assert patch.status_code == 404


@pytest.mark.parametrize(
    "changes",
    [
        {"system": "CID-12"},
        {"code": "   "},
        {"name": ""},
    ],
)
async def test_condition_validation(api, admin, changes):
    category = await add_category(api)
    response = await api.post(BASE, json=condition(category["id"], **changes))
    assert response.status_code == 422


async def test_invalid_category_slug(api, admin):
    response = await api.post(CATEGORIES, json={"slug": "Not A Slug", "name": "X"})
    assert response.status_code == 422


async def test_patch_rejects_null_required_fields(api, admin):
    category = await add_category(api)
    created = (await api.post(BASE, json=condition(category["id"]))).json()
    response = await api.patch(f"{BASE}/{created['id']}", json={"code": None})
    assert response.status_code == 422
    assert "code cannot be null" in response.json()["detail"][0]["msg"]


async def test_missing_rows(api, admin):
    assert (await api.patch(f"{BASE}/{uuid4()}", json={"name": "X"})).status_code == 404
    assert (await api.delete(f"{BASE}/{uuid4()}")).status_code == 404
    missing_category = f"{CATEGORIES}/{uuid4()}"
    assert (await api.delete(missing_category)).status_code == 404


async def test_routes_require_admin(api):
    assert (await api.get(BASE)).status_code == 401
    assert (await api.get(CATEGORIES)).status_code == 401


async def test_seed_is_idempotent(sessionmaker, monkeypatch, capsys):
    monkeypatch.setattr(seed, "SessionLocal", sessionmaker)
    total = sum(len(group.codes) for group in seed.GROUPS)

    await seed.seed_clinical_conditions()
    output = capsys.readouterr().out
    assert output.count("Created category") == len(seed.CATEGORIES)
    assert output.count("Created CID") == total

    await seed.seed_clinical_conditions()
    output = capsys.readouterr().out
    assert "Created" not in output
    assert output.count("Skipped") == total

    async with sessionmaker() as db:
        assert await db.scalar(select(func.count(ClinicalCondition.id))) == total
        assert await db.scalar(select(func.count(ConditionCategory.id))) == len(
            seed.CATEGORIES
        )
        f840 = await db.scalar(
            select(ClinicalCondition).where(ClinicalCondition.code == "F84.0")
        )
        assert f840 is not None and f840.abbreviation == "TEA" and f840.guidance
