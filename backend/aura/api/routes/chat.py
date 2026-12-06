"""Chat endpoint integrating AURASystem.answer with persistent conversation history."""

from __future__ import annotations

from collections.abc import Callable

from fastapi import APIRouter, Depends

from aura.api.dependencies import (
    AuraRunner,
    ConversationStore,
    get_aura_system_provider,
    get_conversation_store,
)
from aura.api.schemas import ChatRequest, ChatResponse, ExecutionMetadata
from aura.db.conversations import ConversationNotFoundError

router = APIRouter(tags=["chat"])


@router.post("/chat", response_model=ChatResponse)
def chat(
    payload: ChatRequest,
    store: ConversationStore = Depends(get_conversation_store),
    get_system: Callable[[str | None], AuraRunner] = Depends(get_aura_system_provider),
) -> ChatResponse:
    """Process one user message through AURASystem and persist the conversation turn."""
    if payload.conversation_id is not None:
        existing = store.get_conversation(payload.conversation_id, user_id=payload.user_id)
        if existing is None:
            raise ConversationNotFoundError(
                f"Conversation '{payload.conversation_id}' was not found for user '{payload.user_id}'."
            )
        conversation_id = existing.conversation.id
        history = store.get_history(conversation_id)
    else:
        created = store.create_conversation(payload.user_id)
        conversation_id = created.id
        history = []

    system = get_system(payload.model)
    agent_response = system.answer(payload.user_id, payload.message, history=history)

    store.append_message(conversation_id, payload.user_id, "user", payload.message)
    assistant_meta = {
        "model_used": agent_response.execution_log.model_used,
        "selected_tool": agent_response.execution_log.selected_tool,
        "tool_status": agent_response.execution_log.tool_status,
        "latency_seconds": agent_response.execution_log.latency_seconds,
        "retrieved_memory": [
            {"field": ref.field.value, "value": ref.value, "scope": ref.scope.value}
            for ref in agent_response.retrieved_memory
        ],
    }
    store.append_message(
        conversation_id,
        payload.user_id,
        "assistant",
        agent_response.response,
        metadata=assistant_meta,
    )

    log = agent_response.execution_log
    return ChatResponse(
        conversation_id=conversation_id,
        user_id=agent_response.user_id,
        message=agent_response.message,
        response=agent_response.response,
        retrieved_memory=agent_response.retrieved_memory,
        plan=agent_response.plan,
        tool_result=agent_response.tool_result,
        execution_metadata=ExecutionMetadata(
            model_used=log.model_used,
            selected_tool=log.selected_tool,
            tool_status=log.tool_status,
            input_tokens=log.input_tokens,
            output_tokens=log.output_tokens,
            extraction_input_tokens=log.extraction_input_tokens,
            extraction_output_tokens=log.extraction_output_tokens,
            generation_input_tokens=log.generation_input_tokens,
            generation_output_tokens=log.generation_output_tokens,
            extraction_latency_seconds=log.extraction_latency_seconds,
            generation_latency_seconds=log.generation_latency_seconds,
            latency_seconds=log.latency_seconds,
            conflict_decisions=log.conflict_decisions,
            errors=log.errors,
        ),
    )
