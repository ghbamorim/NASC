from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

import pytest

from app.core.exceptions import ConflictError, NotFoundError
from app.models.patient_user import PatientRelationship
from app.repositories.channel_conversation import ChannelConversationRepository
from app.repositories.channel_link_token import ChannelLinkTokenRepository
from app.repositories.channel_user import ChannelUserRepository
from app.repositories.conversation import ConversationRepository
from app.schemas.patient import PatientCreate, PatientPatch, PatientUpdate
from app.schemas.user import UserCreate, UserPatch
from app.services.channel_link_token import ChannelLinkTokenService
from app.services.channel_user import ChannelUserService
from app.services.patient import PatientService
from app.services.user import UserService
from tests.unit.conftest import add_user

pytestmark = pytest.mark.anyio


async def test_user_service(db):
    service = UserService(db)
    user = await service.create_user(UserCreate(email="a@example.com", password="x"))
    assert await service.get_user(user.id) is user
    assert await service.get_users() == [user]
    assert await service.get_user_by_email("a@example.com") is user

    await service.update_user(user.id, UserPatch(is_active=True))
    assert user.is_active

    await service.delete_user(user.id)
    await db.flush()
    with pytest.raises(NotFoundError):
        await service.get_user(user.id)
    with pytest.raises(NotFoundError):
        await service.get_user_by_email("a@example.com")


CHILD = PatientRelationship.CHILD
SELF = PatientRelationship.SELF


async def new_patient(service: PatientService, nickname: str | None = None):
    """A patient created by its own new user, so tests choose every other link."""
    owner = await add_user(service.db, f"{uuid4()}@example.com")
    return await service.create_patient(
        PatientCreate(
            name="Ana",
            birth_date=date(2020, 1, 1),
            nickname=nickname,
            relationship=CHILD,
        ),
        owner,
    )


async def test_patient_service_crud_and_links(db):
    service = PatientService(db)
    user = await add_user(db)
    patient = await new_patient(service, "Aninha")

    assert await service.get_patient(patient.id) is patient
    assert await service.get_patients() == [patient]

    link = await service.link_user(patient.id, user.id, CHILD)
    assert await service.link_user(patient.id, user.id, SELF) is link
    assert link.relationship == SELF
    assert (user, "self") in await service.get_users_by_patient(patient.id)
    assert await service.get_patients_by_user(user.id) == [(patient, "self")]

    await service.update_patient(patient.id, PatientPatch(name="Ana Clara"))
    await service.update_patient(patient.id, PatientPatch(nickname="Cacá"))
    await service.update_patient(
        patient.id, PatientUpdate(name="Ana Clara", birth_date=date(2020, 1, 1))
    )
    assert patient.nickname is None

    await service.unlink_user(patient.id, user.id)
    assert await service.get_patients_by_user(user.id) == []

    await service.delete_patient(patient.id)
    await db.flush()
    with pytest.raises(NotFoundError):
        await service.get_patient(patient.id)


async def test_patient_service_rejects_duplicate_nickname_for_a_user(db):
    service = PatientService(db)
    user = await add_user(db)
    first = await new_patient(service, "Aninha")
    second = await new_patient(service, " ANINHA ")
    third = await new_patient(service, "Bia")
    await service.link_user(first.id, user.id, CHILD)
    await service.link_user(third.id, user.id, CHILD)

    with pytest.raises(ConflictError):
        await service.link_user(second.id, user.id, CHILD)
    with pytest.raises(ConflictError):
        await service.update_patient(third.id, PatientPatch(nickname="aninha"))


async def test_patient_service_missing_records(db):
    service = PatientService(db)
    patient = await new_patient(service)
    with pytest.raises(NotFoundError):
        await service.link_user(uuid4(), uuid4(), CHILD)
    with pytest.raises(NotFoundError):
        await service.link_user(patient.id, uuid4(), CHILD)
    with pytest.raises(NotFoundError):
        await service.unlink_user(patient.id, uuid4())
    with pytest.raises(NotFoundError):
        await service.get_users_by_patient(uuid4())
    with pytest.raises(NotFoundError):
        await service.get_patients_by_user(uuid4())


async def test_patient_is_created_linked_to_given_or_current_user(db):
    service = PatientService(db)
    admin = await add_user(db, "admin@example.com", is_admin=True)
    caregiver = await add_user(db, "caregiver@example.com")
    data = {"name": "Ana", "birth_date": date(2020, 1, 1)}

    own = await service.create_patient(PatientCreate(**data, relationship=SELF), admin)
    ward = await service.create_patient(
        PatientCreate(
            **data, user_id=caregiver.id, relationship=PatientRelationship.WARD
        ),
        admin,
    )

    assert await service.get_patients_by_user(admin.id) == [(own, "self")]
    assert await service.get_patients_by_user(caregiver.id) == [(ward, "ward")]
    with pytest.raises(NotFoundError):
        await service.create_patient(
            PatientCreate(**data, user_id=uuid4(), relationship=CHILD), admin
        )


