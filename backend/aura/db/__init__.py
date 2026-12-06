"""PostgreSQL database and repository modules for AURA user state."""

from .database import (
    Database,
    DatabaseConnectionError,
    DatabaseError,
    StateNotFoundError,
    ensure_database_exists,
    init_db,
    redact_database_url,
    resolve_database_url,
)

from .conversations import (
    ConversationDetail,
    ConversationNotFoundError,
    ConversationRecord,
    ConversationRepository,
    MessageRecord,
    UserRecord,
)
from .repository import (
    HistoryAction,
    StateHistoryEntry,
    StateRepository,
    StoredStateItem,
)

__all__ = [
    "ConversationDetail",
    "ConversationNotFoundError",
    "ConversationRecord",
    "ConversationRepository",
    "Database",
    "DatabaseConnectionError",
    "DatabaseError",
    "HistoryAction",
    "MessageRecord",
    "StateHistoryEntry",
    "StateNotFoundError",
    "StateRepository",
    "StoredStateItem",
    "UserRecord",
    "ensure_database_exists",
    "init_db",
    "redact_database_url",
    "resolve_database_url",
]
