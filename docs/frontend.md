# AURA React Frontend (Module 9)

The frontend is a responsive React + TypeScript application (built with Vite) that integrates with the Module 8 FastAPI backend.

## Setup & Run (Windows PowerShell)

1. Start the FastAPI backend (from `AURA/`):
   ```powershell
   $env:PYTHONPATH = "backend"
   .\.venv\Scripts\python.exe -m uvicorn aura.api.app:app --app-dir backend --reload --host 127.0.0.1 --port 8000
   ```
2. Install frontend dependencies and start the Vite dev server (from `AURA/frontend/`):
   ```powershell
   npm install
   npm run dev
   ```
   Open `http://127.0.0.1:5173`.

### Environment Variable

Copy `frontend/.env.example` to `frontend/.env` only if the FastAPI server runs on a non-default URL:

```env
VITE_API_BASE_URL=http://127.0.0.1:8000
```

## Implemented Features

- **User Identification & Switching** (`src/components/UserBar.tsx`): Switch among registered users (`GET /users`), create/register a new user (`POST /users`), pick an Ollama model (`Server default`, `qwen2.5:1.5b`, `qwen2.5:3b`), and view live API + DB readiness (`GET /health`).
- **Conversation History Sidebar** (`src/components/ConversationSidebar.tsx`): Start new threads and browse/load prior user conversations (`GET /conversations`, `GET /conversations/{id}`).
- **Chat Interface** (`src/components/ChatPanel.tsx`): Send messages (`POST /chat`), display user/AURA turns with per-turn tool/memory/latency chips, show loading state while waiting on the LLM, and surface dismissible API/network errors.
- **Memory & Tool Execution Inspector** (`src/components/MemoryInspector.tsx`):
  - **State tab:** Active `effective_state` (`field`, `value`, `scope`, `source`, `confidence`, `priority`) plus optional inactive/overridden items (`GET /users/{user_id}/memory`).
  - **Last Turn tab:** Retrieved memory references with retrieval reasons, planner intent/style/rationale, tool output/errors, token counts, latency, and conflict decisions.
  - **History tab:** Opt-in state transition audit list (`created`, `updated`, `deactivated`).
- **Responsive Design** (`src/styles.css`): Three-pane desktop layout that collapses sidebars into toggleable mobile drawers below `980px`.
- **Security:** Only sanitized API response schemas are consumed; no database URLs, credentials, or internal connection details are exposed.
