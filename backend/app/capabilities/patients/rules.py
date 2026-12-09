"""Deterministic rules of the registered-patients capability.

They work on PatientSelection, the capability's part of the interpretation, and return
a new selection plus a reason when they change it.
"""

import re
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from pydantic_ai.messages import ModelMessage

from app.capabilities.patients.records import RegisteredPatients, normalize_text

REF_PATTERN = re.compile(r"\bpatient_\d+\b", re.IGNORECASE)

OPTION_WORDS = {
    "um": 1, "uma": 1, "primeiro": 1, "primeira": 1,
    "dois": 2, "duas": 2, "segundo": 2, "segunda": 2,
    "tres": 3, "terceiro": 3, "terceira": 3,
    "quatro": 4, "quarto": 4, "quarta": 4,
    "cinco": 5, "quinto": 5, "quinta": 5,
}  # fmt: skip
OPTION_PATTERN = re.compile(
    r"^(?:(?:e|eh|quero|a|o|opcao|numero|num|n|no)\s+)*"
    r"(\d+|" + "|".join(OPTION_WORDS) + r")$"
)


class PatientReference(StrEnum):
    NONE = "none"
    IDENTIFIED = "identified"
    ALL = "all"
    AMBIGUOUS = "ambiguous"
    NOT_REGISTERED = "not_registered"


class PatientSelection(BaseModel):
    """The patients part of an interpretation."""

    model_config = ConfigDict(extra="ignore")

    patient_reference: PatientReference
    patient_refs: list[str] = Field(default_factory=list)

    @classmethod
    def of(cls, interpretation: BaseModel) -> "PatientSelection":
        return cls.model_validate(interpretation.model_dump())

    def fields(self) -> dict[str, Any]:
        return {
            "patient_reference": self.patient_reference,
            "patient_refs": self.patient_refs,
        }


type Change = tuple[PatientSelection, str] | None


def check_selection(
    selection: PatientSelection, patients: RegisteredPatients
) -> list[str]:
    refs = selection.patient_refs
    issues: list[str] = []
    unknown = [ref for ref in refs if ref not in patients.refs]
    if unknown:
        issues.append(f"patient_refs not registered: {', '.join(unknown)}")
    if len(set(refs)) != len(refs):
        issues.append("patient_refs contains duplicates")
    reference = selection.patient_reference
    if reference in (PatientReference.IDENTIFIED, PatientReference.AMBIGUOUS):
        if not refs:
            issues.append(f"patient_reference '{reference}' requires patient_refs")
    elif refs:
        issues.append(f"patient_reference '{reference}' must have empty patient_refs")
    return issues


def history_text(history: list[ModelMessage]) -> str:
    texts: list[str] = []
    for message in history:
        for part in message.parts:
            content = getattr(part, "content", None)
            if isinstance(content, str):
                texts.append(content)
    return " ".join(texts)


def selected_option(message: str) -> int | None:
    """Option number when the whole message is a selection like "3" or "a segunda"."""
    match = OPTION_PATTERN.match(normalize_text(message))
    if match is None:
        return None
    value = match.group(1)
    return int(value) if value.isdigit() else OPTION_WORDS[value]


def resolve_option_selection(
    message: str, pending: list[str], patients: RegisteredPatients
) -> Change:
    """A bare option number refers to the options last shown, never to registry
    order. A number with no matching option requires asking again."""
    option = selected_option(message)
    if option is None:
        return None
    if 1 <= option <= len(pending):
        return (
            PatientSelection(
                patient_reference=PatientReference.IDENTIFIED,
                patient_refs=[pending[option - 1]],
            ),
            f"the user selected option {option} of pending_clarification",
        )
    return (
        PatientSelection(
            patient_reference=PatientReference.AMBIGUOUS,
            patient_refs=pending or patients.refs,
        ),
        f"option {option} matches no option currently offered, so the user must choose "
        + "again",
    )


def require_patient_evidence(
    selection: PatientSelection,
    message: str,
    history: list[ModelMessage],
    pending: list[str],
    patients: RegisteredPatients,
) -> Change:
    """An identified patient must be named in the message or the conversation, or be
    an option the user was just asked to choose from. Otherwise ask to confirm."""
    if selection.patient_reference != PatientReference.IDENTIFIED:
        return None
    evidenced = (
        patients.named_in(message)
        | patients.named_in(history_text(history))
        | set(pending)
        | patients.self_refs  # the user is that patient, so it needs no naming
    )
    missing = [ref for ref in selection.patient_refs if ref not in evidenced]
    if not missing:
        return None
    return (
        PatientSelection(
            patient_reference=PatientReference.AMBIGUOUS, patient_refs=missing
        ),
        "confirmation required because the child was not named in this conversation",
    )


def single_patient(selection: PatientSelection, patients: RegisteredPatients) -> Change:
    """With only one registered patient there is nothing to clarify."""
    if (
        len(patients.refs) != 1
        or selection.patient_reference != PatientReference.AMBIGUOUS
    ):
        return None
    return (
        PatientSelection(
            patient_reference=PatientReference.IDENTIFIED, patient_refs=patients.refs
        ),
        "only one child is registered, so no confirmation is needed",
    )


def registry_order(
    selection: PatientSelection, patients: RegisteredPatients
) -> PatientSelection:
    """Clarification options always follow registry order, not model order."""
    chosen = set(selection.patient_refs)
    ordered = [ref for ref in patients.refs if ref in chosen]
    return selection.model_copy(update={"patient_refs": ordered})


def allowed_mentions(
    selection: PatientSelection, patients: RegisteredPatients
) -> set[str]:
    # The user may always be addressed: a self patient is the person talking.
    match selection.patient_reference:
        case PatientReference.IDENTIFIED:
            return set(selection.patient_refs) | patients.self_refs
        case PatientReference.ALL | PatientReference.NOT_REGISTERED:
            return set(patients.refs)
        case _:
            return patients.self_refs


def mentioned_refs(
    message: str, declared: list[str], patients: RegisteredPatients
) -> set[str]:
    """Patients the message refers to: declared by the model or named in the text."""
    return (set(declared) & set(patients.refs)) | patients.named_in(message)


def check_mentions(
    message: str,
    mentioned: list[str],
    selection: PatientSelection,
    patients: RegisteredPatients,
) -> list[str]:
    issues: list[str] = []
    if REF_PATTERN.search(message):
        issues.append("Message exposes an internal child reference")
    declared = set(mentioned)
    unknown = declared - set(patients.refs)
    if unknown:
        issues.append(f"Declared children not registered: {', '.join(sorted(unknown))}")
    # Names are detected by code, so a named patient counts as mentioned even when the
    # model forgot to declare it; the declaration covers descriptions without names.
    not_allowed = mentioned_refs(message, mentioned, patients) - allowed_mentions(
        selection, patients
    )
    if not_allowed:
        issues.append(
            f"Message mentions children outside the interpretation "
            f"'{selection.patient_reference}': "
            + ", ".join(patients.get(ref).name for ref in sorted(not_allowed))
        )
    return issues


def render_options(
    message: str, selection: PatientSelection, patients: RegisteredPatients
) -> str:
    """Clarification options are rendered by code so their order is exact."""
    if selection.patient_reference != PatientReference.AMBIGUOUS:
        return message
    refs = selection.patient_refs
    if len(refs) == 1:
        options = f"• {patients.describe(refs[0])}"
    else:
        options = "\n".join(
            f"{number}. {patients.describe(ref)}"
            for number, ref in enumerate(refs, start=1)
        )
    return f"{message.rstrip()}\n\n{options}"
