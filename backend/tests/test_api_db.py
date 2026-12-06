"""Real PostgreSQL integration tests for Module 8 ConversationRepository."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from aura.db import ConversationNotFoundError, ConversationRepository, Database, resolve_database_url


@pytest.fixture(scope="module")
def pg_api_db() -> Iterator[Database]:
    db_url = resolve_database_url(use_test_db=True)
    db = Database(database_url=db_url)
    assert db.safe_url.endswith("/aura_test") or "test" in db.safe_url.rsplit("/", 1)[-1]
    repo = ConversationRepository(db)
    repo.initialize()
    yield db
    with db.transaction() as conn:
        conn.execute("DROP TABLE IF EXISTS conversation_messages, conversations, users CASCADE")


@pytest.fixture(autouse=True)
def clean_api_tables(pg_api_db: Database) -> Iterator[None]:
    def _truncate() -> None:
        with pg_api_db.transaction() as conn:
            conn.execute(
                "TRUNCATE TABLE conversation_messages, conversations, users, state_history, state_items "
                "RESTART IDENTITY CASCADE"
            )

    _truncate()
    yield
    _truncate()


def test_postgres_conversation_repository_lifecycle(pg_api_db: Database) -> None:
    repo = ConversationRepository(pg_api_db)

    user = repo.upsert_user("alice", display_name="Alice")
    assert user.user_id == "alice"
    assert user.display_name == "Alice"

    conv = repo.create_conversation("alice")
    repo.append_message(conv.id, "alice", "user", "Explain recursion.")
    repo.append_message(
        conv.id,
        "alice",
        "assistant",
        "Recursion is a function calling itself.",
        metadata={"selected_tool": "direct_answer"},
    )

    detail = repo.get_conversation(conv.id, user_id="alice")
    assert detail is not None
    assert detail.conversation.title == "Explain recursion."
    assert [m.role for m in detail.messages] == ["user", "assistant"]
    assert repo.get_history(conv.id) == [
        {"role": "user", "content": "Explain recursion."},
        {"role": "assistant", "content": "Recursion is a function calling itself."},
    ]

    with pytest.raises(ConversationNotFoundError):
        repo.append_message(conv.id, "bob", "user", "Wrong owner")
