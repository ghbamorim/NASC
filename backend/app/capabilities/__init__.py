"""Registered pipeline capabilities, in call order. Add new capabilities here."""

from app.capabilities.diagnosis.capability import DiagnosisCapability
from app.capabilities.patients.capability import PatientsCapability
from app.pipeline.capability import Capability, Stage, capability_rules

CAPABILITIES: tuple[type[Capability], ...] = (PatientsCapability, DiagnosisCapability)


def rules_for(stage: Stage) -> str:
    """Prompt blocks of every registered capability for one agent."""
    return capability_rules(CAPABILITIES, stage)
