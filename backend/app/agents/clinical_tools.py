import logging
from typing import Any
from uuid import UUID

from pydantic_ai import ModelRetry, RunContext

from app.agents.dependencies import NascDependencies
from app.core.exceptions import ClinicalBlockError, NotFoundError
from app.schemas.child_diagnosis import (
    BaseChildDiagnosis,
    ChildDiagnosisCreate,
    ChildDiagnosisResponse,
    ChildDiagnosisRevision,
)
from app.schemas.child_resolution import ClinicalIntent
from app.schemas.clinical_block import ClinicalBlockReason
from app.schemas.clinical_condition import ClinicalConditionResponse

logger = logging.getLogger("uvicorn.error")


def handle_clinical_block(
    deps: NascDependencies,
    error: ClinicalBlockError,
) -> ModelRetry:
    deps.record_clinical_block(error.reason)

    logger.warning(
        "CLINICAL_OPERATION_BLOCKED reason=%s",
        error.reason.value,
    )

    return ModelRetry(
        f"Clinical operation blocked: {error.reason.value}. "
        "Do not retry the operation with modified data. "
        "Do not attempt another clinical operation during this run. "
        "Inform the caregiver about the restriction."
    )


def validate_clinical_blocks(
    deps: NascDependencies,
) -> None:
    if deps.has_clinical_blocks():
        raise ModelRetry(
            "A clinical operation has been blocked during this run. "
            "Do not attempt another clinical operation. "
            "Inform the caregiver and request clarification if necessary."
        )


def validate_clinical_intent(
    deps: NascDependencies,
    expected_intent: ClinicalIntent,
) -> None:
    validate_clinical_blocks(deps)

    if deps.clinical_information.intent != expected_intent:
        raise handle_clinical_block(
            deps,
            ClinicalBlockError(
                ClinicalBlockReason.CLINICAL_INTENT_MISMATCH,
            ),
        )


def validate_clinical_information(
    deps: NascDependencies,
    data: BaseChildDiagnosis,
    previous: ChildDiagnosisResponse | None = None,
) -> None:
    validate_clinical_blocks(deps)

    information = deps.clinical_information

    fields = (
        "support_level",
        "diagnosed_at",
        "source",
    )

    for field_name in fields:
        expected = getattr(information, field_name)

        if expected is None and previous is not None:
            expected = getattr(previous, field_name)

        received = getattr(data, field_name)

        if received != expected:
            logger.warning(
                "CLINICAL_INFORMATION_MISMATCH field=%s",
                field_name,
            )

            raise handle_clinical_block(
                deps,
                ClinicalBlockError(
                    ClinicalBlockReason.CLINICAL_INFORMATION_MISMATCH,
                ),
            )


def validate_child_reference(
    deps: NascDependencies,
    child_id: UUID,
) -> None:
    validate_clinical_blocks(deps)

    if not deps.was_tool_executed("list_children"):
        raise ModelRetry("Call list_children before selecting a child.")

    if not deps.is_child_allowed(child_id):
        logger.warning("CHILD_CONTEXT_VALIDATION_FAILED")

        raise handle_clinical_block(
            deps,
            ClinicalBlockError(
                ClinicalBlockReason.CHILD_UNRESOLVED,
            ),
        )

    children = deps.get_tool_result("list_children")

    if not any(child["id"] == str(child_id) for child in children):
        raise handle_clinical_block(
            deps,
            ClinicalBlockError(
                ClinicalBlockReason.CHILD_UNRESOLVED,
            ),
        )


def validate_expected_condition(
    deps: NascDependencies,
    condition_id: UUID,
) -> None:
    validate_clinical_blocks(deps)

    if deps.condition_id != condition_id:
        raise handle_clinical_block(
            deps,
            ClinicalBlockError(
                ClinicalBlockReason.CLINICAL_INFORMATION_MISMATCH,
            ),
        )


def validate_condition_reference(
    deps: NascDependencies,
    condition_id: UUID,
) -> None:
    validate_expected_condition(deps, condition_id)

    if not deps.was_tool_executed("list_clinical_conditions"):
        raise ModelRetry("Call list_clinical_conditions before selecting a condition.")

    conditions = deps.get_tool_result("list_clinical_conditions")

    if not any(condition.id == condition_id for condition in conditions):
        raise ModelRetry(
            "Use a condition ID returned by list_clinical_conditions. "
            "Never substitute the requested condition for another condition."
        )


