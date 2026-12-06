"""Conversation management routes for the AURA FastAPI backend."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status

from aura.api.dependencies import ConversationStore, get_conversation_store
from aura.api.schemas import (
    ConversationDetailResponse,
    ConversationListResponse,
    ConversationResponse,
    CreateConversationRequest,
    MessageResponse,
)

router = APIRouter(prefix="/conversations", tags=["conversations"])


@router.post("", response_model=ConversationResponse, status_code=status.HTTP_201_CREATED)
def create_conversation(
    payload: CreateConversationRequest,
    store: ConversationStore = Depends(get_conversation_store),
) -> ConversationResponse:
    """Create a new conversation for a user."""
    record = store.create_conversation(payload.user_id, title=payload.title)
    return ConversationResponse.from_record(record)


@router.get("", response_model=ConversationListResponse)
def list_conversations(
    user_id: str | None = Query(default=None),
    store: ConversationStore = Depends(get_conversation_store),
) -> ConversationListResponse:
    """List conversations, optionally filtered by user_id."""
    records = store.list_conversations(user_id=user_id)
    return ConversationListResponse(
        conversations=[ConversationResponse.from_record(item) for item in records]
    )


@router.get("/{conversation_id}", response_model=ConversationDetailResponse)
def get_conversation(
    conversation_id: str,
    user_id: str | None = Query(default=None),
    store: ConversationStore = Depends(get_conversation_store),
) -> ConversationDetailResponse:
    """Retrieve a conversation and its chronological messages."""
    detail = store.get_conversation(conversation_id, user_id=user_id)
    if detail is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Conversation '{conversation_id}' was not found.",
        )
    return ConversationDetailResponse(
        conversation=ConversationResponse.from_record(detail.conversation),
        messages=[MessageResponse.from_record(msg) for msg in detail.messages],
    )
