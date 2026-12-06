# AURA: Adaptive User-aware Reasoning Assistant
### Architecture, Implementation, and Controlled Evaluation Framework on Local Open-Source LLMs

---

## 1. Abstract

Large Language Models (LLMs) deployed locally at small parameter scales (`1.5B–3B`) are attractive for privacy-preserving, low-cost assistants, yet standard chat loops struggle to maintain evolving, non-contradictory user state across turns and sessions. We present **AURA (Adaptive User-aware Reasoning Assistant)**, an explicit agent architecture layered around local `Qwen2.5` models (`qwen2.5:1.5b` and `qwen2.5:3b` via Ollama) without training or fine-tuning a new foundation model. AURA combines schema-validated structured state extraction (with deterministic rule-based fallback), PostgreSQL persistence with immutable `state_history`, deterministic conflict resolution supporting source authority, priority, temporary overrides, expiration, and revocation, query-relevant memory filtering, deterministic planning and tool orchestration (`calculator`, `document_rag`, `direct_answer`) in LangGraph, a FastAPI REST API, and a React + TypeScript interface. To evaluate whether explicit user-state management outperforms simpler memory designs, we implement five controlled system configurations (**S1–S5**) and a 120-scenario (`178`-turn) development and frozen heldout benchmark suite. Offline verification, extractor benchmarks (`C2`), single-case baseline wiring (`C6`), API/frontend builds (`C8–C9`), and dataset validation (`169` records across Modules 1–10) pass; full multi-turn live `S1–S5` execution over the Module 7 and Module 10 benchmarks remains pending on a machine configured with both PostgreSQL and Ollama.

---

## 2. Introduction

Conversational assistants frequently fail when user preferences shift over time, collide with noisy small talk, or require temporary one-turn exceptions (such as switching output language or requesting a detailed answer for a single question). Relying solely on raw conversation transcripts increases prompt length, mixes stale preferences with current instructions, and gives no deterministic audit trail when two instructions contradict each other.

AURA addresses this gap at the **agent systems level**. Rather than training a custom LLM, AURA wraps a configurable local LLM (`qwen2.5:1.5b` or `qwen2.5:3b`) inside a structured state-management and reasoning pipeline.

---

## 3. Problem Statement

Conventional chat-history or naive profile-injection LLM setups face five recurring challenges:

1. **Preference drift and updates:** A user changes a long-term preference (e.g., switching response language from `Hindi` to `English` or changing `current_goal`).
2. **Temporary overrides vs. long-term state:** A single-turn request ("Just for this answer, reply in Hindi") should not overwrite the user's persistent long-term preference.
3. **Contradictory signals:** Inferred or low-priority preferences must not silently override explicit, higher-priority, or newer user directives.
4. **Revocation and expiration:** Users need to clear preferences ("Forget my language preference") or expire temporary overrides reliably.
5. **Prompt bloat and tool routing:** Injecting an entire user profile into every prompt wastes context budget, while small local models benefit from deterministic routing to exact tools (`calculator`, local `document_rag`) when appropriate.

---

## 4. Research Objectives

1. Design and implement a modular, typed user-state extraction and PostgreSQL persistence layer (`state_items`, `state_history`) independent of any web framework.
2. Implement deterministic, explainable conflict resolution rules with full history preservation.
3. Build a 9-node LangGraph orchestration pipeline (`AURASystem.answer`) integrating memory filtering, planning, tool execution, and local Qwen2.5 generation.
4. Implement five controlled experimental configurations (**S1–S5**) under identical generation settings (`temperature=0`, `seed=42`, `num_ctx=4096`).
5. Construct reproducible pilot and full-scale (`120`-scenario, `178`-turn) datasets with a frozen `heldout` split, alongside a decoupled FastAPI backend and React + TypeScript interface.

---

## 5. Related Work

