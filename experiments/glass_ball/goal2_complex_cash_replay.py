"""Paired actual freight failure and controlled complex translation checks."""
import copy
import hashlib
import json
import sys
from pathlib import Path
from decimal import Decimal
import qualification
import plan_integration as p
from test_cash_allocation_review import funded_fit
from test_complex_cash_allocation_review import standing_translation
from test_plan_integration import invoke
from test_plan_review_response import synthetic_pass_shape


def replay(path,goal1_path):
    raw=path.read_bytes()
    sha=hashlib.sha256(raw).hexdigest()
    assert sha=='d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295'
    state=json.loads(raw);ds=state['investigations']['dossiers']['freight_brokerage']
    d=ds[-1];findings={f['id']:f for dossier in ds for f in dossier['findings']}
    manifest=p.source_term_manifest(d['model'],d['result'],list(findings.values()))
    terms=manifest['terms']
    assert d['verdict']=='OPEN' and not qualification.review_packets(state)
    for key in ('carrier_cost_per_load','financing_cost_per_load','shipper_acquisition_cost_per_load',
                'working_capital_amount_per_load','working_capital_cost_per_load','cash_conversion_days','carrier_payment_days'):
        assert terms[key]['computed_range'] is None and terms[key]['source_state']=='UNRESOLVED_OR_UNCOMPUTED'
    assert terms['financing_cost_per_load']['dropped_reason']=='no cited finding states 38.24'
    assert terms['working_capital_cost_per_load']['dropped_reason']=='no cited finding states 0'
    assert terms['payroll_overhead_per_load']['computed_range']==[152.0,152.0]
    assert terms['revenue_per_load']['computed_range']==[1912.0,1912.0]
    # Reuse independent workstream's corrected replay of the same historical
    # ledger rather than treating its source-allocated payroll as verified.
    g1_raw=goal1_path.read_bytes();g1_sha=hashlib.sha256(g1_raw).hexdigest()
    assert g1_sha=='7557f454a0f4aa006abb5e7987bef7662ba8441a8f1b4141b8420eeb58bbb9f4'
    g1=json.loads(g1_raw);assert g1['ledger_sha256']==sha
    corrected=g1['cases']['freight_brokerage']['replay'][-1]
    assert corrected['finished_at']==d['finished_at']
    assert corrected['result']['known']=={'revenue_per_load':[1912,1912]}
    assert {'payroll_overhead_per_load','financing_cost_per_load','working_capital_cost_per_load'}<=set(corrected['result']['unknown'])
    assert corrected['result']['authority']=='HOLD_SCOPE_OR_UNIT_NOT_A_COMMERCIAL_CONCLUSION'
    # The recorded illustrative frame itself conflicts with reported EBITDA.
    assert Decimal(1912)-Decimal(1723)-Decimal(150)-Decimal(55)-Decimal(4)==-20
    _,proposal,goal,_=funded_fit();proposal['gb2_binding']['candidate']='freight_brokerage'
    a=invoke(path,[proposal],goal)
    b=a['proposals'][0]['gb2_binding'];i=a['gb2_integration']
    assert b['status']=='PACKET_NOT_CURRENT' and not a['execution_authorized']
    assert i['authenticated_qualified_count']==0 and i['selected_plan'] is None
    req=standing_translation();good=synthetic_pass_shape(req)
    contract=req['review_response_schema']['cash_allocation_contract']['complex_local']
    outcome={}
    def controlled(name,response,expected):
        out=p.validate_plan_review_response(req,response)
        assert out['valid_response']==expected and not out['translation_verified'] and not out['execution_authorized']
        outcome[name]={'valid_shape':out['valid_response'],'reason':out.get('reason'),
                       'translation_verified':False,'execution_authorized':False}
    controlled('distinct_local_obligations',good,True)
    bad=copy.deepcopy(good);bad['checks']['translation:costs']['cash_allocations']=[]
    controlled('aggregate_without_event_allocations',bad,False)
    bad=copy.deepcopy(good);bad['checks']['source:price']['mapped_local_terms']=['cost_per_sale']
    controlled('revenue_as_cost',bad,False)
    bad=copy.deepcopy(good);bad['checks']['source:fulfillment']['mapped_local_terms']=['price']
    controlled('cost_as_revenue',bad,False)
    bad=copy.deepcopy(good);rows=bad['checks']['translation:costs']['cash_allocations']
    fee=next(x for x in rows if x['event_id']=='fee_rate')
    fee['amount']='0.02'
    controlled('rate_as_monetary_fee',bad,False)
    bad=copy.deepcopy(good);rows=bad['checks']['translation:costs']['cash_allocations']
    one=next(x for x in rows if x['event_id']=='standing:bridge-charge-1')
    two=next(x for x in rows if x['event_id']=='standing:bridge-charge-2')
    two.update(receipt=one['receipt'],line_locator=one['line_locator'])
    controlled('same_standing_line_two_due_days',bad,False)
    bad=copy.deepcopy(good);rows=bad['checks']['translation:costs']['cash_allocations']
    fee=next(x for x in rows if x['event_id']=='fee_rate')
    fee['event_scope']['basis']='funding_principal'
    controlled('processor_expense_as_borrowing_principal',bad,False)
    return {'authority':'ACTUAL GB2 FAILED DOSSIER + CONTROLLED LOCAL CONTRACT CLAIMS, NO ACTUAL TRANSACTION OR QUALIFIED PACKET',
        'actual':{'ledger_sha256':sha,'candidate':'freight_brokerage','verdict':d['verdict'],'reason':d['reason'],
                  'frame':d['frame'],'illustrative_frame_net_if_all_listed_costs_added':-20,
                  'goal1_corrected_same_ledger':{'source_commit':'997222295c4a397d841685c6a991e8c2c75cb0f5','artifact_sha256':g1_sha,'replay':corrected},
                  'original_retained_manifest_terms':{k:{f:t[f] for f in ('declared_input','computed_range','source_state','expression_roles','finding_ids','dropped_reason')} for k,t in terms.items()},
                  'actual_qualified_count':0,'selected_plan':None,'binding_status':b['status'],'execution_authorized':False},
        'controlled':{'classification':'No real financing principal, supplier, payment or receipt; exact conditional amounts only',
                      'contract':contract,'outcomes':outcome},'commercially_verified':False,'execution_authorized':False}

if __name__=='__main__':
    print(json.dumps(replay(Path(sys.argv[1]),Path(sys.argv[2])),sort_keys=True,indent=2))