async def test_self_link_is_unique_per_user_and_patient(db):
    service = PatientService(db)
    user = await add_user(db, "self@example.com")
    other = await add_user(db, "other@example.com")
    first = await new_patient(service, "Bia")
    second = await new_patient(service, "Cacá")

    await service.link_user(first.id, user.id, SELF)
    # Repeating the same self link is not a conflict.
    await service.link_user(first.id, user.id, SELF)

    with pytest.raises(ConflictError, match="already linked as a patient"):
        await service.link_user(second.id, user.id, SELF)
    with pytest.raises(ConflictError, match="linked to a user as self"):
        await service.link_user(first.id, other.id, SELF)

    # Any other relationship stays allowed alongside a self link.
    await service.link_user(second.id, user.id, PatientRelationship.SIBLING)
    await service.link_user(first.id, other.id, PatientRelationship.GRANDCHILD)


async def test_link_token_generate_and_consume(db):
    user = await add_user(db)
    service = ChannelLinkTokenService(db, expire_minutes=5)

    old = await service.generate(user.id, "telegram")
    token = await service.generate(user.id, "telegram")
    assert await service.consume(old, "telegram") is None
    assert await service.consume(token, "whatsapp") is None
    assert await service.consume("unknown", "telegram") is None

    consumed = await service.consume(token, "telegram")
    assert consumed is not None and consumed.user_id == user.id
    assert await service.consume(token, "telegram") is None


async def test_link_token_generate_rejects_invalid_users(db):
    service = ChannelLinkTokenService(db)
    inactive = await add_user(db, "inactive@example.com", is_active=False)
    linked = await add_user(db, "linked@example.com")
    await ChannelUserRepository(db).create(linked.id, "telegram", "42")

    with pytest.raises(ValueError, match="User not found"):
        await service.generate(uuid4(), "telegram")
    with pytest.raises(ValueError, match="inactive"):
        await service.generate(inactive.id, "telegram")
    with pytest.raises(ValueError, match="already linked"):
        await service.generate(linked.id, "telegram")


async def test_link_token_consume_rejects_inactive_user(db):
    user = await add_user(db)
    service = ChannelLinkTokenService(db)
    token = await service.generate(user.id, "telegram")
    user.is_active = False
    assert await service.consume(token, "telegram") is None


async def test_link_token_revoke(db):
    user = await add_user(db)
    service = ChannelLinkTokenService(db)
    token = await service.generate(user.id, "telegram")
    await service.revoke(user.id, "telegram")
    assert await service.consume(token, "telegram") is None


async def test_channel_user_link_and_unlink(db):
    user = await add_user(db)
    other = await add_user(db, "other@example.com")
    tokens = ChannelLinkTokenService(db)
    service = ChannelUserService(db)

    with pytest.raises(ValueError, match="Invalid or expired"):
        await service.link("telegram", "42", "bad-token")

    channel_user = await service.link(
        "telegram", "42", await tokens.generate(user.id, "telegram")
    )
    assert await service.get_by_user(user.id, "telegram") is channel_user
    assert await service.get_by_external_user("telegram", "42") is channel_user
    assert await service.list_by_user(user.id) == [channel_user]

    with pytest.raises(ValueError, match="External account already linked"):
        await service.link(
            "telegram", "42", await tokens.generate(other.id, "telegram")
        )

    conversation = await ConversationRepository(db).create(user.id)
    await ChannelConversationRepository(db).create(
        channel_user.id, "42", conversation.id
    )
    await service.unlink(user.id, "telegram")
    assert await service.get_by_user(user.id, "telegram") is None

    with pytest.raises(ValueError, match="not linked"):
        await service.unlink(user.id, "telegram")


async def test_channel_user_link_rejects_user_already_linked(db):
    user = await add_user(db)
    await ChannelUserRepository(db).create(user.id, "telegram", "1")
    # A token issued before the link was made.
    await ChannelLinkTokenRepository(db).create(
        user.id,
        "telegram",
        ChannelLinkTokenService.hash_token("early"),
        datetime.now(UTC) + timedelta(minutes=5),
    )
    with pytest.raises(ValueError, match="User already linked"):
        await ChannelUserService(db).link("telegram", "2", "early")


async def test_channel_user_unlink_detects_concurrent_change(db, monkeypatch):
    user = await add_user(db)
    channel_user = await ChannelUserRepository(db).create(user.id, "telegram", "42")
    service = ChannelUserService(db)
    replacement = await ChannelUserRepository(db).create(
        (await add_user(db, "x@example.com")).id, "telegram", "43"
    )
    answers = iter([channel_user, replacement])

    async def get_by_user(**_):
        return next(answers)

    monkeypatch.setattr(service.channel_user_repository, "get_by_user", get_by_user)
    with pytest.raises(ValueError, match="Channel link has changed"):
        await service.unlink(user.id, "telegram")
