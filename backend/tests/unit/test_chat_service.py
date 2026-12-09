from typing import Any, ClassVar
from uuid import uuid4

import pytest
from pydantic_ai.exceptions import ModelAPIError
from pydantic_ai.messages import ModelRequest, ModelResponse

from app.pipeline.context import PipelineContext, PipelineResult
from app.repositories.conversation import ConversationRepository
from app.services import chat as chat_module
from app.services.chat import ChatService
from tests.unit.conftest import add_user

pytestmark = pytest.mark.anyio


class FakePipeline:
    contexts: ClassVar[list[PipelineContext]] = []
    result: ClassVar[PipelineResult | Exception] = PipelineResult(
        message="ok", approved=True
    )

    async def run(self, context: PipelineContext) -> PipelineResult:
        FakePipeline.contexts.append(context)
        if isinstance(FakePipeline.result, Exception):
            raise FakePipeline.result
        return FakePipeline.result


@pytest.fixture(autouse=True)
def pipeline(monkeypatch):
    FakePipeline.contexts = []
    FakePipeline.result = PipelineResult(
        message="ok", approved=True, state={"registered_patients": {"pending": []}}
    )
    monkeypatch.setattr(chat_module, "ChatPipeline", FakePipeline)
    return FakePipeline


async def messages(db, conversation_id: Any, user_id: Any) -> list[Any]:
    db.expunge_all()
    conversation = await ConversationRepository(db).get(conversation_id, user_id)
    assert conversation is not None
    return conversation.messages


async def test_new_conversation_saves_both_messages(db, pipeline):
    user = await add_user(db)
    conversation_id, reply = await ChatService(db).chat(user.id, "oi")

    assert reply == "ok"
    saved = await messages(db, conversation_id, user.id)
    assert [(m.role, m.content) for m in saved] == [("user", "oi"), ("assistant", "ok")]
    assert saved[1].pipeline_state == {"registered_patients": {"pending": []}}
    assert pipeline.contexts[0].history == []


async def test_existing_conversation_passes_history_and_state(db, pipeline):
    user = await add_user(db)
    service = ChatService(db)
    conversation_id, _ = await service.chat(user.id, "oi")
    await service.chat(user.id, "tudo bem?", conversation_id)

    history = pipeline.contexts[1].history
    assert [type(m) for m in history] == [ModelRequest, ModelResponse]


async def test_failed_turn_keeps_previous_state(db, pipeline):
    user = await add_user(db)
    service = ChatService(db)
    conversation_id, _ = await service.chat(user.id, "oi")

    pipeline.result = ModelAPIError("model", "down")
    _, reply = await service.chat(user.id, "de novo", conversation_id)

    assert reply == chat_module.FALLBACK_MESSAGE
    saved = await messages(db, conversation_id, user.id)
    assert saved[-1].pipeline_state == {"registered_patients": {"pending": []}}


async def test_unknown_conversation(db):
    user = await add_user(db)
    with pytest.raises(ValueError, match="Conversation not found"):
        await ChatService(db).chat(user.id, "oi", uuid4())


async def test_repeated_external_message_is_suppressed(db, pipeline):
    user = await add_user(db)
    service = ChatService(db)
    conversation_id, _ = await service.chat(user.id, "oi", external_message_id="m1")

    same_id, reply = await service.chat(
        user.id, "oi", conversation_id, external_message_id="m1"
    )
    assert same_id == conversation_id
    assert reply.startswith("Esta mensagem já foi processada")
    assert len(pipeline.contexts) == 1

    await service.chat(user.id, "novo", conversation_id, external_message_id="m2")
    assert len(pipeline.contexts) == 2
