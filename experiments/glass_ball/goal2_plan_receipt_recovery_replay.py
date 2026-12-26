"""Actual immutable unqualified ledgers, controlled exact-byte recovery only."""
import hashlib,json,sys
from pathlib import Path
import plan_integration as p
from goal2_receipt_role_replay import main as previous
from test_plan_receipt_recovery import funded_recovered_case,recovered_case

def main(paid,native):
    root=Path(__file__).parent
    original=root/'goal2_receipt_role_replay_receipt.json'
    prior=root/'goal2_joined_terminal_cohort_replay_receipt.json'
    data=original.read_bytes()
    assert hashlib.sha256(data).hexdigest()=='8d6ed50b612675ff8f553e6de9549d5e04d17316f4e120938975d64afa399da7'
    real=previous(paid,native,prior)
    assert real==json.loads(data)
    matched=[]
    for translation in (False,True):
        t,r,route,doc=recovered_case(translation)
        x=p.bind_plan_review_receipt_bytes(t,r,route,[doc])
        assert x['status']=='ALL_REQUESTED_BYTES_MATCH_ONLY' and not x['receipt_authenticated'] and not x['execution_authorized']
        matched.append(dict(route='translation' if translation else 'fit',result=x))
    allocations=[]
    for bad in (False,True):
        t,r,route,doc=funded_recovered_case(data,bad)
        x=p.bind_plan_review_receipt_bytes(t,r,route,[doc])
        addressed=next(row for row in x['receipts'] if row['id']==doc['id'])
        assert x['status']=='HOLD_MISSING_OR_INVALID_RECEIPT_BYTES'
        assert addressed['status']==('ALLOCATION_SPAN_UNRESOLVED' if bad else 'EXACT_BYTES_AND_DECLARED_SPANS_MATCH_ONLY')
        assert not x['semantic_scope_verified'] and not x['execution_authorized']
        allocations.append(dict(control='outside-document' if bad else 'exact-four-spans',result=x))
    return dict(classification='Actual unqualified paid/native dossiers; previous captured dossier replay artifact reused as exact bytes in deliberately false controlled cash allocations. Not a transaction receipt or authenticated reviewer evidence.',
        prior_replay_sha256=hashlib.sha256(data).hexdigest(),actual_paid_candidates=len(real['actual_ledger_controls']['paid']['probes']),
        actual_native_candidates=len(real['actual_ledger_controls']['native']['probes']),actual_qualified_count=0,selected_plan=None,
        controlled_complete_byte_matches=matched,controlled_allocation_matches=allocations,execution_authorized=False)
if __name__=='__main__': print(json.dumps(main(*sys.argv[1:]),sort_keys=True,indent=2))