def validate_diagnosis_reference(
    deps: NascDependencies,
    diagnosis_id: UUID,
) -> ChildDiagnosisResponse:
    validate_clinical_blocks(deps)

    if not deps.was_tool_executed("get_child_diagnoses"):
        raise ModelRetry("Call get_child_diagnoses before selecting a diagnosis.")

    diagnoses_by_child = deps.get_tool_result("get_child_diagnoses")

    for diagnoses in diagnoses_by_child.values():
        for diagnosis in diagnoses:
            if diagnosis.id == diagnosis_id:
                validate_child_reference(
                    deps,
                    diagnosis.child_id,
                )

                validate_expected_condition(
                    deps,
                    diagnosis.condition_id,
                )

                return diagnosis

    raise ModelRetry("Use a diagnosis ID returned by get_child_diagnoses.")


async def list_children(
    ctx: RunContext[NascDependencies],
) -> list[dict[str, Any]]:
    """List children linked to the authenticated caregiver."""
    logger.info("TOOL_CALL list_children")

    children = await ctx.deps.child_diagnosis_service.get_children(
        ctx.deps.user_id,
    )

    result = [
        {
            "id": str(child.id),
            "name": child.name,
            "nickname": child.nickname,
        }
        for child in children
    ]

    ctx.deps.record_tool_result("list_children", result)

    logger.info(
        "TOOL_SUCCESS list_children count=%d",
        len(result),
    )

    return result


async def list_clinical_conditions(
    ctx: RunContext[NascDependencies],
) -> list[ClinicalConditionResponse]:
    """List available clinical conditions from the catalog."""
    logger.info("TOOL_CALL list_clinical_conditions")

    conditions = await ctx.deps.child_diagnosis_service.get_clinical_conditions()

    result = [
        ClinicalConditionResponse.model_validate(condition) for condition in conditions
    ]

    ctx.deps.record_tool_result(
        "list_clinical_conditions",
        result,
    )

    logger.info(
        "TOOL_SUCCESS list_clinical_conditions count=%d",
        len(result),
    )

    return result


async def get_child_diagnoses(
    ctx: RunContext[NascDependencies],
    child_id: UUID,
) -> list[ChildDiagnosisResponse]:
    """List active diagnoses reported for a linked child.

    Obtain the child ID from list_children during the current run.
    Never invent or guess a child ID.
    """
    logger.info("TOOL_CALL get_child_diagnoses")

    validate_child_reference(ctx.deps, child_id)

    try:
        diagnoses = await ctx.deps.child_diagnosis_service.get_child_diagnoses(
            child_id=child_id,
            user_id=ctx.deps.user_id,
        )
    except ClinicalBlockError as exc:
        raise handle_clinical_block(ctx.deps, exc) from exc
    except NotFoundError as exc:
        logger.warning("TOOL_FAILURE get_child_diagnoses")
        raise ModelRetry(str(exc)) from exc

    result = [
        ChildDiagnosisResponse.model_validate(diagnosis) for diagnosis in diagnoses
    ]

    stored_results = (
        ctx.deps.get_tool_result("get_child_diagnoses")
        if ctx.deps.was_tool_executed("get_child_diagnoses")
        else {}
    )

    stored_results[str(child_id)] = result

    ctx.deps.record_tool_result(
        "get_child_diagnoses",
        stored_results,
    )

    logger.info("TOOL_SUCCESS get_child_diagnoses")

    return result


