"""Join an exact recovery checkpoint to the existing original-wave archive.

The ordinary V3 archive is unchanged; the separate returned receipt must be
retained alongside it. No evidence admission, source read, provider invocation
or commercial action. All old ordinary review gates remain authoritative.
"""
from copy import deepcopy

from execution_intelligence import NOT_AUTHORIZED, _fingerprint
from execution_workbench import _fields
from execution_workbench_archive import (
    complete_window_review_and_archive, recover_rounds, recover_window_review_receipts,
)
from execution_workbench_round import _validate_collected_round
from execution_workbench_review_recovery_checkpoint import _assemble, _digest, _verify_checkpoint

_PROTOCOL="goal5_untrusted_window_recovery_completion_receipt_v1"


def _receipt(checkpoint,round_,window_receipt):
    p=checkpoint["recovery"]["canonical_progress"]
    if (window_receipt["round_fingerprint"]!=round_["round_fingerprint"]
            or window_receipt["progress"]!=p):
        raise ValueError("archived window review does not reproduce exact checkpoint progress")
    if p["metrics"]["duplicate_results"]:
        raw,_=_assemble(checkpoint["batches"])
        if window_receipt.get("submitted_results")!=raw["results"]:
            raise ValueError("archived duplicate submission history differs from exact checkpoint")
    body=dict(protocol=_PROTOCOL,checkpoint_fingerprint=checkpoint["checkpoint_fingerprint"],
        round_fingerprint=round_["round_fingerprint"],
        window_receipt_fingerprint=window_receipt["receipt_fingerprint"],
        wave_fingerprint=window_receipt["wave_fingerprint"],checkpoint=deepcopy(checkpoint),
        independent_review_authenticated=False,source_context_authenticated=False,
        best_proven=False,execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Retain this auxiliary receipt and its exact fingerprint alongside the ordinary V3 "
                   "archive, including through subsequent ordinary appends. The V3 archive alone "
                   "retains semantic progress, not the failed invocation batch journal. No actual "
                   "source, failed-invocation, reviewer or action authentication.")
    return dict(body,receipt_fingerprint=_fingerprint(body))


def complete_window_recovery_checkpoint_and_archive(archive,round_,checkpoint,selections,*,
        expected_archive_fingerprint,expected_round_fingerprint,expected_checkpoint_fingerprint,
        recheck_by=None):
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
        recheck_by=recheck_by)
    return dict(done,window_recovery_receipt=_receipt(prior,round_,
        done["completion"]["window_review_receipt"]))


def recover_window_recovery_receipt(archive,receipt,*,expected_archive_fingerprint,
                                    expected_receipt_fingerprint):
    """Verify the auxiliary receipt against the current exact archived original.

    The archive may have additional later waves. The original selected window
    receipt and its completed original wave are replayed by existing V3 tools;
    all checkpoint batches are also replayed against that exact original round.
    """
    _fields(receipt,("protocol","checkpoint_fingerprint","round_fingerprint","window_receipt_fingerprint",
        "wave_fingerprint","checkpoint","independent_review_authenticated","source_context_authenticated",
        "best_proven","execution_authorized","authority","limitation","receipt_fingerprint"))
    if (receipt["protocol"]!=_PROTOCOL or not _digest(expected_receipt_fingerprint)
            or receipt["receipt_fingerprint"]!=expected_receipt_fingerprint
            or _fingerprint({k:v for k,v in receipt.items() if k!="receipt_fingerprint"})
               !=expected_receipt_fingerprint):
        raise ValueError("exact retained recovery completion receipt digest required")
    original=recover_rounds(archive,[receipt["round_fingerprint"]],
                            expected_fingerprint=expected_archive_fingerprint)[0]
    window_receipt=recover_window_review_receipts(archive,[receipt["window_receipt_fingerprint"]],
                            expected_fingerprint=expected_archive_fingerprint)[0]
    _validate_collected_round(original)
    prior=_verify_checkpoint(original["active_request"],original["directives"],original["collection"],
                             receipt["checkpoint"],receipt["checkpoint_fingerprint"])
    expected=_receipt(prior,original,window_receipt)
    if expected!=receipt:
        raise ValueError("recovery completion receipt differs from exact archived window/original checkpoint")
    return expected
