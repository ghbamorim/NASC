from uuid import UUID, uuid4

import pytest

from app.core.exceptions import NotFoundError
from app.models.child_user import ChildUser
from app.services.child_condition import ChildConditionService
from tests.unit.conftest import add_user
from tests.unit.test_clinical_conditions import add_category, condition

pytestmark = pytest.mark.anyio


async def setup_child_and_condition(api, **condition_changes) -> tuple[dict, dict]:
    category = await add_category(api)
    created = await api.post(
        "/clinical-conditions", json=condition(category["id"], **condition_changes)
    )
    child = await api.post(
        "/children", json={"name": "Ana", "birth_date": "2018-05-10"}
    )
    return child.json(), created.json()


async def test_associate_list_and_remove(api, admin):
    child, cond = await setup_child_and_condition(api)
    url = f"/children/{child['id']}/conditions/{cond['id']}"

    added = await api.put(url)
    assert added.status_code == 200
    body = added.json()
    assert body["condition"]["code"] == "F84.0"
    assert body["created_by"]["email"] == admin.email
    assert body["created_at"]

    # Associating again keeps the original record.
    again = await api.put(url)
    assert again.json()["created_at"] == body["created_at"]

    listed = (await api.get(f"/children/{child['id']}/conditions")).json()
    assert [c["condition"]["id"] for c in listed] == [cond["id"]]

    in_use = await api.delete(f"/clinical-conditions/{cond['id']}")
    assert in_use.status_code == 409

    assert (await api.delete(url)).status_code == 204
    assert (await api.delete(url)).status_code == 404
    assert (await api.get(f"/children/{child['id']}/conditions")).json() == []
    assert (await api.delete(f"/clinical-conditions/{cond['id']}")).status_code == 204


async def test_association_errors(api, admin):
    child, cond = await setup_child_and_condition(api, is_active=False)

    missing_child = await api.put(f"/children/{uuid4()}/conditions/{cond['id']}")
    assert missing_child.status_code == 404
    missing_condition = await api.put(f"/children/{child['id']}/conditions/{uuid4()}")
    assert missing_condition.status_code == 404
    inactive = await api.put(f"/children/{child['id']}/conditions/{cond['id']}")
    assert inactive.status_code == 409
    assert (await api.get(f"/children/{uuid4()}/conditions")).status_code == 404


async def test_routes_require_admin(api, admin, db):
    from app.core.security import create_access_token
    from app.core.settings import settings

    child, cond = await setup_child_and_condition(api)
    user = await add_user(db)
    api.cookies.set(settings.auth_cookie_name, create_access_token(user.id))

    url = f"/children/{child['id']}/conditions"
    assert (await api.get(url)).status_code == 403
    assert (await api.put(f"{url}/{cond['id']}")).status_code == 403
    assert (await api.delete(f"{url}/{cond['id']}")).status_code == 403


async def test_service_lets_linked_users_manage_their_child(api, admin, db):
    child_json, cond_json = await setup_child_and_condition(api)
    child_id, condition_id = UUID(child_json["id"]), UUID(cond_json["id"])
    guardian = await add_user(db, "guardian@example.com")
    stranger = await add_user(db, "stranger@example.com")
    db.add(ChildUser(child_id=child_id, user_id=guardian.id))
    await db.flush()
    service = ChildConditionService(db)

    added = await service.add_condition(child_id, condition_id, guardian)
    assert added.created_by_user_id == guardian.id
    assert [c.condition_id for c in await service.get_conditions(child_id, guardian)]

    with pytest.raises(NotFoundError):
        await service.get_conditions(child_id, stranger)
    with pytest.raises(NotFoundError):
        await service.remove_condition(child_id, condition_id, stranger)

    await service.remove_condition(child_id, condition_id, guardian)
    assert await service.get_conditions(child_id, guardian) == []
