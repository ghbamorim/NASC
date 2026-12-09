"""Registered pipeline capabilities, in hook order. Add new capabilities here."""

from app.capabilities.patients.capability import PATIENTS
from app.pipeline.capability import Capability, Stage, capability_rules

CAPABILITIES: tuple[Capability, ...] = (PATIENTS,)


def rules_for(stage: Stage) -> str:
    """Prompt blocks of every registered capability for one agent."""
    return capability_rules(CAPABILITIES, stage)
