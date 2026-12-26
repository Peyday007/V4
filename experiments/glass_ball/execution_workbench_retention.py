"""Read-only retention of exact reviewed source context across research waves.

Inputs are caller-retained original requests, directives, immutable collection
receipts and quote notes. Rebuild every receipt before reuse. No rereads, new
sources, implicit expiry, independent admission or external action.
"""
from collections import defaultdict
from copy import deepcopy
from execution_workbench_archive import normalize, WAVE_FIELDS
from execution_intelligence import NOT_AUTHORIZED, _fingerprint, _time
from execution_workbench import _fields, build
from execution_workbench_sources import review, validate_reused_pages


def _validate_history(waves):
    """Private invocation-local snapshot; never accept a caller replay receipt."""
    waves = deepcopy(normalize(waves))
    # A cached page cannot manufacture freshness by self-rehashing a new
    # collection or omit its exact source history. Only original page reads
    # (including explicitly imported snapshots) are lineage roots.
    origins = {}
    identities=[]
    for w in waves:
        _fields(w, WAVE_FIELDS)
        identity=_fingerprint(w)
        identities.append(identity)
        origins[identity] = w
    checked, seen = [], set()
    duplicates = 0
    for w,identity in zip(waves,identities):
        if identity in seen:
            duplicates += 1
            continue
        seen.add(identity)
        original = w["request"]
        routed = review(original, w["directives"], w["collection"], w["notes"],
                        expected_fingerprint=w["expected_fingerprint"])
        cutoff = _time(w["recheck_by"])
        original_at = _time(original["as_of"])
        captured = _time(w["collection"]["captured_at"])
        for lineage in validate_reused_pages(original, w["collection"]):
            root = origins.get(lineage["original_wave_fingerprint"])
            if root is None or root is w:
                raise ValueError("missing original retained body wave")
            rc = root["collection"]
            page = next((p for p in rc["pages"] if p["url"] == lineage["url"]), None)
            current_page = next((p for p in w["collection"]["pages"] if p["url"] == lineage["url"]), None)
            if (page is None or page != current_page or page["text_sha256"] != lineage["text_sha256"]
                    or any(p["url"] == lineage["url"] for p in rc.get("reused_pages", []))
                    or rc["collection_fingerprint"] != lineage["original_collection_fingerprint"]
                    or root["expected_fingerprint"] != lineage["original_collection_fingerprint"]
                    or rc["captured_at"] != lineage["original_captured_at"]
                    or rc.get("fresh_capture_origin", rc["capture_origin"]) != lineage["original_capture_origin"]
                    or root["recheck_by"] != lineage["original_recheck_by"]
                    or cutoff > _time(root["recheck_by"])
                    or root["request"]["origin"] != original["origin"]
                    or rc["scope_fingerprint"] != w["collection"]["scope_fingerprint"]
                    or _time(root["request"]["as_of"]) > original_at):
                raise ValueError("original retained body, scope or cutoff mismatch")
        if cutoff <= original_at or (original["origin"] != "FIXTURE" and cutoff <= captured):
            raise ValueError("invalid original declared review cutoff")
        checked.append((w,identity,routed,cutoff,original_at,captured))
    return waves,checked,duplicates


