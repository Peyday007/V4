"""Paired exact-parent replay; historical ledgers / prior bad plan, controlled pilot."""
import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

PINS={'public-research-state.json':'d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295',
      'native-c8.json':'c8b1e083091acb2b3478bd4b2c44308897bedb8f39e3cef348fbd2e994f17efc',
      'native-current-62d5.json':'4b8917c9e14652c0419a727da2bec0cf93a9b9bbb82620757aa944a74da17d0d'}
PARENT={'planning.py':'b12b891d54b195eec99ab7516f8865df0fa5f6d3','plan_integration.py':'12e7868a033bf52f6d750d9aad6538aed09e1174'}
def blob(path):
    data=path.read_bytes()
    return hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()
def worker(source,ledgers):
    sys.path.insert(0,str(source.resolve()))
    from test_fixed_pilot_design import p,g,get,design
    from test_plan_integration import invoke
    from test_structural import GOAL,OLD
    import plan_integration as integration
    records=[]
    for target in (150,540,590,591):
        gg=g(target=target,deadline_days=20)
        a,v=get(p(close_rate=.5,pilot_design_contract=design(review_day=20)),gg)
        d=v['fixed_design_audit'];j=d['joined_threshold_path']
        records.append({'target':target,'design_fits':d['fits'],'failures':d['failures'],
            'net_cash':j['net_cash'] if j else None,'scale_contacts':j['scale_contacts'] if j else None,
            'status':a['conditional_operating_plan']['status'],'matching_pilot_design':integration.matching_pilot_design(gg,a),
            'execution_authorized':a['execution_authorized']})
    a,v=get(p(),g(target=900,deadline_days=30))
    stage={r['id']:r for r in a['conditional_operating_plan']['stages']}
    terminal={k:stage[k] for k in ('proof_review','reconcile')}
    terminal['scale_gate']={k:stage['scale'].get(k) for k in ('depends_on','conditional_dependency_on_review_decision','on_stop_or_hold_or_no_scale_needed')}
    actual=[]
    for ledger in ledgers:
        assert hashlib.sha256(ledger.read_bytes()).hexdigest()==PINS[ledger.name]
        old=invoke(ledger,[OLD],GOAL)
        probe=invoke(ledger,[p(close_rate=.5,pilot_design_contract=design(review_day=20))],g(target=590,deadline_days=20))
        integration0=probe['gb2_integration']
        assert integration0['authenticated_qualified_count']==0 and integration0['selected_plan'] is None and not probe['execution_authorized']
        assert old['gb2_integration']['authenticated_qualified_count']==0 and old['gb2_integration']['selected_plan'] is None and not old['execution_authorized']
        before=old['proposals'][0]
        assert before['conditional_cash']['settled_sales']==0 and before['verdict']=='STRUCTURAL_CORRECTION_REQUIRED'
        actual.append({'ledger_sha256':PINS[ledger.name],'actual_prior_proposal_result_sha256':integration.fingerprint(old),
                       'prior_cash':before['conditional_cash']['net_cash'],'prior_settled':before['conditional_cash']['settled_sales'],
                       'controlled_probe_status':probe['proposals'][0]['conditional_operating_plan']['status'],
                       'qualified':integration0['authenticated_qualified_count'],'selected':integration0['selected_plan'],
                       'execution_authorized':probe['execution_authorized']})
    return {'scenarios':records,'terminal_stages':terminal,'actual_negative_controls':actual}
def main(parent,ledgers):
    here=Path(__file__).resolve().parent
    for name,expected in PARENT.items():assert blob(parent/name)==expected
    def run(src):
        proc=subprocess.run([sys.executable,__file__,'--worker',str(src),*map(str,ledgers)],check=True,capture_output=True,text=True)
        return json.loads(proc.stdout)
    old,new=run(parent),run(here)
    assert all(not r['design_fits'] for r in old['scenarios'])
    assert [r['design_fits'] for r in new['scenarios']]==[True,True,True,False]
    assert [r['matching_pilot_design'] for r in new['scenarios']]==[True,True,True,False]
    assert all(not r['execution_authorized'] for r in old['scenarios']+new['scenarios'])
    assert new['terminal_stages']['proof_review']['depends_on']==[]
    assert new['terminal_stages']['reconcile']['depends_on']==['proof_review']
    assert old['terminal_stages']['proof_review']['depends_on']==['fulfillment','clearance']
    assert 'scale' in old['terminal_stages']['reconcile']['depends_on']
    assert all(a['actual_prior_proposal_result_sha256']==b['actual_prior_proposal_result_sha256'] for a,b in zip(old['actual_negative_controls'],new['actual_negative_controls']))
    return {'protocol':'goal2_scalar_terminal_replay_v1','classification':'Actual immutable historical GB2 ledgers and original failed GB1 proposal (not observed sales); all fixed-pilot thresholds, branches and costs are controlled conditional inputs, not actual outcomes.',
            'parent':PARENT,'before':old,'after':new}
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--worker',action='store_true')
    parser.add_argument('source',type=Path);parser.add_argument('ledgers',type=Path,nargs='+')
    args=parser.parse_args()
    print(json.dumps(worker(args.source,args.ledgers) if args.worker else main(args.source,args.ledgers),indent=2,sort_keys=True))
