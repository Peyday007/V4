"""Exact paired GB1 next-action replay; actual captured aggregate and retained ledgers,
all positive commercial inputs, reviewer identities and event-line matches controlled.
"""
import argparse, hashlib, json, subprocess, sys
from pathlib import Path
from goal2_complex_terminal_replay import PINS,blob
PARENT={'plan_integration.py':'04d6d80830c8cb6bee6a55a21c3e23b348f2cc63',
        'runtime.py':'83370bc4861089ed26683196d620c6aef370d277'}
ARCHIVE='0bfd097c674703943bc17f67e018156f9de6952976d5c987dc9163d142d8b969'

def worker(src, archive, ledgers):
    sys.path.insert(0,str(src.resolve()))
    from unittest.mock import patch
    import qualification
    from test_candidate_review_bridge import verified
    from test_protected_plan_review_bridge import invoke
    from test_whole_plan_ready import complete_inputs
    from test_whole_plan_recovery import case, complete_fixture, ACTUAL_AGGREGATE
    from test_acquisition_event_lineage import encode
    from test_whole_held_comparison import comparison
    from test_plan_integration import invoke as plain
    from plan_integration import fingerprint,whole_plan_challenge_matches_inputs
    def row(out):
        cur=out.get('current_result',out);i=cur['gb2_integration'];m=i.get('whole_plan_challenge_manifest',{})
        assert i['selected_plan'] is None and not cur['execution_authorized'] and not out['execution_authorized']
        return dict(result_sha256=fingerprint(cur),qualified=i['authenticated_qualified_count'],
            action=i['next_action'],code=i.get('next_action_code'),
            worksheets=[dict(status=w['status'],template=w['proposal_template'] is not None,
                routes=w.get('current_local_review_routes'),candidate_qualification=w.get('candidate_qualification_authenticated',False),
                fingerprint=w['fingerprint']) for w in i['construction_worksheets']],
            links=[dict(sha256=fingerprint(p.get('gb2_binding')),verdict=p['verdict'],
                preparation=p.get('gb2_binding',{}).get('whole_plan_review_preparation',{}).get('status')) for p in cur['proposals']],
            manifest_status=m.get('status'),ready=m.get('challenge_ready_alternative_indices'),
            whole_request=bool(out.get('whole_review_request')),whole_task=bool(out.get('whole_review_task')),
            selected_plan=None,execution_authorized=False)
    f,d,r,raw=complete_inputs();run,m=case(f,encode(d),(r,raw),all_receipts=True)
    ready=run(m,whole_request=True,whole_task=True)
    c=ready['current_result'];assert whole_plan_challenge_matches_inputs(c['gb2_integration']['whole_plan_challenge_manifest']['fingerprint'],f[2],[f[1]],c)
    neg,nm=case(complete_fixture(),ACTUAL_AGGREGATE,all_receipts=True)
    invalid=json.loads(json.dumps(nm));invalid['routes'][0]['protected_request_fingerprint']='a'*64
    rows={'ready':row(ready),'no_recovery':row(neg()),'actual_aggregate':row(neg(nm,whole_request=True)),
          'invalid_recovery':row(neg(invalid))}
    s,p,g,refs,_,_=f
    missing={k:v for k,v in g.items() if k!='starting_cash'}
    with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True):
        rows['missing_objective']=row(invoke(s,p,missing,refs))
    a=archive.read_bytes();assert hashlib.sha256(a).hexdigest()==ARCHIVE
    f2,run2,m2,w,wr,o,q,doc,contract=comparison(a)
    mixed=run2(m2,alternatives=[w],work_recovery=wr,whole_request=True,whole_task=True)
    rows['mixed_archive']=row(mixed)
    assert rows['mixed_archive']['ready']==[0]
    actual=[]
    for path in ledgers:
        h=hashlib.sha256(path.read_bytes()).hexdigest();assert h==PINS[path.name]
        q=neg(nm,path,whole_request=True,whole_task=True)
        o=plain(path)
        actual.append(dict(ledger_sha256=h,unbound=row(o),bound=row(q)))
        assert not q['whole_review_request'] and not q['whole_review_task'] and not o['gb2_integration']['authenticated_qualified_count']
    return dict(actual_aggregate_sha256=hashlib.sha256(ACTUAL_AGGREGATE).hexdigest(),
                actual_archive_sha256=ARCHIVE,controlled_routes=rows,actual_full_ledgers=actual)

def main(parent,archive,ledgers):
    here=Path(__file__).resolve().parent
    assert {n:blob(parent/n) for n in PARENT}==PARENT
    def run(src):
        return json.loads(subprocess.run([sys.executable,__file__,'--worker',str(src),str(archive),*map(str,ledgers)],check=True,capture_output=True,text=True).stdout)
    b,a=run(parent),run(here)
    assert b['actual_full_ledgers']==a['actual_full_ledgers']
    for key in a['controlled_routes']:
        x,y=b['controlled_routes'][key],a['controlled_routes'][key]
        for field in ('qualified','links','manifest_status','ready','whole_request','whole_task','selected_plan','execution_authorized'):
            assert x[field]==y[field],(key,field)
    routes=a['controlled_routes']
    assert routes['ready']['code']==routes['mixed_archive']['code']=='PREPARE_CURRENT_WHOLE_OBJECTIVE_TASK'
    assert routes['no_recovery']['code']==routes['actual_aggregate']['code']=='FOLLOW_CURRENT_LOCAL_REVIEW_ROUTES'
    assert 'Recover exact cited receipt bytes' in routes['no_recovery']['action']
    assert 'Resolve the named deterministic holds' in routes['actual_aggregate']['action']
    assert routes['missing_objective']['code']=='RESOLVE_OBJECTIVE_INPUTS'
    assert routes['invalid_recovery']['code']=='RESOLVE_CURRENT_REVIEW_OR_RECOVERY_SET'
    assert all(x['code'] is None for x in b['controlled_routes'].values())
    return dict(protocol='goal2_current_plan_action_replay_v1',classification=__doc__,
                parent=PARENT,result_blobs={n:blob(here/n) for n in PARENT},
                paired_cases=12,before=b,after=a)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--worker',action='store_true');p.add_argument('parent',type=Path);p.add_argument('archive',type=Path);p.add_argument('ledgers',type=Path,nargs=3);a=p.parse_args()
    print(json.dumps(worker(a.parent,a.archive,a.ledgers) if a.worker else main(a.parent,a.archive,a.ledgers),indent=2,sort_keys=True))
