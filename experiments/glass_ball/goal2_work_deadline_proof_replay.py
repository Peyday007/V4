"""Replay controlled historical E-2 timing variants on three real negative ledgers.
No actual order event or buyer evidence is implied by the controlled sequences.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

PARENT={'planning.py':'a376807349e3ec5b9c8a64c227eb50dce1d600dd',
        'work_at_risk_timeline.py':'0de665a5c1de5fceed16d4e3adfb526e573164f0',
        'plan_integration.py':'4ee49ba026e59ca5c3e2f729c20bea7a7582f243'}


def blob(p):
    data=p.read_bytes()
    return hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()


def worker(src,archive,ledgers):
    sys.path.insert(0,str(src.resolve()))
    import goal2_work_target_kind_replay as earlier
    from goal2_complex_terminal_replay import PINS
    import test_work_deadline_proof as fixture
    from test_plan_integration import invoke
    from plan_integration import fingerprint
    import qualification
    from unittest.mock import patch
    dated=fixture.dated
    previous=earlier.worker(src,archive,ledgers)
    late=fixture.late_payouts
    scenarios={
        'late_clearance':(late(),fixture.goal(),2),
        'small_receipt_then_late_proof':(fixture.low_receipt_then_late_proof(),
             fixture.goal(100,preproof_cap=500,starting_cash=500),3),
        'reversal_then_late_replacement':(fixture.replacement_after_deadline(),
             fixture.goal(1000,preproof_cap=500,starting_cash=500),3),
        'exact_deadline':(late(30),fixture.goal(),2),
        'postdeadline_refund':(fixture.ordered(late(30)+dated.ordered(
             [(31,dated.action('REFUND',order_id='b',amount=1250))])),fixture.goal(),2)
    }
    rows=[]
    for path in ledgers:
        h=hashlib.sha256(path.read_bytes()).hexdigest()
        assert h==PINS[path.name]
        values={}
        with patch.object(qualification,'verify_independent_review',side_effect=AssertionError('no review reads'),create=True) as review:
            for label,(events,g,max_intakes) in scenarios.items():
                proposal={'mechanism':'Controlled E-2 '+label,
                    'preproof_work_contract':dict(dated.TERMS,maximum_attempted_intakes=max_intakes),
                    'dated_work_contract':{'scope':dated.SCOPE,'events':events,
                         'minimum_paid_amount_per_order':1250,'capture_proof_deadline_day':14}}
                r=invoke(path,[proposal],g)
                i=r['gb2_integration']
                assert not r['execution_authorized'] and i['selected_plan'] is None
                assert i['authenticated_qualified_count']==0 and not i['review_packets']
                p=r['proposals'][0]; a=p['conditional_dated_work_audit']
                assert not a['actual_observations'] and not p['execution_authorized']
                values[label]={'status':a['status'],'deadline':a['at_objective_deadline'],
                    'final':a['final'],'first_cleared_threshold':a['first_cleared_threshold'],
                    'reversal_events':a['proof_reversal_events'],'metric':a['conditional_objective_check'],
                    'common_audit_sha256':fingerprint({k:v for k,v in a.items() if k!='status'}),
                    'full_audit_sha256':fingerprint(a),'result_sha256':fingerprint(p),
                    'actual_observations':a['actual_observations'],'execution_authorized':p['execution_authorized']}
            assert not review.called
        assert hashlib.sha256(path.read_bytes()).hexdigest()==h
        rows.append({'ledger_sha256':h,'cases':values,'qualified':0,'review_reads':0,'selected_plan':None})
    return {'previous':previous,'deadline_cases':rows}


def main(parent,archive,ledgers):
    assert {n:blob(parent/n) for n in PARENT}==PARENT
    here=Path(__file__).resolve().parent
    def run(src):
        return json.loads(subprocess.run([sys.executable,__file__,'--worker',str(src),str(archive),
              *map(str,ledgers)],check=True,capture_output=True,text=True).stdout)
    before,after=run(parent),run(here)
    assert before['previous']==after['previous']
    for b,a in zip(before['deadline_cases'],after['deadline_cases']):
        assert b['ledger_sha256']==a['ledger_sha256']
        for label,old in b['cases'].items():
            new=a['cases'][label]
            assert new['common_audit_sha256']==old['common_audit_sha256'],label
            if label in ('exact_deadline','postdeadline_refund'):
                assert old==new,label
            else:
                assert old['status']=='CONDITIONAL_DATED_DIAGNOSTIC_ONLY',label
                assert new['status']=='HOLD_DATED_WORK_UNRESOLVED',label
                assert new['deadline']['cleared_distinct_unrefunded_payers']<2
                assert new['final']['cleared_distinct_unrefunded_payers']==2
                assert new['metric']['target_met_on_declared_path']==(label!='late_clearance')
    prior=before['previous']
    return {'protocol':'goal2_work_deadline_proof_replay_v1','classification':__doc__,
            'parent_blobs':PARENT,'result_blobs':{n:blob(here/n) for n in PARENT},
            'previous_target_cases_equal':sum(len(v) for row in prior['archive_target_cases'] for v in row['modes'].values()),
            'previous_scope_cases_equal':sum(len(row['cases']) for row in prior['previous']['scope_cases']),
            'previous_archive_scenario_equal':len(prior['previous']['prior_exact']['archived_scenario_pairs']),
            'previous_actual_negative_equal':len(prior['previous']['prior_exact']['actual'])*2,
            'deadline_cases_corrected':9,'inclusive_and_postdeadline_controls_equal':6,
            'before':before['deadline_cases'],'after':after['deadline_cases']}


if __name__=='__main__':
    if sys.argv[1]=='--worker':
        print(json.dumps(worker(Path(sys.argv[2]),Path(sys.argv[3]),list(map(Path,sys.argv[4:]))),sort_keys=True))
    else:
        p=argparse.ArgumentParser(description=__doc__);p.add_argument('--parent',type=Path,required=True)
        p.add_argument('--archive',type=Path,required=True);p.add_argument('ledgers',type=Path,nargs=3)
        a=p.parse_args();print(json.dumps(main(a.parent,a.archive,a.ledgers),indent=2,sort_keys=True))
