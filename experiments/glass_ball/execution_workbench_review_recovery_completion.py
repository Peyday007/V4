"""Join an exact recovery checkpoint to the existing original-wave archive.

The ordinary V3 archive is unchanged; the separate returned receipt must be
retained alongside it. No evidence admission, source read, provider invocation
or commercial action. All old ordinary review gates remain authoritative.
"""
from copy import deepcopy

from execution_intelligence import NOT_AUTHORIZED, _fingerprint
from execution_workbench import _fields
from execution_workbench_archive import (
    MAX_RECOVERED_ROUNDS, MAX_RETAINED_WAVES, complete_window_review_and_archive, recover_rounds_and_window_receipts,
)
from execution_workbench_round import _validate_collected_round
from execution_workbench_review_recovery_checkpoint import _assemble, _digest, _verify_checkpoint

_PROTOCOL="goal5_untrusted_window_recovery_completion_receipt_v1"
_GROUP_PROTOCOL="goal5_untrusted_window_recovery_completion_receipt_v2"


def _receipt(checkpoint,round_,window_receipt):
    p=checkpoint["recovery"]["canonical_progress"]
    if (window_receipt["round_fingerprint"]!=round_["round_fingerprint"]
            or window_receipt["progress"]!=p):
        raise ValueError("archived window review does not reproduce exact checkpoint progress")
    if p["metrics"]["duplicate_results"]:
        raw,_=_assemble(checkpoint["batches"])
        if window_receipt.get("submitted_results")!=raw["results"]:
            raise ValueError("archived duplicate submission history differs from exact checkpoint")
    grouped=window_receipt["protocol"]=="goal5_untrusted_window_round_completion_v2"
    body=dict(protocol=_GROUP_PROTOCOL if grouped else _PROTOCOL,checkpoint_fingerprint=checkpoint["checkpoint_fingerprint"],
        round_fingerprint=round_["round_fingerprint"],
        window_receipt_fingerprint=window_receipt["receipt_fingerprint"],
        checkpoint=deepcopy(checkpoint),
        independent_review_authenticated=False,source_context_authenticated=False,
        best_proven=False,execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Retain this auxiliary receipt and its exact fingerprint alongside the ordinary V3 "
                   "archive, including through subsequent ordinary appends. The V3 archive alone "
                   "retains semantic progress, not the failed invocation batch journal. No actual "
                   "source, failed-invocation, reviewer or action authentication.")
    if grouped:body["wave_fingerprints"]=deepcopy(window_receipt["wave_fingerprints"])
    else:body["wave_fingerprint"]=window_receipt["wave_fingerprint"]
    return dict(body,receipt_fingerprint=_fingerprint(body))


def complete_window_recovery_checkpoint_and_archive(archive,round_,checkpoint,selections,*,
        expected_archive_fingerprint,expected_round_fingerprint,expected_checkpoint_fingerprint,
        recheck_by=None,separate_deadlines=False):
    """Use explicit selections and retained exact progress, not reassembled notes.

    No new affirmative observation is inferred from a failed/held invocation.
    Original completion still vetoes every unresolved supportive or omitted
    known-contrary association. Archive publication is caller-controlled.
    """
    _validate_collected_round(round_)
    if round_["round_fingerprint"]!=expected_round_fingerprint:
        raise ValueError("exact original round fingerprint required")
    prior=_verify_checkpoint(round_["active_request"],round_["directives"],round_["collection"],
                             checkpoint,expected_checkpoint_fingerprint)
    raw,_=_assemble(prior["batches"])
    options=prior["options"]
    p=prior["recovery"]["canonical_progress"]
    done=complete_window_review_and_archive(archive,round_,raw["results"],selections,
        expected_fingerprint=expected_archive_fingerprint,expected_round_fingerprint=expected_round_fingerprint,
        expected_progress_fingerprint=p["progress_fingerprint"],max_chars=options["max_chars"],
        overlap_chars=options["overlap_chars"],max_next_windows=options["max_next_windows"],
        next_policy=options.get("next_policy","ORDERED"),context_resolutions=raw["context_resolutions"],
        recheck_by=recheck_by,separate_deadlines=separate_deadlines)
    return dict(done,window_recovery_receipt=_receipt(prior,round_,
        done["completion"]["window_review_receipt"]))


