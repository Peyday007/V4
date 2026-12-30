"""Offline recovery from explicitly supplied source-window invocation failures.

A failed invocation is not a source review or an adverse commercial observation.
No provider client, implicit retry, new source read, or commercial admission.
Keep the auxiliary receipt with the canonical caller-declared progress journal.
"""
from collections import defaultdict
from copy import deepcopy
import re

from execution_intelligence import NOT_AUTHORIZED, _fingerprint, _text
from execution_workbench import _fields, build
from execution_workbench_sources import (
    _review_window_layout, _review_window_row, reconcile_review_windows,
)

_FAILURE_ROUTES = {
    "ACCESS_OR_POLICY": "WAIT_FOR_AUTHORIZED_ACCESS_OR_POLICY",
    "BUDGET_OR_QUOTA": "WAIT_FOR_AUTHORIZED_BUDGET_OR_QUOTA",
    "EMPTY_RESPONSE": "REPAIR_REVIEW_INPUT_OR_ROUTE",
    "TRUNCATED_RESPONSE": "REPAIR_REVIEW_INPUT_OR_ROUTE",
    "MALFORMED_RESPONSE": "REPAIR_REVIEW_INPUT_OR_ROUTE",
    "UNKNOWN_FAILURE": "DIAGNOSE_EXACT_FAILED_INVOCATION",
    "TRANSIENT_TRANSPORT": "RETRY_SAME_WINDOW",
}
_HARD_CLASSES = tuple(k for k in _FAILURE_ROUTES if k != "TRANSIENT_TRANSPORT")
_REPAIRABLE_CLASSES = frozenset(("EMPTY_RESPONSE","TRUNCATED_RESPONSE","MALFORMED_RESPONSE"))
_REPAIR_FIELDS=("window_index","window_id","review_id","failed_attempt_receipt_sha256",
                "repair_receipt_sha256","corrected_input_sha256","reason")


def _checked_failure_repairs(repairs,journal):
    """Exact caller assertions only; never clear other failure classes or authorize retry.

    Each receipt identifies one original failed invocation and review
    association. Duplicate exact submissions are idempotent; competing
    bindings or reusing one receipt for another association are refused.
    """
    if repairs is None:return {},{},0
    if not isinstance(repairs,list) or len(repairs)>8192:
        raise ValueError("bounded explicit failure repair journal required")
    by_receipt={};by_failure={};duplicates=0
    for row in repairs:
        _fields(row,_REPAIR_FIELDS)
        index,rid,failed,receipt,corrected=(row[k] for k in
            ("window_index","review_id","failed_attempt_receipt_sha256","repair_receipt_sha256","corrected_input_sha256"))
        if (type(index) is not int or not isinstance(rid,str) or
            any(not isinstance(x,str) or re.fullmatch(r"[0-9a-f]{64}",x) is None for x in (failed,receipt,corrected))
            or receipt in journal or len(_text(row["reason"]))>2048):
            raise ValueError("exact scoped input repair receipt and corrected input digest required")
        attempt=journal.get(failed)
        if (attempt is None or attempt["failure_class"] not in _REPAIRABLE_CLASSES
            or attempt["window_index"]!=index or attempt["window_id"]!=row["window_id"]
            or rid not in attempt["review_ids"]):
            raise ValueError("repair outside original repairable failed window association")
        key=(index,rid,failed)
        if receipt in by_receipt:
            if by_receipt[receipt]!=row:
                raise ValueError("competing repair data for one receipt")
            duplicates+=1;continue
        if key in by_failure:
            raise ValueError("competing repair receipts for one failed association")
        by_receipt[receipt]=deepcopy(row);by_failure[key]=receipt
    return by_receipt,by_failure,duplicates


