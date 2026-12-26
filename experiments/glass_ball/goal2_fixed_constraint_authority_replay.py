"""Paired replay of fixed cohort comparator constraints and real negative cases."""
import argparse, hashlib, json, subprocess, sys
from pathlib import Path
from goal2_complex_terminal_replay import PINS, blob
PARENT={'planning.py':'6735228e0bf84ff2de60faaf87d78eeb55c3e015',
        'plan_integration.py':'e05c78e97a99f8a74976450481a6024c852f23ad'}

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
    from test_fixed_pilot_design import get
    from test_fixed_constraint_authority import peak_case,time_case,joined
    def funded_time(**kw):
        q,t=time_case(**kw)
        return q,funded(t,prior_goal_spent=0,prior_goal_held_unpaid=0,other_unavailable_cash_excluding_goal_held_unpaid=0)
    # Helpers in this replay are current; parent planning/integration are
    # imported first via pinned source path and no other code is replaced.
    raw,gg=peak_case()
    low=raw|{'reply_rate':.01}
    specs={'peak':(raw,gg),'peak_breach':peak_case(before_proof_peak_funding_ceiling=69),
           'negative_acquisition':(low,gg),'time':funded_time(),
           'daily_breach':funded_time(daily=29),'total_breach':funded_time(total=79)}
    cases={}
    for name,(q,goal0) in specs.items():
        a=run(q,goal0)['proposals'][0]
        d=joined(a);j=d['joined_threshold_path'];op=a['conditional_operating_plan']
        cases[name]={'design_fits':d['fits'],'failures':d['failures'],'joined':j,
            'generic_peak':a.get('conditional_peak_funding_audit',{}).get('base'),
            'generic_owner':a.get('conditional_owner_time_audit',{}).get('base'),
            'verdict':a['verdict'],'plan_status':op['status'],'flags':a['flags'],
            'comparator_flags':a.get('generic_comparator_flags',[]),
            'admission':pi.fit_admission_prerequisites(goal0,a),
            'matches_pilot':pi.matching_pilot_design(goal0,a),'execution_authorized':a['execution_authorized']}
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
                          ('actual_joint_missing_price_and_cost',bb,batch.goal()),('controlled_fixed_constraint',scoped(raw),gg)]:
            o=invoke(ledger,[q],gg);a=o['proposals'][0];i=o['gb2_integration']
            assert i['authenticated_qualified_count']==0 and i['selected_plan'] is None and not o['execution_authorized']
            if name=='actual_original_failed':
                assert a['conditional_cash']['settled_sales']==0 and D(a['conditional_cash']['net_cash'])==-50
            elif name.startswith('actual_'):assert a['verdict']=='MISSING_INPUTS'
            rows.append({'case':name,'fingerprint':pi.fingerprint(o),'verdict':a['verdict'],
                         'selected':i['selected_plan'],'qualified':i['authenticated_qualified_count'],'authorized':o['execution_authorized']})
        actual.append({'sha256':PINS[ledger.name],'cases':rows})
    return {'controlled':cases,'actual_ledger_controls':actual}

def main(parent,ledgers):
    here=Path(__file__).resolve().parent
    for name,expected in PARENT.items():assert blob(parent/name)==expected
    def run(src):
        return json.loads(subprocess.run([sys.executable,__file__,'--worker',str(src),*map(str,ledgers)],check=True,capture_output=True,text=True).stdout)
    before,after=run(parent),run(here)
    for name,flag in [('peak','PEAK_FUNDING_EXCEEDS_CEILING'),('time','OWNER_TIME_SCHEDULE_EXCEEDS_BUDGET_OR_LEAVES_WORK')]:
        o,n=before['controlled'][name],after['controlled'][name]
        assert o['design_fits'] and n['design_fits'] and o['joined']==n['joined']
        assert o['verdict']=='STRUCTURAL_CORRECTION_REQUIRED'
        assert flag in [x['code'] for x in o['flags']]
        assert n['verdict']=='CONDITIONAL_ARITHMETIC_PASS' and n['plan_status']=='CONDITIONAL_FEASIBLE_PENDING_EVIDENCE'
        assert flag in [x['code'] for x in n['comparator_flags']]
        assert n['admission']['declared_inputs_complete'] and not n['admission']['can_admit']
        assert not n['execution_authorized']
    for name in ('peak_breach','daily_breach','total_breach','negative_acquisition'):
        n=after['controlled'][name]
        assert n['verdict']=='STRUCTURAL_CORRECTION_REQUIRED' and not n['execution_authorized']
    assert 'NONPOSITIVE_ACQUISITION_ADJUSTED_CONTRIBUTION' in [x['code'] for x in after['controlled']['negative_acquisition']['flags']]
    for x,y in zip(before['actual_ledger_controls'],after['actual_ledger_controls']):
        assert x['sha256']==y['sha256'] and x['cases'][:3]==y['cases'][:3]
    return {'protocol':'goal2_fixed_constraint_authority_replay_v1',
            'classification':'Real captured ledgers and original failed plan are immutable negatives. All funding balances, capacity budgets and threshold amounts are controlled diagnostics, not actual owner resources, market observations or authentication. No proof, payment or authority.',
            'parent':PARENT,'before':before,'after':after}
from decimal import Decimal as D0
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--worker',action='store_true')
    parser.add_argument('source',type=Path);parser.add_argument('ledgers',type=Path,nargs='+')
    args=parser.parse_args()
    print(json.dumps(worker(args.source,args.ledgers) if args.worker else main(args.source,args.ledgers),indent=2,sort_keys=True))
