"""Immutable actual payer negatives; controlled role allocation mutations, never receipts."""
import copy
import hashlib
import json
import sys
import io
from contextlib import redirect_stdout
from pathlib import Path
from goal2_payer_fixed_pilot_replay import main as prior_replay
from plan_integration import validate_cash_allocations
from test_payer_receipt_binding import case,held,claims
from test_payer_route import DIRECT,BORNE,ADVANCE

def main(ledger,scope):
    previous=prior_replay(ledger,scope)
    previous_bytes=(json.dumps(previous,indent=2,sort_keys=True)+'\n').encode()
    assert hashlib.sha256(previous_bytes).hexdigest()=='bb313e6c76b2a3931b343668f188ace6a20ac7458536ba0409b68197697d66e2'
    with redirect_stdout(io.StringIO()):
        routes={k:held(*case(k)) for k in (DIRECT,BORNE,ADVANCE)}
        _,q,_=case(DIRECT)
        unknown=held(*case(DIRECT,payer_route_contract=dict(q['payer_route_contract'],vendor_amount_per_sale=None)))
    contract=routes[ADVANCE]
    schema,response=claims(contract)
    valid=validate_cash_allocations(schema,response)
    assert valid['complex_local_claims_complete'] and not valid['receipt_lines_verified']
    failures={}
    for mode in ('amount','role','time','missing','overlap','wrong_offer','wrong_unit'):
        bad=copy.deepcopy(response);rows=bad['checks']['translation:costs']['cash_allocations']
        a=next(r for r in rows if r['event_id']=='vendor_payment')
        b=next(r for r in rows if r['event_id']=='vendor_principal_clearance')
        if mode=='amount':b['amount']='20'
        elif mode=='role':b['event_scope']['economic_effect']='OWN_EARNED_FEE'
        elif mode=='time':b['event_scope']['due_day']=1
        elif mode=='missing':rows.remove(b)
        elif mode=='wrong_offer':b['event_scope']['offer']='other offer'
        elif mode=='wrong_unit':b['event_scope']['candidate_transaction_unit']='other unit'
        else:b['receipt']=a['receipt'];b['line_locator']=a['line_locator']
        try:validate_cash_allocations(schema,bad)
        except ValueError as exc:failures[mode]=str(exc)
        else:raise AssertionError('accepted '+mode)
    schema_u,response_u=claims(unknown)
    try:validate_cash_allocations(schema_u,response_u)
    except ValueError as exc:failures['unknown_vendor']=str(exc)
    else:raise AssertionError('unknown vendor accepted')
    return {'authority':'ACTUAL LEDGER/SOURCE NEGATIVES; SEPARATE CONTROLLED CLAIM SHAPE ONLY; NO AUTHENTICATION, ACTUAL RECEIPT, QUALIFICATION OR PLAN',
            'ledger_sha256':previous['ledger_sha256'],'source_scope_receipt_sha256':previous['source_scope_receipt_sha256'],
            'prior_fixed_pilot_replay_sha256':hashlib.sha256(previous_bytes).hexdigest(),'actual_probes':previous['actual_probes'],
            'controlled_contracts':routes,'unknown_vendor_contract':unknown,'controlled_valid_claim_reconciliation':valid,
            'controlled_invalid_claims':failures,'authenticated_qualified_count':0,'selected_plan':None,'execution_authorized':False}

if __name__=='__main__':print(json.dumps(main(*sys.argv[1:]),indent=2,sort_keys=True))
