# AURA FastAPI Backend (Module 8)

The FastAPI backend exposes the core `AURASystem` pipeline (`system.answer(user_id, message, history=...)`), user/conversation management, and sanitized memory inspection over HTTP while keeping `backend/aura/agent/` independent of FastAPI.

## Running Locally (Windows PowerShell)

From the repository root (`AURA/`):

```powershell
$env:PYTHONPATH = "backend"
.\.venv\Scripts\python.exe -m uvicorn aura.api.app:app --app-dir backend --reload --host 127.0.0.1 --port 8000
```

Interactive OpenAPI docs are available at `http://127.0.0.1:8000/docs` when the server is running.

### Configuration

- `OLLAMA_HOST`: Ollama server URL (default `http://localhost:11434`)
- `DEV_MODEL`: Default model used when `ChatRequest.model` is omitted (default `qwen2.5:1.5b`)
- `MAIN_MODEL`: Secondary configured model (default `qwen2.5:3b`)
- `DATABASE_URL`: PostgreSQL connection URL (never logged or returned by any endpoint)
- `CORS_ORIGINS`: JSON list of allowed frontend origins (defaults to `localhost:5173`, `127.0.0.1:5173`, `localhost:3000`, `127.0.0.1:3000`)

## Database Tables

Core user-state tables remain in `backend/aura/db/schema.sql` (`state_items`, `state_history`).
API user and conversation persistence uses idempotent tables in `backend/aura/db/api_schema.sql`:

- `users` (`user_id`, `display_name`, `created_at`, `updated_at`)
- `conversations` (`id`, `user_id`, `title`, `created_at`, `updated_at`)
- `conversation_messages` (`id`, `conversation_id`, `user_id`, `role`, `content`, `metadata`, `created_at`)

## Endpoints

### `GET /health`
Returns service readiness (`status`: `"ok"` or `"degraded"`, `database_ok`, `ollama_host`, `default_model`). Does not expose database credentials.

### Users
- `POST /users` (`201 Created`): Create or update a user (`{"user_id": "alice", "display_name": "Alice"}`).
- `GET /users`: List known users ordered by recent activity.
- `GET /users/{user_id}`: Fetch a user profile (`404` if missing).
- `GET /users/{user_id}/conversations`: List conversations for `user_id`.

### Conversations
- `POST /conversations` (`201 Created`): Create a conversation (`{"user_id": "alice", "title": "Optional title"}`). Auto-registers the user if absent.
- `GET /conversations?user_id=...`: List conversations (all or filtered by `user_id`).
- `GET /conversations/{conversation_id}?user_id=...`: Return conversation metadata and chronological messages (`404` if missing or owned by another user).

### Chat
- `POST /chat`:
  - Request: `{"user_id": "alice", "message": "Explain recursion.", "conversation_id": null, "model": null}`
  - Behavior: Uses `conversation_id` (loading recent persisted turns as `history`) or creates a new conversation automatically, executes `AURASystem.answer(...)`, persists both `user` and `assistant` messages, and returns `ChatResponse` (`conversation_id`, `user_id`, `message`, `response`, `retrieved_memory`, `plan`, `tool_result`, `execution_metadata`).

### Memory Inspection
- `GET /users/{user_id}/memory?include_inactive=false&include_history=false`:
  - Returns `effective_state`, `all_items`, and optional `history` via `SafeMemoryItem` and `SafeHistoryEntry` without exposing internal DB URLs or secrets.

## Error Responses

All errors return a uniform JSON shape (`{"error_code": "...", "detail": "..."}`):
- `400` (`invalid_request`): Invalid domain arguments (`ValueError`)
- `404` (`not_found`): Missing user, conversation, or state item
- `422` (`validation_error`): Pydantic / FastAPI request validation failure (including blank strings or unknown extra fields)
- `503` (`database_unavailable` / `llm_unavailable`): PostgreSQL or Ollama connection/model unavailability (database URLs are redacted)
- `500` (`database_error` / `pipeline_error` / `tool_error`): Unexpected backend failure
