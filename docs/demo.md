# AURA Demonstration Guide

This guide walks through verifying and demonstrating AURA end-to-end across PostgreSQL, Ollama, FastAPI, React, and the CLI.

## 1. Pre-flight Verification

1. Ensure PostgreSQL is running and `.env` has valid `DATABASE_URL` and `TEST_DATABASE_URL` (`aura` and `aura_test`).
2. Ensure Ollama is running (`ollama serve`) with `qwen2.5:1.5b` and/or `qwen2.5:3b` pulled.
3. Initialize schemas idempotently:
   ```powershell
   $env:PYTHONPATH = "backend"
   .\.venv\Scripts\python.exe -m aura.db.init
   ```

## 2. Start the Web Stack

- **Terminal 1 (FastAPI Backend):**
  ```powershell
  $env:PYTHONPATH = "backend"
  .\.venv\Scripts\python.exe -m uvicorn aura.api.app:app --app-dir backend --host 127.0.0.1 --port 8000
  ```
  Verify `http://127.0.0.1:8000/health` returns `"status": "ok"` and `"database_ok": true`.
- **Terminal 2 (React Frontend):**
  ```powershell
  cd frontend
  npm run dev
  ```
  Open `http://127.0.0.1:5173`.

## 3. Recommended Live Demo Script (5 Turns)

1. **Establish a long-term preference:**
   - Send: `From now on, keep your answers concise and respond in English.`
   - Inspect the **State** tab in the right-hand Memory & Trace panel: `answer_length=concise` and `language=English` appear in `long_term` scope.
2. **Verify preference recall:**
   - Send: `Explain recursion.`
   - Observe a concise English explanation and check the **Last Turn** tab showing `retrieved_memory` and `direct_answer`.
3. **Demonstrate temporary override without overwriting long-term state:**
   - Send: `For this answer only, respond in Hindi. Explain a stack.`
   - Observe the Hindi response, then send `Explain a queue.` and verify AURA automatically reverts to `English` (`override_once` cleaned up after the turn).
4. **Demonstrate deterministic tool selection (`calculator`):**
   - Send: `What is 15% of 2480?`
   - Observe `selected_tool=calculator`, `372` in tool output, and concise formatting preserved.
5. **Demonstrate state revocation & history audit:**
   - Send: `Forget my answer length preference.`
   - Open the **History** tab (check *Load state transition history*) to show immutable `created` / `deactivated` state transitions preserved in PostgreSQL.

## 4. Terminal CLI Alternative

For a pure terminal demonstration without FastAPI/React:

```powershell
$env:PYTHONPATH = "backend"
.\.venv\Scripts\python.exe -m aura.cli --user-id demo_user --model qwen2.5:3b
```
