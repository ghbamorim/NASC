"""End-to-end patient registration and user links through the real API and database.

Formerly scripts/validate-patients.sh. No Gemini calls.
"""

from typing import Any
from uuid import uuid4

import pytest
from httpx import AsyncClient

from tests.integration.conftest import _client, _login

pytestmark = pytest.mark.anyio

MISSING = "00000000-0000-0000-0000-000000000000"


async def expect(response_awaitable: Any, status: int) -> Any:
    response = await response_awaitable
    assert response.status_code == status, response.text
    return response.json() if response.content else None


async def test_patient_registration_links_and_access(
    app: Any, admin_client: AsyncClient
) -> None:
    api = admin_client
    password = uuid4().hex

    # Caregivers
    users = []
    for n in (1, 2):
        body = {"email": f"cuidador-{uuid4().hex[:8]}-{n}@nasc.example.com",
                "password": password, "is_active": True}  # fmt: skip
        users.append(await expect(api.post("/users", json=body), 201))
    u1, u2 = (user["id"] for user in users)

    # Registration, linked on creation
    c1 = (await expect(api.post("/patients", json={
        "name": "Patient Test 1", "birth_date": "2020-05-10", "nickname": "Teste",
        "sex": "male", "race_color": "brown", "user_id": u1, "relationship": "child",
    }), 201))["id"]  # fmt: skip
    c2 = (await expect(api.post("/patients", json={
        "name": "Patient Test 2", "birth_date": "2021-08-15",
        "user_id": u1, "relationship": "ward",
    }), 201))["id"]  # fmt: skip
    listed = await expect(api.get("/patients"), 200)
    assert {c1, c2} <= {p["id"] for p in listed}
    patient = await expect(api.get(f"/patients/{c1}"), 200)
    assert (patient["name"], patient["birth_date"]) == ("Patient Test 1", "2020-05-10")

    # Without user_id the patient is linked to the logged-in administrator.
    own = (await expect(api.post("/patients", json={
        "name": "Patient Test 3", "birth_date": "2019-01-01", "relationship": "child",
    }), 201))["id"]  # fmt: skip
    owners = await expect(api.get(f"/patients/{own}/users"), 200)
    assert len(owners) == 1 and owners[0]["relationship"] == "child"
    assert owners[0]["email"].startswith("admin-")
    await expect(api.delete(f"/patients/{own}"), 204)

    # Updates
    put = await expect(api.put(f"/patients/{c1}", json={
        "name": "Nome Atualizado", "birth_date": "2020-05-10",
    }), 200)  # fmt: skip
    assert (put["name"], put["nickname"]) == ("Nome Atualizado", None)
    patched = await expect(
        api.patch(f"/patients/{c1}", json={"nickname": "Novo apelido"}), 200
    )
    assert (patched["nickname"], patched["name"], patched["birth_date"]) == (
        "Novo apelido", "Nome Atualizado", "2020-05-10",
    )  # fmt: skip
    cleared = await expect(api.patch(f"/patients/{c1}", json={"nickname": None}), 200)
    assert cleared["nickname"] is None

    # Field validation
    for body in (
        {"name": "Invalid", "birth_date": "2999-01-01", "relationship": "child"},
        {"name": "", "birth_date": "2020-01-01", "relationship": "child"},
        {"name": "Sem vínculo", "birth_date": "2020-01-01"},
        {"name": "Vínculo", "birth_date": "2020-01-01", "relationship": "other"},
    ):
        await expect(api.post("/patients", json=body), 422)
    for body in ({"name": None}, {"birth_date": None}, {"race_color": "invalid"}):
        await expect(api.patch(f"/patients/{c1}", json=body), 422)
    await expect(api.get(f"/patients/{MISSING}"), 404)

    # Links and relationships
    child, self_ = {"relationship": "child"}, {"relationship": "self"}
    await expect(api.put(f"/patients/{c1}/users/{u1}", json=child), 204)
    await expect(api.put(f"/patients/{c1}/users/{u2}", json=child), 204)
    await expect(api.put(f"/patients/{c1}/users/{u1}", json=child), 204)  # repeated
    await expect(api.put(f"/patients/{c1}/users/{u1}"), 422)  # relationship required
    # Linking again changes the relationship.
    await expect(api.put(f"/patients/{c2}/users/{u1}", json=child), 204)
    by_user = await expect(api.get(f"/users/{u1}/patients"), 200)
    assert {p["id"]: p["relationship"] for p in by_user} == {c1: "child", c2: "child"}

    # A user is at most one patient, and a patient is at most one user.
    await expect(api.put(f"/patients/{c2}/users/{u2}", json=self_), 204)
    await expect(api.put(f"/patients/{c2}/users/{u1}", json=self_), 409)
    await expect(api.put(f"/patients/{c1}/users/{u2}", json=self_), 409)
    linked = await expect(api.get(f"/patients/{c2}/users"), 200)
    assert {u["id"]: u["relationship"] for u in linked} == {u1: "child", u2: "self"}
    await expect(api.delete(f"/patients/{c2}/users/{u2}"), 204)

    caregivers = await expect(api.get(f"/patients/{c1}/users"), 200)
    assert sorted(u["id"] for u in caregivers) == sorted([u1, u2])

    await expect(api.delete(f"/patients/{c1}/users/{u2}"), 204)
    await expect(api.get(f"/patients/{c1}"), 200)
    await expect(api.get(f"/users/{u2}"), 200)
    remaining = await expect(api.get(f"/patients/{c1}/users"), 200)
    assert [u["id"] for u in remaining] == [u1]
    await expect(api.delete(f"/patients/{c1}/users/{u2}"), 404)

    # Access control
    async with _client(app) as anonymous:
        await expect(anonymous.get("/patients"), 401)
    async with _client(app) as ordinary:
        await _login(ordinary, users[0]["email"], password)
        forbidden = [
            ordinary.get("/patients"),
            ordinary.get(f"/patients/{c1}"),
            ordinary.post("/patients", json={"name": "Proibido",
                          "birth_date": "2020-01-01", "relationship": "child"}),
            ordinary.put(f"/patients/{c1}", json={"name": "Proibido",
                         "birth_date": "2020-01-01"}),
            ordinary.patch(f"/patients/{c1}", json={"name": "Proibido"}),
            ordinary.delete(f"/patients/{c1}"),
            ordinary.put(f"/patients/{c1}/users/{u2}", json=child),
            ordinary.delete(f"/patients/{c1}/users/{u1}"),
            ordinary.get(f"/patients/{c1}/users"),
            ordinary.get(f"/users/{u1}/patients"),
        ]  # fmt: skip
        for request in forbidden:
            await expect(request, 403)

    # Deletion and referential integrity
    await expect(api.delete(f"/patients/{c1}"), 204)
    await expect(api.get(f"/patients/{c1}"), 404)
    left = await expect(api.get(f"/users/{u1}/patients"), 200)
    assert [p["id"] for p in left] == [c2]
    await expect(api.delete(f"/users/{u1}"), 204)
    await expect(api.get(f"/patients/{c2}"), 200)
    assert await expect(api.get(f"/patients/{c2}/users"), 200) == []
    await expect(api.delete(f"/patients/{c2}"), 204)
    await expect(api.delete(f"/users/{u2}"), 204)
