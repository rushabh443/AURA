"""Offline API tests for AURA Module 8 (FastAPI backend)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from typing import Any, Literal

import pytest
from fastapi.testclient import TestClient

from aura.agent.planner import DeterministicPlanner
from aura.agent.state import AgentResponse, ExecutionLog, MemoryReference, PlanDecision
from aura.api.app import create_app
from aura.api.dependencies import (
    get_aura_system_provider,
    get_conversation_store,
    get_memory_reader,
    get_state_reader,
)
from aura.api.routes.health import get_database_health_checker
from aura.db.conversations import (
    ConversationDetail,
    ConversationNotFoundError,
    ConversationRecord,
    MessageRecord,
    UserRecord,
)
from aura.db.database import DatabaseConnectionError
from aura.db.repository import HistoryAction, StateHistoryEntry, StoredStateItem
from aura.llm.ollama_client import OllamaClientError
from aura.schemas import Scope, StateField, StateItem, StateSource, ToolName
from aura.tools.executor import ToolResult


class InMemoryConversationStore:
    """In-memory ConversationStore test double for offline API route testing."""

    def __init__(self) -> None:
        self._users: dict[str, UserRecord] = {}
        self._conversations: dict[str, ConversationRecord] = {}
        self._messages: dict[str, list[MessageRecord]] = {}
        self._next_msg_id = 1
        self._next_conv_seq = 1

    def upsert_user(self, user_id: str, *, display_name: str | None = None) -> UserRecord:
        now = datetime.now(timezone.utc)
        existing = self._users.get(user_id)
        if existing is None:
            record = UserRecord(
                user_id=user_id,
                display_name=display_name,
                created_at=now,
                updated_at=now,
            )
        else:
            record = UserRecord(
                user_id=user_id,
                display_name=display_name if display_name is not None else existing.display_name,
                created_at=existing.created_at,
                updated_at=now,
            )
        self._users[user_id] = record
        return record

    def get_user(self, user_id: str) -> UserRecord | None:
        return self._users.get(user_id)

    def list_users(self) -> list[UserRecord]:
        return list(self._users.values())

    def create_conversation(
        self,
        user_id: str,
        *,
        title: str | None = None,
        conversation_id: str | None = None,
    ) -> ConversationRecord:
        self.upsert_user(user_id)
        now = datetime.now(timezone.utc)
        conv_id = conversation_id or f"conv_{self._next_conv_seq}"
        self._next_conv_seq += 1
        record = ConversationRecord(
            id=conv_id,
            user_id=user_id,
            title=title,
            created_at=now,
            updated_at=now,
        )
        self._conversations[conv_id] = record
        self._messages[conv_id] = []
        return record

    def list_conversations(self, user_id: str | None = None) -> list[ConversationRecord]:
        items = list(self._conversations.values())
        if user_id is not None:
            items = [item for item in items if item.user_id == user_id]
        return items

    def get_conversation(
        self,
        conversation_id: str,
        *,
        user_id: str | None = None,
    ) -> ConversationDetail | None:
        conv = self._conversations.get(conversation_id)
        if conv is None or (user_id is not None and conv.user_id != user_id):
            return None
        return ConversationDetail(conversation=conv, messages=list(self._messages[conversation_id]))

    def append_message(
        self,
        conversation_id: str,
        user_id: str,
        role: Literal["user", "assistant"],
        content: str,
        *,
        metadata: Mapping[str, Any] | None = None,
    ) -> MessageRecord:
        conv = self._conversations.get(conversation_id)
        if conv is None or conv.user_id != user_id:
            raise ConversationNotFoundError(
                f"Conversation '{conversation_id}' was not found for user '{user_id}'."
            )
        now = datetime.now(timezone.utc)
        msg = MessageRecord(
            id=self._next_msg_id,
            conversation_id=conversation_id,
            user_id=user_id,
            role=role,
            content=content,
            metadata=dict(metadata or {}),
            created_at=now,
        )
        self._next_msg_id += 1
        self._messages[conversation_id].append(msg)
        next_title = conv.title or (content[:80] if role == "user" else None)
        self._conversations[conversation_id] = ConversationRecord(
            id=conv.id,
            user_id=conv.user_id,
            title=next_title,
            created_at=conv.created_at,
            updated_at=now,
        )
        return msg

    def get_history(self, conversation_id: str, *, limit: int = 20) -> list[dict[str, str]]:
        msgs = self._messages.get(conversation_id, [])[-limit:]
        return [{"role": m.role, "content": m.content} for m in msgs]


class FakeMemoryAndStateService:
    """In-memory StateReader and MemoryReader test double."""

    def __init__(self) -> None:
        ts = datetime(2026, 12, 7, 1, 0, tzinfo=timezone.utc)
        self.active_item = StoredStateItem(
            id=1,
            user_id="alice",
            field=StateField.answer_length,
            value="concise",
            confidence=0.95,
            source=StateSource.explicit,
            timestamp=ts,
            scope=Scope.long_term,
            priority=5,
            active=True,
            expires_at=None,
            created_at=ts,
            updated_at=ts,
        )
        self.inactive_item = StoredStateItem(
            id=2,
            user_id="alice",
            field=StateField.language,
            value="Hindi",
            confidence=0.9,
            source=StateSource.explicit,
            timestamp=ts,
            scope=Scope.temporary,
            priority=5,
            active=False,
            expires_at=None,
            created_at=ts,
            updated_at=ts,
        )
        self.history_entry = StateHistoryEntry(
            id=10,
            state_item_id=1,
            user_id="alice",
            version=1,
            action=HistoryAction.created,
            previous_state=None,
            new_state=self.active_item.to_state_item(),
            changed_at=ts,
        )

    def get_effective_state(
        self,
        user_id: str,
        *,
        at_time: datetime | None = None,
        auto_expire: bool = True,
    ) -> dict[StateField, StoredStateItem]:
        if user_id != "alice":
            return {}
        return {StateField.answer_length: self.active_item}

    def get_state(
        self,
        user_id: str,
        *,
        active_only: bool = True,
        scope: Scope | str | None = None,
        field: StateField | str | None = None,
    ) -> list[StoredStateItem]:
        if user_id != "alice":
            return []
        items = [self.active_item] if active_only else [self.active_item, self.inactive_item]
        return items

    def get_history(
        self,
        user_id: str,
        *,
        state_item_id: int | None = None,
    ) -> list[StateHistoryEntry]:
        if user_id != "alice":
            return []
        return [self.history_entry]


class FakeAuraSystem:
    """Fake AURASystem recording calls and returning deterministic AgentResponse."""

    def __init__(self, model: str = "qwen2.5:3b") -> None:
        self.model = model
        self.calls: list[dict[str, Any]] = []
        self.error_to_raise: Exception | None = None

    def answer(
        self,
        user_id: str,
        message: str,
        *,
        history: Sequence[Mapping[str, str]] | None = None,
    ) -> AgentResponse:
        if self.error_to_raise is not None:
            raise self.error_to_raise
        self.calls.append(
            {
                "user_id": user_id,
                "message": message,
                "history": list(history or []),
                "model": self.model,
            }
        )
        plan = PlanDecision(
            user_intent="general_question",
            requires_memory=True,
            requires_tool=False,
            selected_tool=ToolName.direct_answer,
            response_style="concise",
            rationale="Direct answer using concise preference.",
        )
        tool_result = ToolResult(
            tool_name=ToolName.direct_answer.value,
            success=True,
            output="",
            data={"mode": "direct_answer"},
        )
        mem_ref = MemoryReference(
            id=1,
            field=StateField.answer_length,
            value="concise",
            scope=Scope.long_term,
            source=StateSource.explicit,
            priority=5,
            reason="always_included_preference",
        )
        reply = f"Answer({self.model}): {message}"
        log = ExecutionLog(
            user_id=user_id,
            message=message,
            retrieved_memory=[mem_ref],
            planner_decision=plan,
            selected_tool=ToolName.direct_answer.value,
            tool_status="success",
            model_used=self.model,
            response=reply,
            input_tokens=120,
            output_tokens=24,
            latency_seconds=0.42,
            conflict_decisions=["no_conflict_accept_new"],
        )
        return AgentResponse(
            user_id=user_id,
            message=message,
            response=reply,
            plan=plan,
            tool_result=tool_result,
            retrieved_memory=[mem_ref],
            execution_log=log,
        )


@pytest.fixture
def api_harness():
    app = create_app()
    store = InMemoryConversationStore()
    mem_service = FakeMemoryAndStateService()
    fake_systems: dict[str, FakeAuraSystem] = {"qwen2.5:3b": FakeAuraSystem(model="qwen2.5:3b")}
    db_healthy = {"ok": True}

    def _get_system(model: str | None = None) -> FakeAuraSystem:
        key = model or "qwen2.5:3b"
        if key not in fake_systems:
            fake_systems[key] = FakeAuraSystem(model=key)
        return fake_systems[key]

    app.dependency_overrides[get_conversation_store] = lambda: store
    app.dependency_overrides[get_memory_reader] = lambda: mem_service
    app.dependency_overrides[get_state_reader] = lambda: mem_service
    app.dependency_overrides[get_aura_system_provider] = lambda: _get_system
    app.dependency_overrides[get_database_health_checker] = lambda: (lambda: db_healthy["ok"])

    client = TestClient(app)
    return client, store, fake_systems, db_healthy


def test_health_endpoint_ok_and_degraded(api_harness) -> None:
    client, _store, _systems, db_healthy = api_harness

    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["database_ok"] is True
    assert "password" not in resp.text

    db_healthy["ok"] = False
    degraded = client.get("/health")
    assert degraded.status_code == 200
    assert degraded.json()["status"] == "degraded"
    assert degraded.json()["database_ok"] is False


def test_user_endpoints_crud_and_validation(api_harness) -> None:
    client, _store, _systems, _db = api_harness

    created = client.post("/users", json={"user_id": " alice ", "display_name": "Alice"})
    assert created.status_code == 201
    assert created.json()["user_id"] == "alice"
    assert created.json()["display_name"] == "Alice"

    listed = client.get("/users")
    assert listed.status_code == 200
    assert [u["user_id"] for u in listed.json()["users"]] == ["alice"]

    fetched = client.get("/users/alice")
    assert fetched.status_code == 200
    assert fetched.json()["display_name"] == "Alice"

    missing = client.get("/users/nobody")
    assert missing.status_code == 404
    assert missing.json()["error_code"] == "not_found"

    blank_user = client.post("/users", json={"user_id": "   "})
    assert blank_user.status_code == 422
    assert blank_user.json()["error_code"] == "validation_error"

    extra_field = client.post("/users", json={"user_id": "bob", "unexpected": 1})
    assert extra_field.status_code == 422


def test_conversation_endpoints_and_filtering(api_harness) -> None:
    client, _store, _systems, _db = api_harness

    c1 = client.post("/conversations", json={"user_id": "alice", "title": "Study Plan"})
    c2 = client.post("/conversations", json={"user_id": "bob", "title": "Math"})
    assert c1.status_code == 201
    assert c2.status_code == 201

    alice_list = client.get("/conversations", params={"user_id": "alice"})
    assert alice_list.status_code == 200
    assert len(alice_list.json()["conversations"]) == 1
    assert alice_list.json()["conversations"][0]["title"] == "Study Plan"

    alice_alias = client.get("/users/alice/conversations")
    assert alice_alias.status_code == 200
    assert len(alice_alias.json()["conversations"]) == 1

    missing = client.get("/conversations/does-not-exist")
    assert missing.status_code == 404


def test_chat_endpoint_creates_and_continues_conversation(api_harness) -> None:
    client, _store, fake_systems, _db = api_harness

    first = client.post("/chat", json={"user_id": "alice", "message": "Explain recursion."})
    assert first.status_code == 200
    first_body = first.json()
    conv_id = first_body["conversation_id"]
    assert conv_id
    assert first_body["response"] == "Answer(qwen2.5:3b): Explain recursion."
    assert first_body["retrieved_memory"][0]["field"] == "answer_length"
    assert first_body["execution_metadata"]["selected_tool"] == "direct_answer"
    assert first_body["execution_metadata"]["input_tokens"] == 120

    second = client.post(
        "/chat",
        json={
            "user_id": "alice",
            "conversation_id": conv_id,
            "message": "Give a shorter recap.",
            "model": "qwen2.5:1.5b",
        },
    )
    assert second.status_code == 200
    assert second.json()["response"] == "Answer(qwen2.5:1.5b): Give a shorter recap."
    assert fake_systems["qwen2.5:1.5b"].calls[0]["history"] == [
        {"role": "user", "content": "Explain recursion."},
        {"role": "assistant", "content": "Answer(qwen2.5:3b): Explain recursion."},
    ]

    detail = client.get(f"/conversations/{conv_id}")
    assert detail.status_code == 200
    assert [m["role"] for m in detail.json()["messages"]] == [
        "user",
        "assistant",
        "user",
        "assistant",
    ]

    wrong_owner = client.post(
        "/chat",
        json={"user_id": "bob", "conversation_id": conv_id, "message": "Hi"},
    )
    assert wrong_owner.status_code == 404


def test_chat_validation_and_error_handlers(api_harness) -> None:
    client, _store, fake_systems, _db = api_harness

    bad_payload = client.post("/chat", json={"user_id": "alice", "message": "   "})
    assert bad_payload.status_code == 422
    assert bad_payload.json()["error_code"] == "validation_error"

    fake_systems["qwen2.5:3b"].error_to_raise = OllamaClientError("Ollama unreachable")
    llm_err = client.post("/chat", json={"user_id": "alice", "message": "Hi"})
    assert llm_err.status_code == 503
    assert llm_err.json()["error_code"] == "llm_unavailable"

    fake_systems["qwen2.5:3b"].error_to_raise = DatabaseConnectionError(
        "Could not connect to PostgreSQL (postgresql://user:***@localhost:5432/aura)"
    )
    db_err = client.post("/chat", json={"user_id": "alice", "message": "Hi"})
    assert db_err.status_code == 503
    assert db_err.json()["error_code"] == "database_unavailable"
    assert "***" in db_err.json()["detail"]

    fake_systems["qwen2.5:3b"].error_to_raise = ValueError("Invalid user state request")
    val_err = client.post("/chat", json={"user_id": "alice", "message": "Hi"})
    assert val_err.status_code == 400
    assert val_err.json()["error_code"] == "invalid_request"


def test_memory_inspection_endpoint(api_harness) -> None:
    client, _store, _systems, _db = api_harness

    resp = client.get("/users/alice/memory")
    assert resp.status_code == 200
    body = resp.json()
    assert body["user_id"] == "alice"
    assert len(body["effective_state"]) == 1
    assert body["effective_state"][0]["field"] == "answer_length"
    assert len(body["all_items"]) == 1
    assert body["history"] == []

    full = client.get(
        "/users/alice/memory",
        params={"include_inactive": "true", "include_history": "true"},
    )
    assert full.status_code == 200
    full_body = full.json()
    assert len(full_body["all_items"]) == 2
    assert len(full_body["history"]) == 1
    assert full_body["history"][0]["action"] == "created"
    assert "user_id" not in full_body["all_items"][0]