async def propose_diagnosis(
    ctx: RunContext[NascDependencies],
    data: ChildDiagnosisCreate,
) -> dict[str, Any]:
    """Propose a diagnosis reported by the caregiver.

    Obtain the child ID from list_children and the condition ID
    from list_clinical_conditions during the current run.

    The proposal requires explicit confirmation before execution.
    Never infer a diagnosis, support level, diagnosis date, or source.
    Preserve explicitly provided clinical information.
    Request clarification when required information is missing.
    """
    logger.info("TOOL_CALL propose_diagnosis")

    validate_clinical_intent(
        ctx.deps,
        ClinicalIntent.CREATE,
    )

    validate_child_reference(
        ctx.deps,
        data.child_id,
    )

    validate_condition_reference(
        ctx.deps,
        data.condition_id,
    )

    validate_clinical_information(
        ctx.deps,
        data,
    )

    try:
        action = await ctx.deps.child_diagnosis_service.propose_diagnosis(
            user_id=ctx.deps.user_id,
            conversation_id=ctx.deps.conversation_id,
            data=data,
        )
    except ClinicalBlockError as exc:
        raise handle_clinical_block(ctx.deps, exc) from exc
    except (NotFoundError, ValueError) as exc:
        logger.warning("TOOL_FAILURE propose_diagnosis")
        raise ModelRetry(str(exc)) from exc

    result = {
        "status": action.status.value,
        "action": action.action.value,
        "payload": action.payload,
        "confirmation_required": True,
    }

    ctx.deps.record_tool_result(
        "propose_diagnosis",
        result,
    )

    logger.info("TOOL_SUCCESS propose_diagnosis")

    return result


async def propose_diagnosis_revision(
    ctx: RunContext[NascDependencies],
    diagnosis_id: UUID,
    data: ChildDiagnosisRevision,
) -> dict[str, Any]:
    """Propose a complete revision of an active diagnosis.

    Obtain the diagnosis ID from get_child_diagnoses
    during the current run.

    Preserve existing information unless the caregiver requests a change.
    Never infer new clinical information.
    The proposal requires explicit confirmation.
    """
    logger.info("TOOL_CALL propose_diagnosis_revision")

    validate_clinical_intent(
        ctx.deps,
        ClinicalIntent.REVISE,
    )

    previous = validate_diagnosis_reference(
        ctx.deps,
        diagnosis_id,
    )

    validate_clinical_information(
        ctx.deps,
        data,
        previous=previous,
    )

    try:
        action = await ctx.deps.child_diagnosis_service.propose_diagnosis_revision(
            user_id=ctx.deps.user_id,
            conversation_id=ctx.deps.conversation_id,
            diagnosis_id=diagnosis_id,
            data=data,
        )
    except ClinicalBlockError as exc:
        raise handle_clinical_block(ctx.deps, exc) from exc
    except (NotFoundError, ValueError) as exc:
        logger.warning("TOOL_FAILURE propose_diagnosis_revision")
        raise ModelRetry(str(exc)) from exc

    result = {
        "status": action.status.value,
        "action": action.action.value,
        "payload": action.payload,
        "confirmation_required": True,
    }

    ctx.deps.record_tool_result(
        "propose_diagnosis_revision",
        result,
    )

    logger.info("TOOL_SUCCESS propose_diagnosis_revision")

    return result


async def propose_diagnosis_discard(
    ctx: RunContext[NascDependencies],
    diagnosis_id: UUID,
) -> dict[str, Any]:
    """Propose invalidating an active diagnosis without deleting its history.

    Obtain the diagnosis ID from get_child_diagnoses
    during the current run.

    The proposal requires explicit confirmation.
    """
    logger.info("TOOL_CALL propose_diagnosis_discard")

    validate_clinical_intent(
        ctx.deps,
        ClinicalIntent.DISCARD,
    )

    validate_diagnosis_reference(
        ctx.deps,
        diagnosis_id,
    )

    try:
        action = await ctx.deps.child_diagnosis_service.propose_diagnosis_discard(
            user_id=ctx.deps.user_id,
            conversation_id=ctx.deps.conversation_id,
            diagnosis_id=diagnosis_id,
        )
    except ClinicalBlockError as exc:
        raise handle_clinical_block(ctx.deps, exc) from exc
    except (NotFoundError, ValueError) as exc:
        logger.warning("TOOL_FAILURE propose_diagnosis_discard")
        raise ModelRetry(str(exc)) from exc

    result = {
        "status": action.status.value,
        "action": action.action.value,
        "payload": action.payload,
        "confirmation_required": True,
    }

    ctx.deps.record_tool_result(
        "propose_diagnosis_discard",
        result,
    )

    logger.info("TOOL_SUCCESS propose_diagnosis_discard")

    return result
