"""Registered pipeline capabilities, in hook order. Add new capabilities here."""

from app.capabilities.children.capability import CHILDREN
from app.pipeline.capability import Capability, Stage, capability_rules

CAPABILITIES: tuple[Capability, ...] = (CHILDREN,)


def rules_for(stage: Stage) -> str:
    """Prompt blocks of every registered capability for one agent."""
    return capability_rules(CAPABILITIES, stage)
