"""Actual negative ledgers; controlled E-2 owner minutes outside objective horizon, not work receipts."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

PARENT={'planning.py':'b9b6d37fe173c165d94c5a9030359448f2bb6054',
        'plan_integration.py':'8e3ca2ef3fa2318c06f57d0a9bbf3f0b40b33cd6',
        'work_at_risk_timeline.py':'80b674c6c1c11ed68dbc1c25db889565ec2b1e20'}
PREVIOUS_RECEIPT='a3a7f0d35b1f9925d8d4387aa4e1502eb218f3deabd344d25eee2b3d92f2e45c'

def worker(src,ledgers):
    sys.path.insert(0,str(src.resolve()))
    from goal2_complex_terminal_replay import PINS
    from test_plan_integration import invoke
    from plan_integration import fingerprint
    from test_work_deadline_proof import goal
    from test_dated_work_exposure import two_orders, TERMS, G, SCOPE
    from test_work_late_owner_capacity import late_work
    import qualification
    from unittest.mock import patch
    before=late_work();before[1]['owner_minutes']=1
    physical_before=two_orders();physical_before[1]['owner_minutes']=1000;physical_before[2]['owner_minutes']=1000
    cases={'late_unknown':(late_work(),goal()),
           'late_unknown_no_budget':(late_work(),G),
           'late_physical':(late_work(1000,1000),goal()),
           'late_physical_no_budget':(late_work(1000,1000),G),
           'before_physical_no_budget':(physical_before,G),
           'before_known_breach':(before,goal()),
           'no_late_work':(two_orders(),goal())}
    out=[]
    for path in ledgers:
        h=hashlib.sha256(path.read_bytes()).hexdigest();assert h==PINS[path.name]
        values={}
        with patch.object(qualification,'verify_independent_review',side_effect=AssertionError('no review reads'),create=True) as gate:
            for label,(events,g) in cases.items():
                p={'mechanism':'Controlled E-2 '+label,'preproof_work_contract':TERMS,
                   'dated_work_contract':{'scope':SCOPE,'events':events,'minimum_paid_amount_per_order':1250,
                                          'capture_proof_deadline_day':14}}
                r=invoke(path,[p],g);i=r['gb2_integration'];a=r['proposals'][0]
                assert not r['execution_authorized'] and i['selected_plan'] is None and not a['execution_authorized']
                assert i['authenticated_qualified_count']==0 and not i['review_packets']
                t=a['conditional_dated_work_audit']
                values[label]={'dated_status':t['status'],'owner_time_fits':t['owner_time_fits'],
                     'owner_time_check':t['owner_time_check'],'postdeadline_owner_minutes':t['postdeadline_owner_minutes'],
                     'postdeadline_owner_capacity':t.get('postdeadline_owner_capacity'),
                     'physical_owner_day_violations':t.get('physical_owner_day_violations'),
                     'objective':t['conditional_objective_check'],'trace_sha256':fingerprint(t['events']),
                     'deadline_sha256':fingerprint(t['at_objective_deadline']),'final_sha256':fingerprint(t['final']),
                     'proposal_sha256':fingerprint(a)}
            assert not gate.called
        assert hashlib.sha256(path.read_bytes()).hexdigest()==h
        out.append({'ledger_sha256':h,'cases':values,'qualified':0,'review_reads':0,'selected_plan':None})
    return out

def main(parent,ledgers):
    from goal2_work_deadline_proof_replay import blob
    here=Path(__file__).resolve().parent
    assert {n:blob(parent/n) for n in PARENT}==PARENT
    r=parent/'goal2_work_scalar_role_replay_receipt.json'
    assert hashlib.sha256(r.read_bytes()).hexdigest()==PREVIOUS_RECEIPT
    def run(src):
        return json.loads(subprocess.run([sys.executable,__file__,'--worker',str(src),
             *map(str,ledgers)],check=True,capture_output=True,text=True).stdout)
    before,after=run(parent),run(here)
    for b,a in zip(before,after):
        assert b['ledger_sha256']==a['ledger_sha256']
        for label,new in a['cases'].items():
            old=b['cases'][label]
            assert all(new[k]==old[k] for k in ['objective','trace_sha256','deadline_sha256','final_sha256',
                       'owner_time_check','postdeadline_owner_minutes'])
            if label=='no_late_work':
                assert new==old;continue
            if label in ('late_unknown','late_unknown_no_budget'):
                assert new['dated_status']=='HOLD_DATED_WORK_UNRESOLVED' and new['owner_time_fits'] is None
                assert new['postdeadline_owner_capacity']['status']=='UNRESOLVED_OUTSIDE_DECLARED_WINDOW'
                if label=='late_unknown':
                    assert old['dated_status']=='HOLD_DATED_LIMIT_OR_CONTRACT_BREACH' and old['owner_time_fits'] is False
            else:
                assert new['dated_status']=='HOLD_DATED_LIMIT_OR_CONTRACT_BREACH' and new['owner_time_fits'] is False
                if 'physical' in label:
                    assert new['physical_owner_day_violations']==[{'day':1 if label.startswith('before') else 37,'minutes':2000}]
                if label=='before_known_breach':
                    assert not old['owner_time_check']['fits'] and old['owner_time_fits'] is False
    return {'protocol':'goal2_work_late_owner_replay_v1','classification':__doc__,
            'parent_blobs':PARENT,'result_blobs':{n:blob(here/n) for n in PARENT},
            'retained_prior_receipt_sha256':PREVIOUS_RECEIPT,
            'replayed_cases':21,'before':before,'after':after}

if __name__=='__main__':
    if sys.argv[1]=='--worker':
        print(json.dumps(worker(Path(sys.argv[2]),list(map(Path,sys.argv[3:]))),sort_keys=True))
    else:
        p=argparse.ArgumentParser(description=__doc__);p.add_argument('--parent',type=Path,required=True)
        p.add_argument('ledgers',type=Path,nargs=3)
        a=p.parse_args();print(json.dumps(main(a.parent,a.ledgers),indent=2,sort_keys=True))
