"""Full S1-S5 experiment runner, heldout freeze guard, and ablation/failure analyzer."""

from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.metadata
import json
import platform
import sys
from collections import Counter, defaultdict
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "eval"))

import pilot  # noqa: E402
from aura.agent.system import AURASystem  # noqa: E402
from aura.baselines import SystemId, create_baseline_system  # noqa: E402
from aura.baselines.systems import S5AuraSystem  # noqa: E402
from aura.config import GENERATION_OPTIONS, settings  # noqa: E402
from aura.db import Database, StateRepository  # noqa: E402
from aura.evaluation_schemas import ExperimentScenario  # noqa: E402
from aura.extractor import ExtractionResult  # noqa: E402
from aura.llm.ollama_client import OllamaClient  # noqa: E402
from aura.rule_extractor import extract_with_rules  # noqa: E402
from aura.schemas import OperationType, StateItem, StateOperation  # noqa: E402
from aura.services.state_manager import StateManager  # noqa: E402

DEFAULT_EXPERIMENTS_DIR = ROOT / "data" / "experiments"
DEFAULT_DOCS_DIR = DEFAULT_EXPERIMENTS_DIR / "docs"
DEFAULT_FREEZE_FILE = DEFAULT_EXPERIMENTS_DIR / "heldout.sha256"


class HeldoutFreezeError(RuntimeError):
    """Raised when the frozen heldout dataset fails SHA-256 verification."""


class RuleOnlyExtractor:
    """Ablation extractor using only deterministic rules (no LLM extraction calls)."""

    def extract(
        self,
        message: str,
        prior_state: Sequence[StateItem] | None = None,
    ) -> ExtractionResult:
        ops = extract_with_rules(message, prior_state=prior_state)
        if not ops:
            ops = [StateOperation(operation=OperationType.none)]
        return ExtractionResult(
            operations=ops,
            used_fallback=True,
            retries=0,
            input_tokens=0,
            output_tokens=0,
            latency_seconds=0.0,
            raw_output="rule_only",
        )


def verify_heldout_freeze(
    heldout_path: Path = DEFAULT_EXPERIMENTS_DIR / "heldout.json",
    freeze_path: Path = DEFAULT_FREEZE_FILE,
) -> str:
    """Verify frozen heldout.json matches its recorded SHA-256 digest."""
    if not freeze_path.exists():
        raise HeldoutFreezeError(f"Heldout freeze manifest not found: {freeze_path}")
    if not heldout_path.exists():
        raise HeldoutFreezeError(f"Heldout dataset not found: {heldout_path}")

    manifest = json.loads(freeze_path.read_text(encoding="utf-8"))
    expected_sha = manifest.get("experiments_heldout_sha256")
    if not isinstance(expected_sha, str) or not expected_sha:
        raise HeldoutFreezeError("Invalid heldout freeze manifest: missing experiments_heldout_sha256.")

    actual_sha = hashlib.sha256(heldout_path.read_bytes()).hexdigest()
    if actual_sha != expected_sha:
        raise HeldoutFreezeError(
            f"Heldout dataset checksum mismatch: expected {expected_sha}, got {actual_sha}."
        )
    return actual_sha


def load_experiments(
    split: str,
    *,
    experiments_dir: Path = DEFAULT_EXPERIMENTS_DIR,
    freeze_path: Path = DEFAULT_FREEZE_FILE,
) -> list[ExperimentScenario]:
    """Load dev, heldout, or both experiment splits with strict validation and freeze checks."""
    if split not in {"dev", "heldout", "all"}:
        raise ValueError(f"Unsupported split '{split}'. Expected 'dev', 'heldout', or 'all'.")

    target_splits = ["dev", "heldout"] if split == "all" else [split]
    scenarios: list[ExperimentScenario] = []
    seen_ids: set[str] = set()

    for name in target_splits:
        path = experiments_dir / f"{name}.json"
        if name == "heldout":
            verify_heldout_freeze(path, freeze_path)
        raw_items = json.loads(path.read_text(encoding="utf-8"))
        loaded = [ExperimentScenario.model_validate(item) for item in raw_items]
        for item in loaded:
            if item.split != name:
                raise ValueError(f"Scenario '{item.id}' in {path} has split '{item.split}', expected '{name}'.")
            if item.id in seen_ids:
                raise ValueError(f"Duplicate scenario id '{item.id}' across experiment splits.")
            seen_ids.add(item.id)
        scenarios.extend(loaded)

    if not scenarios:
        raise ValueError("Experiment dataset must not be empty.")
    return scenarios