def _validate_receipt(receipt,expected_receipt_fingerprint):
    grouped=isinstance(receipt,dict) and receipt.get("protocol")==_GROUP_PROTOCOL
    _fields(receipt,("protocol","checkpoint_fingerprint","round_fingerprint","window_receipt_fingerprint",
        "checkpoint","independent_review_authenticated","source_context_authenticated",
        "best_proven","execution_authorized","authority","limitation","receipt_fingerprint")+
        (("wave_fingerprints",) if grouped else ("wave_fingerprint",)))
    if (receipt["protocol"] not in (_PROTOCOL,_GROUP_PROTOCOL) or not _digest(expected_receipt_fingerprint)
            or receipt["receipt_fingerprint"]!=expected_receipt_fingerprint
            or _fingerprint({k:v for k,v in receipt.items() if k!="receipt_fingerprint"})
               !=expected_receipt_fingerprint
            or any(not _digest(receipt[k]) for k in ("round_fingerprint","window_receipt_fingerprint",
                                                   "checkpoint_fingerprint"))):
        raise ValueError("exact retained recovery completion receipt digest required")
    if grouped:
        w=receipt["wave_fingerprints"]
        if not isinstance(w,list) or not 1<=len(w)<=MAX_RETAINED_WAVES or any(not _digest(k) for k in w) or len(set(w))!=len(w):
            raise ValueError("bounded ordered exact recovery completion wave digests required")
    elif not _digest(receipt["wave_fingerprint"]):
        raise ValueError("exact retained recovery completion wave digest required")


def _recover_against_original(receipt,original,window_receipt):
    _validate_collected_round(original)
    prior=_verify_checkpoint(original["active_request"],original["directives"],original["collection"],
                             receipt["checkpoint"],receipt["checkpoint_fingerprint"])
    expected=_receipt(prior,original,window_receipt)
    if expected!=receipt:
        raise ValueError("recovery completion receipt differs from exact archived window/original checkpoint")
    return expected


def recover_window_recovery_receipt(archive,receipt,*,expected_archive_fingerprint,
                                    expected_receipt_fingerprint):
    """Verify the auxiliary receipt against the current exact archived original.

    The archive may have additional later waves. The original selected window
    receipt and its completed original wave are replayed by existing V3 tools;
    all checkpoint batches are also replayed against that exact original round.
    """
    _validate_receipt(receipt,expected_receipt_fingerprint)
    originals,windows=recover_rounds_and_window_receipts(archive,[receipt["round_fingerprint"]],
        [receipt["window_receipt_fingerprint"]],expected_fingerprint=expected_archive_fingerprint)
    return _recover_against_original(receipt,originals[0],windows[0])


def recover_window_recovery_receipts(archive,receipts,*,expected_archive_fingerprint,
                                     expected_receipt_fingerprints):
    """Recover a bounded, explicitly ordered batch without N archive decodes.

    Every sidecar needs its independently retained exact fingerprint. Each
    distinct original round and window receipt is selected jointly using existing
    V3 replay gates. Distinct failure histories for the same ordinary window
    receipt remain separate and each checkpoint is independently replayed.
    No partial output is returned on any mismatch.
    """
    if (not isinstance(receipts,list) or not 1<=len(receipts)<=MAX_RECOVERED_ROUNDS
            or not isinstance(expected_receipt_fingerprints,list)
            or len(expected_receipt_fingerprints)!=len(receipts)
            or any(not _digest(k) for k in expected_receipt_fingerprints)
            or len(set(expected_receipt_fingerprints))!=len(receipts)):
        raise ValueError("bounded distinct explicitly pinned recovery completion receipts required")
    for receipt,digest in zip(receipts,expected_receipt_fingerprints):
        _validate_receipt(receipt,digest)
    round_ids=list(dict.fromkeys(r["round_fingerprint"] for r in receipts))
    window_ids=list(dict.fromkeys(r["window_receipt_fingerprint"] for r in receipts))
    originals,windows=recover_rounds_and_window_receipts(archive,round_ids,window_ids,
                                      expected_fingerprint=expected_archive_fingerprint)
    by_round={r["round_fingerprint"]:r for r in originals}
    by_window={r["receipt_fingerprint"]:r for r in windows}
    recovered=[_recover_against_original(r,by_round[r["round_fingerprint"]],
                                       by_window[r["window_receipt_fingerprint"]]) for r in receipts]
    return dict(protocol="goal5_untrusted_window_recovery_receipt_batch_v1",
        archive_fingerprint=expected_archive_fingerprint,
        receipt_fingerprints=list(expected_receipt_fingerprints),receipts=recovered,
        metrics=dict(distinct_original_rounds=len(round_ids),distinct_window_receipts=len(window_ids),
                     distinct_checkpoint_replays=len(recovered),archive_selector_calls=1),
        independent_review_authenticated=False,source_context_authenticated=False,
        best_proven=False,execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Exact offline sidecar and ordinary selected archive replay only. No independent "
                   "source, invocation, review or execution authentication; retain each sidecar/digest.")