- **Memory-augmented and stateful agents:** Prior agent architectures separate working context from persistent memory (e.g., episodic/semantic memory stores and MemGPT-style tiered context management), motivating AURA's separation between PostgreSQL `state_items` and query-filtered prompt injection.
- **Graph-based agent orchestration:** Stateful graph workflows (LangGraph) enable explicit node-level inspection, deterministic tool gating, and reproducible telemetry compared to unconstrained tool loops.
- **Retrieval-Augmented Generation (RAG):** Lexical and dense retrieval baselines (represented in AURA by `S3` lexical TF-IDF memory and `DocumentRAGTool`) retrieve unstructured text snippets by lexical overlap, which struggles when preferences are phrased differently from the query or conflict across timestamps.
- **Small open-weight local models:** `Qwen2.5` (`1.5B`, `3B`) served locally via Ollama enables reproducible, privacy-preserving experiments on consumer hardware, highlighting the value of structured scaffolding around compact models.

---

## 6. Proposed Architecture

AURA organizes reasoning into nine decoupled layers exposed through `AURASystem.answer(user_id, message, history=...)`:

```mermaid
flowchart TD
    UI["React + TypeScript Frontend (Module 9)"] --> API["FastAPI REST API (Module 8)"]
    CLI["Terminal CLI (Module 5)"] --> CORE["AURASystem.answer (LangGraph Pipeline)"]
    API --> CORE
    API --> CONVDB["PostgreSQL: users, conversations, conversation_messages"]

    subgraph CORE_ARCH["Core AURA Agent Architecture (Modules 0-6)"]
        CORE --> EX["Layer 2: StateExtractor (Qwen2.5 JSON + Rule Fallback)"]
        EX --> CR["Layer 4: ConflictResolver (Deterministic Policies)"]
        CR --> SM["Layer 3: StateManager & StateRepository"]
        SM --> STATEDB["PostgreSQL: state_items, state_history"]
        CR --> MR["Layer 5: Query-Relevant Memory Retrieval"]
        MR --> PL["Layer 6: DeterministicPlanner"]
        PL --> TS["Layer 7: Tool Selector & Executor"]
        TS --> T1["calculator (AST)"]
        TS --> T2["document_rag (TF-IDF)"]
        TS --> T3["direct_answer"]
        T1 --> RG["Layer 8: Response Generator (Qwen2.5 via Ollama)"]
        T2 --> RG
        T3 --> RG
        RG --> LOG["ExecutionLog & Turn Cleanup"]
    end
```

### 9-Node LangGraph Execution Flow

```mermaid
flowchart LR
    S(["START"]) --> N1["1. input_processing"]
    N1 --> N2["2. state_extraction"]
    N2 --> N3["3. state_update (ConflictResolver + StateManager)"]
    N3 --> N4["4. memory_retrieval"]
    N4 --> N5["5. planner"]
    N5 --> N6["6. tool_selection"]
    N6 --> N7["7. tool_execution"]
    N7 --> N8["8. response_generation (+ override_once cleanup)"]
    N8 --> N9["9. execution_logging"]
    N9 --> E(["END"])
```

---

## 7. Methodology

### 7.1 Controlled Experimental Configurations (S1–S5)

All five configurations share `OllamaClient`, `GENERATION_OPTIONS` (`temperature=0`, `seed=42`, `num_ctx=4096`), and a single untimed warm-up call per model (`warmup_model`) before timing:

| ID | Configuration | Conversation History | Persistent Memory | Conflict Resolution & Tools |
| :--- | :--- | :--- | :--- | :--- |
| **S1** | Current Query Only | Ignored | None | None |
| **S2** | Conversation History | Passed verbatim | None | None |
| **S3** | RAG Memory | User turns indexed | Lexical TF-IDF snippets | None |
| **S4** | Static Profile | Passed | Fixed `static_profile` | None (no dynamic updates) |
| **S5** | Full AURA | Passed | PostgreSQL evolving state | Full 9-node pipeline + tools |

### 7.2 Conflict Resolution Policies

`ConflictResolver` (`backend/aura/services/conflict_resolver.py`) applies deterministic precedence:
1. **Expiration & cleanup:** Active `temporary` items past `expires_at` are deactivated before resolution; `override_once` items are deactivated at turn end.
2. **Repeated values:** Identical same-scope active values resolve to `keep_existing` (`same_value_repeated`).
3. **Stale timestamps:** Incoming items older than active state resolve to `keep_existing` (`older_timestamp_rejected`).
4. **Source authority:** `inferred` cannot override active `explicit`/`feedback` (`inferred_cannot_override_explicit`); `explicit`/`feedback` supersedes `inferred` (`explicit_supersedes_inferred`).
5. **Priority & recency:** Within the same source tier, lower priority is rejected; equal or higher priority updates the item while recording immutable `JSONB` snapshots in `state_history`.
6. **Temporary scope isolation & revocation:** `temporary` overrides coexist with `long_term` state without destroying it; `revoke` deactivates matching items and restores any preserved `long_term` state.

