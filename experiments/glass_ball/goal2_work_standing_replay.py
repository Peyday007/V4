"""Paired negative-ledger replay: historical E-2 amounts plus declared controlled standing schedules, not actual trading outcomes."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

PARENT={'planning.py':'a376807349e3ec5b9c8a64c227eb50dce1d600dd',
        'work_at_risk_timeline.py':'691189c5daeb124a4613f6e9ccb3adb40574023d',
        'plan_integration.py':'5d8ba43c53cf6e98a055de87e28e9907ff537807'}

def worker(src,archive,ledgers):
    sys.path.insert(0,str(src.resolve()))
    import goal2_work_deadline_proof_replay as previous
    from goal2_complex_terminal_replay import PINS
    import test_work_deadline_proof as f
    from test_standing_cash import schedule
    from test_plan_integration import invoke
    from plan_integration import fingerprint
    import qualification
    from unittest.mock import patch
    d=f.dated
    prior=previous.worker(src,archive,ledgers)
    scenarios={
        'initial_breach':(schedule(('standing',0,300)),d.two_orders(),f.goal()),
        'late_breach':(schedule(('standing',29,300)),d.two_orders(),f.goal()),
        'exact_affordable':(schedule(('standing-a',0,100),('standing-b',29,200)),d.two_orders(),f.goal(preproof_cap=600,starting_cash=600)),
        'no_sales':(schedule(('standing',30,300)),[],f.goal(preproof_cap=600,starting_cash=600)),
        'beyond_horizon':(schedule(('standing',31,1)),d.two_orders(),f.goal()),
        'duplicate':(schedule(('standing',0,1),('standing',1,1)),d.two_orders(),f.goal()),
    }
    rows=[]
    for path in ledgers:
        h=hashlib.sha256(path.read_bytes()).hexdigest()
        assert h==PINS[path.name]
        cases={}
        with patch.object(qualification,'verify_independent_review',side_effect=AssertionError('no review reads'),create=True) as review:
            for label,(st,events,g) in scenarios.items():
                p={'mechanism':'Controlled E-2 '+label,'preproof_work_contract':d.TERMS,
                   'standing_cost_contract':st,'dated_work_contract':{'scope':d.SCOPE,'events':events,
                   'minimum_paid_amount_per_order':1250,'capture_proof_deadline_day':14}}
                r=invoke(path,[p],g);i=r['gb2_integration'];a=r['proposals'][0]
                assert not r['execution_authorized'] and i['selected_plan'] is None
                assert i['authenticated_qualified_count']==0 and not i['review_packets']
                assert not a['execution_authorized']
                en=a.get('conditional_preproof_work_audit',{});t=a.get('conditional_dated_work_audit',{})
                cases[label]={'verdict':a['verdict'],'envelope_status':en.get('status'),
                   'maximum_preproof_commitment':en.get('maximum_preproof_commitment'),
                   'dated_status':t.get('status'),'peak_cash':t.get('peak_required_opening_cash'),
                   'deadline':t.get('at_objective_deadline'),'objective':t.get('conditional_objective_check'),
                   'standing_payment_events':t.get('standing_payment_events'),
                   'proposal_sha256':fingerprint(a)}
            assert not review.called
        assert hashlib.sha256(path.read_bytes()).hexdigest()==h
        rows.append({'ledger_sha256':h,'cases':cases,'qualified':0,'review_reads':0,'selected_plan':None})
    return {'prior':prior,'cases':rows}

def main(parent,archive,ledgers):
    from goal2_work_deadline_proof_replay import blob
    here=Path(__file__).resolve().parent
    assert {n:blob(parent/n) for n in PARENT}==PARENT
    def run(src):
        return json.loads(subprocess.run([sys.executable,__file__,'--worker',str(src),str(archive),
              *map(str,ledgers)],check=True,capture_output=True,text=True).stdout)
    before,after=run(parent),run(here)
    assert before['prior']==after['prior']
    for b,a in zip(before['cases'],after['cases']):
        assert b['ledger_sha256']==a['ledger_sha256']
        for label in ('initial_breach','late_breach','exact_affordable'):
            old,new=b['cases'][label],a['cases'][label]
            assert old['maximum_preproof_commitment']==old['peak_cash']=='299'
            assert old['dated_status']=='CONDITIONAL_DATED_DIAGNOSTIC_ONLY'
            assert new['maximum_preproof_commitment']==new['peak_cash']=='599'
            assert new['objective']['amount']==old['objective']['amount']=='2500'
            assert new['deadline']['bank_cash_delta']=='1913'
            assert new['dated_status']==('CONDITIONAL_DATED_DIAGNOSTIC_ONLY' if label=='exact_affordable' else 'HOLD_DATED_LIMIT_OR_CONTRACT_BREACH')
        assert a['cases']['no_sales']['deadline']['bank_cash_delta']=='-300'
        assert a['cases']['no_sales']['dated_status']=='HOLD_DATED_WORK_UNRESOLVED'
        for label in ('beyond_horizon','duplicate'):
            assert b['cases'][label]['verdict']=='PREPROOF_WORK_DIAGNOSTIC_ONLY'
            assert a['cases'][label]['verdict']=='INVALID'
    return {'protocol':'goal2_work_standing_replay_v1','classification':__doc__,'parent_blobs':PARENT,
            'result_blobs':{n:blob(here/n) for n in PARENT},'prior_full_output_equal':True,
            'prior_output_sha256':hashlib.sha256(json.dumps(before['prior'],sort_keys=True).encode()).hexdigest(),
            'replayed_cases':18,'before':before['cases'],'after':after['cases']}

if __name__=='__main__':
    if sys.argv[1]=='--worker':
        print(json.dumps(worker(Path(sys.argv[2]),Path(sys.argv[3]),list(map(Path,sys.argv[4:]))),sort_keys=True))
    else:
        p=argparse.ArgumentParser(description=__doc__);p.add_argument('--parent',type=Path,required=True)
        p.add_argument('--archive',type=Path,required=True);p.add_argument('ledgers',type=Path,nargs=3)
        a=p.parse_args();print(json.dumps(main(a.parent,a.archive,a.ledgers),indent=2,sort_keys=True))
