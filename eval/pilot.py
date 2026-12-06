"""Development-only, multi-turn pilot evaluation; never reads heldout datasets."""
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.metadata
import json
import platform
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
sys.path.insert(0, str(ROOT / 'eval'))

from aura.baselines import SystemId, create_baseline_system
from aura.config import GENERATION_OPTIONS, settings
from aura.db import Database, StateRepository
from aura.schemas import StateOperation
from aura.services.state_manager import StateManager
from aura.llm.ollama_client import OllamaClient
from eval_baselines import evaluate_check, _snippet_matches_state_pair, warmup_model


from aura.evaluation_schemas import PilotScenario, PilotTurn


def load_pilot(path: Path) -> list[PilotScenario]:
    scenarios = [PilotScenario.model_validate(item) for item in json.loads(path.read_text(encoding='utf-8'))]
    ids = [s.id for s in scenarios]
    if not scenarios or len(ids) != len(set(ids)):
        raise ValueError('Pilot must be non-empty with unique scenario IDs.')
    return scenarios


def guard_test_database(db: Database) -> None:
    """Fail before any write; do not rely on assertions or a 'test' substring."""
    target = urlsplit(db.safe_url)
    development = urlsplit(settings.database_url)
    name = target.path.lstrip('/')
    if not (name.startswith('test_') or name.endswith('_test')):
        raise ValueError('Pilot requires a database named test_* or *_test.')
    # Even different host aliases must not permit the configured development name.
    if target.path == development.path:
        raise ValueError('Pilot database must differ from the development database.')


def cleanup_user(db: Database, user_id: str) -> None:
    guard_test_database(db)
    if not user_id.startswith('pilot_'):
        raise ValueError('Only pilot-owned users may be cleaned up.')
    with db.transaction() as conn:
        conn.execute('DELETE FROM state_items WHERE user_id = %s', (user_id,))


def _operation_set(items: list[dict]) -> set[str]:
    return {json.dumps(StateOperation.model_validate(x).model_dump(mode='json'), sort_keys=True) for x in items}


def score_turn(result, turn: PilotTurn, persistent_state=None) -> dict:
    s5 = result.system_id == SystemId.S5
    checks = [dict(check.model_dump(mode='json'), passed=evaluate_check(result.response, check)) for check in turn.checks]
    expected = {(x.field.value, x.value) for x in turn.expected_memory or []}
    actual = {(x.field.value, x.value) for x in result.retrieved_memory}
    if result.system_id == SystemId.S3:
        snippets = [str(x.get('text', '')) for x in result.metadata.get('rag_matches', [])]
        hits = sum(any(_snippet_matches_state_pair(s, f, v) for s in snippets) for f, v in expected)
        precision = None  # Unstructured snippets have no reliable pair denominator.
    else:
        hits = len(expected & actual)
        precision = hits / len(actual) if actual and turn.expected_memory is not None else None
    operations = result.metadata.get('extracted_operations', [])
    extraction = None
    if s5 and turn.expected_operations is not None:
        extraction = _operation_set(operations) == _operation_set([x.model_dump(mode='json') for x in turn.expected_operations])
    state_exact = None
    if s5 and turn.expected_persistent_state is not None and persistent_state is not None:
        state_exact = {(x.field.value, x.value, x.scope.value) for x in turn.expected_persistent_state} == {
            (x.field.value, x.value, x.scope.value) for x in persistent_state if x.active
        }
    return {
        'checks': checks,
        'response_checks_pass': all(x['passed'] for x in checks) if checks else None,
        'memory_recall': hits / len(expected) if expected and turn.expected_memory is not None else None,
        'memory_precision': precision,
        'empty_memory_correct': not actual if turn.expected_memory == [] and result.system_id != SystemId.S3 else None,
        'extraction_exact': extraction,
        'state_transition_exact': state_exact,
        'tool_correct': result.selected_tool == turn.expected_tool.value if s5 else None,
    }


def summarize(records: list[dict]) -> list[dict]:
    groups = defaultdict(list)
    for record in records:
        groups[(record['model'], record['system'])].append(record)
    rows = []
    for (model, system), items in groups.items():
        ok = [r for r in items if r['status'] == 'ok']
        row = dict(model=model, system=system, turns=len(items), successful_turns=len(ok),
                   errors=sum(r['status'] == 'error' for r in items),
                   skipped=sum(r['status'] == 'skipped' for r in items))
        for metric in ('response_checks_pass', 'memory_recall', 'memory_precision', 'extraction_exact', 'state_transition_exact', 'tool_correct'):
            values = [r['scores'][metric] for r in ok if r['scores'][metric] is not None]
            row[metric + '_n'] = len(values)
            row[metric + '_mean'] = sum(values) / len(values) if values else None
        # Infrastructure failures count against this rate; unscored turns do not.
        eligible = [r for r in items if r['has_response_checks']]
        row['response_success_all_attempts'] = sum(r['status'] == 'ok' and r['scores']['response_checks_pass'] is True for r in eligible) / len(eligible) if eligible else None
        for metric in ('input_tokens', 'output_tokens', 'latency_seconds'):
            row['mean_' + metric] = sum(r['result'][metric] for r in ok) / len(ok) if ok else None
        rows.append(row)
    return rows


