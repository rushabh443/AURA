"""Pydantic request and response schemas for the AURA FastAPI backend."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from aura.agent.state import MemoryReference, PlanDecision
from aura.db.conversations import ConversationRecord, MessageRecord, UserRecord
from aura.db.repository import StateHistoryEntry, StoredStateItem
from aura.schemas import Scope, StateField, StateSource
from aura.tools.executor import ToolResult


def _require_non_blank(value: str, field_name: str) -> str:
    stripped = value.strip()
    if not stripped:
        raise ValueError(f"{field_name} must not be empty or whitespace.")
    return stripped


class ErrorResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    error_code: str
    detail: str


class HealthResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["ok", "degraded"]
    database_ok: bool
    ollama_host: str
    default_model: str


class CreateUserRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: str = Field(min_length=1, max_length=128)
    display_name: str | None = Field(default=None, max_length=200)

    @field_validator("user_id")
    @classmethod
    def validate_user_id(cls, value: str) -> str:
        return _require_non_blank(value, "user_id")

    @field_validator("display_name")
    @classmethod
    def validate_display_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None


class UserResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: str
    display_name: str | None = None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_record(cls, record: UserRecord) -> "UserResponse":
        return cls(
            user_id=record.user_id,
            display_name=record.display_name,
            created_at=record.created_at,
            updated_at=record.updated_at,
        )


class UserListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    users: list[UserResponse] = Field(default_factory=list)


class CreateConversationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: str = Field(min_length=1, max_length=128)
    title: str | None = Field(default=None, max_length=200)

    @field_validator("user_id")
    @classmethod
    def validate_user_id(cls, value: str) -> str:
        return _require_non_blank(value, "user_id")

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None


class ConversationResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    user_id: str
    title: str | None = None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_record(cls, record: ConversationRecord) -> "ConversationResponse":
        return cls(
            id=record.id,
            user_id=record.user_id,
            title=record.title,
            created_at=record.created_at,
            updated_at=record.updated_at,
        )


class ConversationListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    conversations: list[ConversationResponse] = Field(default_factory=list)


class MessageResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int
    conversation_id: str
    role: Literal["user", "assistant"]
    content: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime

    @classmethod
    def from_record(cls, record: MessageRecord) -> "MessageResponse":
        return cls(
            id=record.id,
            conversation_id=record.conversation_id,
            role=record.role,
            content=record.content,
            metadata=record.metadata,
            created_at=record.created_at,
        )


class ConversationDetailResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    conversation: ConversationResponse
    messages: list[MessageResponse] = Field(default_factory=list)


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: str = Field(min_length=1, max_length=128)
    message: str = Field(min_length=1, max_length=8000)
    conversation_id: str | None = Field(default=None, max_length=128)
    model: str | None = Field(default=None, max_length=128)

    @field_validator("user_id")
    @classmethod
    def validate_user_id(cls, value: str) -> str:
        return _require_non_blank(value, "user_id")

    @field_validator("message")
    @classmethod
    def validate_message(cls, value: str) -> str:
        return _require_non_blank(value, "message")

    @field_validator("conversation_id", "model")
    @classmethod
    def validate_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None


class ExecutionMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model_used: str
    selected_tool: str
    tool_status: str
    input_tokens: int = 0
    output_tokens: int = 0
    extraction_input_tokens: int = 0
    extraction_output_tokens: int = 0
    generation_input_tokens: int = 0
    generation_output_tokens: int = 0
    extraction_latency_seconds: float = 0.0
    generation_latency_seconds: float = 0.0
    latency_seconds: float = 0.0
    conflict_decisions: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)


class ChatResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    conversation_id: str
    user_id: str
    message: str
    response: str
    retrieved_memory: list[MemoryReference] = Field(default_factory=list)
    plan: PlanDecision
    tool_result: ToolResult
    execution_metadata: ExecutionMetadata


class SafeMemoryItem(BaseModel):
    """Sanitized representation of a user-state item safe for API/UI consumption."""

    model_config = ConfigDict(extra="forbid")

    id: int
    field: StateField
    value: str
    confidence: float
    source: StateSource
    timestamp: datetime
    scope: Scope
    priority: int
    active: bool
    expires_at: datetime | None = None
    updated_at: datetime

    @classmethod
    def from_stored(cls, item: StoredStateItem) -> "SafeMemoryItem":
        return cls(
            id=item.id,
            field=item.field,
            value=item.value,
            confidence=item.confidence,
            source=item.source,
            timestamp=item.timestamp,
            scope=item.scope,
            priority=item.priority,
            active=item.active,
            expires_at=item.expires_at,
            updated_at=item.updated_at,
        )


class SafeHistoryEntry(BaseModel):
    """Sanitized state-history transition entry without internal DB identifiers."""

    model_config = ConfigDict(extra="forbid")

    version: int
    action: str
    field: StateField | None = None
    previous_value: str | None = None
    new_value: str | None = None
    changed_at: datetime

    @classmethod
    def from_entry(cls, entry: StateHistoryEntry) -> "SafeHistoryEntry":
        source_item = entry.new_state or entry.previous_state
        return cls(
            version=entry.version,
            action=entry.action.value,
            field=source_item.field if source_item is not None else None,
            previous_value=entry.previous_state.value if entry.previous_state is not None else None,
            new_value=entry.new_state.value if entry.new_state is not None else None,
            changed_at=entry.changed_at,
        )


class MemoryInspectionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: str
    effective_state: list[SafeMemoryItem] = Field(default_factory=list)
    all_items: list[SafeMemoryItem] = Field(default_factory=list)
    history: list[SafeHistoryEntry] = Field(default_factory=list)
