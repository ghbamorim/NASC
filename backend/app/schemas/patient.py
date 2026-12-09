from datetime import date
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.patient import RaceColor, Sex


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
    pass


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