def run_pilot(scenarios, models, systems, client, output: Path, *, database=None,
              docs_dir=None, warmup=True, factory=create_baseline_system, state_reader=None) -> list[dict]:
    """One fresh system/user per scenario; follow-ups share that scenario's state."""
    if SystemId.S5 in systems:
        if database is None:
            raise ValueError('S5 needs an explicit test database.')
        guard_test_database(database)
    records = []
    run_id = uuid4().hex
    with output.open('x', encoding='utf-8') as stream:
        def emit(record):
            records.append(record)
            stream.write(json.dumps(record, ensure_ascii=False) + '\n')
            stream.flush()

        for model in models:
            warmup_error = None
            if warmup:
                try:
                    warmup_model(client, model)
                except Exception as exc:
                    warmup_error = type(exc).__name__
            for system_id in systems:
                for scenario in scenarios:
                    user = f'pilot_{run_id}_{uuid4().hex}'
                    history = [dict(role=h.role.value, content=h.content) for h in scenario.history]
                    failure = warmup_error
                    system = None
                    try:
                        if failure is None:
                            try:
                                system = factory(system_id, database=database if system_id == SystemId.S5 else None,
                                    ollama_client=client, model=model, static_profile=scenario.initial_state,
                                    docs_dir=docs_dir)
                            except Exception as exc:
                                failure = type(exc).__name__
                        for index, turn in enumerate(scenario.turns):
                            record = dict(run_id=run_id, model=model, system=system_id.value,
                                scenario_id=scenario.id, category=scenario.category, turn=index,
                                query=turn.query, has_response_checks=bool(turn.checks),
                                expected=turn.model_dump(mode='json'))
                            if failure:
                                record.update(status='error' if index == 0 else 'skipped', error_type=failure)
                                emit(record)
                                continue
                            try:
                                # Seed S5 once: reseeding after revocation would resurrect removed state.
                                initial = scenario.initial_state if index == 0 or system_id != SystemId.S5 else None
                                result = system.answer(user, turn.query, history=list(history), initial_state=initial)
                                persistent = None
                                if system_id == SystemId.S5:
                                    persistent = (state_reader(user) if state_reader else StateManager(StateRepository(database)).get_state(user))
                                record.update(status='ok', result=result.model_dump(mode='json'),
                                    persistent_state=[dict(field=x.field.value, value=x.value, scope=x.scope.value, active=x.active) for x in persistent] if persistent is not None else None,
                                    scores=score_turn(result, turn, persistent))
                                history.extend([dict(role='user', content=turn.query), dict(role='assistant', content=result.response)])
                            except Exception as exc:
                                # Exception text can contain credentials or request bodies: log type only.
                                failure = type(exc).__name__
                                record.update(status='error', error_type=failure)
                            emit(record)
                    finally:
                        if system_id == SystemId.S5 and system is not None:
                            cleanup_user(database, user)
    return records


def write_summary(records: list[dict], directory: Path) -> None:
    rows = summarize(records)
    if rows:
        with (directory / 'summary.csv').open('w', newline='', encoding='utf-8') as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    failures = [r for r in records if r['status'] != 'ok' or any(
        r['scores'][key] is False for key in ('response_checks_pass', 'extraction_exact', 'state_transition_exact', 'tool_correct'))]
    (directory / 'failures.json').write_text(json.dumps(failures, indent=2, ensure_ascii=False), encoding='utf-8')


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset', type=Path, default=ROOT / 'data/pilot/dev.json')
    parser.add_argument('--docs-dir', type=Path, default=ROOT / 'data/pilot/docs')
    parser.add_argument('--output-dir', type=Path, default=ROOT / 'eval/results/pilot')
    parser.add_argument('--models', nargs='+', default=[settings.dev_model, settings.main_model])
    parser.add_argument('--systems', nargs='+', choices=[s.value for s in SystemId], default=[s.value for s in SystemId])
    parser.add_argument('--validate-only', action='store_true')
    args = parser.parse_args(argv)
    scenarios = load_pilot(args.dataset)
    if args.validate_only:
        print(f'Validated {len(scenarios)} dev scenarios, {sum(len(s.turns) for s in scenarios)} turns.')
        return 0
    directory = args.output_dir / (datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '_' + uuid4().hex[:8])
    directory.mkdir(parents=True, exist_ok=False)
    systems = [SystemId(s) for s in args.systems]
    manifest = dict(started_at=datetime.now(timezone.utc).isoformat(), split='dev',
        models=args.models, systems=args.systems, generation_options=GENERATION_OPTIONS,
        dataset_sha256=hashlib.sha256(args.dataset.read_bytes()).hexdigest(),
        python=platform.python_version(),
        source_sha256={str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for base in (ROOT / 'backend/aura', ROOT / 'eval') for p in sorted(base.rglob('*.py'))},
        packages={name: importlib.metadata.version(name) for name in ('pydantic', 'langgraph', 'ollama', 'psycopg')},
        document_sha256={str(p.relative_to(args.docs_dir)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(args.docs_dir.rglob('*')) if p.is_file()},
        status='started')
    (directory / 'dataset.json').write_bytes(args.dataset.read_bytes())
    try:
        database = Database(use_test_db=True) if SystemId.S5 in systems else None
        if database:
            guard_test_database(database)
            database.initialize()
        records = run_pilot(scenarios, args.models, systems, OllamaClient(), directory / 'turns.jsonl', database=database, docs_dir=args.docs_dir)
        write_summary(records, directory)
        manifest['status'] = 'completed' if all(r['status'] == 'ok' for r in records) else 'completed_with_errors'
    except Exception as exc:
        manifest.update(status='blocked', error_type=type(exc).__name__)
        print(f'Pilot blocked: {type(exc).__name__}. Check local PostgreSQL/Ollama configuration; no scores fabricated.')
    finally:
        (directory / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    print(f'Pilot artifacts: {directory}')
    return 0 if manifest['status'] == 'completed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
