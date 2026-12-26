"""Paired replay of fixed cohort target authority, protected transport and real negatives."""
import argparse, hashlib, json, subprocess, sys
from pathlib import Path
from goal2_complex_terminal_replay import PINS, blob
PARENT={'planning.py':'b2ccd25882c9e0ee13b239c2365aaa2e7ddcf68e',
        'plan_integration.py':'8307941db2f4283c11111a19c128111643862b50'}

def worker(source,ledgers):
    sys.path.insert(0,str(source.resolve()))
    from test_fixed_pilot_design import p,g
    from test_objective_funding import funded,run,scoped
    from test_peak_funding_windows import windowed
    from test_fixed_recurring_pilot import terms as recurring, g as recurring_goal
    from test_fixed_batch_pilot import FixedBatchPilotTest
    from test_plan_integration import invoke
    from test_structural import GOAL,OLD
    from goal2_captured_dossiers import historical_dossier
    import plan_integration as pi
    from decimal import Decimal as D
    from unittest.mock import patch
    from test_fixed_pilot_design import get
    from test_whole_plan_recovery import complete_fixture,case,projection
    from test_acquisition_cohort_bytes import ACTUAL_AGGREGATE
    from test_candidate_review_bridge import verified
    from test_protected_plan_review_bridge import invoke as invoke_protected
    import qualification
    raw=p(reply_rate=.1,close_rate=.5)
    gg=g(target=400)
    specs={str(target):(raw,g(target=target)) for target in (400,540,590,591,800)}
    specs['failed_cap']=(raw,g(target=400,preproof_cap=259))
    specs['substantive_flag']=(p(reply_rate=.9,close_rate=.5),gg)
    specs['generic_positive']=(p(reply_rate=.5,close_rate=.5),gg)
    cases={}
    for name,(q,goal0) in specs.items():
        a,v=get(q,goal0)
        d=v['fixed_design_audit'];j=d['joined_threshold_path'];op=a['conditional_operating_plan'];o=op['modeled_outcome']
        cases[name]={'design_fits':d['fits'],'failures':d['failures'],
            'joined':j,'generic_net_cash':a['conditional_cash']['net_cash'],
            'generic_meets_target':a['conditional_cash']['meets_target'],
            'projected_net_cash':o.get('net_cash'),'projected_meets_target':o.get('meets_target'),
            'stress_meets_target':o.get('stress_meets_target'),'no_proof_release_meets_target':o.get('no_proof_release_meets_target'),
            'verdict':a['verdict'],'plan_status':op['status'],'flags':a['flags'],
            'matches_pilot':pi.matching_pilot_design(goal0,a),'execution_authorized':a['execution_authorized']}
    s,pp,goal0,refs,_,key=complete_fixture();pp['reply_rate']=.001
    with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True):
        out=invoke_protected(s,pp,goal0,refs)
    a=out['proposals'][0];t=a['gb2_binding'].get('protected_plan_review_request')
    transport={'request_prepared':bool(t),'verdict':a['verdict'],'generic':a['conditional_cash']['net_cash'],
        'joined':a['conditional_operating_plan']['modeled_outcome']['joined_threshold_path']['net_cash'],
        'selected':out['gb2_integration']['selected_plan'],'execution_authorized':out['execution_authorized']}
    if t:
        run0,m=case((s,pp,goal0,refs,t,key),ACTUAL_AGGREGATE,all_receipts=True)
        b,stage=projection(run0(m));transport['stage']=stage['status'];transport['cohort_status']=b['acquisition_cohort_arithmetic']['status']
        transport['execution_authorized']=stage['execution_authorized'];transport['whole_plan_review_verified']=stage['whole_plan_review_verified']
    actual=[]
    batch=FixedBatchPilotTest()
    for ledger in ledgers:
        assert hashlib.sha256(ledger.read_bytes()).hexdigest()==PINS[ledger.name]
        docs=json.loads(ledger.read_bytes())['investigations']['dossiers']
        rec=historical_dossier(docs,'emergency_generator_monthly_test')
        joint=docs['pooled_local_advertising'][0]
        rinputs={i['name']:i['low'] for i in rec['model']['inputs']}
        binputs={i['name']:i['low'] for i in joint['model']['inputs']}
        assert rinputs['rev'] is binputs['ad_slot_price'] is binputs['printing_per_home'] is None
        rr=recurring();rr['price']=rinputs['rev']
        bb=batch.terms();bb['price']=binputs['ad_slot_price'];bb['batch_contract']['shared_fulfillment_cost']=binputs['printing_per_home']
        rows=[]
        for name,q,gg in [('actual_original_failed',OLD,GOAL),('actual_periodic_missing_price',rr,recurring_goal()),
                          ('actual_joint_missing_price_and_cost',bb,batch.goal()),('controlled_fixed_threshold',scoped(raw),gg)]:
            o=invoke(ledger,[q],gg);a=o['proposals'][0];i=o['gb2_integration']
            assert i['authenticated_qualified_count']==0 and i['selected_plan'] is None and not o['execution_authorized']
            if name=='actual_original_failed':
                assert a['conditional_cash']['settled_sales']==0 and D(a['conditional_cash']['net_cash'])==-50
            elif name.startswith('actual_'):assert a['verdict']=='MISSING_INPUTS'
            rows.append({'case':name,'fingerprint':pi.fingerprint(o),'verdict':a['verdict'],
                         'selected':i['selected_plan'],'qualified':i['authenticated_qualified_count'],'authorized':o['execution_authorized']})
        actual.append({'sha256':PINS[ledger.name],'cases':rows})
    return {'controlled':cases,'protected_transport':transport,'actual_ledger_controls':actual}

