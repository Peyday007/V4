"""Paired replay of the entire joined fixed-cohort peak cap and real negatives."""
import argparse, hashlib, json, subprocess, sys
from pathlib import Path
from goal2_complex_terminal_replay import PINS, blob
PARENT={'planning.py':'f13d27694a6f7a537e5be421b57e0c2c34665fa4',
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
    raw=p(close_rate=.5,contacts_per_day=10,capacity_per_day=10,market_sales=500)
    def goal(deadline,**limits):
        return windowed(funded(g(target=2000,deadline_days=deadline,cap=20000,starting_cash=10000),
            prior_goal_spent=0,prior_goal_held_unpaid=0,other_unavailable_cash_excluding_goal_held_unpaid=0),
            **(dict(total=20000,before=270,weekly=20000)|limits))
    specs={'before_90':goal(90),'before_23':goal(23),'before_269':goal(90,before=269),
           'total_90':goal(90,before=None,total=270),'weekly_90':goal(90,before=None,weekly=266),
           'unrestrictive':goal(90,before=20000)}
    cases={}
    for name,gg in specs.items():
        a=run(raw,gg)['proposals'][0]
        design=a['conditional_execution_sequence']['proof_gate']['validation_experiment']['fixed_design_audit']
        j=design['joined_threshold_path']
        cases[name]={'design_fits':design['fits'],'failures':design['failures'],
                     'joined':None if j is None else {k:j[k] for k in ('fits','failures','peak_full_reservation_exposure','target_metric',
                        'scale_contacts','scale_contact_schedule','execution_authorized','all_contact_unit_cost_sensitivity',
                        'peak_funding_check','peak_funding_limited_days') if k in j},
                     'pilot_peak':design['maximum_all_outcome_commitment'],
                     'generic_peak':a['conditional_peak_funding_audit']['base']['new_plan_peak_funding'],
                     'plan_status':a['conditional_operating_plan']['status'],
                     'matches_pilot':pi.matching_pilot_design(gg,a),'execution_authorized':a['execution_authorized']}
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
                          ('actual_joint_missing_price_and_cost',bb,batch.goal()),('controlled_bounded_peak',scoped(raw),specs['before_90'])]:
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
    for name in ('before_90','before_23'):
        o,n=before['controlled'][name],after['controlled'][name]
        assert o['design_fits'] and o['matches_pilot'] and D0(o['joined']['peak_full_reservation_exposure'])>260
        assert D0(n['joined']['peak_full_reservation_exposure'])<=260 and n['joined']['peak_funding_check']['fits']
        assert not n['execution_authorized']
    assert after['controlled']['before_90']['design_fits'] and after['controlled']['before_90']['matches_pilot']
    assert not after['controlled']['before_23']['design_fits'] and not after['controlled']['before_23']['matches_pilot']
    assert 'JOINED_PEAK_FUNDING_LIMITED_SCALE' in after['controlled']['before_23']['failures']
    for name in ('total_90','weekly_90','unrestrictive'):
        old,new=(v['controlled'][name]['joined'] for v in (before,after))
        for key in ('peak_full_reservation_exposure','target_metric','scale_contacts','scale_contact_schedule','fits'):
            assert old[key]==new[key],(name,key)
    for x,y in zip(before['actual_ledger_controls'],after['actual_ledger_controls']):
        assert x['sha256']==y['sha256'] and x['cases'][:3]==y['cases'][:3]
    return {'protocol':'goal2_joined_peak_replay_v1',
            'classification':'Real captured ledgers and original failed plan are immutable negatives. All peak amounts, deadlines and joined schedules are controlled conditional examples, not real owner balances or observations. No proof, payment or authority.',
            'parent':PARENT,'before':before,'after':after}
from decimal import Decimal as D0
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--worker',action='store_true')
    parser.add_argument('source',type=Path);parser.add_argument('ledgers',type=Path,nargs='+')
    args=parser.parse_args()
    print(json.dumps(worker(args.source,args.ledgers) if args.worker else main(args.source,args.ledgers),indent=2,sort_keys=True))