### 7.3 Evaluation Datasets & Metrics

- **Extraction dataset (`data/extraction/`):** `20` `dev`, `10` `heldout`, `6` `examples` (`36` `ExtractionExample` records).
- **Development pilot (`data/pilot/dev.json`):** `12` scenarios (`16` turns) + `data/pilot/docs/handbook.md`.
- **Full experiment suite (`data/experiments/`):** `70` `dev` scenarios (`104` turns) and `50` **frozen** `heldout` scenarios (`74` turns) = **`120` scenarios (`178` turns)** across 8 categories (`profile_recall`, `preference_change`, `temporary_override`, `conflict_resolution`, `revocation`, `goal_change`, `noisy_history`, `tool_selection`), protected by SHA-256 verification (`data/experiments/heldout.sha256`).
- **Metrics:** Rule-based response checks (`max_words`, `min_words`, `language` script heuristic, `contains`, `not_contains`), structured memory recall/precision, extraction exact match, post-turn persistent state exact match, tool-selection accuracy (`S5`), token counts, and end-to-end/generation latency.

---

## 8. Implementation Summary (Modules 0–11)

| Module | Component | Key Artifacts |
| :--- | :--- | :--- |
| **0–1** | Ollama Client & Schemas | `backend/aura/config.py`, `llm/ollama_client.py`, `schemas.py`, `eval/bench.py`, `eval/validate_data.py` |
| **2** | State Extractor | `backend/aura/extractor.py`, `rule_extractor.py`, `prompts/extractor.txt`, `eval/eval_extractor.py` |
| **3–4** | State Manager & Conflict Resolver | `backend/aura/db/schema.sql`, `database.py`, `repository.py`, `services/state_manager.py`, `conflict_resolver.py` |
| **5** | Core LangGraph Pipeline & CLI | `backend/aura/agent/` (`pipeline.py`, `memory.py`, `planner.py`, `system.py`), `tools/`, `cli.py` |
| **6** | S1–S5 Baselines | `backend/aura/baselines/` (`base.py`, `systems.py`), `eval/eval_baselines.py` |
| **7** | Pilot Runner | `backend/aura/evaluation_schemas.py`, `eval/pilot.py`, `data/pilot/` |
| **8** | FastAPI Backend | `backend/aura/api/` (`app.py`, `schemas.py`, `dependencies.py`, `routes/`), `db/conversations.py`, `db/api_schema.sql` |
| **9** | React + TS Frontend | `frontend/src/` (`App.tsx`, `api/client.ts`, `components/`), `docs/frontend.md` |
| **10** | Full Dataset & Experiments | `data/experiments/` (`dev.json`, `heldout.json`, `heldout.sha256`), `eval/run_experiments.py` |
| **11** | Polish, Demo & Report | `backend/aura/db/init.py`, `README.md`, `docs/demo.md`, `docs/report.md` |

---

## 9. Experimental Setup

- **Recorded C0–C6 Hardware/OS Environment (`docs/progress.md`):** Windows (`10.0.26300`), 12th Gen Intel Core i5-12450HX, 11.7 GiB RAM, NVIDIA GeForce RTX 2050 (4096 MiB VRAM, CUDA 13.2), PostgreSQL 17.11 (`aura` and `aura_test`), Ollama (`qwen2.5:1.5b` and `qwen2.5:3b`).
- **Current Module 8–11 Verification Environment:** Windows, Python `3.13.6`, Node `v22.20.0`, `ollama 0.6.5` (client), `langgraph 1.2.25`, `pydantic 2.14.4`, `psycopg 3.3.9`, `fastapi 0.165.2`, `uvicorn 0.55.0`; PostgreSQL not installed locally on this verification host, and only `qwen2.5:3b` pulled locally in Ollama.

---

## 10. Results (Observed Only — No Fabricated Metrics)

### 10.1 Module 0 Ollama Benchmark (`eval/results/bench_20261206_212141.csv`)

