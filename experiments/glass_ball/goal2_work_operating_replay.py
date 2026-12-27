"""Actual unchanged negative ledgers; archived E-2 terms and controlled timelines, not trade receipts."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

PARENT={'planning.py':'b9b6d37fe173c165d94c5a9030359448f2bb6054',
        'plan_integration.py':'58eae6e6d752ce7db80cca48d20cf2f69f36832a',
        'work_at_risk_timeline.py':'6a06dcec95177b1d70351f11796d7e103be49221'}
PRIOR='fa56f660f1788e467ad9b8b2a3e367ff252cb012a14378889af84ce16da35355'

def worker(src,ledgers):
    sys.path.insert(0,str(src.resolve()))
    from goal2_complex_terminal_replay import PINS
    from test_plan_integration import invoke
    from plan_integration import fingerprint
    from test_work_deadline_proof import goal, late_payouts
    from test_dated_work_exposure import two_orders, TERMS, SCOPE, ordered, action, intake
    from test_preproof_work_exposure import HISTORICAL, GOAL
    from test_work_late_owner_capacity import late_work
    import qualification
    from unittest.mock import patch
    refund=two_orders()[:-2]+[dict(day=25,sequence=12,owner_minutes=0,kind='REFUND',order_id='b',amount=1250)]
    unpaid=ordered([(0,action('FIXED_SPEND',amount=57)),(1,intake('a','buyer-a')),
                    (2,action('WORK_SPEND',order_id='a',amount=110)),(37,action('CLOSE',order_id='a'))])
    cases={'archived_unbounded':(None,HISTORICAL,GOAL,{}),
           'bounded_target_arithmetic':(two_orders(),TERMS,goal(),{}),
           'no_run':([],TERMS,goal(),{}),'unpaid_or_rejected':(unpaid,TERMS,goal(),{}),
           'refund':(refund,TERMS,goal(),{}),'late_payout':(late_payouts(),TERMS,goal(),{}),
           'late_capacity':(late_work(),TERMS,goal(),{}),
           'known_breach':(two_orders(),TERMS,goal(preproof_cap=298),{}),
           'unmodeled_terms':(two_orders(),TERMS,goal(),{'setup_cost':0})}
    out=[]
    for path in ledgers:
        h=hashlib.sha256(path.read_bytes()).hexdigest();assert h==PINS[path.name]
        values={}
        with patch.object(qualification,'verify_independent_review',side_effect=AssertionError('no review reads'),create=True) as gate:
            for label,(events,terms,g,extra) in cases.items():
                p={'mechanism':'Archived or controlled E-2 '+label,'preproof_work_contract':terms,**extra}
                if events is not None:p['dated_work_contract']={'scope':SCOPE,'events':events,
                    'minimum_paid_amount_per_order':1250,'capture_proof_deadline_day':14}
                r=invoke(path,[p],g);i=r['gb2_integration'];a=r['proposals'][0]
                assert not r['execution_authorized'] and i['selected_plan'] is None and not a['execution_authorized']
                assert i['authenticated_qualified_count']==0 and not i['review_packets']
                assert a['verdict']=='PREPROOF_WORK_DIAGNOSTIC_ONLY'
                e=a['conditional_preproof_work_audit'];d=a.get('conditional_dated_work_audit')
                w=a.get('conditional_operating_plan')
                row={'envelope_sha256':fingerprint(e),'dated_sha256':None if d is None else fingerprint(d),
                     'envelope_status':e['status'],'dated_status':None if d is None else d['status'],
                     'worksheet_sha256':None if w is None else fingerprint(w),'comparison':r.get('conditional_approach_comparison'),
                     'proof_count':len(a['plan_defensibility'].get('required_receipts',{}))}
                if w:
                    stages={s['id']:s for s in w['stages']}
                    assert not w['execution_authorized'] and not w['proof_release_authorized'] and not w['commercially_supported']
                    assert all(not v['verified'] for v in a['plan_defensibility']['required_receipts'].values())
                    assert not any(s['established'] for s in stages.values())
                    assert w['modeled_outcome']['at_objective_deadline']==(d or {}).get('at_objective_deadline')
                    assert w['modeled_outcome']['final']==(d or {}).get('final')
                    for name in ('proof_review','reconcile'):
                        assert not stages[name]['depends_on'] and not stages[name]['depends_on_any']
                    row.update(worksheet_status=w['status'],modeled_outcome=w['modeled_outcome'],
                        terminal_branches=list(stages['reconcile']['required_resolutions_by_branch']),
                        capture_cutoff=stages['capture_checkpoint']['day'],reconcile_day=stages['reconcile']['day'])
                values[label]=row
            assert not gate.called
        assert hashlib.sha256(path.read_bytes()).hexdigest()==h
        out.append({'ledger_sha256':h,'cases':values,'qualified':0,'review_reads':0,'selected_plan':None})
    return out

def main(parent,ledgers):
    from goal2_work_deadline_proof_replay import blob
    here=Path(__file__).resolve().parent
    assert {n:blob(parent/n) for n in PARENT}==PARENT
    assert hashlib.sha256((parent/'goal2_work_late_owner_replay_receipt.json').read_bytes()).hexdigest()==PRIOR
    def run(src):
        return json.loads(subprocess.run([sys.executable,__file__,'--worker',str(src),
             *map(str,ledgers)],check=True,capture_output=True,text=True).stdout)
    before,after=run(parent),run(here)
    for b,a in zip(before,after):
        assert b['ledger_sha256']==a['ledger_sha256']
        for label,new in a['cases'].items():
            old=b['cases'][label]
            assert all(new[k]==old[k] for k in ['envelope_sha256','dated_sha256','envelope_status','dated_status'])
            assert old['worksheet_sha256'] is None and old['proof_count']==0
            assert new['worksheet_sha256'] and new['proof_count']==10
            assert new['worksheet_status'].startswith('HOLD_') and new['reconcile_day']==30
            assert new['capture_cutoff']==(None if label=='archived_unbounded' else 14)
            if old['comparison'] is not None:
                assert old['comparison']['not_auditable'][0]['verdict']=='PREPROOF_WORK_DIAGNOSTIC_ONLY'
                assert new['comparison']['audited_approaches'][0]['status']==new['worksheet_status']
                assert new['comparison']['selected_approach'] is None
            # Keep receipt compact; the exact operating plan is reproducible
            # from its fingerprint and fixtures, not represented as actual proof.
            if new['comparison'] is not None:
                new['comparison']={'status':new['comparison']['audited_approaches'][0]['status'],
                                   'selected_approach':None}
    return {'protocol':'goal2_work_operating_replay_v1','classification':__doc__,
           'parent_blobs':PARENT,'result_blobs':{n:blob(here/n) for n in PARENT},
           'retained_prior_receipt_sha256':PRIOR,'replayed_cases':27,'before':before,'after':after}

if __name__=='__main__':
    if sys.argv[1]=='--worker':
        print(json.dumps(worker(Path(sys.argv[2]),list(map(Path,sys.argv[3:]))),sort_keys=True))
    else:
        p=argparse.ArgumentParser(description=__doc__);p.add_argument('--parent',type=Path,required=True)
        p.add_argument('ledgers',type=Path,nargs=3)
        a=p.parse_args();print(json.dumps(main(a.parent,a.ledgers),indent=2,sort_keys=True))
