"""Read-only retention of exact reviewed source context across research waves.

Inputs are caller-retained original requests, directives, immutable collection
receipts and quote notes. Rebuild every receipt before reuse. No rereads, new
sources, implicit expiry, independent admission or external action.
"""
from collections import defaultdict
from copy import deepcopy
from itertools import groupby
from execution_workbench_archive import normalize, WAVE_FIELDS
from execution_intelligence import NOT_AUTHORIZED, _fingerprint, _time, _text
from execution_workbench import _fields, build
from execution_workbench_sources import review, validate_reused_pages, ingest_context, _SINGLE_PENDING_SUMMARY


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
        checked.append(_check_wave(w,identity,origins))
    return waves,checked,duplicates


def _check_wave(w,identity,origins):
    """Validate one exact wave against its complete, internal lineage roots."""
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
    return w,identity,routed,cutoff,original_at,captured


def _extend_validated_wave(validated,wave):
    """Private same-invocation append; do not accept external validation receipts."""
    previous,checked,duplicates=validated
    w=deepcopy(wave)
    waves=normalize([*previous,w])
    _fields(w,WAVE_FIELDS)
    identity=_fingerprint(w)
    origins={wid:root for root,wid,*_ in checked}
    if identity in origins:
        return waves,checked,duplicates+1
    origins[identity]=w
    return waves,[*checked,_check_wave(w,identity,origins)],duplicates


_RETAINED_SUMMARY = ("Retained caller-reviewed exact quotes from active scoped waves; "
                     "no source, reviewer, freshness, commercial or execution authority established.")
_PENDING_SUMMARY = ("Retained unresolved reads/reviews from active scoped waves; "
                    "earlier support cannot resolve later pending context.")


def _resolve_pending_holds(request, validated, ready_tasks, active_ids):
    """Retire only a reproduced mechanical hold with later exact reviewed recovery.

    The original finding must survive verbatim in a fully replayed archived
    request. Reproduce its generation by removing that one finding and
    replaying the preceding observations, then require genuinely later active
    reviewed support or an undisputed neutral exclusion for every pending
    association (exact body if known). Neutral exclusions require separately
    retained support for every required alternative.
    No independent or semantic hold is retired; no authority is granted.
    """
    candidates = {_fingerprint(f): f for f in request["findings"]
        if f["task_id"] in ready_tasks and f["status"] == "UNRESOLVED"
        and (f["summary"] == _PENDING_SUMMARY or f["summary"].startswith(_SINGLE_PENDING_SUMMARY))
        and _time(f["valid_until"]) > _time(request["as_of"]) }
    if not candidates:
        return []
    ordered = sorted(validated[1], key=lambda w: (w[4], w[5]))
    resolved = {}
    times, roots = _capture_times(validated[1])
    by_identity = {x[1]: x for x in ordered if x[1] in active_ids}
    for i, (wave, identity, _, _, _, _) in enumerate(ordered):
        if not i or identity not in active_ids:
            continue
        carried = {_fingerprint(f) for f in wave["request"]["findings"]}
        for key in (candidates.keys() & carried) - resolved.keys():
            hold = candidates[key]
            single_origin = None
            if hold["summary"].startswith(_SINGLE_PENDING_SUMMARY):
                original = by_identity.get(hold["summary"][len(_SINGLE_PENDING_SUMMARY):])
                if original is None or times[original[1]] >= times[identity]:
                    continue
                root_wave = original[0]
                if root_wave["collection"].get("reused_pages"):
                    continue  # Direct ingestion never generates a hold from reused bodies.
                # The exact source wave, including notes and the prior request,
                # must reproduce this particular mechanical hold. The marker
                # cannot independently establish any evidence or permission.
                replay = ingest_context(root_wave["request"], root_wave["directives"],
                    root_wave["collection"], root_wave["notes"],
                    expected_fingerprint=root_wave["expected_fingerprint"],
                    recheck_by=root_wave["recheck_by"])
                single_origin = times[original[1]]
            else:
                prior_request = {**wave["request"], "findings": [f for f in wave["request"]["findings"]
                                 if _fingerprint(f) != key]}
                prefix = [x for x in ordered[:i] if (x[4],x[5]) < (ordered[i][4],ordered[i][5])]
                replay = _project_history(prior_request, ([x[0] for x in prefix], prefix, 0),
                                          allow_hold_recovery=False)
            if hold not in replay["findings"]:
                continue
            pending = next((x for x in replay["unresolved"] if x["task_id"] == hold["task_id"]), None)
            if not pending or not pending["pending"]:
                continue
            if single_origin is None and pending["classifications"] != ["SUPPORTS_CONTEXT"]:
                # The prior multi-wave projection may contain a distinct
                # neutral exclusion before a mechanical hold was generated.
                # Recheck the exact prior active rows, not merely the labels:
                # only fully covered alternatives and undisputed bodies qualify.
                prior_rows=[row for entry in replay["history"] if entry["status"]=="ACTIVE"
                            for row in entry["review"]["reviewed"] if row["task_id"]==hold["task_id"]]
                if (set(pending["classifications"])!={"SUPPORTS_CONTEXT","OUT_OF_SCOPE"}
                        or pending["uncovered_alternatives"] or not _undisputed_neutral_coverage(prior_rows)):
                    continue
            if single_origin is not None and not set(pending["classifications"]) <= {"SUPPORTS_CONTEXT"}:
                continue
            links = [p for p in pending["pending"] if "url" in p] if single_origin is not None else pending["pending"]
            if not links:
                continue
            reviews = [(row,wid) for _, wid, receipt, _, at, captured in ordered if wid in active_ids
                       and (at,captured)>=(ordered[i][4],ordered[i][5])
                       for row in receipt["reviewed"] if row["task_id"] == hold["task_id"]
                       and row["classification"] in ("SUPPORTS_CONTEXT","OUT_OF_SCOPE")]
            recovery_ids = set()
            for missing in links:
                matching = [row for row,wid in reviews if row["alternative"] == missing["alternative"]
                            and row["url"] == missing["url"] and
                            ("text_sha256" not in missing or row["text_sha256"] == missing["text_sha256"])
                            and (single_origin is None or "text_sha256" in missing
                                 or roots.get((wid,row["url"]),times[wid]) > single_origin)]
                if not matching:
                    break
                recovery_ids.update(row["review_id"] for row in matching)
            else:
                resolved[key] = {"finding": hold, "archived_request_wave": identity,
                                 "recovery_review_ids": sorted(recovery_ids)}
    return [resolved[key] for key in sorted(resolved)]


