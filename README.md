# AURA — Adaptive User-aware Reasoning Assistant

AURA is a modular research architecture built on top of small local open-source LLMs (`qwen2.5:1.5b` and `qwen2.5:3b` via Ollama). Instead of modifying model weights, AURA adds explicit user-state extraction, PostgreSQL persistence, deterministic conflict resolution, relevance-filtered memory retrieval, deterministic planning, tool orchestration (`calculator`, `document_rag`, `direct_answer`), a FastAPI backend, a React + TypeScript UI, and controlled `S1–S5` evaluation harnesses.

## Repository Layout

- `backend/aura/`: Core agent, schemas, extractors, PostgreSQL repositories, conflict resolver, LangGraph pipeline, baselines (`S1–S5`), CLI, and FastAPI backend
- `backend/tests/`: Unit, API, and PostgreSQL/Ollama integration tests
- `frontend/`: Vite + React + TypeScript web interface
- `data/`: Extraction datasets, pilot scenarios, full 120-scenario `dev` + frozen `heldout` experiment datasets, and synthetic RAG documents
- `eval/`: Validation, benchmarking, extractor evaluation, baseline comparison, pilot runner, and full experiment runner
- `docs/`: Architecture/API/frontend/experiment guides, progress log, demo guide, and final research report

## Setup (Windows PowerShell)

1. **Prerequisites:** Python 3.11+, PostgreSQL 15+, Node.js 20+, and [Ollama](https://ollama.com/).
2. **Backend environment:**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```
3. **Configuration:** Copy `.env.example` to `.env` and update `DATABASE_URL` / `TEST_DATABASE_URL` (never commit `.env`).
4. **Ollama models:**
   ```powershell
   ollama pull qwen2.5:1.5b
   ollama pull qwen2.5:3b
   ```
5. **Initialize PostgreSQL schemas:**
   ```powershell
   $env:PYTHONPATH = "backend"
   .\.venv\Scripts\python.exe -m aura.db.init
   ```
6. **Frontend dependencies:**
   ```powershell
   cd frontend
   npm install
   ```

## Running the System

- **FastAPI Backend:**
  ```powershell
  $env:PYTHONPATH = "backend"
  .\.venv\Scripts\python.exe -m uvicorn aura.api.app:app --app-dir backend --reload --host 127.0.0.1 --port 8000
  ```
- **React Frontend:**
  ```powershell
  cd frontend
  npm run dev
  ```
- **Terminal CLI Demo:**
  ```powershell
  $env:PYTHONPATH = "backend"
  .\.venv\Scripts\python.exe -m aura.cli --user-id demo_user
  ```

## Verification & Evaluation

```powershell
# Offline data + unit + API tests
.\.venv\Scripts\python.exe eval/validate_data.py
.\.venv\Scripts\python.exe eval/run_experiments.py --split all --validate-only --verify-freeze
.\.venv\Scripts\python.exe -m pytest backend/tests/test_experiments.py backend/tests/test_api.py backend/tests/test_pilot.py backend/tests/test_schemas.py backend/tests/test_extractor.py backend/tests/test_ollama_client.py -m "not integration" -q

# Full suite (requires running PostgreSQL aura_test + Ollama)
.\.venv\Scripts\python.exe -m pytest backend/tests -v -rs

# Controlled S1-S5 evaluation (requires running PostgreSQL aura_test + Ollama)
.\.venv\Scripts\python.exe eval/run_experiments.py --split dev --models qwen2.5:1.5b qwen2.5:3b
```

## Documentation

- [Research Report](docs/report.md)
- [Live Demonstration Guide](docs/demo.md)
- [FastAPI Reference](docs/api.md)
- [React Frontend Guide](docs/frontend.md)
- [Module 10 Experiments Guide](docs/experiments.md)
- [Development Progress Log](docs/progress.md)
