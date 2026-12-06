"""Dependency wiring for the AURA FastAPI backend."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any, Literal, Protocol

from aura.agent.state import AgentResponse
from aura.agent.system import AURASystem
from aura.config import settings
from aura.db.conversations import (
    ConversationDetail,
    ConversationRecord,
    ConversationRepository,
    MessageRecord,
    UserRecord,
)
from aura.db.database import Database
from aura.db.repository import StateHistoryEntry, StateRepository, StoredStateItem
from aura.llm.ollama_client import OllamaClient
from aura.schemas import Scope, StateField
from aura.services.conflict_resolver import ConflictResolver
from aura.services.state_manager import StateManager


class AuraRunner(Protocol):
    """Minimal protocol satisfied by AURASystem and test doubles."""

    def answer(
        self,
        user_id: str,
        message: str,
        *,
        history: Sequence[Mapping[str, str]] | None = None,
    ) -> AgentResponse: ...


class ConversationStore(Protocol):
    """Persistence contract for API users, conversations, and messages."""

    def upsert_user(self, user_id: str, *, display_name: str | None = None) -> UserRecord: ...

    def get_user(self, user_id: str) -> UserRecord | None: ...

    def list_users(self) -> list[UserRecord]: ...

    def create_conversation(
        self,
        user_id: str,
        *,
        title: str | None = None,
        conversation_id: str | None = None,
    ) -> ConversationRecord: ...

    def list_conversations(self, user_id: str | None = None) -> list[ConversationRecord]: ...

    def get_conversation(
        self,
        conversation_id: str,
        *,
        user_id: str | None = None,
    ) -> ConversationDetail | None: ...

    def append_message(
        self,
        conversation_id: str,
        user_id: str,
        role: Literal["user", "assistant"],
        content: str,
        *,
        metadata: Mapping[str, Any] | None = None,
    ) -> MessageRecord: ...

    def get_history(self, conversation_id: str, *, limit: int = 20) -> list[dict[str, str]]: ...


class MemoryReader(Protocol):
    """Read-only state and conflict inspection contract."""

    def get_effective_state(
        self,
        user_id: str,
        *,
        at_time: datetime | None = None,
        auto_expire: bool = True,
    ) -> dict[StateField, StoredStateItem]: ...


class StateReader(Protocol):
    """Read-only state item and history contract."""

    def get_state(
        self,
        user_id: str,
        *,
        active_only: bool = True,
        scope: Scope | str | None = None,
        field: StateField | str | None = None,
    ) -> list[StoredStateItem]: ...

    def get_history(
        self,
        user_id: str,
        *,
        state_item_id: int | None = None,
    ) -> list[StateHistoryEntry]: ...


class ApiServices:
    """Lazy-initialized backend services shared across FastAPI routes."""

    def __init__(
        self,
        *,
        database: Database | None = None,
        docs_dir: Path | None = None,
    ) -> None:
        self._database = database or Database()
        self._docs_dir = docs_dir
        self._initialized = False
        self._state_manager = StateManager(StateRepository(self._database))
        self._conflict_resolver = ConflictResolver(self._state_manager)
        self._conversation_repo = ConversationRepository(self._database)
        self._ollama_client = OllamaClient()
        self._systems: dict[str, AURASystem] = {}

    def ensure_initialized(self) -> None:
        """Initialize PostgreSQL tables once on first database-backed request."""
        if not self._initialized:
            self._conversation_repo.initialize()
            self._initialized = True

    def check_database(self) -> bool:
        """Check PostgreSQL connectivity without leaking credentials."""
        return self._database.check_connection()

    @property
    def conversation_repo(self) -> ConversationRepository:
        self.ensure_initialized()
        return self._conversation_repo

    @property
    def state_manager(self) -> StateManager:
        self.ensure_initialized()
        return self._state_manager

    @property
    def conflict_resolver(self) -> ConflictResolver:
        self.ensure_initialized()
        return self._conflict_resolver

    def get_aura_system(self, model: str | None = None) -> AURASystem:
        """Return a configured AURASystem instance for the requested model."""
        self.ensure_initialized()
        selected_model = (model or settings.dev_model).strip() or settings.dev_model
        if selected_model not in self._systems:
            self._systems[selected_model] = AURASystem(
                database=self._database,
                state_manager=self._state_manager,
                conflict_resolver=self._conflict_resolver,
                ollama_client=self._ollama_client,
                model=selected_model,
                docs_dir=self._docs_dir,
            )
        return self._systems[selected_model]


_default_services: ApiServices | None = None


def get_api_services() -> ApiServices:
    global _default_services
    if _default_services is None:
        _default_services = ApiServices()
    return _default_services


def get_conversation_store() -> ConversationStore:
    return get_api_services().conversation_repo


def get_state_reader() -> StateReader:
    return get_api_services().state_manager


def get_memory_reader() -> MemoryReader:
    return get_api_services().conflict_resolver


def get_aura_system_provider() -> Any:
    services = get_api_services()
    return services.get_aura_system