| Model | Average tokens/sec | Schema-invalid outputs (of 4) | Notes |
| :--- | ---: | ---: | :--- |
| `qwen2.5:1.5b` | 42.15 | 0 | Schema-valid JSON on all 4 prompts |
| `qwen2.5:3b` | 28.51 | 0 | Schema-valid JSON on all 4 prompts |

### 10.2 Module 2 State Extractor Evaluation (`eval/results/extractor_all_20261206_214003.csv`)

| Split | Model / Method | Exact Match | First-Try Valid JSON | Retry Rate | Fallback Rate | Avg Input Tokens | Avg Latency (s) |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `dev` (`n=20`) | `qwen2.5:1.5b` | 12/20 (60.0%) | 100.0% | 0.0% | 0.0% | 630.1 | 0.797 |
| `dev` (`n=20`) | `qwen2.5:3b` | 17/20 (85.0%) | 75.0% | 25.0% | 10.0% | 833.8 | 1.387 |
| `dev` (`n=20`) | `rule_based` | 13/20 (65.0%) | N/A | N/A | 100.0% | 0.0 | 0.000 |
| `heldout` (`n=10`) | `qwen2.5:1.5b` | 4/10 (40.0%) | 90.0% | 10.0% | 0.0% | 707.0 | 1.083 |
| `heldout` (`n=10`) | `qwen2.5:3b` | 4/10 (40.0%) | 90.0% | 10.0% | 0.0% | 708.4 | 1.591 |
| `heldout` (`n=10`) | `rule_based` | 7/10 (70.0%) | N/A | N/A | 100.0% | 0.0 | 0.000 |

### 10.3 Module 6 Single-Case Baseline Sanity Run (`eval/results/baselines_dev_20261206_235414.csv`)

> **Important scope caveat:** Run on `1` `TestCase` (`tc_001`) to verify end-to-end `S1–S5` telemetry; not statistically significant for comparative claims.

| Model | System | Checks | Memory Relevance | Tool Accuracy | Total Input Tokens (Ext / Gen) | Output Tokens (Ext / Gen) | E2E Latency (s) | Gen Latency (s) |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `qwen2.5:1.5b` | `S1` | 5/5 (100.0%) | 0.0000 | N/A | 77.0 | 16.0 | 0.226 | 0.226 |
| `qwen2.5:1.5b` | `S2` | 5/5 (100.0%) | 0.0000 | N/A | 110.0 | 16.0 | 0.211 | 0.211 |
| `qwen2.5:1.5b` | `S3` | 4/5 (80.0%) | 0.0000 | N/A | 77.0 | 85.0 | 1.025 | 1.025 |
| `qwen2.5:1.5b` | `S4` | 4/5 (80.0%) | 0.6667 | N/A | 124.0 | 85.0 | 1.016 | 1.016 |
| `qwen2.5:1.5b` | `S5` | 5/5 (100.0%) | 0.6667 | 100.0% | 930.0 (663.0 / 267.0) | 48.0 (32.0 / 16.0) | 1.298 | 0.264 |
| `qwen2.5:3b` | `S1` | 4/5 (80.0%) | 0.0000 | N/A | 77.0 | 98.0 | 2.019 | 2.019 |
| `qwen2.5:3b` | `S2` | 5/5 (100.0%) | 0.0000 | N/A | 110.0 | 16.0 | 0.360 | 0.360 |
| `qwen2.5:3b` | `S3` | 5/5 (100.0%) | 0.0000 | N/A | 77.0 | 66.0 | 1.392 | 1.393 |
| `qwen2.5:3b` | `S4` | 5/5 (100.0%) | 0.6667 | N/A | 124.0 | 16.0 | 0.361 | 0.361 |
| `qwen2.5:3b` | `S5` | 5/5 (100.0%) | 0.6667 | 100.0% | 930.0 (663.0 / 267.0) | 30.0 (26.0 / 4.0) | 1.281 | 0.209 |

### 10.4 Module 7 & Module 10 Live Execution Status