def _project_history(request, validated):
    """Reevaluate current scope, task identity and time without rereading receipts."""
    current = build(request)
    now = _time(request["as_of"])
    waves,checked,duplicates=validated
    if not waves:
        raise ValueError("bounded retained collection waves required")
    task_ids = {t["task_id"] for t in current["tasks"]}
    history,active=[],[]
    for w,identity,routed,cutoff,original_at,captured in checked:
        original=w["request"]
        same_scope = (original["origin"] == request["origin"]
                      and w["collection"]["scope_fingerprint"] == current["scope_fingerprint"])
        if not same_scope:
            state = "OTHER_SCOPE"
        elif original_at > now or (request["origin"] != "FIXTURE" and captured > now):
            state = "FUTURE_CONTEXT"
        elif cutoff <= now:
            state = "EXPIRED"
        else:
            state = "ACTIVE"
        entry = {"wave_fingerprint": identity, "status": state, "review": routed,
                 "recheck_by": w["recheck_by"],
                 "unmatched_task_ids": sorted({x["task_id"] for x in
                    w["collection"]["work_items"] if x["task_id"] not in task_ids})}
        history.append(entry)
        if state == "ACTIVE":
            active.append(entry)

    findings, unresolved = [], []
    # Previously context-ready tasks can receive new contrary evidence and must
    # re-enter conflict routing. Do not let a positive receipt immunize a task.
    # Index active associations once, preserving original order and every
    # unresolved read. No scope/expiry filtering or review semantics change.
    by_task=defaultdict(list)
    for entry in active:
        for row in entry["review"]["reviewed"]:
            by_task[row["task_id"]].append({**row,"recheck_by":entry["recheck_by"]})
    # Same chronology as explicit association routing. A replayed archive can
    # be imported out of order; earlier support cannot retire a newer failed
    # read, and an unreviewed version needs its own exact content hash.
    times={identity:(original_at,captured) for _,identity,_,_,original_at,captured in checked}
    missing=defaultdict(lambda: defaultdict(list))
    unreviewed=defaultdict(lambda: defaultdict(list))
    def link(x):return x["alternative"],x["url"]
    def body_link(x):return (*link(x),x["text_sha256"])
    for entry in sorted(active,key=lambda h:times[h["wave_fingerprint"]]):
        receipt=entry["review"]
        for row in receipt["reviewed"]:
            tid=row["task_id"]
            missing[tid].pop(link(row),None)
            unreviewed[tid].pop(body_link(row),None)
        for row in receipt["missing_reads"]:
            missing[row["task_id"]][link(row)].append((row,entry["recheck_by"]))
        for row in receipt["unreviewed"]:
            unreviewed[row["task_id"]][body_link(row)].append((row,entry["recheck_by"]))
    for task in current["next_tasks"] + current["review_queue"]:
        tid = task["task_id"]
        rows=by_task[tid]
        pending_receipts=[item for v in (missing[tid],unreviewed[tid])
                          for entries in v.values() for item in entries]
        pending=[row for row,_ in pending_receipts]
        required = set(task["alternatives"] or [None])
        covered = {x["alternative"] for x in rows if x["classification"] == "SUPPORTS_CONTEXT"}
        states = {x["classification"] for x in rows}
        if "CONTRADICTS" in states:
            status = "CONFLICT"
        elif required == covered and not pending and not states.intersection({"PARTIAL", "UNKNOWN"}):
            status = "CONTEXT_READY"
        else:
            unresolved.append({"task_id": tid, "lever": task["lever"],
                               "uncovered_alternatives": sorted(required - covered, key=lambda x: str(x)),
                               "pending": pending, "classifications": sorted(states)})
            # Newly reviewed partial/unknown observations can invalidate the
            # ready context. Do not immunize it against later uncertainty.
            if task["route"] == "INDEPENDENT_SCOPE_AND_EVIDENCE_REVIEW" and (pending or states.intersection({"PARTIAL", "UNKNOWN"})):
                status = "UNRESOLVED"
            else:
                continue
        if status == "CONTEXT_READY" and task["route"] == "INDEPENDENT_SCOPE_AND_EVIDENCE_REVIEW":
            continue
        findings.append({"task_id": tid, "status": status,
                         "source_ids": sorted({x["review_id"] for x in rows}),
                         "summary": ("Retained unresolved reads/reviews from active scoped waves; "
                                     "earlier support cannot resolve later pending context."
                                     if status=="UNRESOLVED" and pending else
                                     "Retained caller-reviewed exact quotes from active scoped waves; "
                                     "no source, reviewer, freshness, commercial or execution authority established."),
                         "valid_until": min([x["recheck_by"] for x in rows]+
                                            ([cutoff for _,cutoff in pending_receipts] if status=="UNRESOLVED" else []),key=_time)})
    # Repeat the same merge against the returned request without accumulating
    # identical findings; preserve previous history exactly as supplied.
    old = {_fingerprint(f) for f in request["findings"]}
    findings = [f for f in findings if _fingerprint(f) not in old]
    updated = {**request, "findings": [*request["findings"], *findings]}
    return {"protocol": "goal5_retained_exact_source_context_v1", "history": history,
            "duplicate_waves": duplicates, "unresolved": unresolved, "findings": findings,
            "next_request": updated, "workbench": build(updated),
            "source_context_authenticated": False, "independent_review_authenticated": False,
            "source_freshness_authenticated": False, "best_proven": False,
            "execution_authorized": False, "authority": NOT_AUTHORIZED}


def merge_context(request,waves):
    return _project_history(request,_validate_history(waves))
