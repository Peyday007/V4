"""Actual ledger negatives, captured aggregate, controlled companion bytes."""
import hashlib, json, sys
from pathlib import Path
from test_whole_plan_recovery import case, complete_fixture, projection
from test_acquisition_cohort_bytes import fixture, ACTUAL_AGGREGATE
from test_acquisition_role_clock import controlled, bind_roles
from test_acquisition_event_lineage import encode

def main(*ledgers):
    run,m=case(complete_fixture(),ACTUAL_AGGREGATE,all_receipts=True)
    actual=[]
    for path in map(Path,ledgers):
        out=run(m,path);g=out['gb2_integration']
        assert g['receipt_recovery_set']['status']=='HOLD_INVALID_RECEIPT_RECOVERY_SET'
        assert g['authenticated_qualified_count']==0 and g['selected_plan'] is None
        assert all('whole_plan_review_preparation' not in x['gb2_binding'] for x in out['proposals'])
        actual.append(dict(ledger_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
            review_packets=len(g['review_packets']),qualified=0,selected_plan=None,recovery_set=g['receipt_recovery_set']))
    b,q=projection(run(m))
    assert b['matched_count']==b['required_count'] and q['status']=='HOLD_DETERMINISTIC_RECONCILIATION'
    f=fixture(True,collection_days=5);doc,data=controlled(f);r,data=bind_roles(doc,data)
    run_role,rm=case(f,encode(doc),(r,data),all_receipts=True)
    rb,rq=projection(run_role(rm))
    assert rb['matched_count']==rb['required_count']
    cash=rb['acquisition_cohort_arithmetic']['transaction_role_timing']['cash_reconciliation']
    assert cash['status']=='HOLD_DECLARED_CASH_DISCREPANCY'
    rm['routes'][0]['response_fingerprint']='f'*64
    rejected,rejected_q=projection(run_role(rm))
    assert rejected['matched_count']==0 and rejected_q['status']=='HOLD_RECEIPT_RECOVERY_SET'
    return dict(protocol='gb1_whole_plan_recovery_replay_v1',
      classification='Actual historical ledger negatives and observed campaign aggregate; companion receipt bytes, reviewer identities and per-unit role events controlled. No market qualification, plan approval, or external effect.',
      prior_role_cash_receipt_sha256=hashlib.sha256(Path(__file__).with_name('goal2_acquisition_role_cash_replay_receipt.json').read_bytes()).hexdigest(),
      actual_ledger_negatives=actual,actual_aggregate_sha256=hashlib.sha256(ACTUAL_AGGREGATE).hexdigest(),
      aggregate_bytes=dict(required=b['required_count'],matched=b['matched_count'],stage=q),
      controlled_cash=dict(required=rb['required_count'],matched=rb['matched_count'],cash=cash,stage=rq),
      stale_set=dict(matched=rejected['matched_count'],stage=rejected_q),
      selected_plan=None,execution_authorized=False)

if __name__=='__main__':print(json.dumps(main(*sys.argv[1:]),sort_keys=True,indent=2))
