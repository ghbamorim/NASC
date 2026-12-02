from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class BaseClinicalCondition(BaseModel):
    code: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=255)


class ClinicalConditionCreate(BaseClinicalCondition):
    pass


class ClinicalConditionResponse(BaseClinicalCondition):
    id: UUID
    model_config = ConfigDict(from_attributes=True)
