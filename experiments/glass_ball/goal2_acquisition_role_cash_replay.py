"""Exact prior actual negative controls and controlled full-leg cash diagnostics."""
import copy, hashlib, json, sys
from pathlib import Path
from goal2_acquisition_role_replay import main as previous
from test_acquisition_cohort_bytes import fixture, ACTUAL_AGGREGATE
from test_acquisition_role_clock import controlled, checked, diagnostic_only, role
from test_acquisition_role_cash import batch, cash

def strip_new(value):
    if isinstance(value,dict):return {k:strip_new(v) for k,v in value.items() if k!='cash_reconciliation'}
    if isinstance(value,list):return [strip_new(v) for v in value]
    return value

def main(paid,native,current):
    prior=Path(__file__).with_name('goal2_acquisition_role_replay_receipt.json')
    old=json.loads(prior.read_bytes())
    latest=previous(paid,native,current)
    assert strip_new(latest)==old,'prior role-clock/real negatives changed'
    cases=[]
    def retain(label,r,status,fit=None):
        r=cash(r);assert r['status']==status,(label,r)
        assert not r['actual_cash_verified'] and not r['execution_authorized']
        cases.append(dict(case=label,fit=fit,result=r))
    for fit in (False,True):
        f=fixture(fit,collection_days=5)
        doc,raw=controlled(f)
        # Prior v15 shape had matching role receipts/clock but 100 vs the
        # modeled gross 900; current gross check explicitly holds.
        retain('on_time_undercollection',checked(f,doc,raw),'HOLD_DECLARED_CASH_DISCREPANCY',fit)
        doc['transaction_events'][-1]['amount']='900'
        retain('full_gross_sale',checked(f,doc,raw),'DECLARED_GROSS_ROLE_COMPARISON_ONLY',fit)
        retain('actual_aggregate_as_role_receipt',checked(f,doc,raw,wrong_raw=ACTUAL_AGGREGATE),'HOLD_ROLE_RECEIPTS_OR_SCOPE_UNRESOLVED',fit)
        doc['transaction_events'][-1]['amount']='400'
        doc['transaction_events'].append(role('second-cleared','SALE_CLEARANCE','2026-12-07',amount='500',cash_class='UNRESTRICTED_SALE_CASH'))
        retain('partial_receipts_unsupported_not_counted',checked(f,doc,raw),'HOLD_ROLE_RECEIPTS_OR_SCOPE_UNRESOLVED',fit)
    f=fixture(collection_days=5);doc,raw=batch(f)
    retain('same_deposit_release',diagnostic_only(doc,raw),'DECLARED_GROSS_ROLE_COMPARISON_ONLY')
    doc['transaction_events'][-1]['amount']='400'
    retain('partial_deposit_vs_payout',diagnostic_only(doc,raw),'HOLD_DECLARED_CASH_DISCREPANCY')
    doc,raw=batch(f);doc['transaction_events'].pop()
    retain('no_original_deposit',diagnostic_only(doc,raw),'HOLD_CASH_ROLE_INCOMPLETE')
    doc,raw=batch(f);doc['transaction_events'].append(role('cancel-0','FULL_BATCH_CANCELLATION','2026-12-07'))
    retain('payout_and_cancel_same_unit',diagnostic_only(doc,raw),'HOLD_DECLARED_CASH_DISCREPANCY')
    doc,raw=controlled(f);sc=doc['cohort_scope'];sc['model_mode']='payer_route_one_off'
    sc['stage_timing_terms'].update({'payer_route_contract.route':'COORDINATOR_ADVANCES_REIMBURSED','payer_route_contract.reimbursement_lag_days':2,'payer_route_contract.vendor_amount_per_sale':'8.25'})
    doc['transaction_events'][-1].update(role='FEE_CLEARANCE',cash_class='OWN_EARNED_FEE',amount='900')
    doc['transaction_events'] += [role('advance-0','VENDOR_ADVANCE','2026-12-03',amount='8.25',cash_class='OPERATOR_PRINCIPAL_DISBURSEMENT'),
        role('principal-0','PRINCIPAL_REIMBURSEMENT','2026-12-05',amount='8.25',cash_class='PRINCIPAL_RECOVERY')]
    retain('fee_disjoint_principal_recovery',diagnostic_only(doc,raw),'DECLARED_GROSS_ROLE_COMPARISON_ONLY')
    doc['transaction_events'][-3]['amount']='908.25'
    retain('principal_padded_fee',diagnostic_only(doc,raw),'HOLD_DECLARED_CASH_DISCREPANCY')
    doc['transaction_events'][-3]['amount']='900';doc['transaction_events'][-1]['amount']='8'
    retain('principal_shortfall',diagnostic_only(doc,raw),'HOLD_DECLARED_CASH_DISCREPANCY')
    return dict(protocol='gb1_acquisition_role_cash_replay_v1',
                classification='Actual historical ledger negative controls and campaign aggregate; all per-unit role events, costs, escrow and receipt joins controlled. No actual paid order, settlement, qualification or independent reviewer.',
                prior_receipt_sha256=hashlib.sha256(prior.read_bytes()).hexdigest(),
                prior_role_clock_and_negative_projection_unchanged=True,
                actual_aggregate_sha256=old['actual_aggregate_sha256'],actual_paid_dossier_count=old['actual_paid_dossier_count'],
                actual_native_dossier_count=old['actual_native_dossier_count'],current_native_controls=old['current_native_controls'],
                prior_payer_negative_controls=old['prior_payer_negative_controls'],actual_qualified_count=0,selected_plan=None,
                cases=cases,execution_authorized=False)

if __name__=='__main__':print(json.dumps(main(*sys.argv[1:]),sort_keys=True,indent=2))