def main(parent,ledgers):
    here=Path(__file__).resolve().parent
    for name,expected in PARENT.items():assert blob(parent/name)==expected
    def run(src):
        return json.loads(subprocess.run([sys.executable,__file__,'--worker',str(src),*map(str,ledgers)],check=True,capture_output=True,text=True).stdout)
    before,after=run(parent),run(here)
    for name in ('400','540'):
        o,n=before['controlled'][name],after['controlled'][name]
        assert o['design_fits'] and n['design_fits'] and o['joined']==n['joined']
        assert not o['generic_meets_target'] and not n['generic_meets_target']
        assert o['verdict']=='STRUCTURAL_CORRECTION_REQUIRED'
        assert n['verdict']=='CONDITIONAL_ARITHMETIC_PASS' and n['plan_status']=='CONDITIONAL_FEASIBLE_PENDING_EVIDENCE'
        assert n['projected_meets_target'] and n['stress_meets_target']
        assert not n['execution_authorized']
    for name in ('590','591','800'):
        n=after['controlled'][name]
        assert not n['stress_meets_target'] and not n['execution_authorized']
        if name!='590':assert n['plan_status']=='HYPOTHETICAL_PROOF_RELEASE_REQUIRED'
    for name in ('failed_cap','substantive_flag'):
        n=after['controlled'][name];assert n['verdict']=='STRUCTURAL_CORRECTION_REQUIRED' and not n['execution_authorized']
    assert after['controlled']['generic_positive']['plan_status']==before['controlled']['generic_positive']['plan_status']
    assert not before['protected_transport']['request_prepared']
    t=after['protected_transport']
    assert t['request_prepared'] and t['stage']=='HOLD_DETERMINISTIC_RECONCILIATION' and t['cohort_status']=='HOLD_NO_MATCHED_TYPED_COHORT'
    assert t['selected'] is None and not t['whole_plan_review_verified'] and not t['execution_authorized']
    for x,y in zip(before['actual_ledger_controls'],after['actual_ledger_controls']):
        assert x['sha256']==y['sha256'] and x['cases'][:3]==y['cases'][:3]
    return {'protocol':'goal2_fixed_path_authority_replay_v1',
            'classification':'Real captured ledgers and original failed plan are immutable negatives. The separate historical aggregate is actual non-cohort evidence. All fixed threshold amounts, conversion assumptions and reviewer transport are controlled diagnostics, not actual observations or authentication. No proof, payment or authority.',
            'parent':PARENT,'before':before,'after':after}
from decimal import Decimal as D0
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--worker',action='store_true')
    parser.add_argument('source',type=Path);parser.add_argument('ledgers',type=Path,nargs='+')
    args=parser.parse_args()
    print(json.dumps(worker(args.source,args.ledgers) if args.worker else main(args.source,args.ledgers),indent=2,sort_keys=True))