def _capture_times(checked):
    times={wid:(at,captured) for _,wid,_,_,at,captured in checked}
    roots={(wid,r["url"]):times[r["original_wave_fingerprint"]]
           for wave,wid,*_ in checked for r in wave["collection"].get("reused_pages",[])}
    return times,roots


def _association_pending(active, times, roots):
    """A simultaneous failed read remains pending; exact body review is decisive
    for that same association and version, even when capture times tie."""
    missing=defaultdict(lambda: defaultdict(list))
    unreviewed=defaultdict(lambda: defaultdict(list))
    def link(row):return row["alternative"],row["url"]
    def body_link(row):return (*link(row),row["text_sha256"])
    key=lambda h:times[h["wave_fingerprint"]]
    for observed,batch in groupby(sorted(active,key=key),key=key):
        group=list(batch)
        reviewed=[(r,h["wave_fingerprint"]) for h in group for r in h["review"]["reviewed"]]
        for row,wid in reviewed:
            # A review of reused bytes cannot establish a new successful read.
            original=roots.get((wid,row["url"]),times[wid])
            by_link=missing[row["task_id"]]
            k=link(row)
            if k in by_link:
                remaining=[item for item in by_link[k] if item[2]>=original]
                if remaining:by_link[k]=remaining
                else:del by_link[k]
        for h in group:
            for row in h["review"]["missing_reads"]:
                missing[row["task_id"]][link(row)].append((row,h["recheck_by"],observed))
            for row in h["review"]["unreviewed"]:
                unreviewed[row["task_id"]][body_link(row)].append((row,h["recheck_by"]))
        for row,_ in reviewed:
            unreviewed[row["task_id"]].pop(body_link(row),None)
    for links in missing.values():
        for k,items in links.items():links[k]=[(r,c) for r,c,_ in items]
    return missing,unreviewed


def _expired_original_changes(checked, history):
    """An expired competing newer observation invalidates resurrection of
    an older cached body. Only a strictly newer active original read, or the
    same exact current body, can remove the recheck barrier."""
    states={h["wave_fingerprint"]:h["status"] for h in history}
    active=defaultdict(list);expired=defaultdict(list)
    for wave,wid,_,_,at,captured in checked:
        state=states[wid]
        if state not in ("ACTIVE","EXPIRED"):continue
        reused={p["url"] for p in wave["collection"].get("reused_pages",[])}
        for page in wave["collection"]["pages"]:
            if page["url"] not in reused:
                target=active if state=="ACTIVE" else expired
                target[page["url"]].append(((at,captured),page["text_sha256"],wid))
    barriers={}
    for url, observations in active.items():
        latest=max(t for t,_,_ in observations)
        hashes={h for t,h,_ in observations if t==latest}
        competing=[(h,wid) for t,h,wid in expired[url] if t>=latest and h not in hashes]
        if competing:barriers[url]=sorted(set(competing))
    return barriers


