from datetime import date
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.patient import RaceColor, Sex
from app.models.patient_user import PatientRelationship
from app.schemas.user import UserResponse


class BasePatient(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    birth_date: date
    nickname: str | None = Field(default=None, max_length=100)
    sex: Sex | None = None
    race_color: RaceColor | None = None

    @field_validator("birth_date")
    @classmethod
    def validate_birth_date(cls, value: date) -> date:
        if value > date.today():
            raise ValueError("Birth date cannot be in the future")
        return value


class PatientCreate(BasePatient):
    user_id: UUID | None = None
    """User to link the new patient to; the logged-in user when omitted."""
    relationship: PatientRelationship


LINK_FIELDS = {"user_id", "relationship"}


class PatientUpdate(BasePatient):
    pass


class PatientPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    birth_date: date | None = None
    nickname: str | None = Field(default=None, max_length=100)
    sex: Sex | None = None
    race_color: RaceColor | None = None

    @field_validator("name", "birth_date")
    @classmethod
    def validate_required_fields(cls, value):
        if value is None:
            raise ValueError("Field cannot be null")
        return value

    @field_validator("birth_date")
    @classmethod
    def validate_birth_date(cls, value: date) -> date:
        if value > date.today():
            raise ValueError("Birth date cannot be in the future")
        return value


class PatientResponse(BasePatient):
    id: UUID
    model_config = ConfigDict(from_attributes=True)

    @property
    def age(self) -> int:
        today = date.today()
        return (
            today.year
            - self.birth_date.year
            - ((today.month, today.day) < (self.birth_date.month, self.birth_date.day))
        )


class PatientUserLink(BaseModel):
    relationship: PatientRelationship


class LinkedPatientResponse(PatientResponse):
    relationship: PatientRelationship

    @classmethod
    def of(cls, patient: object, relationship: str) -> "LinkedPatientResponse":
        data = PatientResponse.model_validate(patient).model_dump()
        return cls.model_validate(data | {"relationship": relationship})


class LinkedUserResponse(UserResponse):
    relationship: PatientRelationship

    @classmethod
    def of(cls, user: object, relationship: str) -> "LinkedUserResponse":
        data = UserResponse.model_validate(user).model_dump()
        return cls.model_validate(data | {"relationship": relationship})
