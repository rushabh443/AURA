"""Offline tests for Module 10 full datasets, freeze verification, and experiment runner."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "eval"))

import pilot  # noqa: E402
import run_experiments  # noqa: E402
import validate_data  # noqa: E402
from aura.baselines import BaselineResult, SystemId  # noqa: E402


def test_full_dataset_counts_categories_and_split_isolation() -> None:
    dev = run_experiments.load_experiments("dev")
    heldout = run_experiments.load_experiments("heldout")

    assert len(dev) == 70
    assert len(heldout) == 50
    assert len(dev) + len(heldout) == 120

    expected_categories = {
        "profile_recall",
        "preference_change",
        "temporary_override",
        "conflict_resolution",
        "revocation",
        "goal_change",
        "noisy_history",
        "tool_selection",
    }
    assert {s.category for s in dev} == expected_categories
    assert {s.category for s in heldout} == expected_categories
    assert all(s.split == "dev" for s in dev)
    assert all(s.split == "heldout" for s in heldout)

    dev_ids = {s.id for s in dev}
    held_ids = {s.id for s in heldout}
    assert not (dev_ids & held_ids)

    dev_first_queries = {s.turns[0].query for s in dev}
    held_first_queries = {s.turns[0].query for s in heldout}
    assert not (dev_first_queries & held_first_queries)


def test_heldout_freeze_verification_and_tamper_detection(tmp_path: Path) -> None:
    sha = run_experiments.verify_heldout_freeze()
    assert len(sha) == 64

    fake_heldout = tmp_path / "heldout.json"
    fake_heldout.write_text("[]", encoding="utf-8")
    fake_freeze = tmp_path / "heldout.sha256"
    fake_freeze.write_text(
        json.dumps({"experiments_heldout_sha256": "0" * 64}),
        encoding="utf-8",
    )

    with pytest.raises(run_experiments.HeldoutFreezeError):
        run_experiments.verify_heldout_freeze(fake_heldout, fake_freeze)


def test_rule_only_ablation_extractor() -> None:
    extractor = run_experiments.RuleOnlyExtractor()
    pref = extractor.extract("From now on, answer in Hindi.")
    assert pref.used_fallback is True
    assert pref.operations[0].field is not None
    assert pref.operations[0].field.value == "language"
    assert pref.operations[0].value == "Hindi"

    noise = extractor.extract("The bus was late today.")
    assert len(noise.operations) == 1
    assert noise.operations[0].operation.value == "none"


def test_experiment_runner_category_breakdown_and_failure_report(tmp_path: Path) -> None:
    scenarios = run_experiments.load_experiments("dev")[:2]

    def _factory(system_id: SystemId, **_kwargs):
        def _answer(user_id: str, message: str, **_kw):
            return BaselineResult(
                system_id=system_id,
                user_id=user_id,
                message=message,
                response="Short explanation.",
                input_tokens=50,
                output_tokens=10,
                latency_seconds=0.25,
            )

        return SimpleNamespace(answer=_answer)

    records = pilot.run_pilot(
        scenarios,
        ["mock-model"],
        [SystemId.S1, SystemId.S4],
        None,
        tmp_path / "turns.jsonl",
        factory=_factory,
        warmup=False,
    )
    run_experiments.write_experiment_outputs(records, tmp_path, variant_label="none")

    summary_rows = list(csv.DictReader((tmp_path / "summary.csv").open(encoding="utf-8")))
    assert len(summary_rows) == 2
    assert {row["system"] for row in summary_rows} == {"S1", "S4"}
    assert all(row["variant"] == "none" for row in summary_rows)

    cat_rows = list(csv.DictReader((tmp_path / "category_breakdown.csv").open(encoding="utf-8")))
    assert len(cat_rows) == 2
    assert all(row["category"] == "profile_recall" for row in cat_rows)

    failures = json.loads((tmp_path / "failures.json").read_text(encoding="utf-8"))
    assert "counts" in failures and "failures" in failures


def test_validate_data_includes_all_experiment_datasets() -> None:
    counts, errors = validate_data.validate_data()
    assert errors == []
    assert sum(counts["ExperimentScenario"].values()) == 120
