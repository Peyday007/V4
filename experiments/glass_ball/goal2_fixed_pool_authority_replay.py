"""Paired replay of fixed cohort contact denominator authority and real negative cases."""
import argparse, hashlib, json, subprocess, sys
from pathlib import Path
from goal2_complex_terminal_replay import PINS, blob
PARENT={'planning.py':'7ab86c12eb8b94ed601e5cbe2174352384595b25',
        'plan_integration.py':'82a2c5ddfe0d851fb5c8f4b43cfe38b62f5b6d2a','acquisition_cohort.py':'264e154da35851e60153ed16bd898e055b7e3ca4'}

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
    from copy import deepcopy
    from test_fixed_path_authority import low_rate_fixture
    from test_acquisition_dated_pool import dated
    from test_acquisition_event_lineage import recover
    from test_acquisition_cohort_bytes import ACTUAL_AGGREGATE,recover as recover_aggregate
    from acquisition_cohort import audit_remaining_horizon
    f=low_rate_fixture()
    doc,src,raw0=dated(f,[(0,0)]*2)
    x=recover(f,doc,src,raw0)
    cases={'exact_request':{'horizon':x['remaining_horizon'],'dated':x['dated_availability'],
                            'point_status':x['status'],'execution_authorized':x['execution_authorized']},
           'actual_aggregate':recover_aggregate(f,ACTUAL_AGGREGATE)}
    sc=doc['cohort_scope']
    for name,pool,scale in [('one_short',1,[]),('three_more_one_short',4,[{'contact_day':4,'contacts':3}]),
                           ('three_more_exact',5,[{'contact_day':4,'contacts':3}])]:
        scope=deepcopy(sc);scope['remaining_contact_requirement']['conditional_post_review_contact_schedule']=scale
        cases[name]=audit_remaining_horizon({'declared_remaining_unique_reachable_count':pool},scope)
    raw,gg=__import__('test_fixed_constraint_authority').peak_case()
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
                          ('actual_joint_missing_price_and_cost',bb,batch.goal()),('controlled_fixed_pool',scoped(raw),gg)]:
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
    o,n=(v['controlled']['exact_request'] for v in (before,after))
    assert o['dated']==n['dated'] and n['dated']['status']=='DECLARED_DATED_MATCH_ONLY'
    assert o['horizon']['minimum_contact_shortfall']==3998
    assert n['horizon']['minimum_contact_shortfall']==0 and n['horizon']['generic_comparator_contact_shortfall']==3998
    assert n['horizon']['status']=='HOLD_DATED_REACHABILITY_UNPROVEN'
    assert n['point_status']=='HOLD_POINT_ASSUMPTION_DISCREPANCY'
    assert not n['execution_authorized']
    assert after['controlled']['actual_aggregate']==before['controlled']['actual_aggregate']
    assert after['controlled']['actual_aggregate']['status']=='HOLD_NO_MATCHED_TYPED_COHORT'
    assert after['controlled']['one_short']['minimum_contact_shortfall']==1
    assert after['controlled']['three_more_one_short']['conditional_joined_path_contact_shortfall']==1
    assert after['controlled']['three_more_exact']['status']=='HOLD_DATED_REACHABILITY_UNPROVEN'
    for x,y in zip(before['actual_ledger_controls'],after['actual_ledger_controls']):
        assert x['sha256']==y['sha256'] and x['cases'][:3]==y['cases'][:3]
    return {'protocol':'goal2_fixed_pool_authority_replay_v1',
            'classification':'Real captured ledgers and original failed plan are immutable negatives. All additional typed cohort and per-buyer availability lines are controlled diagnostics; actual historical aggregate is a negative. Not genuine buyer IDs, observations or authentication. No proof, payment or authority.',
            'parent':PARENT,'before':before,'after':after}
from decimal import Decimal as D0
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--worker',action='store_true')
    parser.add_argument('source',type=Path);parser.add_argument('ledgers',type=Path,nargs='+')
    args=parser.parse_args()
    print(json.dumps(worker(args.source,args.ledgers) if args.worker else main(args.source,args.ledgers),indent=2,sort_keys=True))