def _undisputed_neutral_coverage(rows):
    """Only for mechanical recovery: no conflicting body or review identity.

    Coverage of all required alternatives is separately checked by the caller.
    Do not let exclusion itself supply support, adjudicate a semantic hold,
    or treat different active versions of an exact association as settled.
    """
    versions=defaultdict(set);dispositions=defaultdict(set);identities=defaultdict(set)
    for row in rows:
        link=(row["alternative"],row["url"]);body=(*link,row["text_sha256"])
        versions[link].add(row["text_sha256"])
        dispositions[body].add(row["classification"])
        identities[row["review_id"]].add(row["classification"])
    return (all(len(s)==1 for s in versions.values())
            and all(len(s)==1 for s in dispositions.values())
            and all(len(s)==1 for s in identities.values()))



_SCOPE_PROPOSITION_FIELDS=("alternative","url","text_sha256","quote","claim","decision_effect")


def _scope_proposition_key(row):
    # Ordinary source review already validates _text on these three fields.
    # Boundary padding cannot make conflicting verdicts disappear. This is a
    # conservative dispute key, not an equivalence or scope admission.
    return tuple(row[k] for k in _SCOPE_PROPOSITION_FIELDS[:3])+tuple(
        _text(row[k]) for k in _SCOPE_PROPOSITION_FIELDS[3:])


def _exact_scope_disputes(rows):
    """Conflicting scope verdicts on one validated proposition, not merely one body.

    Distinct internal content, body and alternative stay separate. Raw variants
    remain accessible even when their validated boundary-trimmed cores agree.
    Only active, task-bound, replay-validated notes enter this comparison.
    """
    groups={}
    for row in rows:
        classification=row["classification"]
        if classification not in {"SUPPORTS_CONTEXT","OUT_OF_SCOPE"}:continue
        key=_scope_proposition_key(row)
        verdicts,variants=groups.setdefault(key,(defaultdict(set),{}))
        verdicts[classification].add(row["review_id"])
        raw=tuple(row[k] for k in _SCOPE_PROPOSITION_FIELDS)
        variants.setdefault(raw,defaultdict(set))[classification].add(row["review_id"])
    def ids_by_verdict(verdicts):
        return {state:sorted(ids) for state,ids in sorted(verdicts.items())}
    disputes=[]
    for key,(verdicts,variants) in groups.items():
        if len(verdicts)!=2:continue
        # Preserve the exact old report when every original used one raw
        # proposition; mixed variants expose their original text and IDs.
        item={**dict(zip(_SCOPE_PROPOSITION_FIELDS,next(iter(variants)) if len(variants)==1 else key)),
              "classifications":sorted(verdicts),"review_ids_by_classification":ids_by_verdict(verdicts)}
        if len(variants)>1:
            item["raw_proposition_variants"]=[
                dict(zip(_SCOPE_PROPOSITION_FIELDS[3:],raw[3:]),review_ids_by_classification=ids_by_verdict(states))
                for raw,states in variants.items()]
        disputes.append(item)
    return disputes


