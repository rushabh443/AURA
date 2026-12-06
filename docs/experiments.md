# Module 10 — Full Dataset and Controlled Experiments

## Dataset Overview

The expanded multi-turn evaluation dataset lives under `data/experiments/` and contains **120 scenarios (178 turns)** across 8 categories:

| Split | Scenarios | Turns | Path | Status |
| :--- | ---: | ---: | :--- | :--- |
| `dev` | 70 | 104 | `data/experiments/dev.json` | Development & error inspection |
| `heldout` | 50 | 74 | `data/experiments/heldout.json` | **Frozen** (`data/experiments/heldout.sha256`) |

Categories covered in both `dev` and `heldout`:
- `profile_recall`
- `preference_change`
- `temporary_override`
- `conflict_resolution`
- `revocation`
- `goal_change`
- `noisy_history`
- `tool_selection` (`calculator`, `document_rag`, `direct_answer`)

The isolated document corpus for `document_rag` scenarios is `data/experiments/docs/knowledge_base.md`.

## Heldout Freeze Integrity

`data/experiments/heldout.sha256` records the SHA-256 digest of `data/experiments/heldout.json` (and `data/extraction/eval_heldout.json`).
`eval/run_experiments.py` automatically verifies this SHA-256 before loading `heldout` and raises `HeldoutFreezeError` if any mismatch is detected. Do not tune prompts, rules, or thresholds against `heldout` results.

## Running Validation and Live Experiments (Windows PowerShell)

Offline validation & freeze check:
```powershell
.\.venv\Scripts\python.exe eval/validate_data.py
.\.venv\Scripts\python.exe eval/run_experiments.py --split all --validate-only --verify-freeze
```

Live S1–S5 experiments (requires running PostgreSQL with `TEST_DATABASE_URL` / `aura_test` and running Ollama with target models):
```powershell
# Development split across S1-S5
.\.venv\Scripts\python.exe eval/run_experiments.py --split dev --models qwen2.5:1.5b qwen2.5:3b

# Frozen heldout evaluation
.\.venv\Scripts\python.exe eval/run_experiments.py --split heldout --models qwen2.5:1.5b qwen2.5:3b

# Ablation: S5 with deterministic rule-only extractor (no LLM extraction)
.\.venv\Scripts\python.exe eval/run_experiments.py --split dev --systems S5 --ablation rule_only_extractor --models qwen2.5:3b
```

Each run creates a timestamped directory under `eval/results/experiments/` containing:
- `turns.jsonl`: raw per-turn responses, retrieved memory, operations, state transitions, tokens, and latency
- `summary.csv`: per-model / system / variant aggregate metrics
- `category_breakdown.csv`: per-category accuracy and memory breakdown
- `failures.json`: categorized infrastructure errors and quality failures
- `manifest.json`: dataset/freeze SHA-256 hashes, package versions, `GENERATION_OPTIONS`, and completion status

## Current Status

- Dataset validation, freeze manifest, experiment runner, ablation support, and offline unit tests are complete and verified.
- Live S1–S5 comparative runs and failure analysis await a running PostgreSQL instance (`aura_test`) and Ollama model execution. No metrics are fabricated.
