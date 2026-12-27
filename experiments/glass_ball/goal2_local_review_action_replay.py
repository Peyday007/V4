"""Exact current local review route paired replay, real full-ledger negatives and
controlled positive review transport. No actual commercial or review approval."""
import argparse,hashlib,json,subprocess,sys
from pathlib import Path
from goal2_complex_terminal_replay import PINS,blob
PARENT={'plan_integration.py':'78f6325a4c4431499e06d3bef1d89926a4992ecb',
        'runtime.py':'83370bc4861089ed26683196d620c6aef370d277'}

def worker(src,ledgers):
    sys.path.insert(0,str(src.resolve()))
    from unittest.mock import patch
    import qualification
    from plan_integration import fingerprint
    from test_candidate_review_bridge import verified
    from test_candidate_review_set_alignment import two_packets,addresses
    from test_protected_plan_review_bridge import invoke,prepare
    from test_whole_plan_recovery import complete_fixture,case,ACTUAL_AGGREGATE
    from test_plan_integration import invoke as plain
    def row(o):
        i=o['gb2_integration'];assert not o['execution_authorized'] and i['selected_plan'] is None
        return dict(result_sha256=fingerprint(o),qualified=i['authenticated_qualified_count'],
            action=i['next_action'],code=i.get('next_action_code'),request_routes=i.get('next_action_review_requests'),
            work=[dict(status=w['status'],template=w['proposal_template'] is not None,fingerprint=w['fingerprint']) for w in i['construction_worksheets']],
            links=[dict(sha256=fingerprint(p.get('gb2_binding')),verdict=p['verdict']) for p in o['proposals']],
            execution_authorized=False,selected_plan=None)
    s,p,g,refs,t,key=complete_fixture()
    with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True):
        rows={'complete':row(invoke(s,p,g,refs))}
    for label,tr in [('incomplete',False),('translation',True)]:
        s,packet,p,g,refs,t,_=prepare(tr)
        with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True):
            rows[label]=row(invoke(s,p,g,refs))
    s,p,q,p0,g=two_packets()
    with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True):
        rows['unrepresented']=row(invoke(s,p0,g,addresses((p,42),(q,44))))
    f=complete_fixture();run,m=case(f,ACTUAL_AGGREGATE,all_receipts=True)
    rows['aggregate_already_reviewed']=row(run(m))
    actual=[]
    for path in ledgers:
        h=hashlib.sha256(path.read_bytes()).hexdigest();assert h==PINS[path.name]
        o=plain(path);bound=run(m,path)
        assert not o['gb2_integration']['authenticated_qualified_count'] and not bound['gb2_integration']['authenticated_qualified_count']
        actual.append(dict(ledger_sha256=h,unbound=row(o),stale_bound=row(bound)))
    return dict(controlled=rows,actual_full_ledgers=actual,
                actual_aggregate_sha256=hashlib.sha256(ACTUAL_AGGREGATE).hexdigest())

def main(parent,ledgers):
    here=Path(__file__).resolve().parent
    assert {n:blob(parent/n) for n in PARENT}==PARENT
    def run(src):return json.loads(subprocess.run([sys.executable,__file__,'--worker',str(src),*map(str,ledgers)],
                                                 check=True,capture_output=True,text=True).stdout)
    b,a=run(parent),run(here)
    assert b['actual_full_ledgers']==a['actual_full_ledgers']
    for label,code in [('complete','AUTHENTICATE_CURRENT_LOCAL_REVIEW'),('incomplete','RESOLVE_CURRENT_LOCAL_DECLARATIONS'),('translation','RESOLVE_CURRENT_SOURCE_TRANSLATION')]:
        x=b['controlled'][label];y=a['controlled'][label]
        assert x['code'] is None and y['code']==code and len(y['request_routes'])==1
        assert x['links']==y['links'] and x['qualified']==y['qualified']==1
    assert a['controlled']['complete']['work'][0]['template'] is False
    assert a['controlled']['incomplete']['work'][0]['template'] is True and a['controlled']['translation']['work'][0]['template'] is True
    for label in ('unrepresented','aggregate_already_reviewed'):assert b['controlled'][label]==a['controlled'][label]
    return dict(protocol='goal2_local_review_action_replay_v1',classification=__doc__,paired_cases=11,parent=PARENT,
                result_blobs={k:blob(here/k) for k in PARENT},before=b,after=a)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--worker',action='store_true');p.add_argument('parent',type=Path);p.add_argument('ledgers',nargs=3,type=Path);a=p.parse_args()
    print(json.dumps(worker(a.parent,a.ledgers) if a.worker else main(a.parent,a.ledgers),indent=2,sort_keys=True))
