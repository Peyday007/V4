"""Actual negative ledger replay, controlled historical E-2 added terms; no actual orders."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

PARENT={'planning.py':'c5aaafb62092bdbc95d4b44f00c94d75178d9923',
        'work_at_risk_timeline.py':'80b674c6c1c11ed68dbc1c25db889565ec2b1e20',
        'plan_integration.py':'5d8ba43c53cf6e98a055de87e28e9907ff537807'}

def worker(src,archive,ledgers):
    sys.path.insert(0,str(src.resolve()))
    import goal2_work_contract_overlap_replay as prior
    from goal2_complex_terminal_replay import PINS
    from test_plan_integration import invoke
    from plan_integration import fingerprint
    from test_work_deadline_proof import goal
    from test_preproof_work_exposure import GOAL
    from test_work_contract_overlap import DATED
    import test_dated_work_exposure as d
    import qualification
    from unittest.mock import patch
    previous=prior.worker(src,archive,ledgers)
    cases={'tax_gross':({'tax_liability':300},goal(2000)),
           'tax_net':({'tax_liability':300},goal(2000,target_kind='net_cash')),
           'unknown_null':({'chargeback_reserve':None},goal()),
           'known_breach':({'tax_liability':300},goal(preproof_cap=298)),
           'preproof_only':({'tax_liability':300,'price':1250},dict(GOAL,starting_cash=300)),
           'descriptor_control':({'buyer':'hypothetical buyer','offer':'service','acquisition':'route',
                                 'fulfillment':'service','id':'test','evidence_ids':[]},goal())}
    out=[]
    for path in ledgers:
        h=hashlib.sha256(path.read_bytes()).hexdigest()
        assert h==PINS[path.name]
        values={}
        with patch.object(qualification,'verify_independent_review',side_effect=AssertionError('no review reads'),create=True) as gate:
            for label,(extra,g) in cases.items():
                p={'mechanism':'Controlled E-2 '+label,'preproof_work_contract':d.TERMS,
                   **({} if label=='preproof_only' else {'dated_work_contract':DATED}),**extra}
                r=invoke(path,[p],g);i=r['gb2_integration'];a=r['proposals'][0]
                assert not r['execution_authorized'] and i['selected_plan'] is None and not a['execution_authorized']
                assert i['authenticated_qualified_count']==0 and not i['review_packets']
                t=a.get('conditional_dated_work_audit',{})
                e=a['conditional_preproof_work_audit']
                values[label]={'unmodeled':a.get('unmodeled_proposal_terms'),'verdict':a['verdict'],
                     'unassessed_fields':a['unassessed_proposal_fields'],'dated_status':t.get('status'),
                     'envelope_status':e['status'],'preproof_max':e['maximum_preproof_commitment'],
                     'preproof_fits':e['preproof_cap_fits'],'cash_fits':t.get('cash_backing_fits'),
                     'no_release_fits':t.get('no_proof_release_cap_fits'),'objective':t.get('conditional_objective_check'),
                     'trace_sha256':fingerprint(t.get('events')),'deadline_sha256':fingerprint(t.get('at_objective_deadline')),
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
        for label,new in a['cases'].items():
            old=b['cases'][label]
            if label=='descriptor_control':
                assert new==old
                continue
            assert old['unmodeled'] is None and new['unmodeled'] is not None
            assert new['trace_sha256']==old['trace_sha256'] and new['deadline_sha256']==old['deadline_sha256']
            assert new['preproof_max']==old['preproof_max']=='299'
            if label=='known_breach':
                assert new['dated_status']==old['dated_status']=='HOLD_DATED_LIMIT_OR_CONTRACT_BREACH'
                assert new['preproof_fits'] is False and new['no_release_fits'] is False
            else:
                assert new['envelope_status']=='HOLD_INCOMPLETE_OR_UNBOUNDED_EXPOSURE'
                assert new['preproof_fits'] is None
                if label!='preproof_only':
                    assert old['dated_status']=='CONDITIONAL_DATED_DIAGNOSTIC_ONLY'
                    assert new['dated_status']=='HOLD_DATED_WORK_UNRESOLVED' and new['cash_fits'] is None
            if label!='preproof_only':
                assert new['objective']['amount'] is None and new['objective']['target_met_on_declared_path'] is None
                assert new['objective']['modeled_subset_amount']==old['objective']['amount']
    return {'protocol':'goal2_work_unassessed_terms_replay_v1','classification':__doc__,
            'parent_blobs':PARENT,'result_blobs':{n:blob(here/n) for n in PARENT},
            'prior_full_output_equal':True,
            'prior_output_sha256':hashlib.sha256(json.dumps(before['prior'],sort_keys=True).encode()).hexdigest(),
            'replayed_cases':18,'before':before['cases'],'after':after['cases']}

if __name__=='__main__':
    if sys.argv[1]=='--worker':
        print(json.dumps(worker(Path(sys.argv[2]),Path(sys.argv[3]),list(map(Path,sys.argv[4:]))),sort_keys=True))
    else:
        p=argparse.ArgumentParser(description=__doc__);p.add_argument('--parent',type=Path,required=True)
        p.add_argument('--archive',type=Path,required=True);p.add_argument('ledgers',type=Path,nargs=3)
        a=p.parse_args();print(json.dumps(main(a.parent,a.archive,a.ledgers),indent=2,sort_keys=True))
