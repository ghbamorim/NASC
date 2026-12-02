from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class AgentResponseType(StrEnum):
    GENERAL = "general"
    LINKED_CHILDREN = "linked_children"
    CLINICAL_CONDITIONS = "clinical_conditions"
    CHILD_DIAGNOSES = "child_diagnoses"
    CLINICAL_PROPOSAL = "clinical_proposal"


class AgentResponse(BaseModel):
    type: AgentResponseType
    message: str = Field(min_length=1)

    model_config = ConfigDict(extra="forbid")
