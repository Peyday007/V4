"""Read-only, scope-bound intake for caller-supplied native reply summaries.

The adapter parses only the exact redacted aggregate emitted by the current
held-reply report format. No inbox access, actions, inferred sales, independent
source authentication, or automatic commercial qualification.
"""
import hashlib
import re
from copy import deepcopy
from execution_intelligence import NOT_AUTHORIZED, _fingerprint, _ids, _time
from execution_workbench import _fields, build

_FIELDS=("source_id","workflow_revision","serving_revision","observed_at","scope_fingerprint",
         "status","detail","detail_sha256")
_KEYS=("replies","threads","answered_now","answered_before","possible_information","possible_orders",
       "opted_out","automatic","other","reported_api_calls","held_possible_orders",
       "held_information","incomplete_thread_checks")
_N=r"(0|[1-9][0-9]{0,6})"
_PATTERN=re.compile(
    rf"{_N} replies in {_N} threads: {_N} answered now, {_N} answered before; "
    rf"{_N} possible information requests, {_N} possible order requests, {_N} opted out, "
    rf"{_N} auto-replies, {_N} for a person to read in the Instantly unibox\. {_N} API calls\.(.*)")
_HELD=re.compile(
    rf" Held for review: {_N} possible orders, {_N} information requests\. "
    rf"{_N} thread checks incomplete\.(.*)")
_CUTOFF=re.compile(r" (?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) (?:[1-9]|[12][0-9]|3[01]), [0-9]{4} booking cutoff passed")
_SIGNATURE=" publisher signature unavailable"
_PAGINATION=" incomplete reply pagination"
_NO_READ={
    "FAILED":"Could not verify the campaign reply list. No replies sent.",
    "DONE":"dry run: order form and 3 card files present; no network",
    "NEEDS_OWNER":"no Instantly key: the campaign sends, but replies wait in the Instantly unibox",
}
_ACTIONS={
    "NO_AGGREGATE_RECEIPT":"Obtain an authorized redacted aggregate report; missing is not zero.",
    "INCOMPLETE_READ":"Reconcile only missing pagination/thread observations through the existing authorized reader; retain observed counts without extrapolation.",
    "VERSION_UNCONFIRMED":"Bind the actual workflow and serving revisions to the original report before any decision.",
    "REPORTED_SEND_REQUIRES_RECONCILIATION":"Reconcile any reported send or unresolved positive-thread send outcome and applicable hold with the existing authorized operator; do not send or infer a sale.",
    "NO_HELD_DETAIL":"Retain reported counts only; this native format contains no held-intent evidence.",
    "REVIEW_REPORTED_HELD_INTENT":"Independently verify the reported intent against current buyer, offer, fulfillment, payment and permission evidence; no action from the counts.",
    "NO_HELD_INTENT_REPORTED":"Retain the complete reported held-count context; absence of held intent does not establish absence of demand.",
}


def _revision(value):
    return value is None or (isinstance(value,str) and re.fullmatch(r"[0-9a-f]{40}",value) is not None)


def _parse(detail,status):
    match=_PATTERN.fullmatch(detail)
    if not match:raise ValueError("expected exact redacted reply aggregate format")
    counts=dict(zip(_KEYS[:10],map(int,match.groups()[:-1])))
    suffix=match.group(11)
    reasons=[];partial_page=None;missing=None
    held=_HELD.fullmatch(suffix) if suffix else None
    if suffix and not held:raise ValueError("unexpected aggregate reason or nonaggregate data")
    if held:
        counts.update(zip(_KEYS[10:],map(int,held.groups()[:-1])))
        suffix=held.group(4)
        cutoff=_CUTOFF.match(suffix)
        if cutoff:
            reasons.append(cutoff.group().strip());suffix=suffix[cutoff.end():]
        for known in (_SIGNATURE,_PAGINATION):
            if suffix.startswith(known):
                reasons.append(known.strip());suffix=suffix[len(known):]
        if suffix:raise ValueError("unexpected aggregate reason or nonaggregate data")
        partial_page=_PAGINATION.strip() in reasons
        missing=counts["incomplete_thread_checks"]
    else:
        counts.update({k:None for k in _KEYS[10:]})
    categories=sum(counts[k] for k in ("possible_information","possible_orders","opted_out","automatic","other"))
    positives=counts["possible_information"]+counts["possible_orders"]
    accounted=sum(counts[k] or 0 for k in ("answered_now","answered_before","held_possible_orders","held_information","incomplete_thread_checks"))
    deficit=positives-accounted
    if (counts["threads"]>counts["replies"] or categories!=counts["threads"] or deficit<0 or
        (held and (counts["held_possible_orders"]>counts["possible_orders"] or counts["held_information"]>counts["possible_information"] or
                   (not reasons and not missing) or (status=="PARTIAL" and (partial_page or missing or deficit)) or
                   (status=="FAILED" and not (partial_page or missing or deficit)) or status not in ("PARTIAL","FAILED"))) or
        (not held and (status not in ("DONE","PARTIAL","FAILED") or
                       (status=="DONE" and deficit) or
                       (status=="PARTIAL" and (not deficit or not counts["answered_now"])) or
                       (status=="FAILED" and (not deficit or counts["answered_now"]))))):
        raise ValueError("inconsistent aggregate status, counts or hold partition")
    return counts,reasons,partial_page,missing,deficit,bool(held)


