"""Preserve actual ledger controls and exercise controlled post-paid timing."""
import hashlib,json,sys
from pathlib import Path
from goal2_acquisition_dated_replay import main as previous
from test_acquisition_cohort_bytes import fixture,export,audit,event,recover,ACTUAL_AGGREGATE

def main(paid,native,current_native):
    prior=Path(__file__).with_name('goal2_acquisition_dated_replay_receipt.json')
    old=json.loads(prior.read_bytes());now=previous(paid,native,current_native)
    for key in ('actual_aggregate_sha256','current_native_controls','prior_payer_negative_controls',
                'actual_qualified_count','selected_plan','execution_authorized','cases'):
        assert old[key]==now[key],key
    cases=[]
    for fit in (False,True):
        f=fixture(fit,collection_days=5)
        negative=recover(f,ACTUAL_AGGREGATE)
        assert negative['status']=='HOLD_NO_MATCHED_TYPED_COHORT' and 'stage_timing' not in negative
        cases.append(dict(fit=fit,case='actual_historical_aggregate_not_stage_evidence',result=negative))
        for label in ('on_time','late_clearance','unrecorded','refunded_unresolved','cleared_before_acceptance'):
            doc=export(f[4],f[5]);row=doc['prospects'][0]
            if label=='late_clearance':row['cleared']=event('clear-0','2026-12-12')
            if label in ('unrecorded','refunded_unresolved'):row.update(accepted=None,cleared=None)
            if label=='refunded_unresolved':row['refund']=event('refund-0','2026-12-09')
            if label=='cleared_before_acceptance':row['cleared']=event('clear-0','2026-12-04')
            x=audit(f,doc);s=x['stage_timing']
            assert x['status']=='POINT_ARITHMETIC_NOT_CONTRADICTED_ONLY'
            assert not s['timing_verified'] and not x['execution_authorized']
            assert s['status']=={'on_time':'HOLD_STAGE_CLOCK_MAPPING_UNPROVEN','late_clearance':'HOLD_DECLARED_STAGE_TIMING_DISCREPANCY',
                'unrecorded':'HOLD_UNRESOLVED_STAGE_TAILS','refunded_unresolved':'HOLD_DECLARED_REFUND_RECONCILIATION',
                'cleared_before_acceptance':'HOLD_STAGE_CLOCK_MAPPING_UNPROVEN'}[label]
            cases.append(dict(fit=fit,case='controlled_'+label,result=s))
        contract=dict(scope='CASH_BACKED_SUPPLIER_COMMITMENT_THEN_ACCEPTED_SERVICE_THEN_CLEARANCE_NO_PREPAY_OR_POST_DELIVERY_CLAIMS_IN_SCENARIO',
                      acceptance_lag_days=3,post_acceptance_clearance_days=2,late_clearance_sensitivity_days=1)
        f=fixture(fit,collection_days=5,delivery_contract=contract)
        doc=export(f[4],f[5]);doc['prospects'][0]['cleared']=event('clear-0','2026-12-08')
        s=audit(f,doc)['stage_timing']
        assert s['accepted_to_cleared']['late_observed']==1 and s['paid_to_cleared']['bound_days'] is None
        assert not s['timing_verified'] and not s['execution_authorized']
        cases.append(dict(fit=fit,case='controlled_late_nonprepaid_acceptance_to_clearance',result=s))
        doc['prospects'][0]['cleared']=event('clear-0','2026-12-04')
        s=audit(f,doc)['stage_timing']
        assert s['accepted_to_cleared']['before_anchor']==1 and s['status']=='HOLD_DECLARED_STAGE_TIMING_DISCREPANCY'
        cases.append(dict(fit=fit,case='controlled_invalid_nonprepaid_stage_order',result=s))
    return dict(protocol='gb1_acquisition_stage_timing_replay_v1',
        classification='Actual unchanged unqualified ledger cohorts and original aggregate. Every per-order date/response/identity is a controlled fixture; no actual paid order, cleared funds, cancellation or authorization inferred.',
        prior_receipt_sha256=hashlib.sha256(prior.read_bytes()).hexdigest(),
        actual_aggregate_sha256=now['actual_aggregate_sha256'],actual_paid_dossier_count=now['actual_paid_dossier_count'],
        actual_native_dossier_count=now['actual_native_dossier_count'],current_native_controls=now['current_native_controls'],
        prior_payer_negative_controls=now['prior_payer_negative_controls'],actual_qualified_count=0,
        selected_plan=None,execution_authorized=False,cases=cases)
if __name__=='__main__':print(json.dumps(main(*sys.argv[1:]),sort_keys=True,indent=2))
