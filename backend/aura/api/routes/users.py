"""User management routes for the AURA FastAPI backend."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from aura.api.dependencies import ConversationStore, get_conversation_store
from aura.api.schemas import (
    ConversationListResponse,
    ConversationResponse,
    CreateUserRequest,
    UserListResponse,
    UserResponse,
)

router = APIRouter(prefix="/users", tags=["users"])


@router.post("", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_or_update_user(
    payload: CreateUserRequest,
    store: ConversationStore = Depends(get_conversation_store),
) -> UserResponse:
    """Create or update a user identifier and optional display name."""
    record = store.upsert_user(payload.user_id, display_name=payload.display_name)
    return UserResponse.from_record(record)


@router.get("", response_model=UserListResponse)
def list_users(
    store: ConversationStore = Depends(get_conversation_store),
) -> UserListResponse:
    """List known users ordered by recent activity."""
    return UserListResponse(users=[UserResponse.from_record(u) for u in store.list_users()])


@router.get("/{user_id}", response_model=UserResponse)
def get_user(
    user_id: str,
    store: ConversationStore = Depends(get_conversation_store),
) -> UserResponse:
    """Retrieve a single user by user_id."""
    record = store.get_user(user_id)
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"User '{user_id}' was not found.")
    return UserResponse.from_record(record)


@router.get("/{user_id}/conversations", response_model=ConversationListResponse)
def list_user_conversations(
    user_id: str,
    store: ConversationStore = Depends(get_conversation_store),
) -> ConversationListResponse:
    """List conversations belonging to user_id."""
    conversations = store.list_conversations(user_id=user_id)
    return ConversationListResponse(
        conversations=[ConversationResponse.from_record(c) for c in conversations]
    )