def build_experiment_system(
    system_id: SystemId,
    *,
    database: Database | None = None,
    ollama_client: OllamaClient | None = None,
    model: str | None = None,
    static_profile: Sequence[StateItem] | None = None,
    docs_dir: Path | None = None,
    ablation: str = "none",
):
    """Build S1-S5 or an S5 ablation variant cleanly reusing existing classes."""
    if ablation == "rule_only_extractor" and system_id == SystemId.S5:
        if database is None:
            raise ValueError("S5 ablation requires an explicit test database.")
        state_manager = StateManager(StateRepository(database))
        aura = AURASystem(
            database=database,
            state_manager=state_manager,
            extractor=RuleOnlyExtractor(),  # type: ignore[arg-type]
            ollama_client=ollama_client,
            model=model,
            docs_dir=docs_dir,
        )
        return S5AuraSystem(aura_system=aura)

    return create_baseline_system(
        system_id,
        database=database if system_id == SystemId.S5 else None,
        ollama_client=ollama_client,
        model=model,
        static_profile=static_profile,
        docs_dir=docs_dir,
    )


def summarize_by_category(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Aggregate per-turn scores grouped by (model, system, category)."""
    groups: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for rec in records:
        groups[(rec["model"], rec["system"], rec["category"])].append(rec)

    rows: list[dict[str, Any]] = []
    for (model, system, category), items in sorted(groups.items()):
        ok = [r for r in items if r["status"] == "ok"]
        row: dict[str, Any] = {
            "model": model,
            "system": system,
            "category": category,
            "turns": len(items),
            "successful_turns": len(ok),
            "errors": sum(r["status"] == "error" for r in items),
            "skipped": sum(r["status"] == "skipped" for r in items),
        }
        for metric in (
            "response_checks_pass",
            "memory_recall",
            "memory_precision",
            "extraction_exact",
            "state_transition_exact",
            "tool_correct",
        ):
            vals = [r["scores"][metric] for r in ok if r["scores"][metric] is not None]
            row[f"{metric}_n"] = len(vals)
            row[f"{metric}_mean"] = sum(vals) / len(vals) if vals else None
        rows.append(row)
    return rows


def categorize_failures(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Produce a structured breakdown of infrastructure errors and quality failures."""
    counts: Counter[str] = Counter()
    items: list[dict[str, Any]] = []

    for rec in records:
        reasons: list[str] = []
        if rec["status"] != "ok":
            reasons.append(f"infra:{rec.get('error_type') or rec['status']}")
        else:
            scores = rec["scores"]
            if scores.get("response_checks_pass") is False:
                reasons.append("response_check_failed")
            if scores.get("memory_recall") is not None and scores["memory_recall"] < 1.0:
                reasons.append("memory_recall_incomplete")
            if scores.get("extraction_exact") is False:
                reasons.append("extraction_mismatch")
            if scores.get("state_transition_exact") is False:
                reasons.append("state_transition_mismatch")
            if scores.get("tool_correct") is False:
                reasons.append("tool_mismatch")

        if reasons:
            for reason in reasons:
                counts[reason] += 1
            items.append(
                {
                    "model": rec["model"],
                    "system": rec["system"],
                    "scenario_id": rec["scenario_id"],
                    "category": rec["category"],
                    "turn": rec["turn"],
                    "status": rec["status"],
                    "reasons": reasons,
                }
            )

    return {"counts": dict(sorted(counts.items())), "failures": items}


def write_experiment_outputs(
    records: list[dict[str, Any]],
    directory: Path,
    *,
    variant_label: str = "baseline",
) -> None:
    """Write summary.csv, category_breakdown.csv, and failures.json from raw turns."""
    summary_rows = pilot.summarize(records)
    for row in summary_rows:
        row["variant"] = variant_label
    if summary_rows:
        with (directory / "summary.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(summary_rows[0]))
            writer.writeheader()
            writer.writerows(summary_rows)

    cat_rows = summarize_by_category(records)
    if cat_rows:
        with (directory / "category_breakdown.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(cat_rows[0]))
            writer.writeheader()
            writer.writerows(cat_rows)

    failure_report = categorize_failures(records)
    (directory / "failures.json").write_text(
        json.dumps(failure_report, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=["dev", "heldout", "all"], default="dev")
    parser.add_argument("--experiments-dir", type=Path, default=DEFAULT_EXPERIMENTS_DIR)
    parser.add_argument("--docs-dir", type=Path, default=DEFAULT_DOCS_DIR)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "eval/results/experiments")
    parser.add_argument("--models", nargs="+", default=[settings.dev_model, settings.main_model])
    parser.add_argument(
        "--systems",
        nargs="+",
        choices=[s.value for s in SystemId],
        default=[s.value for s in SystemId],
    )
    parser.add_argument(
        "--ablation",
        choices=["none", "rule_only_extractor"],
        default="none",
    )
    parser.add_argument("--validate-only", action="store_true")
    parser.add_argument("--verify-freeze", action="store_true")
    args = parser.parse_args(argv)

    if args.verify_freeze:
        sha = verify_heldout_freeze(
            args.experiments_dir / "heldout.json",
            args.experiments_dir / "heldout.sha256",
        )
        print(f"Heldout freeze verified: {sha}")
        if args.validate_only:
            scenarios = load_experiments(args.split, experiments_dir=args.experiments_dir)
            print(f"Validated {len(scenarios)} scenarios ({sum(len(s.turns) for s in scenarios)} turns) for split={args.split}.")
        return 0

    scenarios = load_experiments(
        args.split,
        experiments_dir=args.experiments_dir,
        freeze_path=args.experiments_dir / "heldout.sha256",
    )
    if args.validate_only:
        print(
            f"Validated {len(scenarios)} scenarios ({sum(len(s.turns) for s in scenarios)} turns) "
            f"for split={args.split}."
        )
        return 0

    run_dir = args.output_dir / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "_" + uuid4().hex[:8])
    run_dir.mkdir(parents=True, exist_ok=False)
    systems = [SystemId(s) for s in args.systems]

    manifest: dict[str, Any] = {
        "started_at": datetime.now(timezone.utc).isoformat(),
        "split": args.split,
        "models": args.models,
        "systems": args.systems,
        "ablation": args.ablation,
        "generation_options": GENERATION_OPTIONS,
        "scenarios": len(scenarios),
        "turns": sum(len(s.turns) for s in scenarios),
        "python": platform.python_version(),
        "packages": {
            name: importlib.metadata.version(name)
            for name in ("pydantic", "langgraph", "ollama", "psycopg")
        },
        "status": "started",
    }
    if (args.experiments_dir / "heldout.sha256").exists():
        manifest["heldout_freeze_sha256"] = verify_heldout_freeze(
            args.experiments_dir / "heldout.json",
            args.experiments_dir / "heldout.sha256",
        )

    def _factory(system_id: SystemId, **kwargs: Any):
        return build_experiment_system(system_id, ablation=args.ablation, **kwargs)

    try:
        database = Database(use_test_db=True) if SystemId.S5 in systems else None
        if database is not None:
            pilot.guard_test_database(database)
            database.initialize()
        records = pilot.run_pilot(
            scenarios,
            args.models,
            systems,
            OllamaClient(),
            run_dir / "turns.jsonl",
            database=database,
            docs_dir=args.docs_dir,
            factory=_factory,
        )
        write_experiment_outputs(records, run_dir, variant_label=args.ablation)
        manifest["status"] = "completed" if all(r["status"] == "ok" for r in records) else "completed_with_errors"
    except Exception as exc:
        manifest.update(status="blocked", error_type=type(exc).__name__)
        print(f"Experiment blocked: {type(exc).__name__}. Check local PostgreSQL/Ollama setup; no scores fabricated.")
    finally:
        (run_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    print(f"Experiment artifacts: {run_dir}")
    return 0 if manifest["status"] == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