def prepare_window_review_recovery(request, directives, collection, *,
        expected_fingerprint, expected_progress_fingerprint, max_chars, overlap_chars,
        results, max_next_windows, failure_attempts, max_transient_attempts,
        next_policy="ORDERED", context_resolutions=None, failure_repairs=None):
    """Recompute exact prior progress, then plan only still-unseen runnable scope.

    Each supplied SHA-256 names a caller-retained, per-window failed invocation
    receipt. Identical receipt replays are free of additional attempt counts;
    divergent contents for the same receipt are refused. The digest does not
    authenticate the receipt or prove the mechanism causing failure.
    A nontransient failure is held even if another transient failure follows;
    an explicit valid semantic result still goes through the unchanged review
    progress gate. Hold clearance is not inferred from retries or missing data.
    Optional repair receipts only reopen exact input/route failures for
    planning. They are not permission, a semantic result or a corrected-input
    verification; the original failure journal and transport cap remain.
    """
    if (type(max_transient_attempts) is not int or not 1 <= max_transient_attempts <= 10
            or not isinstance(failure_attempts, list) or len(failure_attempts) > 8192):
        raise ValueError("bounded explicit failure journal and transient attempt ceiling required")
    progress = reconcile_review_windows(request, directives, collection,
        expected_fingerprint=expected_fingerprint, max_chars=max_chars,
        overlap_chars=overlap_chars, results=results, max_next_windows=max_next_windows,
        next_policy=next_policy, context_resolutions=context_resolutions)
    if progress["progress_fingerprint"] != expected_progress_fingerprint:
        raise ValueError("exact current review progress fingerprint required")
    return _recover_from_progress(request, collection, progress, failure_attempts,
        max_transient_attempts, expected_fingerprint, max_chars, overlap_chars,
        max_next_windows, next_policy, failure_repairs=failure_repairs)


