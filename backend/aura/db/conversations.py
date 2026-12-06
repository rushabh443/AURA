"""Typed PostgreSQL repository for API users, conversations, and messages."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field

from aura.db.database import Database, DatabaseError, SCHEMA_PATH

API_SCHEMA_PATH = Path(__file__).resolve().parent / "api_schema.sql"


class ConversationNotFoundError(DatabaseError):
    """Raised when a requested conversation does not exist or belongs to another user."""


class UserRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: str
    display_name: str | None = None
    created_at: datetime
    updated_at: datetime


class ConversationRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    user_id: str
    title: str | None = None
    created_at: datetime
    updated_at: datetime


class MessageRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int
    conversation_id: str
    user_id: str
    role: Literal["user", "assistant"]
    content: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class ConversationDetail(BaseModel):
    model_config = ConfigDict(extra="forbid")

    conversation: ConversationRecord
    messages: list[MessageRecord] = Field(default_factory=list)


def _clean_user_id(user_id: str) -> str:
    if not isinstance(user_id, str) or not user_id.strip():
        raise ValueError("user_id must be a non-empty string.")
    return user_id.strip()


def _clean_optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def _row_to_user(row: Mapping[str, Any]) -> UserRecord:
    return UserRecord(
        user_id=str(row["user_id"]),
        display_name=row.get("display_name"),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _row_to_conversation(row: Mapping[str, Any]) -> ConversationRecord:
    return ConversationRecord(
        id=str(row["id"]),
        user_id=str(row["user_id"]),
        title=row.get("title"),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _row_to_message(row: Mapping[str, Any]) -> MessageRecord:
    raw_meta = row.get("metadata")
    return MessageRecord(
        id=int(row["id"]),
        conversation_id=str(row["conversation_id"]),
        user_id=str(row["user_id"]),
        role=str(row["role"]),  # type: ignore[arg-type]
        content=str(row["content"]),
        metadata=dict(raw_meta) if isinstance(raw_meta, Mapping) else {},
        created_at=row["created_at"],
    )


class ConversationRepository:
    """PostgreSQL persistence for users, conversations, and messages."""

    def __init__(self, database: Database) -> None:
        self._db = database

    def initialize(self) -> None:
        """Initialize core state tables and API user/conversation tables idempotently."""
        self._db.initialize()
        api_ddl = API_SCHEMA_PATH.read_text(encoding="utf-8")
        with self._db.transaction() as conn:
            conn.execute(api_ddl)

    def ensure_api_tables(self) -> None:
        """Apply only api_schema.sql inside a transaction when DB already exists."""
        core_ddl = SCHEMA_PATH.read_text(encoding="utf-8")
        api_ddl = API_SCHEMA_PATH.read_text(encoding="utf-8")
        with self._db.transaction() as conn:
            conn.execute(core_ddl)
            conn.execute(api_ddl)

    def upsert_user(self, user_id: str, *, display_name: str | None = None) -> UserRecord:
        """Create or update a user record."""
        clean_user = _clean_user_id(user_id)
        clean_name = _clean_optional_text(display_name)
        with self._db.transaction() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO users (user_id, display_name)
                    VALUES (%s, %s)
                    ON CONFLICT (user_id) DO UPDATE
                    SET display_name = COALESCE(EXCLUDED.display_name, users.display_name),
                        updated_at = NOW()
                    RETURNING user_id, display_name, created_at, updated_at
                    """,
                    (clean_user, clean_name),
                )
                row = cur.fetchone()
                assert row is not None
                return _row_to_user(row)

    def get_user(self, user_id: str) -> UserRecord | None:
        """Fetch a single user record by user_id."""
        clean_user = _clean_user_id(user_id)
        with self._db.transaction() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT user_id, display_name, created_at, updated_at FROM users WHERE user_id = %s",
                    (clean_user,),
                )
                row = cur.fetchone()
                return _row_to_user(row) if row is not None else None

    def list_users(self) -> list[UserRecord]:
        """List all registered users ordered by most recently updated."""
        with self._db.transaction() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT user_id, display_name, created_at, updated_at
                    FROM users
                    ORDER BY updated_at DESC, user_id ASC
                    """
                )
                return [_row_to_user(row) for row in cur.fetchall()]

    def create_conversation(
        self,
        user_id: str,
        *,
        title: str | None = None,
        conversation_id: str | None = None,
    ) -> ConversationRecord:
        """Create a new conversation for user_id, registering the user if absent."""
        clean_user = _clean_user_id(user_id)
        clean_title = _clean_optional_text(title)
        conv_id = _clean_optional_text(conversation_id) or uuid4().hex

        with self._db.transaction() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO users (user_id)
                    VALUES (%s)
                    ON CONFLICT (user_id) DO NOTHING
                    """,
                    (clean_user,),
                )
                cur.execute(
                    """
                    INSERT INTO conversations (id, user_id, title)
                    VALUES (%s, %s, %s)
                    RETURNING id, user_id, title, created_at, updated_at
                    """,
                    (conv_id, clean_user, clean_title),
                )
                row = cur.fetchone()
                assert row is not None
                return _row_to_conversation(row)

    def list_conversations(self, user_id: str | None = None) -> list[ConversationRecord]:
        """List conversations, optionally filtered by user_id."""
        clauses: list[str] = []
        params: list[object] = []
        if user_id is not None:
            clauses.append("user_id = %s")
            params.append(_clean_user_id(user_id))

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        query = f"""
            SELECT id, user_id, title, created_at, updated_at
            FROM conversations
            {where_sql}
            ORDER BY updated_at DESC, id ASC
        """
        with self._db.transaction() as conn:
            with conn.cursor() as cur:
                cur.execute(query, params)
                return [_row_to_conversation(row) for row in cur.fetchall()]

    def get_conversation(
        self,
        conversation_id: str,
        *,
        user_id: str | None = None,
    ) -> ConversationDetail | None:
        """Retrieve a conversation and its chronological messages."""
        clean_conv = _clean_optional_text(conversation_id)
        if clean_conv is None:
            raise ValueError("conversation_id must be a non-empty string.")

        query = "SELECT id, user_id, title, created_at, updated_at FROM conversations WHERE id = %s"
        params: list[object] = [clean_conv]
        if user_id is not None:
            query += " AND user_id = %s"
            params.append(_clean_user_id(user_id))

        with self._db.transaction() as conn:
            with conn.cursor() as cur:
                cur.execute(query, params)
                conv_row = cur.fetchone()
                if conv_row is None:
                    return None
                cur.execute(
                    """
                    SELECT id, conversation_id, user_id, role, content, metadata, created_at
                    FROM conversation_messages
                    WHERE conversation_id = %s
                    ORDER BY created_at ASC, id ASC
                    """,
                    (clean_conv,),
                )
                messages = [_row_to_message(row) for row in cur.fetchall()]
                return ConversationDetail(
                    conversation=_row_to_conversation(conv_row),
                    messages=messages,
                )

    def append_message(
        self,
        conversation_id: str,
        user_id: str,
        role: Literal["user", "assistant"],
        content: str,
        *,
        metadata: Mapping[str, Any] | None = None,
    ) -> MessageRecord:
        """Append a message to an existing conversation owned by user_id."""
        clean_conv = _clean_optional_text(conversation_id)
        if clean_conv is None:
            raise ValueError("conversation_id must be a non-empty string.")
        clean_user = _clean_user_id(user_id)
        clean_content = content.strip()
        if not clean_content:
            raise ValueError("message content must not be empty.")
        if role not in {"user", "assistant"}:
            raise ValueError("role must be 'user' or 'assistant'.")

        with self._db.transaction() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT id, user_id, title FROM conversations WHERE id = %s FOR UPDATE",
                    (clean_conv,),
                )
                conv_row = cur.fetchone()
                if conv_row is None or str(conv_row["user_id"]) != clean_user:
                    raise ConversationNotFoundError(
                        f"Conversation '{clean_conv}' was not found for user '{clean_user}'."
                    )

                cur.execute(
                    """
                    INSERT INTO conversation_messages (conversation_id, user_id, role, content, metadata)
                    VALUES (%s, %s, %s, %s, %s)
                    RETURNING id, conversation_id, user_id, role, content, metadata, created_at
                    """,
                    (
                        clean_conv,
                        clean_user,
                        role,
                        clean_content,
                        Jsonb(dict(metadata)) if metadata is not None else None,
                    ),
                )
                msg_row = cur.fetchone()
                assert msg_row is not None

                next_title = conv_row.get("title")
                if next_title is None and role == "user":
                    next_title = clean_content[:80]

                cur.execute(
                    """
                    UPDATE conversations
                    SET title = %s,
                        updated_at = NOW()
                    WHERE id = %s
                    """,
                    (next_title, clean_conv),
                )
                cur.execute(
                    "UPDATE users SET updated_at = NOW() WHERE user_id = %s",
                    (clean_user,),
                )
                return _row_to_message(msg_row)

    def get_history(self, conversation_id: str, *, limit: int = 20) -> list[dict[str, str]]:
        """Return the most recent conversation turns formatted for AURASystem.answer."""
        clean_conv = _clean_optional_text(conversation_id)
        if clean_conv is None:
            raise ValueError("conversation_id must be a non-empty string.")
        if limit <= 0:
            return []

        with self._db.transaction() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT role, content
                    FROM (
                        SELECT id, role, content, created_at
                        FROM conversation_messages
                        WHERE conversation_id = %s
                        ORDER BY created_at DESC, id DESC
                        LIMIT %s
                    ) AS recent
                    ORDER BY created_at ASC, id ASC
                    """,
                    (clean_conv, limit),
                )
                return [
                    {"role": str(row["role"]), "content": str(row["content"])}
                    for row in cur.fetchall()
                ]
