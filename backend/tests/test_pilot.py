"""Offline regression tests for the pilot; no live-model claims."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace
import pytest
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'eval'))
import pilot
from aura.baselines import BaselineResult, SystemId
from aura.agent.state import MemoryReference
from aura.schemas import StateItem

def result(sid=SystemId.S1, **kw):
    return BaselineResult(system_id=sid,user_id='test',message='query',response='42',input_tokens=10,output_tokens=2,latency_seconds=1,**kw)

def case(turns=None):
    return pilot.PilotScenario(id='test',category='test',turns=turns or [pilot.PilotTurn(query='6 * 7',checks=[dict(type='contains',value='42')])])

def test_dataset():
    cases=pilot.load_pilot(ROOT/'data/pilot/dev.json')
    assert len(cases)==12 and sum(len(c.turns) for c in cases)==16
    assert all(c.split=='dev' for c in cases)
    assert {'temporary_override','revocation','document_lookup'} <= {c.category for c in cases}

@pytest.mark.parametrize('name',['contest','aura','latest'])
def test_rejects_non_test_database(name):
    with pytest.raises(ValueError): pilot.guard_test_database(SimpleNamespace(safe_url='postgresql://host/'+name))

def test_rejects_development_database(monkeypatch):
    monkeypatch.setattr(pilot.settings,'database_url','postgresql://dev/aura_test')
    with pytest.raises(ValueError): pilot.guard_test_database(SimpleNamespace(safe_url='postgresql://other/aura_test'))

def test_duplicate_and_heldout_rejected(tmp_path):
    path=tmp_path/'cases.json';raw=case().model_dump(mode='json')
    path.write_text(json.dumps([raw,raw]))
    with pytest.raises(ValueError): pilot.load_pilot(path)
    raw['split']='heldout';path.write_text(json.dumps([raw]))
    with pytest.raises(ValueError): pilot.load_pilot(path)

def test_unscored_is_not_success():
    scores=pilot.score_turn(result(),pilot.PilotTurn(query='hello'))
    assert scores['response_checks_pass'] is None
    assert scores['tool_correct'] is None
    assert scores['extraction_exact'] is None

def test_memory_precision():
    refs=[MemoryReference(id=i,field=f,value=v,scope='long_term',source='explicit',priority=1,reason='test') for i,(f,v) in enumerate([('language','English'),('answer_length','concise')])]
    scores=pilot.score_turn(result(SystemId.S5,retrieved_memory=refs),pilot.PilotTurn(query='hi',expected_memory=[dict(field='language',value='English')]))
    assert scores['memory_recall']==1 and scores['memory_precision']==.5

def test_s3_no_generic_value_match():
    scores=pilot.score_turn(result(SystemId.S3,metadata={'rag_matches':[{'text':'English is spoken here'}]}),pilot.PilotTurn(query='hi',expected_memory=[dict(field='language',value='English')]))
    assert scores['memory_recall']==0 and scores['memory_precision'] is None

def test_extraction_and_state_independent():
    operation=dict(operation='override_once',field='language',value='Hindi',scope='temporary')
    state=StateItem(field='language',value='English',scope='long_term',source='explicit',confidence=.95,priority=1,active=True,timestamp='2026-01-01T00:00:00Z')
    turn=pilot.PilotTurn(query='Hindi once',expected_operations=[operation],expected_persistent_state=[dict(field='language',value='English')])
    scores=pilot.score_turn(result(SystemId.S5,metadata={'extracted_operations':[operation]}),turn,[state])
    assert scores['extraction_exact'] is True and scores['state_transition_exact'] is True
    assert pilot.score_turn(result(SystemId.S5),turn,[state])['extraction_exact'] is False

def test_history_and_scenario_isolation(tmp_path):
    calls=[]
    def factory(sid,**kwargs):
        def answer(user,query,**kw):
            calls.append((user,query,kw));return result(sid)
        return SimpleNamespace(answer=answer)
    first=case([pilot.PilotTurn(query='one'),pilot.PilotTurn(query='two')]);second=case().model_copy(update={'id':'other'})
    records=pilot.run_pilot([first,second],['mock'],[SystemId.S1],None,tmp_path/'raw.jsonl',factory=factory,warmup=False)
    assert len(records)==3
    assert calls[0][0]==calls[1][0]!=calls[2][0]
    assert calls[0][2]['history']==[] and calls[2][2]['history']==[]
    assert calls[1][2]['history']==[{'role':'user','content':'one'},{'role':'assistant','content':'42'}]
    assert len((tmp_path/'raw.jsonl').read_text().splitlines())==3

def test_failures_and_skips(tmp_path):
    def factory(*args,**kwargs):
        def answer(*a,**k): raise RuntimeError('secret-password-do-not-log')
        return SimpleNamespace(answer=answer)
    turn=pilot.PilotTurn(query='one',checks=[dict(type='contains',value='42')])
    records=pilot.run_pilot([case([turn,turn])],['mock'],[SystemId.S1],None,tmp_path/'raw.jsonl',factory=factory,warmup=False)
    assert [r['status'] for r in records]==['error','skipped']
    assert 'secret-password' not in (tmp_path/'raw.jsonl').read_text()
    row=pilot.summarize(records)[0]
    assert row['response_success_all_attempts']==0 and row['mean_latency_seconds'] is None
    assert row['response_checks_pass_n']==0
    pilot.write_summary(records,tmp_path)
    assert len(json.loads((tmp_path/'failures.json').read_text()))==2

def test_s5_no_reseed_after_revocation(tmp_path,monkeypatch):
    calls=[];cleaned=[]
    monkeypatch.setattr(pilot,'cleanup_user',lambda db,user:cleaned.append(user))
    def factory(sid,**kwargs):
        def answer(user,query,**kw): calls.append(kw['initial_state']);return result(sid)
        return SimpleNamespace(answer=answer)
    scenario=pilot.load_pilot(ROOT/'data/pilot/dev.json')[4]
    pilot.run_pilot([scenario],['mock'],[SystemId.S5],None,tmp_path/'raw.jsonl',database=SimpleNamespace(safe_url='postgresql://localhost/aura_test'),factory=factory,state_reader=lambda u:[],warmup=False)
    assert calls[0]==scenario.initial_state and calls[1] is None and len(cleaned)==1

def test_output_not_overwritten(tmp_path):
    path=tmp_path/'raw.jsonl';path.write_text('original')
    with pytest.raises(FileExistsError): pilot.run_pilot([case()],['mock'],[SystemId.S1],None,path,warmup=False)
    assert path.read_text()=='original'

def test_warmup_failure_is_recorded(tmp_path,monkeypatch):
    def fail(*args): raise ConnectionError('secret')
    monkeypatch.setattr(pilot,'warmup_model',fail)
    records=pilot.run_pilot([case()],['mock'],[SystemId.S1],None,tmp_path/'raw.jsonl')
    assert records[0]['status']=='error' and records[0]['error_type']=='ConnectionError'
    assert 'secret' not in (tmp_path/'raw.jsonl').read_text()

def test_s5_cleanup_after_answer_failure(tmp_path,monkeypatch):
    cleaned=[]
    monkeypatch.setattr(pilot,'cleanup_user',lambda db,user:cleaned.append(user))
    def factory(*a,**k):
        def fail(*a,**k): raise RuntimeError('failure')
        return SimpleNamespace(answer=fail)
    records=pilot.run_pilot([case()],['mock'],[SystemId.S5],None,tmp_path/'raw.jsonl',database=SimpleNamespace(safe_url='postgresql://host/aura_test'),factory=factory,warmup=False)
    assert records[0]['status']=='error' and len(cleaned)==1