def _recover_from_progress(request, collection, progress, failure_attempts,
        max_transient_attempts, expected_fingerprint, max_chars, overlap_chars,
        max_next_windows, next_policy, *, failure_repairs=None):
    """Private: only use freshly canonicalized progress in this invocation."""
    if (type(max_transient_attempts) is not int or not 1 <= max_transient_attempts <= 10
            or not isinstance(failure_attempts,list) or len(failure_attempts)>8192):
        raise ValueError("bounded explicit failure journal and transient attempt ceiling required")
    stride, layout, total = _review_window_layout(collection, progress, max_chars, overlap_chars)
    by_index = {index:(first,page,ids) for first,count,page,ids in layout
                for index in range(first,first+count)}
    recorded = {(r["window_index"],r["review_id"]) for r in progress["results"]}
    journal, per_pair, windows, duplicates = {}, defaultdict(list), {}, 0
    count_associations = 0
    for attempt in failure_attempts:
        _fields(attempt,("window_index","window_id","review_ids","attempt_receipt_sha256",
                         "failure_class","reason"))
        index, ids, sha, cls = (attempt[k] for k in
            ("window_index","review_ids","attempt_receipt_sha256","failure_class"))
        if (type(index) is not int or not 0 <= index < total
                or not isinstance(ids,list) or not ids or any(not isinstance(r,str) for r in ids)
                or len(set(ids)) != len(ids)
                or not isinstance(sha,str) or re.fullmatch(r"[0-9a-f]{64}",sha) is None
                or not isinstance(cls,str) or cls not in _FAILURE_ROUTES
                or len(_text(attempt["reason"])) > 2048):
            raise ValueError("exact bounded failed window invocation receipt required")
        first,page,scope = by_index[index]
        if index not in windows:
            # Cache identity only; held rows do not retain copied source text.
            window = _review_window_row(first,page,scope,index,expected_fingerprint,max_chars,stride)
            windows[index] = window["window_id"]
        if attempt["window_id"] != windows[index] or not set(ids).issubset(scope):
            raise ValueError("failed invocation outside exact original window association")
        normalized = deepcopy(attempt)
        normalized["review_ids"] = [rid for rid in scope if rid in ids]
        if sha in journal:
            if journal[sha] != normalized:
                raise ValueError("competing scope or failure facts for one invocation receipt")
            duplicates += 1
            continue
        count_associations += len(ids)
        if count_associations > 32768:
            raise ValueError("failure journal exceeds 32768 attempted associations")
        journal[sha] = normalized
        for rid in ids:
            per_pair[index,rid].append(sha)

    repair_receipts,repairs_by_failure,duplicate_repairs=_checked_failure_repairs(failure_repairs,journal)
    holds, retryable, resolved_failed = {}, set(), 0
    repair_ready=set()
    for (index,rid), receipts in per_pair.items():
        if (index,rid) in recorded:
            resolved_failed += 1
            continue
        unresolved=[sha for sha in receipts if (index,rid,sha) not in repairs_by_failure]
        classes = {journal[sha]["failure_class"] for sha in unresolved}
        route = next((_FAILURE_ROUTES[cls] for cls in _HARD_CLASSES if cls in classes),None)
        # A corrected input does not replenish transport retry budget. All
        # original transient attempts remain charged, even across repairs.
        transient_count=sum(journal[sha]["failure_class"]=="TRANSIENT_TRANSPORT" for sha in receipts)
        if route is None and transient_count < max_transient_attempts:
            if transient_count:retryable.add((index,rid))
            if len(unresolved)!=len(receipts):repair_ready.add((index,rid))
            continue
        hold=dict(window_index=index,window_id=windows[index],review_id=rid,
            route=route or "RETRY_LIMIT_REACHED", attempt_receipt_sha256s=list(receipts),
            failure_classes=[cls for cls in _FAILURE_ROUTES if any(journal[sha]["failure_class"]==cls for sha in receipts)])
        if failure_repairs is not None:
            hold["unresolved_failure_attempt_receipt_sha256s"]=unresolved
            hold["repair_receipt_sha256s"]=[repairs_by_failure[index,rid,sha] for sha in receipts
                if (index,rid,sha) in repairs_by_failure]
        holds[index,rid]=hold

    # Enumerate the exact unseen denominator without materializing its text.
    # Runnable siblings need not wait for a blocked association sharing a page.
    candidates = []
    for index,(first,page,ids) in by_index.items():
        ready = [rid for rid in ids if (index,rid) not in recorded and (index,rid) not in holds]
        if ready:
            candidates.append((index,first,page,ids,ready))
    if next_policy == "PRIORITY_SHORTEST_SCOPE" and candidates:
        tiers = {"BLOCKING":0,"MATERIAL":1,"LATER":2}
        tier = {t["task_id"]:tiers[t.get("priority","MATERIAL")] for t in build(request)["tasks"]}
        task = {r["review_id"]:r["task_id"] for r in progress["unreviewed"]}
        scopes = defaultdict(set)
        for index,_,_,_,ready in candidates:
            for rid in ready:scopes[task[rid]].add(index)
        def priority(row):
            index,_,_,_,ready = row
            tasks = {task[rid] for rid in ready}
            best = min((tier[t],len(scopes[t])) for t in tasks)
            return (*best,-sum((tier[t],len(scopes[t]))==best for t in tasks),
                    -sum((tier[task[rid]],len(scopes[task[rid]]))==best for rid in ready),index)
        candidates.sort(key=priority)
    pending = []
    for index,first,page,ids,ready in candidates[:max_next_windows]:
        window = _review_window_row(first,page,ids,index,expected_fingerprint,max_chars,stride)
        row=dict(**window, pending_review_ids=list(ready),
            retry_review_ids=[rid for rid in ready if (index,rid) in retryable])
        if failure_repairs is not None:
            row["repair_review_ids"]=[rid for rid in ready if (index,rid) in repair_ready]
            row["required_input_repairs"]=[deepcopy(repair_receipts[repairs_by_failure[index,rid,sha]])
                for rid in row["repair_review_ids"] for sha in per_pair[index,rid]
                if (index,rid,sha) in repairs_by_failure]
        pending.append(row)

    ready_count = sum(len(row[-1]) for row in candidates)
    assert ready_count+len(holds) == progress["metrics"]["unseen_associations"]
    result = dict(protocol="goal5_untrusted_source_window_recovery_v1",
        collection_fingerprint=expected_fingerprint, canonical_progress=progress,
        max_transient_attempts=max_transient_attempts,
        failure_attempts=list(journal.values()), holds=[holds[key] for key in sorted(holds)],
        next_ready_windows=pending,
        metrics=dict(unique_failed_attempts=len(journal),duplicate_failed_attempts=duplicates,
                     unique_failed_associations=len(per_pair),failed_with_recorded_associations=resolved_failed,
                     held_unseen_associations=len(holds),ready_unseen_associations=ready_count,
                     retryable_unseen_associations=len(retryable),
                     runnable_windows=len(candidates),returned_runnable_windows=len(pending)),
        findings=[],independent_review_authenticated=False,source_context_authenticated=False,
        best_proven=False,execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Caller-declared invocation receipts only; no authenticated failure cause, "
                   "negative source finding, authorization or semantic completion. Use next_ready_windows "
                   "for the bounded recovery queue. Preserve all attempts beside canonical progress; "
                   "normal review/lineage gates remain mandatory. No retries executed.")
    if failure_repairs is not None:
        result["protocol"]="goal5_untrusted_source_window_recovery_v2"
        result["failure_repairs"]=list(repair_receipts.values())
        result["metrics"].update(unique_failure_repairs=len(repair_receipts),
            duplicate_failure_repairs=duplicate_repairs,repair_ready_unseen_associations=len(repair_ready))
        result["limitation"] += (" Explicit caller input/route repair receipts reopen only repairable invocation "
            "associations for planning, never prove corrected input, actual review, permission or launch. "
            "Retain all failed attempts; use required_input_repairs to verify the exact corrected input before any separately authorized retry.")
    return dict(result,recovery_fingerprint=_fingerprint(result))