- **Partial live `S1` observation on `qwen2.5:3b` (`eval/results/pilot/20261206T202725Z_0103bf6d/turns.jsonl`, 4 turns before cancellation):** `S1` failed `pilot_01` (`max_words <= 70`, produced `307` output tokens in `44.85s`) and `pilot_02` (answered in English when `Hindi` was expected, `195` tokens in `30.01s`), and passed `pilot_03` turns `0–1` (`English` present in query, `18.75s` and `58.28s`).
- **Pending full runs:** Full `S1–S5` pilot (`12` scenarios) and full Module 10 experiment runs (`120` scenarios, `dev` + frozen `heldout`, plus `rule_only_extractor` ablation) have not yet completed live execution on a host with PostgreSQL and both Qwen2.5 models active. Accordingly, no `S5 > S1–S4` superiority claim is made here.

---

## 11. Discussion

1. **Extractor latency vs. exact-match trade-off:** In `C2`, `qwen2.5:3b` achieved higher `dev` exact match (`85.0%`) than `qwen2.5:1.5b` (`60.0%`), but dropped to `40.0%` on the 10-item `heldout` split while `rule_based` scored `70.0%`, indicating prompt generalization fragility on small local models and justifying AURA's hybrid LLM + deterministic fallback design.
2. **Token overhead of `S5`:** In `C6` (`tc_001`), `S5` consumed `930` input tokens (`663` extraction + `267` generation) vs. `77–124` for `S1–S4`, highlighting why deterministic rule-only extraction (`--ablation rule_only_extractor`) and lightweight planning are important levers to measure against accuracy.
3. **Host-dependent inference latency:** Local generation latency depends strongly on GPU VRAM offloading; when `qwen2.5:3b` runs slow/CPU-bound (~`6–7 tok/s`), multi-turn `120`-scenario sweeps across 5 systems require dedicated batch runtime.

---

## 12. Limitations

- **Live `S1–S5` full-dataset results pending:** PostgreSQL was unavailable on the Module 8–11 verification host, and the partial `S1–S4` pilot run was canceled due to ~38s/turn local inference time.
- **Lexical retrieval (`S3` and `DocumentRAGTool`):** TF-IDF/lexical matching fails on zero-overlap paraphrases unless dense embeddings are introduced.
- **Fixed state taxonomy:** Core state fields are constrained to six schema fields (`answer_length`, `knowledge_level`, `example_style`, `language`, `urgency`, `current_goal`), with strict string matching on `current_goal` evaluation.
- **Heuristic response checks:** `CheckType.language` detects Devanagari vs. Latin/ASCII characters rather than full linguistic fluency, and lexical checks do not substitute for human evaluation.

---

## 13. Conclusion

AURA delivers a complete, decoupled, end-to-end user-aware agent architecture spanning schema validation, hybrid state extraction, PostgreSQL state/history persistence, deterministic conflict resolution, a 9-node LangGraph pipeline, `S1–S5` controlled baselines, FastAPI endpoints, a React + TypeScript UI, and a `120`-scenario (`178`-turn) frozen-heldout evaluation harness. Every offline component, dataset, API contract, and frontend build is verified; completing the live `S1–S5` runs on a PostgreSQL + Ollama host will produce the final comparative metrics without altering the architecture.

---

## 14. Future Work

1. Execute the full `dev` and frozen `heldout` `S1–S5` experiments and `rule_only_extractor` ablation on a GPU-accelerated PostgreSQL + Ollama host and publish the empirical comparison tables.
2. Add optional local embedding retrieval for `S3` and `DocumentRAGTool` while keeping lexical retrieval as an ablation baseline.
3. Extend `StateField` schemas (e.g., `technical_skills`, `active_project`) and evaluate multi-step tool chaining in LangGraph.
4. Conduct human evaluation alongside automated response checks for Hindi fluency and personalization quality.

---

## 15. References

1. Qwen Team, *Qwen2.5 Technical Report*, Alibaba Group, 2024.
2. Ollama, *Local Large Language Model Runner*, https://ollama.com/.
3. LangChain AI, *LangGraph: Stateful Multi-Actor Applications with LLMs*, https://www.langchain.com/langgraph.
4. Ramírez, S., *FastAPI Framework*, https://fastapi.tiangolo.com/.
5. Packer, C., et al., *MemGPT: Towards LLMs as Operating Systems*, arXiv:2310.08560, 2023.
6. Lewis, P., et al., *Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks*, NeurIPS, 2020.