def review(request,source,*,expected_request_fingerprint):
    """Use original supplied scope and exact aggregate only; keep unknowns.

    Metadata and content digests are declared by the caller, not authenticated.
    Complete counts here describe the *reported* held intent, never buyer
    qualification, orders, cash, customer outcomes, or action authorization.
    """
    work=build(request)
    if _fingerprint(request)!=expected_request_fingerprint:
        raise ValueError("exact reviewed workbench request required")
    _fields(source,_FIELDS)
    _ids([source["source_id"]])
    if source["scope_fingerprint"]!=work["scope_fingerprint"]:
        raise ValueError("aggregate scope mismatch")
    if _time(source["observed_at"])>_time(work["as_of"]):
        raise ValueError("aggregate observation is outside current knowledge time")
    if not all(_revision(source[k]) for k in ("workflow_revision","serving_revision")):
        raise ValueError("exact declared revision or explicit unknown required")
    status=source["status"]
    if status not in (None,"PARTIAL","FAILED","DONE","NEEDS_OWNER"):
        raise ValueError("unknown aggregate status")
    detail=source["detail"]
    if detail is None:
        if source["detail_sha256"] is not None:raise ValueError("missing report digest mismatch")
    elif (not isinstance(detail,str) or len(detail)>1024 or
          hashlib.sha256(detail.encode()).hexdigest()!=source["detail_sha256"]):
        raise ValueError("exact bounded aggregate digest required")
    counts=None;reasons=[];complete_count=None;page_incomplete=None;thread_incomplete=None;deficit=None
    if detail is None or (status in _NO_READ and detail==_NO_READ[status]):
        state="NO_AGGREGATE_RECEIPT"
    else:
        counts,reasons,page_incomplete,thread_incomplete,deficit,held=_parse(detail,status)
        if counts["answered_now"] or deficit:
            state="REPORTED_SEND_REQUIRES_RECONCILIATION"
        elif status=="FAILED":
            state="INCOMPLETE_READ"
        elif not all(source[k] for k in ("workflow_revision","serving_revision")):
            state="VERSION_UNCONFIRMED"
        elif not held:
            state="NO_HELD_DETAIL"
        else:
            complete_count=counts["held_possible_orders"]+counts["held_information"]
            state="REVIEW_REPORTED_HELD_INTENT" if complete_count else "NO_HELD_INTENT_REPORTED"
    buyer=next(t for t in work["tasks"] if t["lever"]=="buyer" and t.get("key","buyer")=="buyer")
    out=dict(protocol="goal5_reply_aggregate_review_v1",origin=work["origin"],
        request_fingerprint=expected_request_fingerprint,scope_fingerprint=work["scope_fingerprint"],
        source=deepcopy(source),observed_counts=counts,reported_hold_reasons=reasons,
        reported_pagination_incomplete=page_incomplete,reported_incomplete_thread_checks=thread_incomplete,
        unaccounted_positive_count=deficit,complete_held_intent_count=complete_count,
        eligible_units=None,conversion=None,paid_orders=None,cleared_net_cash=None,customer_outcomes=None,
        decision_state=state,review_task_id=buyer["task_id"],next_action=_ACTIONS[state],
        source_context_authenticated=False,independent_review_authenticated=False,
        execution_authorized=False,best_proven=False,authority=NOT_AUTHORIZED)
    return dict(out,review_fingerprint=_fingerprint(out))
