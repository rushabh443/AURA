# Module 7 — Development pilot evaluation

Implementation is ready for local service verification. Live S1–S5 experiments are pending; no comparative quality results or superiority claims are available.

## Run on Windows (PowerShell)

From the extracted project root, in your existing Python environment:

```powershell
python -m pip install -r requirements.txt
python eval/validate_data.py
python eval/pilot.py --validate-only
python -m pytest backend/tests/test_pilot.py -q
```

Start your existing PostgreSQL service and Ollama. Use `.env` to configure `DATABASE_URL` for development and `TEST_DATABASE_URL` for a separate disposable test database, normally `aura_test`. Never point both at the same database. The pilot checks the test name before initializing it, never drops a database, and removes only its own randomly named users after each scenario. Existing repository tests independently truncate test tables, so run those only against a dedicated test database.

```powershell
ollama pull qwen2.5:1.5b
ollama pull qwen2.5:3b
python eval/pilot.py --models qwen2.5:1.5b
python eval/pilot.py --models qwen2.5:1.5b qwen2.5:3b
```

If Ollama is not already running, run `ollama serve` in a separate terminal. To check S1–S4 without PostgreSQL:

```powershell
python eval/pilot.py --systems S1 S2 S3 S4 --models qwen2.5:1.5b
```

Each command creates a unique directory under `eval/results/pilot/`. Return code 1 means an infrastructure/setup error occurred; inspect the manifest and error records. A completed run can still contain failed quality checks: inspect the CSV and failures file. Review and fix development failures before considering the later full-dataset module.

## Files and architecture

Created:
- `backend/aura/evaluation_schemas.py`: strict development scenario/turn schemas; explicit unscored versus empty expectations.
- `eval/pilot.py`: multi-turn runner reusing the existing S1–S5 factory, generation settings, checks and warm-up logic.
- `data/pilot/dev.json`: 12 development scenarios, 16 turns; initial profile facts also supplied as human-readable prior user turns for history baselines.
- `data/pilot/docs/handbook.md`: small fictional document with verifiable retrieval answers, isolated from normal application documents.
- `backend/tests/test_pilot.py`: 16 offline tests, including parametrized database guards, isolation, follow-up history, state/extraction scoring, failures, cleanup and no reseeding after revocation.
- This guide and `docs/module7_validation.md`.

Modified: `eval/validate_data.py` recognizes pilot schemas; `README.md` and `docs/progress.md` describe current status. No production agent modules were rewritten. No new third-party dependency was added. No commits or tags were created.

Each scenario gets a fresh system and random user ID. Turns within the scenario share memory and actual conversation history. S5 receives initial state once, so a later turn cannot resurrect revoked preferences by reseeding. S4 remains fixed. S1 ignores history by design. S3 retrieves lexical memory from the provided profile/history, with its existing limitations.

## Output and metrics

- `turns.jsonl`: flushed after every turn; query, expectations, response, memory, tool, extraction/conflict metadata, persistent state, actual tokens/timing and individual checks.
- `summary.csv`: per-model/system aggregates with scored sample counts, success/error/skip counts and an all-attempt response success rate.
- `failures.json`: failed checks and infrastructure errors/skipped dependent turns.
- `manifest.json`: UTC run time, dataset/document/source hashes, Python and key package versions, generation settings and completion status.
- `dataset.json`: exact development dataset used for the run.

Metrics:
- Response checks: exact lexical/word-count/language-script rules; useful diagnostics, not a general semantic quality score.
- Memory recall: fraction of explicitly expected relevant field/value pairs retrieved. Structured precision also penalizes extra pairs. S3 pair precision is unscored because snippets have no reliable structured denominator; its recall requires field and value tokens together. This may undercount naturally worded memory.
- Extraction exact match: normalized sets of operations, scored only for S5 when gold operations exist.
- State transition exact match: active field/value/scope triples after the answer and temporary-override cleanup. This checks end-to-end state handling, not isolated resolver accuracy independent of extraction. Conflict decisions are recorded for diagnosis.
- Tool accuracy: S5 only; other systems do not execute tools.
- Tokens/latency: actual existing baseline telemetry, excluding warm-up. Averages cover successful turns and carry success counts. Failures never become fabricated zeros.

Null expectations are unscored. Empty state/memory expectations explicitly mean no entries. Turns without response checks do not count as successes. An error skips dependent follow-up turns, preserves records and continues with the next scenario. Exception classes are recorded without arbitrary exception messages, which may contain credentials.

## Research limits and next step

This is a hand-authored development pilot. Do not tune against `data/extraction/eval_heldout.json`; it was not edited or evaluated. Existing one-turn TestCase files and the older evaluator remain available unchanged. Full heldout comparison cases belong to Module 10.

Document tasks deliberately exercise S5's document tool; S1–S4 do not receive that corpus through their current interfaces. Report those separately from memory/personality tasks, not as proof that memory architecture alone improves answers. Generated histories diverge across systems after the first response, as expected for closed-loop interaction. Report this condition.

Goal extraction has strict value matching and may count equivalent paraphrases as failures. Hindi checks detect script, not full language correctness. Small sample sizes, deterministic ordering, hardware/model-version differences, context limits and lexical retrieval constrain conclusions. Human review is still needed.

Completion gate: run the real PostgreSQL/Ollama tests and pilot on the configured machine, inspect failures, then review Module 7. Module 8 has not begun.
