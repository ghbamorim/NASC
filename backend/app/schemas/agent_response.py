from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class AgentResponseType(StrEnum):
    GENERAL = "general"
    LINKED_CHILDREN = "linked_children"


class AgentResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: AgentResponseType
    message: str = Field(min_length=1)
    child_ids: list[UUID] = Field(default_factory=list)
