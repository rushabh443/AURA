# Module 7 validation record

Date: 7 December 2026 (India). Execution host timestamps are UTC.

## Verified

- Installed only the existing `requirements.txt` dependencies.
- `python eval/pilot.py --validate-only`: 12 development scenarios, 16 turns validated.
- `python eval/validate_data.py`: 49 records validated with unique IDs.
- Offline suite command:
  `python -m pytest backend/tests/test_pilot.py backend/tests/test_schemas.py backend/tests/test_extractor.py backend/tests/test_ollama_client.py -m "not integration" -q -rs`
  Result: **74 passed, 2 deselected, 1 warning** (0.81 seconds). Includes 16 new pilot tests.
- Earlier full-suite attempt, before the final two pilot tests were added:
  `python -m pytest backend/tests -q -rs --tb=short`
  Result: **72 passed, 2 skipped, 46 setup errors, 1 warning** (1.54 seconds).
  All 46 setup errors were PostgreSQL connection refusals. The two skips were live Ollama extractor/client tests. The warning is an environment plugin's pytest deprecation warning.
- A dataset-validator incompatibility discovered during development was fixed by registering the new pilot schema. The final validator and schema tests pass.

The hosted environment's proxy settings initially prevented Ollama imports because optional SOCKS support was absent. Localhost validation commands were rerun with HTTP/HTTPS/ALL proxy environment variables unset for those processes only. No dependency was added to work around that environment detail.

## Live attempts and blockers

- `python eval/pilot.py --systems S1 --models qwen2.5:1.5b`: Ollama unavailable. Runner persisted failure/skip records and returned 1; no model responses or quality scores were generated.
- `python eval/pilot.py --models qwen2.5:1.5b`: blocked before execution by PostgreSQL connection refusal; manifest recorded `DatabaseConnectionError` and the command returned 1.
- PostgreSQL and Ollama executables were not present in this environment. SQLite was not used.

Blocked-run artifacts are diagnostic only, not pilot research results. They snapshot the development version at the time of each attempt. Mocked offline tests validate orchestration and scoring; they do not validate real model quality or PostgreSQL transactions.

Status: implementation and offline verification complete; live integration, pilot analysis and full Module 7 acceptance remain pending. Follow `docs/module7.md` on the configured development machine.
