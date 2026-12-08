from dataclasses import dataclass, field
from uuid import UUID

from pydantic_ai.messages import ModelMessage

from app.pipeline.children import RegisteredChildren


@dataclass
class PipelineContext:
    message: str
    history: list[ModelMessage]
    children: RegisteredChildren
    pending_refs: list[str] = field(default_factory=list)
    """Candidates presented in the previous assistant message, in presented order."""


@dataclass
class PipelineResult:
    message: str
    approved: bool
    mentioned_child_ids: list[UUID] = field(default_factory=list)
    presented_child_ids: list[UUID] = field(default_factory=list)
