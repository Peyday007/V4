"""Three real negative ledgers; controlled historical E-2 extra contract assertions, not real trade events."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

PARENT={'planning.py':'5af1aa9235ef9963cb7b830ae47ff356eae3ebec',
        'work_at_risk_timeline.py':'80b674c6c1c11ed68dbc1c25db889565ec2b1e20',
        'plan_integration.py':'5d8ba43c53cf6e98a055de87e28e9907ff537807'}
def worker(src,archive,ledgers):
    sys.path.insert(0,str(src.resolve()))
    import goal2_work_standing_replay as prior
    from goal2_complex_terminal_replay import PINS
    import test_work_deadline_proof as f
    from planning import OWNER_LABOR_SCOPE, CONTACT_COST_SCOPE
    from test_plan_integration import invoke
    from plan_integration import fingerprint
    import qualification
    from unittest.mock import patch
    d=f.dated
    previous=prior.worker(src,archive,ledgers)
    labor={'scope':OWNER_LABOR_SCOPE,'fixed_minutes_by_day':[{'day':0,'minutes':60}],
           'minutes_per_contact':0,'minutes_per_booking':0,'minutes_per_acceptance':0,'minutes_per_clearance':0}
    cases={'owner_labor':({'owner_labor_contract':labor},f.goal()),
           'owner_labor_missing_cash':({'owner_labor_contract':labor},d.GOAL),
           'acquisition_cost':({'acquisition_cost_per_contact':60,'acquisition_cost_scope':CONTACT_COST_SCOPE},f.goal()),
           'alternate_cohort':({'recurring_contract':{'scope':'declared recurring'},'pilot_design_contract':{'scope':'declared fixed cohort'}},f.goal())}
    out=[]
    for path in ledgers:
        h=hashlib.sha256(path.read_bytes()).hexdigest()
        assert h==PINS[path.name]
        values={}
        with patch.object(qualification,'verify_independent_review',side_effect=AssertionError('no review reads'),create=True) as gate:
            for label,(extra,g) in cases.items():
                p={'mechanism':'Controlled E-2 '+label,'preproof_work_contract':d.TERMS,
                   'dated_work_contract':{'scope':d.SCOPE,'events':d.two_orders(),
                       'minimum_paid_amount_per_order':1250,'capture_proof_deadline_day':14},**extra}
                r=invoke(path,[p],g);i=r['gb2_integration'];a=r['proposals'][0]
                assert not r['execution_authorized'] and i['selected_plan'] is None and not a['execution_authorized']
                assert i['authenticated_qualified_count']==0 and not i['review_packets']
                t=a.get('conditional_dated_work_audit',{})
                values[label]={'verdict':a['verdict'],'unmodeled_terms':a.get('unmodeled_terms'),
                     'unassessed_fields':a.get('unassessed_proposal_fields'),'dated_status':t.get('status'),
                     'owner_time_fits':t.get('owner_time_fits'),'objective':t.get('conditional_objective_check'),
                     'proposal_sha256':fingerprint(a)}
            assert not gate.called
        assert hashlib.sha256(path.read_bytes()).hexdigest()==h
        out.append({'ledger_sha256':h,'cases':values,'qualified':0,'review_reads':0,'selected_plan':None})
    return {'prior':previous,'cases':out}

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
        assert b['cases']['owner_labor']['owner_time_fits'] is True
        assert b['cases']['owner_labor']['dated_status']=='CONDITIONAL_DATED_DIAGNOSTIC_ONLY'
        for label,new in a['cases'].items():
            old=b['cases'][label]
            assert old['verdict']=='PREPROOF_WORK_DIAGNOSTIC_ONLY'
            assert new['verdict']=='UNMODELED_TERMS' and new['dated_status'] is None and new['objective'] is None
            assert new['unmodeled_terms']==old['unassessed_fields']
    return {'protocol':'goal2_work_contract_overlap_replay_v1','classification':__doc__,
            'parent_blobs':PARENT,'result_blobs':{n:blob(here/n) for n in PARENT},
            'prior_full_output_equal':True,'prior_output_sha256':hashlib.sha256(json.dumps(before['prior'],sort_keys=True).encode()).hexdigest(),
            'replayed_cases':12,'before':before['cases'],'after':after['cases']}

if __name__=='__main__':
    if sys.argv[1]=='--worker':
        print(json.dumps(worker(Path(sys.argv[2]),Path(sys.argv[3]),list(map(Path,sys.argv[4:]))),sort_keys=True))
    else:
        p=argparse.ArgumentParser(description=__doc__);p.add_argument('--parent',type=Path,required=True)
        p.add_argument('--archive',type=Path,required=True);p.add_argument('ledgers',type=Path,nargs=3)
        a=p.parse_args();print(json.dumps(main(a.parent,a.archive,a.ledgers),indent=2,sort_keys=True))
