"""Replay retained real unqualified ledgers, actual aggregate and controlled joins."""
import copy,hashlib,json,sys
from pathlib import Path
from goal2_acquisition_cohort_replay import main as previous
from test_acquisition_cohort_bytes import ACTUAL_AGGREGATE,fixture,export,audit
from test_acquisition_event_lineage import linked,bind,recover,ref,encode

def main(paid,native,current_native):
    prior=Path(__file__).with_name('goal2_acquisition_cohort_replay_receipt.json')
    old=json.loads(prior.read_bytes());now=previous(paid,native,current_native)
    for key in ('actual_aggregate','current_native_controls','prior_payer_negative_controls','actual_qualified_count','selected_plan','execution_authorized'):
        assert old[key]==now[key],key
    f=fixture();doc,rows=linked(f);src,raw=bind(doc,rows)
    linked_result=recover(f,doc,src,raw)
    assert linked_result['occurrence_lineage']['status']=='ALL_DECLARED_OCCURRENCE_LINES_MATCH_ONLY'
    assert linked_result['remaining_horizon']['minimum_contact_shortfall']==4
    actual_attempt=copy.deepcopy(doc);actual_ref,actual_raw=bind(actual_attempt,rows,ACTUAL_AGGREGATE)
    negative=recover(f,actual_attempt,actual_ref,actual_raw)
    assert negative['occurrence_lineage']['matched_count']==0 and negative['occurrence_lineage']['status']=='HOLD_OCCURRENCE_RECEIPTS_UNRESOLVED'
    enough=copy.deepcopy(doc);enough['remaining_reachable_ids']=[f'future-{i}' for i in range(8)]
    enough_result=recover(f,enough,src,raw)
    assert enough_result['remaining_horizon']['status']=='HOLD_DATED_REACHABILITY_UNPROVEN'
    rows_out=[dict(case='separately_recovered_controlled_typed_records',result=linked_result),
              dict(case='actual_aggregate_falsely_presented_as_original_occurrence_lines',result=negative),
              dict(case='missing_original_record_bytes',result=recover(f,doc,src,None)),
              dict(case='uncited_original_record_bytes',result=recover(f,doc,src,raw,cite=False)),
              dict(case='dated_availability_unproven_even_with_eight_ids',result=enough_result),
              dict(case='legacy_count_only',result=audit(f,export(f[4],f[5])))]
    for item in rows_out:
        assert item['result']['execution_authorized'] is False
        assert item['result']['occurrence_lineage']['independent_lineage_verified'] is False
    return dict(protocol='gb1_acquisition_occurrence_lineage_replay_v1',
        classification='Actual unchanged unqualified ledgers and original campaign aggregate; all unique observations, receipt maps and authenticated review identities are deliberately controlled fixtures; no new observation or actual finance event.',
        prior_receipt_sha256=hashlib.sha256(prior.read_bytes()).hexdigest(),actual_ledger_cohorts_unchanged=True,
        actual_aggregate_sha256=hashlib.sha256(ACTUAL_AGGREGATE).hexdigest(),
        actual_paid_dossier_count=now['actual_paid_dossier_count'],actual_native_dossier_count=now['actual_native_dossier_count'],
        current_native_controls=now['current_native_controls'],prior_payer_negative_controls=now['prior_payer_negative_controls'],
        actual_qualified_count=0,selected_plan=None,execution_authorized=False,controlled_or_actual_negative=rows_out)
if __name__=='__main__':print(json.dumps(main(*sys.argv[1:]),sort_keys=True,indent=2))
