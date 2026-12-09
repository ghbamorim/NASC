from enum import StrEnum
from typing import Annotated
from uuid import UUID

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    ValidationInfo,
    field_validator,
)


class CodeSystem(StrEnum):
    """Stored as text: a new classification (e.g. CID-12) needs no migration."""

    CID_10 = "CID-10"
    CID_11 = "CID-11"


Slug = Annotated[
    str, Field(min_length=1, max_length=50, pattern=r"^[a-z0-9]+([_-][a-z0-9]+)*$")
]


def normalize_code(value: object) -> object:
    return value.strip().upper() if isinstance(value, str) else value


Code = Annotated[
    str, BeforeValidator(normalize_code), Field(min_length=1, max_length=20)
]


# Categories


class ConditionCategoryData(BaseModel):
    slug: Slug
    name: str = Field(min_length=1, max_length=100)


class ConditionCategoryResponse(ConditionCategoryData):
    id: UUID
    model_config = ConfigDict(from_attributes=True)


# Conditions


class BaseClinicalCondition(BaseModel):
    system: CodeSystem
    code: Code
    name: str = Field(min_length=1, max_length=255)
    abbreviation: str | None = Field(default=None, max_length=20)
    category_id: UUID
    guidance: str | None = None
    guidance_source: str | None = Field(default=None, max_length=500)
    is_active: bool = True


class ClinicalConditionCreate(BaseClinicalCondition):
    pass


class ClinicalConditionUpdate(BaseClinicalCondition):
    pass


class ClinicalConditionPatch(BaseModel):
    system: CodeSystem | None = None
    code: Code | None = None
    name: str | None = Field(default=None, min_length=1, max_length=255)
    abbreviation: str | None = Field(default=None, max_length=20)
    category_id: UUID | None = None
    guidance: str | None = None
    guidance_source: str | None = Field(default=None, max_length=500)
    is_active: bool | None = None

    @field_validator("system", "code", "name", "category_id", "is_active")
    @classmethod
    def validate_required_fields(cls, value, info: ValidationInfo):
        if value is None:
            raise ValueError(f"{info.field_name} cannot be null")
        return value


class ClinicalConditionResponse(BaseClinicalCondition):
    id: UUID
    model_config = ConfigDict(from_attributes=True)
