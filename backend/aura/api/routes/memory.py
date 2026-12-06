"""Sanitized user-memory inspection route for the AURA FastAPI backend."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from aura.api.dependencies import (
    MemoryReader,
    StateReader,
    get_memory_reader,
    get_state_reader,
)
from aura.api.schemas import MemoryInspectionResponse, SafeHistoryEntry, SafeMemoryItem

router = APIRouter(prefix="/users", tags=["memory"])


@router.get("/{user_id}/memory", response_model=MemoryInspectionResponse)
def inspect_user_memory(
    user_id: str,
    include_inactive: bool = Query(default=False),
    include_history: bool = Query(default=False),
    memory_reader: MemoryReader = Depends(get_memory_reader),
    state_reader: StateReader = Depends(get_state_reader),
) -> MemoryInspectionResponse:
    """Return effective and stored user memory without exposing internal DB secrets."""
    clean_user = user_id.strip()
    if not clean_user:
        raise ValueError("user_id must not be empty.")

    effective = memory_reader.get_effective_state(clean_user)
    all_items = state_reader.get_state(clean_user, active_only=not include_inactive)
    history = state_reader.get_history(clean_user) if include_history else []

    return MemoryInspectionResponse(
        user_id=clean_user,
        effective_state=[SafeMemoryItem.from_stored(item) for item in effective.values()],
        all_items=[SafeMemoryItem.from_stored(item) for item in all_items],
        history=[SafeHistoryEntry.from_entry(entry) for entry in history],
    )
