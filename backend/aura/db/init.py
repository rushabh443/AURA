"""CLI helper for idempotent PostgreSQL database and schema initialization."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from aura.db.conversations import ConversationRepository  # noqa: E402
from aura.db.database import Database, DatabaseError  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Initialize AURA PostgreSQL database schemas.")
    parser.add_argument(
        "--test-db",
        action="store_true",
        help="Target TEST_DATABASE_URL / derived *_test database instead of DATABASE_URL.",
    )
    parser.add_argument(
        "--core-only",
        action="store_true",
        help="Initialize only core state tables (schema.sql), omitting API conversation tables.",
    )
    parser.add_argument(
        "--check-only",
        action="store_true",
        help="Only verify PostgreSQL connectivity without creating databases or tables.",
    )
    args = parser.parse_args(argv)

    db = Database(use_test_db=args.test_db)
    try:
        if args.check_only:
            ok = db.check_connection()
            print(f"PostgreSQL connectivity ({db.safe_url}): {'OK' if ok else 'FAILED'}")
            return 0 if ok else 1

        if args.core_only:
            db.initialize()
            print(f"Initialized core state schema on {db.safe_url}.")
        else:
            ConversationRepository(db).initialize()
            print(f"Initialized core + API schemas on {db.safe_url}.")
        return 0
    except DatabaseError as exc:
        print(f"Database initialization failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
