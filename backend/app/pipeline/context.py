from dataclasses import dataclass, field
from typing import Any

from pydantic_ai.messages import ModelMessage

from app.pipeline.capability import CapabilityTurn


@dataclass
class PipelineContext:
    message: str
    history: list[ModelMessage]
    turns: list[CapabilityTurn] = field(default_factory=list)
    """Registered capabilities, loaded for this turn."""


@dataclass
class PipelineResult:
    message: str
    approved: bool
    state: dict[str, Any] = field(default_factory=dict)
    """Per-capability state to persist with the reply, by capability name."""
    response_type: str = "general"
