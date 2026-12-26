"""Real immutable dossier negative + explicit controlled arithmetic stress.
No matching transaction, price entitlement, demand or commercial review inferred.
Usage: python goal2_batch_rejection_replay.py <actual paid ledger> <output>
"""
import hashlib, json, sys
from decimal import Decimal as D
from pathlib import Path
from test_batch_cash import BatchCashTest
from test_plan_integration import invoke, fixture
from test_structural import GOAL

def replay(path):
    payload=path.read_bytes()
    assert hashlib.sha256(payload).hexdigest()=='60f78683cc69f4943c3168d4786090ba37df5f8e4bcd8986c90f50d855e48385'
    rows=json.loads(payload)['investigations']['dossiers']['pooled_local_advertising']
    actual=rows[-1];terms={r['name']:r for r in actual['model']['inputs']}
    assert actual['verdict']=='OPEN'
    names=('ad_slot_price','all_inclusive_per_home','homes_in_mailing','printing_per_home','postage_per_piece')
    source={k:terms[k] for k in names}
    assert terms['payment_fee_rate']['low'] is None
    # Actual source scope and missing cost stay unresolved in the real path.
    bad=BatchCashTest().terms(shared_fulfillment_cost=None)
    bad.update(price=terms['ad_slot_price']['low'],fee_rate=terms['payment_fee_rate']['low'])
    goal=dict(GOAL,target=100,cap=3000,starting_cash=3000,preproof_cap=3000,deadline_days=10)
    negative=invoke(path,[bad],goal)
    assert negative['proposals'][0]['verdict']=='MISSING_INPUTS'
    assert negative['gb2_integration']['authenticated_qualified_count']==0
    assert negative['gb2_integration']['selected_plan'] is None and not negative['execution_authorized']
    # Only a counterfactual combination of recorded numeric reference values,
    # not source equivalence. All unknown additional costs set to explicit
    # zero strictly for an optimistic controlled lower-bound illustration.
    price=D(str(terms['ad_slot_price']['low']))
    shared=D(str(terms['all_inclusive_per_home']['low']))*int(terms['homes_in_mailing']['low'])
    assert price==397 and shared==3000
    p=BatchCashTest().terms(minimum_paid_units=8,maximum_paid_units=8,delivery_capacity_units=8,
                           shared_fulfillment_cost=int(shared),booking_cutoff_day=3)
    p.update(price=int(price),setup_cost=0,cost_per_sale=0,fee_rate=0,reply_rate=1,close_rate=1,
             contacts_per_day=4,capacity_per_day=4,market_sales=8,acquisition_cost_per_contact=0,
             acquisition_cost_scope='PER_DISTINCT_ELIGIBLE_CONTACT_AT_ATTEMPT_DISJOINT_FROM_SETUP_AND_UNIT_COST')
    # Pull the canonical scope constant rather than relying on spelling.
    from planning import CONTACT_COST_SCOPE, PARTIAL_REFUND_SCOPE, PAYOUT_SCOPE
    p['acquisition_cost_scope']=CONTACT_COST_SCOPE
    p['batch_contract'].update(partial_refund_contract={'scope':PARTIAL_REFUND_SCOPE,'cancelled_paid_units_at_cutoff':0,'partial_refund_days':1,'refund_fee_per_unit':0},
                               payout_contract={'scope':PAYOUT_SCOPE,'post_acceptance_payout_days':1})
    p['pilot_design_contract']={'scope':'FIXED_REFUNDABLE_JOINT_BATCH_COHORT_NO_PROOF_RELEASE','sample_size':8,
        'contact_schedule':[{'day':0,'contacts':4},{'day':1,'contacts':4}],
        'observation_cutoff_day':7,'review_day':8,'max_committed_expense':3000,
        'minimum_paid_delivered_cleared':8,'late_deposit_clearance_days':1,'late_payout_days':1,'late_refund_days':1}
    assumed=invoke(fixture()[0],[p],goal)['proposals'][0]
    design=assumed['conditional_batch_pilot_audit']
    assert design['fits'] and design['objective_path_fits']
    success=design['scenarios']['threshold'];reject=design['scenarios']['delivery_rejection_after_commitment']
    assert D(success['net_cash'])==price*8-shared==176
    assert D(reject['net_cash'])==-shared==-3000 and D(reject['refunds_paid'])==price*8==3176
    assert D(reject['collected_cash'])==0 and reject['fulfilled_units']==0
    assert not assumed['execution_authorized'] and not assumed['commercially_supported']
    assert all(D(e['raw_cleared_deposits'])==D(e['refunds_paid'])+D(e['outstanding_refundable_cash']) for e in reject['events'])
    return {'authority':'ACTUAL_RECORDED_UNQUALIFIED_NEGATIVE_AND_CONTROLLED_COUNTERFACTUAL_NOT_MARKET_OUTCOME',
            'ledger_sha256':hashlib.sha256(payload).hexdigest(),'candidate':actual['candidate'],'actual_verdict':actual['verdict'],
            'actual_reason':actual['reason'],'recorded_source_inputs_not_local_verified':source,
            'actual_unknown_terms':[r for r in ('overhead_general','acquisition_cost','payment_fee_rate','capital_cost_rate','capital_factor','regulatory_obligation') if terms[r]['low'] is None],
            'actual_plan_negative':{'verdict':negative['proposals'][0]['verdict'],'qualified_count':0,'selected_plan':None,'execution_authorized':False},
            'controlled_assumptions':'Eight hypothetical paid units, uniform reference price and shared cost; source scope not established. Zero extra unit/setup/fee/acquisition/refund charges strictly as unsupported optimistic diagnostic assumptions, not actual terms. All costs paid at commitment, no supplier recovery, full refund lag from rejection. No live observations.',
            'controlled_goal':goal,'controlled_proposal':p,
            'successful_threshold':success,'post_commitment_full_rejection':reject,'independent_arithmetic_oracle':{'gross':'3176','shared_cost':'3000','success_net':'176','rejection_net':'-3000','rejected_refunds':'3176'},
            'commercially_verified':False,'execution_authorized':False}

if __name__=='__main__':
    result=replay(Path(sys.argv[1]));Path(sys.argv[2]).write_text(json.dumps(result,sort_keys=True,indent=2)+'\n')