def _project_history(request, validated, *, allow_hold_recovery=True):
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
    ready_tasks = set()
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
    times,roots=_capture_times(checked)
    missing,unreviewed=_association_pending(active,times,roots)
    def link(x):return x["alternative"],x["url"]
    # A different later original body explicitly retained for another task
    # is not evidence reviewed for this task. Preserve its actual capture
    # identity as a new review requirement, never as a fabricated review.
    active_ids={h["wave_fingerprint"] for h in active}
    observed_by_url=defaultdict(list)
    reviewed_links=defaultdict(list)
    failed_links=defaultdict(list)
    expired_failed_links=defaultdict(list)
    expired_ids={h["wave_fingerprint"] for h in history if h["status"]=="EXPIRED"}
    for wave,wid,receipt,_,at,captured in checked:
        if wid in expired_ids:
            for row in receipt["missing_reads"]:
                expired_failed_links[(row["task_id"],*link(row))].append((row,(at,captured),wid))
        if wid not in active_ids:continue
        reused={p["url"] for p in wave["collection"].get("reused_pages",[])}
        for page in wave["collection"]["pages"]:
            if page["url"] not in reused:
                observed_by_url[page["url"]].append((page["text_sha256"],(at,captured),wid,wave["recheck_by"]))
        for row in receipt["missing_reads"]:
            failed_links[(row["task_id"],*link(row))].append((at,captured))
        for row in receipt["reviewed"]:
            reviewed_links[(row["task_id"],*link(row))].append((row["text_sha256"],roots.get((wid,row["url"]),(at,captured))))
    shared_pending=defaultdict(list)
    expired_changes=_expired_original_changes(checked,history)
    for (tid,alt,url),reviews in reviewed_links.items():
        hashes={h for h,_ in reviews};earliest=min([t for _,t in reviews]+failed_links[tid,alt,url])
        for body_hash,seen,wid,cutoff in observed_by_url[url]:
            if body_hash not in hashes and seen>=earliest:
                shared_pending[tid].append((dict(task_id=tid,alternative=alt,url=url,text_sha256=body_hash,
                    original_observation_wave=wid,reason="LATER_SHARED_BODY_REQUIRES_EXACT_ASSOCIATION_REVIEW"),cutoff))
        # A shorter-lived failed read must not resurrect an older exact
        # association. Its failure is not current positive evidence, but remains
        # a recheck barrier while older reviewed context is still active.
        latest_review_original=max(t for _,t in reviews)
        for row,seen,wid in expired_failed_links[tid,alt,url]:
            if seen>=latest_review_original:
                cutoff=min((r["recheck_by"] for r in by_task[tid]
                            if link(r)==(alt,url)),key=_time)
                shared_pending[tid].append((dict(row,original_observation_wave=wid,
                    reason="EXPIRED_FAILED_READ_RECHECK_REQUIRED"),cutoff))
        # An expiry does not make a superseded cached body current again.
        # Require a fresh read rather than review of already expired bytes.
        if url in expired_changes:
            cutoff=min((row["recheck_by"] for row in by_task[tid]
                        if link(row)==(alt,url)),key=_time)
            for body_hash,wid in expired_changes[url]:
                shared_pending[tid].append((dict(task_id=tid,alternative=alt,url=url,
                    expired_text_sha256=body_hash,original_observation_wave=wid,
                    reason="EXPIRED_COMPETING_ORIGINAL_RECHECK_REQUIRED"),cutoff))
    for task in current["next_tasks"] + current["review_queue"]:
        tid = task["task_id"]
        rows=by_task[tid]
        pending_receipts=[item for v in (missing[tid],unreviewed[tid])
                          for entries in v.values() for item in entries]
        pending_receipts+=shared_pending[tid]
        pending=[row for row,_ in pending_receipts]
        required = set(task["alternatives"] or [None])
        covered = {x["alternative"] for x in rows if x["classification"] == "SUPPORTS_CONTEXT"}
        states = {x["classification"] for x in rows}
        scope_disputes = _exact_scope_disputes(rows)
        if "CONTRADICTS" in states or scope_disputes:
            status = "CONFLICT"
            # A contrary note or exact scope disagreement changes the decision
            # route, not whether other originals still need independent review.
            if pending or scope_disputes:
                unresolved.append({"task_id": tid, "lever": task["lever"],
                                   "uncovered_alternatives": sorted(required - covered, key=lambda x: str(x)),
                                   "pending": pending, "classifications": sorted(states),
                                   **({"scope_disputes":scope_disputes} if scope_disputes else {})})
        elif required == covered and not pending and not states.intersection({"PARTIAL", "UNKNOWN"}):
            status = "CONTEXT_READY"
            if states == {"SUPPORTS_CONTEXT"} or (states == {"SUPPORTS_CONTEXT","OUT_OF_SCOPE"}
                    and _undisputed_neutral_coverage(rows)):
                ready_tasks.add(tid)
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
                         "summary": (_PENDING_SUMMARY
                                     if status=="UNRESOLVED" and pending else
                                     _RETAINED_SUMMARY),
                         "valid_until": min([x["recheck_by"] for x in rows]+
                                            ([cutoff for _,cutoff in pending_receipts] if status=="UNRESOLVED" else []),key=_time)})
    # Repeat the same merge against the returned request without accumulating
    # identical findings; preserve previous history in the archive exactly as supplied.
    old = {_fingerprint(f) for f in request["findings"]}
    findings = [f for f in findings if _fingerprint(f) not in old]
    # Original holds remain verbatim in the exact archived request, exposed
    # in the resolution receipt. Only the active routing request is changed,
    # so public prepare/review/complete can replay the identical packet.
    recovered = (_resolve_pending_holds(request, validated, ready_tasks,
                  {h["wave_fingerprint"] for h in active}) if allow_hold_recovery else [])
    retired = {_fingerprint(r["finding"]) for r in recovered}
    updated = {**request, "findings": [f for f in request["findings"]
                if not retired or _fingerprint(f) not in retired] + findings}
    return {**({"resolved_pending_holds": recovered} if recovered else {}),"protocol": "goal5_retained_exact_source_context_v1", "history": history,
            "duplicate_waves": duplicates, "unresolved": unresolved, "findings": findings,
            "next_request": updated, "workbench": build(updated),
            "source_context_authenticated": False, "independent_review_authenticated": False,
            "source_freshness_authenticated": False, "best_proven": False,
            "execution_authorized": False, "authority": NOT_AUTHORIZED}


def merge_context(request,waves):
    return _project_history(request,_validate_history(waves))
