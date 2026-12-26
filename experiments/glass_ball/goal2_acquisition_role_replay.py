"""Retain actual negative controls; replay declared transaction-role joins."""
import hashlib,json,sys
from pathlib import Path
from goal2_acquisition_stage_replay import main as previous
from test_acquisition_cohort_bytes import fixture, ACTUAL_AGGREGATE, recover as recover_raw
from test_acquisition_role_clock import controlled,checked,diagnostic_only,role

def main(paid,native,current):
    prior=Path(__file__).with_name('goal2_acquisition_stage_replay_receipt.json')
    old=json.loads(prior.read_bytes());now=previous(paid,native,current)
    assert old==now
    cases=[]
    for fit in (False,True):
        f=fixture(fit,collection_days=5);r=recover_raw(f,ACTUAL_AGGREGATE)
        assert r['status']=='HOLD_NO_MATCHED_TYPED_COHORT'
        cases.append(dict(fit=fit,case='actual_aggregate_only',result=r))
        for name in ('exact_roles','wrong_cash_role','mismatched_original_amount','actual_aggregate_as_role_lines','missing_booking'):
            doc,raw=controlled(f);kw={}
            if name=='wrong_cash_role':doc['transaction_events'][-1].update(role='RESTRICTED_DEPOSIT',cash_class='RESTRICTED_CUSTOMER_FUNDS')
            if name=='mismatched_original_amount':kw['mutate']=lambda rows:rows[-1].update(amount='999')
            if name=='actual_aggregate_as_role_lines':kw['wrong_raw']=ACTUAL_AGGREGATE
            if name=='missing_booking':doc['transaction_events'].pop(0)
            r=checked(f,doc,raw,**kw)
            assert r['status']=={'exact_roles':'DECLARED_ROLE_CLOCK_COMPARISON_ONLY',
                'wrong_cash_role':'HOLD_TRANSACTION_ROLE_OR_STAGE_UNRESOLVED',
                'mismatched_original_amount':'HOLD_TRANSACTION_RECEIPTS_UNRESOLVED',
                'actual_aggregate_as_role_lines':'HOLD_TRANSACTION_RECEIPTS_UNRESOLVED',
                'missing_booking':'HOLD_TRANSACTION_ROLE_OR_STAGE_UNRESOLVED'}[name]
            assert not r['execution_authorized'] and not r['timing_verified']
            if name=='actual_aggregate_as_role_lines':assert not r['lineage']['matched_count']
            cases.append(dict(fit=fit,case=name,result=r))
    f=fixture(collection_days=5);doc,raw=controlled(f)
    sc=doc['cohort_scope'];sc['model_mode']='payer_route_one_off'
    sc['stage_timing_terms'].update({'payer_route_contract.route':'COORDINATOR_ADVANCES_REIMBURSED','payer_route_contract.reimbursement_lag_days':2,'payer_route_contract.vendor_amount_per_sale':'8.25'})
    doc['transaction_events'][-1].update(role='FEE_CLEARANCE',cash_class='OWN_EARNED_FEE')
    doc['transaction_events'] += [role('advance-0','VENDOR_ADVANCE','2026-12-03',amount='8.25',cash_class='OPERATOR_PRINCIPAL_DISBURSEMENT'),role('principal-0','PRINCIPAL_REIMBURSEMENT','2026-12-05',amount='8.00',cash_class='PRINCIPAL_RECOVERY')]
    r=diagnostic_only(doc,raw);assert 'PRINCIPAL_AMOUNT_DISCREPANCY' in r['role_discrepancies']
    cases.append(dict(case='controlled_payer_principal_amount_shortfall',result=r))
    return dict(protocol='gb1_acquisition_role_replay_v1',classification='Actual retained unqualified research ledgers and campaign aggregate; all individual roles, events, amounts and receipt joins are controlled examples, not actual business receipts or authority.',
        prior_receipt_sha256=hashlib.sha256(prior.read_bytes()).hexdigest(),actual_paid_dossier_count=old['actual_paid_dossier_count'],actual_native_dossier_count=old['actual_native_dossier_count'],actual_aggregate_sha256=old['actual_aggregate_sha256'],current_native_controls=old['current_native_controls'],prior_payer_negative_controls=old['prior_payer_negative_controls'],actual_qualified_count=0,selected_plan=None,execution_authorized=False,cases=cases)
if __name__=='__main__':print(json.dumps(main(*sys.argv[1:]),sort_keys=True,indent=2))
