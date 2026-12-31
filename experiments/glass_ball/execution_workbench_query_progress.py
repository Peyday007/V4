"""Prepare next research query wave from immutable, explicitly supplied rounds.

Preserve literal query choices, not a perpetual fresh-search override.
Use existing original-lead and exact retained-review routing first. A reused
anchor may be deferred only while its own exact supported context is active
and uncontested. Keep the original rounds to reopen expired/changed context.
No readers, inferred evidence, or execution authority.
"""
from collections import defaultdict
from execution_intelligence import _fingerprint,_time,NOT_AUTHORIZED
from execution_workbench_continuation import _prepare_continuation,_LEGACY_POLICY,_RESIDUAL_POLICY,_RESIDUAL_EXCHANGE_POLICY
from execution_workbench_round import _covered_associations,_active_review_rows,_exact_local_conflict,_prepare_with_projection,_preview_prepared,_finish_start,_attach_result,_search_prepared,SearchReceiptPending
from execution_workbench_cache import _retained_body_index
from execution_workbench_queries import _check,search,_query_phrase,_provider_phrase_key,_RESIDUAL_QUERY_POLICIES
from execution_workbench import _fields

_PROGRESS_CLEAR={"BODY_ALREADY_REVIEWED","ACTIVE_CONTEXT_PRESENT",
                 "CURRENT_TASK_DEFERRED_OR_CHANGED","EXPLICIT_DEFERRAL_RETAINED"}
_RECOVERED_NO_LEAD_REASONS={"CLEAN_NO_LEAD_REFRESH_AFTER_ACQUISITION_CONFLICT",
                            "CLEAN_NO_LEAD_REFRESH_AFTER_FAILURE"}

def _current_query_match(query,work,tasks,key,anchor):
    # An exact legacy casefold receipt may include a second association whose
    # distinct provider literal was never sent. Same anchor alone is not
    # proof of an attempted query; keep that association eligible.
    task=tasks.get(key[0])
    if task is None:return False
    expected=_query_phrase(work["scope"],task,key[1],anchor)
    return len(expected)<=80 and _provider_phrase_key(query["phrase"])==_provider_phrase_key(expected)


def _exact_query_captures(work,anchors,prior_rounds):
    """One exact matching capture index; include global identity collisions."""
    tasks={t["task_id"]:t for t in work["tasks"]}
    captures=defaultdict(list);identities=defaultdict(set);first_seen={}
    for r in prior_rounds:
        qp,sr=r["query_plan"],r["search_result"]
        if qp is None or sr is None:continue
        bound={(a["task_id"],a["alternative"]):a for a in qp["anchors"]}
        originally_ready={t["task_id"] for t in qp["workbench"]["review_queue"]}
        ready_requested={(a["task_id"],a["alternative"]) for a in qp.get("recheck_associations",[])
                         if a["task_id"] in originally_ready}
        # Routing was independently replayed by _prior_leads. A syntactically
        # nonempty response with only unsafe/rejected links is not a usable
        # clean recovery for this exact association.
        routes={(x["query_id"],x["task_id"],x["alternative"]):x
                for x in r["lead_routing"]["lead_routing"]}
        rejected=defaultdict(list)
        for lead in r["lead_routing"]["rejected_leads"]:
            if lead["reason"]=="UNSUPPORTED_OR_UNSAFE_URL":
                rejected[lead["query_id"]].append(lead["lead"])
        for query,row in zip(qp["queries"],sr["queries"]):
            meta=row.get("acquisition") or {}
            if meta.get("id"):
                identity=meta["id"];body=meta["result_fingerprint"]
                identities[identity].add((_fingerprint(meta["provider_key"]),body))
                k=(identity,body);at=_time(sr["captured_at"])
                first_seen[k]=min(first_seen.get(k,at),at)
            for a in query["associations"]:
                key=(a["task_id"],a["alternative"])
                if bound.get(key)==anchors.get(key) and _current_query_match(query,work,tasks,key,bound.get(key)):
                    route=routes[query["query_id"],*key]
                    usable=any(route.get(k) for k in ("selected_urls","remaining_urls","already_reviewed_urls"))
                    captures[key].append(dict(origin_round_fingerprint=r["round_fingerprint"],
                        search_fingerprint=sr["search_fingerprint"],query_id=query["query_id"],
                        phrase=query["phrase"],captured_at=sr["captured_at"],error=row["error"],
                        invalid_row_count=row["invalid_row_count"],overflow_count=row["overflow_count"],
                        returned_hits=len(row["hits"]),_usable_hit=usable, _explicit_ready_recheck=key in ready_requested,
                        _rejected_only=bool(row["hits"]) and not usable and rejected[query["query_id"]]==row["hits"],
                        _rejected_fingerprint=_fingerprint(row["hits"]) if row["hits"] and not usable and rejected[query["query_id"]]==row["hits"] else None,
                        acquisition_id=meta.get("id"),
                        acquisition_mode=meta.get("mode"),result_fingerprint=meta.get("result_fingerprint")))
    return captures,identities,first_seen


def _incomplete_captures(history,identities,first_seen,*,allow_clean_empty=False):
    """Keep partial-result attempts until distinct later usable clean acquisition.

    Caller-recorded chronology only. Cached replays, legacy unverified
    refreshes and globally conflicting acquisition identities cannot clear.
    """
    partial=[x for x in history if x["error"] is not None or x["invalid_row_count"] or x["overflow_count"]]
    if not partial:return []
    def observed_at(row):
        identity=row["acquisition_id"];at=_time(row["captured_at"])
        return first_seen.get((identity,row["result_fingerprint"]),at) if identity and len(identities[identity])==1 else at
    partial_ids={x["acquisition_id"] for x in partial}
    cutoff=max(observed_at(x) for x in partial)
    clean=any(x["acquisition_mode"]=="ACQUIRED" and x["acquisition_id"] not in partial_ids
              and len(identities[x["acquisition_id"]])==1
              and (x["_usable_hit"] or (allow_clean_empty and not x["returned_hits"]))
              and x["error"] is None and not x["invalid_row_count"] and not x["overflow_count"]
              and observed_at(x)>cutoff for x in history)
    return [] if clean else [{k:v for k,v in x.items() if not k.startswith("_")} for x in partial]


def _capture_attempt_rows(history,identities):
    """Preserve exact body/receipt provenance; count only nonconflicting IDs.

    Different bodies sharing one identity must never become one misleading
    attempt. Tagged no-ID identical bodies retain all source receipt refs.
    Input order is preserved for ordinary historical manifests.
    """
    groups={}
    for x in history:
        identity=x["acquisition_id"];fp=x["result_fingerprint"]
        group=(("acquisition",identity,fp) if identity else ("unobserved",x["query_id"],fp)
               if x["acquisition_mode"] is not None else ("receipt",x["search_fingerprint"],x["query_id"]))
        outcomes=[kind for kind,flag in (("TRANSPORT_ERROR",x["error"] is not None),
            ("INVALID_ROWS",x["invalid_row_count"]),("OVERFLOW",x["overflow_count"]),
            ("REJECTED_LEADS",x["_rejected_only"])) if flag]
        row=groups.setdefault(group,dict(origin_round_fingerprints=[],
            search_fingerprint=x["search_fingerprint"],query_id=x["query_id"],phrase=x["phrase"],
            captured_at=x["captured_at"],outcomes=outcomes or ["CLEAN_EMPTY"],
            **(dict(rejected_lead_count=x["returned_hits"],rejected_leads_fingerprint=x["_rejected_fingerprint"])
               if x["_rejected_only"] else {})))
        if x["origin_round_fingerprint"] not in row["origin_round_fingerprints"]:
            row["origin_round_fingerprints"].append(x["origin_round_fingerprint"])
        if x["acquisition_mode"] is not None:
            row.setdefault("acquisition_id",identity);row.setdefault("result_fingerprint",fp)
            modes=row.setdefault("acquisition_modes",[])
            if x["acquisition_mode"] not in modes:modes.append(x["acquisition_mode"])
            receipts=row.setdefault("origin_search_fingerprints",[])
            if x["search_fingerprint"] not in receipts:receipts.append(x["search_fingerprint"])
    rows=list(groups.values())
    observed={x["acquisition_id"] for x in rows if "ACQUIRED" in x.get("acquisition_modes",[])
              and x.get("acquisition_id") and len(identities[x["acquisition_id"]])==1}
    return rows,len(observed)


def _failed_ready_rechecks(capture_index,ready_keys):
    """One acquisition-aware history for all explicit READY failure classes.

    Cached/unobserved results do not clear a failed explicit check or consume
    a fresh invocation. Only a distinct, later, nonconflicting acquired clean
    usable/empty result supersedes it. Preserve every exact failure receipt,
    including no-lead failures, without inferring commercial evidence.
    """
    captures,identities,first_seen=capture_index
    holds=[]
    def observed_at(row):
        identity=row["acquisition_id"];at=_time(row["captured_at"])
        return first_seen.get((identity,row["result_fingerprint"]),at) if identity and len(identities[identity])==1 else at
    for key in ready_keys:
        history=[x for x in captures.get(key,[]) if x["_explicit_ready_recheck"]]
        failures=[x for x in history if x["error"] is not None or x["invalid_row_count"]
                  or x["overflow_count"] or x["_rejected_only"]]
        if not failures:continue
        failed_ids={x["acquisition_id"] for x in failures}
        cutoff=max(observed_at(x) for x in failures)
        recovery=any(x["acquisition_mode"]=="ACQUIRED" and x["acquisition_id"] not in failed_ids
            and len(identities[x["acquisition_id"]])==1
            and (x["_usable_hit"] or not x["returned_hits"])
            and x["error"] is None and not x["invalid_row_count"] and not x["overflow_count"]
            and observed_at(x)>cutoff for x in history)
        if recovery:continue
        rows,observed=_capture_attempt_rows(sorted(failures,key=lambda row:(_time(row["captured_at"]),row["search_fingerprint"])),identities)
        holds.append(dict(task_id=key[0],alternative=key[1],attempts=rows,
                    observed_route_invocations=observed,hold_reason="EXPLICIT_READY_RECHECK_RETRY_REQUIRED"))
    return holds


def _spent_disputed_queries(merged,work,anchors,capture_index,leads,changed_urls,explicit):
    """Stop only automatic repetition of exact, already-reviewed disputed leads.

    An active unresolved conflict remains a conflict. A fresh explicit anchor
    or source can still be supplied to ordinary research rounds; this does not
    mark a search exhaustive or permit any decision. Missing/partial/changed
    bodies and unattributed adverse findings never enter this hold. Keep
    incomplete exact captures separately retryable by explicit refresh.
    Capture chronology and acquisition identity remain untrusted scheduling
    inputs, not proof of omitted sources or actual independent acquisition.
    """
    if not merged or work.get("conflict_policy")!="FOCUS_NEW_CONFLICT_EVIDENCE":return [],[]
    active=_active_review_rows(merged)
    pending={(r["task_id"],p["alternative"]) for r in merged["unresolved"] for p in r["pending"]}
    # Only previously executed queries carrying the same exact literal anchor
    # qualify. Original rounds have already passed exact receipt replay.
    captures,identities,first_seen=capture_index
    queried={key:{(x["origin_round_fingerprint"],x["query_id"]) for x in history}
             for key,history in captures.items() if key in anchors}
    by_assoc=defaultdict(list)
    for row in leads:by_assoc[row["task_id"],row["alternative"]].append(row)
    result=[];incomplete=[]
    for task in work["next_tasks"]:
        if task["route"]!="RESOLVE_CONFLICT" or not _exact_local_conflict(task,active,_time(work["as_of"])):continue
        for alt in task["alternatives"]:
            key=(task["task_id"],alt);rows=active[key];known=by_assoc[key]
            if key in explicit or key in pending or not queried.get(key) or not rows or not known:continue
            states={n["classification"] for n in rows}
            if "CONTRADICTS" not in states or not states<={"SUPPORTS_CONTEXT","CONTRADICTS"}:continue
            versions=defaultdict(set)
            for n in rows:versions[n["url"]].add(n["text_sha256"])
            if any(len(v)!=1 for v in versions.values()) or set(versions).intersection(changed_urls):continue
            if not all(l["status"]=="BODY_ALREADY_REVIEWED" for l in known):continue
            if not any((src.get("origin_round_fingerprint"),src.get("query_id")) in queried[key]
                       and src.get("kind")=="RETAINED_SEARCH_LEAD" for l in known for src in l["sources"]):continue
            # A partial capture can contain a fully reviewed valid lead and
            # still omit unknown leads. Do not declare the exact query spent.
            # A later distinct acquired clean result can supersede that
            # transport problem for scheduling only; cached recaptures and
            # globally conflicting acquisition IDs cannot establish a retry occurred.
            partial=_incomplete_captures(captures[key],identities,first_seen)
            if partial:
                incomplete.append(dict(task_id=key[0],alternative=alt,attempts=partial,
                    hold_reason="INCOMPLETE_CONFLICT_SEARCH_REQUIRES_EXPLICIT_REFRESH_OR_NEW_QUERY"))
                continue
            result.append(dict(task_id=key[0],alternative=alt))
    return result,incomplete


def _spent_excluded_queries(merged,work,capture_index,leads,changed_urls,excluded):
    """Hold exact reviewed-out-of-scope leads; incomplete captures require
    explicit recovery rather than repeated automatic identical searches.
    """
    if not merged:return [],[]
    active=_active_review_rows(merged)
    pending={(r["task_id"],p["alternative"]) for r in merged["unresolved"] for p in r["pending"]}
    captures,identities,first_seen=capture_index
    by_assoc=defaultdict(list)
    for row in leads:by_assoc[row["task_id"],row["alternative"]].append(row)
    result=[];incomplete=[]
    for task in work["next_tasks"]:
        if task["route"]=="RESOLVE_CONFLICT":continue
        for a in task["alternatives"] or [None]:
            key=(task["task_id"],a);rows=active[key];known=by_assoc[key]
            history=captures[key]
            if key in excluded or key in pending or not history or not rows or not known:continue
            if {n["classification"] for n in rows}!={"OUT_OF_SCOPE"}:continue
            versions=defaultdict(set)
            for n in rows:versions[n["url"]].add(n["text_sha256"])
            if any(len(v)!=1 for v in versions.values()) or set(versions).intersection(changed_urls):continue
            if not all(l["status"]=="BODY_ALREADY_REVIEWED" and l["url"] in versions for l in known):continue
            # Require provenance from a visible returned hit of this exact
            # query, even if the original capture was partial.
            hit_origins={(x["origin_round_fingerprint"],x["query_id"]) for x in history if x["returned_hits"]}
            if not any((src.get("origin_round_fingerprint"),src.get("query_id")) in hit_origins
                       and src.get("kind")=="RETAINED_SEARCH_LEAD" for l in known for src in l["sources"]):continue
            reviewed_ids=sorted({n["review_id"] for n in rows})
            partial=_incomplete_captures(history,identities,first_seen)
            if partial:
                incomplete.append(dict(task_id=key[0],alternative=a,attempts=partial,
                    reviewed_exclusion_ids=reviewed_ids,
                    hold_reason="INCOMPLETE_EXCLUDED_SEARCH_REQUIRES_EXPLICIT_REFRESH_OR_NEW_QUERY"))
                continue
            # Preserve legacy mixed clean-empty behavior; do not infer
            # exhausted scope where a complete receipt returned no hits.
            if any(not x["returned_hits"] and x["error"] is None and not x["invalid_row_count"]
                   and not x["overflow_count"] for x in history):continue
            queried=[{k:x[k] for k in ("origin_round_fingerprint","query_id","search_fingerprint")}
                     for x in history if x["returned_hits"] and x["error"] is None
                     and not x["invalid_row_count"] and not x["overflow_count"]]
            if not queried:continue
            result.append(dict(task_id=key[0],alternative=a,attempts=queried,reviewed_exclusion_ids=reviewed_ids))
    return result,incomplete


def _clean_empty_capture(row):
    return not row["returned_hits"] and row["error"] is None and not row["invalid_row_count"] and not row["overflow_count"]


def _pending_keys(work):
    return {(t["task_id"],a) for t in work["next_tasks"] for a in t["alternatives"] or [None]}


def _colliding_capture(row,identities):
    return bool(row["acquisition_id"] and len(identities[row["acquisition_id"]])>1)


def _spent_empty_queries(work,capture_index,excluded):
    """Exact clean empty history can defer repetition, not the unknown.

    Globally conflicting route identity cannot be an ordinary empty receipt.
    Route it through explicit failure recovery instead of hiding the conflict.
    """
    captures,identities,_=capture_index;pending=_pending_keys(work)
    result=[]
    for key,history in captures.items():
        if key not in pending or key in excluded or not history:continue
        if all(_clean_empty_capture(x) and not _colliding_capture(x,identities) for x in history):
            rows=[{k:x[k] for k in ("origin_round_fingerprint","search_fingerprint","query_id","phrase","captured_at")} for x in history]
            result.append(dict(task_id=key[0],alternative=key[1],attempts=rows))
    return result


def _ready_recheck_keys(work,capture_index,excluded):
    """Exact previously requested READY associations that remain READY."""
    allowed={(t["task_id"],a) for t in work["review_queue"] for a in t["alternatives"] or [None]}
    return [key for key,rows in capture_index[0].items() if key in allowed and key not in excluded
            and any(x["_explicit_ready_recheck"] for x in rows)]


def _clean_no_lead_after_bad_capture(history,identities,first_seen):
    """Strictly newer distinct consistent acquired empty repairs transport only.

    Failed/colliding body chronology cannot be reset by replay timestamps;
    conflicting or no-ID lineage has no attributed acquisition chronology.
    Original commercial unknown and receipt provenance remain untouched.
    """
    bad=[x for x in history if _colliding_capture(x,identities) or not _clean_empty_capture(x)]
    if not bad:return False
    def observed_at(x):
        if _colliding_capture(x,identities) or not x["acquisition_id"]:
            return _time(x["captured_at"])
        return first_seen[(x["acquisition_id"],x["result_fingerprint"])]
    cutoff=max(observed_at(x) for x in bad)
    failed_ids={x["acquisition_id"] for x in bad}
    return any(x["acquisition_mode"]=="ACQUIRED" and x["acquisition_id"] not in failed_ids
        and not _colliding_capture(x,identities) and _clean_empty_capture(x)
        and observed_at(x)>cutoff for x in history)


def _spent_failed_searches(work,capture_index,excluded,*,include_refresh_candidates=False):
    """Bound automatic no-lead retries without spending conflicting IDs.

    Use the same replayed capture index as READY, conflict and exclusion
    recovery. A collision is an unresolved transport provenance defect, not
    a successful empty, two invocations, or permission to repeat endlessly.
    Preserve legitimate safe leads for the normal collection/review route.
    Legacy-only and ordinary noncolliding histories keep existing routing.
    """
    captures,identities,first_seen=capture_index;pending=_pending_keys(work)
    holds=[]
    for (t,a),history in captures.items():
        if (t,a) not in pending or (t,a) in excluded or not history:continue
        if any(x["returned_hits"] and not x["_rejected_only"] for x in history):continue
        collisions=[x for x in history if _colliding_capture(x,identities)]
        if not collisions and all(_clean_empty_capture(x) for x in history):continue
        rows,observed=_capture_attempt_rows(history,identities)
        tagged=[r for r in rows if "acquisition_modes" in r]
        if not tagged:
            if len(rows)>=2:holds.append(dict(task_id=t,alternative=a,attempts=rows))
            continue
        clean_after=_clean_no_lead_after_bad_capture(history,identities,first_seen)
        if collisions:
            # Retain exact conflicts even after clean acquisition.
            reason=("CLEAN_NO_LEAD_REFRESH_AFTER_ACQUISITION_CONFLICT" if clean_after
                    else "CONFLICTING_ACQUISITION_REQUIRES_EXPLICIT_REFRESH")
        elif clean_after:
            reason="CLEAN_NO_LEAD_REFRESH_AFTER_FAILURE"
        elif observed>=2:
            reason="DISTINCT_NO_LEAD_ACQUISITIONS_EXHAUSTED"
        elif any(len(r["origin_search_fingerprints"])>=2 and
                 any(m in ("CACHE_REPLAY","CACHE_UNOBSERVED") for m in r["acquisition_modes"]) for r in tagged):
            reason="CACHE_REPEATED_NEEDS_REFRESH"
        elif include_refresh_candidates:
            reason="EXPLICIT_RETRY_AVAILABLE"
        else:continue
        holds.append(dict(task_id=t,alternative=a,attempts=rows,
                          observed_route_invocations=observed,hold_reason=reason))
    return holds


def _retry_rotation_proposal(work,query_plan,retryable,*,ready_only=False,identities=None):
    """At most one bounded local rotation proposal, no provider invocation.

    Only already-selected all-retry literal groups with more *observed*
    nonconflicting invocations than a budget-deferred same-tier retry peer
    are candidates. Never rotate a mixed group containing untouched work,
    legacy/no-ID uncertainty, mixed pending/READY groups or unresolved identity collisions.
    The caller independently compares the resulting exact planner coverage.
    """
    if not query_plan:return None
    tasks={t["task_id"]:t for t in work["review_queue" if ready_only else "next_tasks"]}
    reasons=(("EXPLICIT_READY_RECHECK_RETRY_REQUIRED",) if ready_only else
        ("DISTINCT_NO_LEAD_ACQUISITIONS_EXHAUSTED","CACHE_REPEATED_NEEDS_REFRESH","EXPLICIT_RETRY_AVAILABLE"))
    rows={(h["task_id"],h["alternative"]):h for h in retryable
        if h["task_id"] in tasks and h.get("hold_reason") in reasons
        and h.get("observed_route_invocations",0)>0
        and all(a.get("acquisition_id") and a.get("acquisition_modes")
                and set(a["acquisition_modes"])<={"ACQUIRED","CACHE_REPLAY"}
                and (not ready_only or (identities is not None and len(identities.get(a["acquisition_id"],()))==1))
                for a in h["attempts"])}
    if len(rows)<2:return None
    counts={k:r["observed_route_invocations"] for k,r in rows.items()}
    def tier(key):return tasks[key[0]].get("priority","MATERIAL")
    def exact_ready(key,phrase):
        return not ready_only or (phrase is not None and any(
            _provider_phrase_key(a["phrase"])==_provider_phrase_key(phrase) for a in rows[key]["attempts"]))
    peers={(a["task_id"],a["alternative"]) for a in query_plan["deferred_associations"]
           if a["reason"]=="QUERY_BUDGET_DEFERRED" and (a["task_id"],a["alternative"]) in rows
           and exact_ready((a["task_id"],a["alternative"]),a.get("proposed_phrase"))}
    choices=[]
    for q in query_plan["queries"]:
        keys=[(a["task_id"],a["alternative"]) for a in q["associations"]]
        if not keys or any(k not in counts or not exact_ready(k,q.get("phrase")) for k in keys):continue
        lower={p for p in peers if any(tier(k)==tier(p) and counts[p]<counts[k] for k in keys)}
        if not lower or not all(any(tier(k)==tier(p) and counts[p]<counts[k] for p in lower) for k in keys):continue
        choices.append((max(counts[k] for k in keys),sum(counts[k] for k in keys),keys,lower))
    if not choices:return None
    _,_,keys,lower=max(choices,key=lambda c:c[:2])
    return dict(holds=[dict(task_id=k[0],alternative=k[1]) for k in keys],
        records=[rows[k] for k in keys],counts=counts,lower=lower,ready_only=ready_only)


def _rotation_comparison(work,before,after,proposal):
    """Accept only coverage nonreduction and less repeated eligible work."""
    if not after or before["query_policy"]!=after["query_policy"]:return None
    by_id={t["task_id"]:t for t in work["tasks"]}
    tiers=("BLOCKING","MATERIAL","LATER")
    def selected(qp):
        return {(a["task_id"],a["alternative"]) for q in qp["queries"] for a in q["associations"]}
    def score(keys):
        return [v for t in tiers for v in (len({k[0] for k in keys if by_id[k[0]].get("priority","MATERIAL")==t}),
                     sum(by_id[k[0]].get("priority","MATERIAL")==t for k in keys))]
    b,a=selected(before),selected(after)
    if proposal.get("ready_only"):
        # Preserve the exact pending selection, not merely its count; READY
        # checks are never permitted to displace ordinary unresolved work.
        ready={(x["task_id"],x["alternative"]) for x in before.get("recheck_associations",[])}
        if (before.get("recheck_associations")!=after.get("recheck_associations") or
                b-ready!=a-ready):return None
    bscore,ascore=score(b),score(a)
    before_work=sum(proposal["counts"].get(k,0) for k in b)
    after_work=sum(proposal["counts"].get(k,0) for k in a)
    if (len(after["queries"])<len(before["queries"]) or
            any(new<old for new,old in zip(ascore,bscore)) or
            not (a-b)&proposal["lower"] or after_work>=before_work):return None
    if before["query_policy"] in _RESIDUAL_QUERY_POLICIES:
        if before["residual_context"]["credited_associations"]!=after["residual_context"]["credited_associations"]:return None
        bc=before["query_allocation"]["priority_complete_score"];ac=after["query_allocation"]["priority_complete_score"]
        if any(new<old for new,old in zip(ac,bc)):return None
    return dict(temporary_deferred_retry_attempts=proposal["records"],
        baseline_selected_association_observed_invocation_sum=before_work,selected_association_observed_invocation_sum=after_work,
        baseline_priority_task_and_association_counts=bscore,priority_task_and_association_counts=ascore,
        newly_selected_less_attempted_associations=[dict(task_id=t,alternative=x) for t,x in
            sorted((a-b)&proposal["lower"],key=lambda k:(k[0],str(k[1])))],
        limitation=("Invocation-local rotation of selected exact explicit READY failed rechecks; " if proposal.get("ready_only") else
                    "Invocation-local rotation of selected exact no-lead retry groups; ")+
                    "summed per-association observed caller-recorded acquisition counts are scheduling inputs, not unique provider invocations, provider proof or decision quality. All original unknowns and independent review requirements remain.")


def _recorded_anchor_rows(prior_rounds,current_ids):
    """Separate actual recorded choices from bound automatic copies.

    Round hashes and exact plan replay already protect structural integrity,
    not identity/intent. A new bound round carries exact root selectors. An
    absent original is a per-association research prerequisite, not a new
    recorded choice. Legacy rounds remain caller-recorded and unclassified.
    """
    by_id={r["round_fingerprint"]:r for r in prior_rounds}
    plans={};markers={};history=[]
    for fid,r in by_id.items():
        if {t["task_id"] for t in r["workbench"]["tasks"]}!=current_ids:
            raise ValueError("changed execution questions require explicit new scope mapping")
        qp=r["query_plan"]
        if qp is not None:
            if r["search_result"] is None:_check(r["active_request"],qp,prior_waves=r["prior_waves"])
            history.append(qp["query_plan_fingerprint"])
        anchors={(a["task_id"],a["alternative"]):a for a in qp["anchors"]} if qp else {}
        plans[fid]=anchors
        marker=r.get("query_anchor_lineage")
        if marker is None:continue
        _fields(marker,("protocol","bound_progress_fingerprint","active_request_fingerprint","original_round_fingerprints",
                        "explicit_anchor_selections","anchors","lineage_fingerprint"))
        f=marker["bound_progress_fingerprint"];orig_ids=marker["original_round_fingerprints"]
        preimage={k:v for k,v in marker.items() if k not in ("bound_progress_fingerprint","lineage_fingerprint")}
        if (marker["protocol"]!="goal5_bound_query_anchor_lineage_v1" or not isinstance(f,str) or len(f)!=64
                or any(c not in "0123456789abcdef" for c in f) or not isinstance(marker["anchors"],list)
                or len(marker["anchors"])!=len(anchors) or marker["lineage_fingerprint"]!=_fingerprint(preimage)
                or marker["active_request_fingerprint"]!=_fingerprint(r["active_request"])
                or not isinstance(orig_ids,list) or not 1<=len(orig_ids)<=16
                or any(not isinstance(x,str) or len(x)!=64 or any(c not in "0123456789abcdef" for c in x) for x in orig_ids)
                or len(set(orig_ids))!=len(orig_ids) or fid in orig_ids):
            raise ValueError("exact bound anchor lineage commitment required")
        selections=marker["explicit_anchor_selections"]
        if not isinstance(selections,list) or len(selections)>len(anchors):
            raise ValueError("exact bound explicit anchor selection evidence required")
        selected={}
        for sel in selections:
            _fields(sel,("task_id","alternative","origin_round_fingerprint"))
            t,a,rid=sel["task_id"],sel["alternative"],sel["origin_round_fingerprint"]
            if (not isinstance(t,str) or (a is not None and not isinstance(a,str)) or not isinstance(rid,str)
                    or (t,a) not in anchors or (t,a) in selected or rid not in orig_ids):
                raise ValueError("invalid exact bound explicit anchor selection")
            selected[t,a]=rid
        lines={}
        for line in marker["anchors"]:
            _fields(line,("task_id","alternative","kind","origins"))
            t,a=line["task_id"],line["alternative"]
            if not isinstance(t,str) or (a is not None and not isinstance(a,str)):
                raise ValueError("invalid anchor lineage association")
            key=(t,a);origins=line["origins"]
            if (key not in anchors or key in lines or line["kind"] not in ("CARRIED_RECORDED_ANCHOR","EXPLICIT_SELECTED_ORIGINAL_ANCHOR")
                    or not isinstance(origins,list) or not 1<=len(origins)<=16 or
                    (line["kind"]=="EXPLICIT_SELECTED_ORIGINAL_ANCHOR" and len(origins)!=1)):
                raise ValueError("lineage must match original literal association")
            seen=set()
            for origin in origins:
                _fields(origin,("origin_round_fingerprint","query_plan_fingerprint","as_of"))
                rid=origin["origin_round_fingerprint"];qid=origin["query_plan_fingerprint"]
                if (not isinstance(rid,str) or not isinstance(qid,str) or len(rid)!=64 or len(qid)!=64
                        or any(c not in "0123456789abcdef" for c in rid+qid) or rid==fid or rid in seen
                        or rid not in orig_ids or _time(origin["as_of"])>_time(r["active_request"]["as_of"])):
                    raise ValueError("invalid exact anchor lineage root")
                seen.add(rid)
            if line["kind"]=="EXPLICIT_SELECTED_ORIGINAL_ANCHOR":
                if selected.pop(key,None)!=origins[0]["origin_round_fingerprint"]:
                    raise ValueError("explicit recorded anchor must match exact bound selector")
            elif key in selected:raise ValueError("carried anchor cannot claim an explicit selector")
            lines[key]=line
        if selected:raise ValueError("unmatched bound explicit selector")
        markers[fid]=lines
    # Resolve explicit recorded roots recursively; carries are never roots.
    # Missing exact records remain visible, even if another candidate exists.
    memo={}
    def verify(fid,key,stack):
        marker=markers.get(fid,{}).get(key)
        if marker is None:return []
        if (fid,key) in memo:return memo[fid,key]
        if fid in stack:raise ValueError("cyclic anchor lineage")
        missing=[]
        for origin in marker["origins"]:
            rid=origin["origin_round_fingerprint"]
            if rid not in by_id:
                missing.append(dict(task_id=key[0],alternative=key[1],copy_round_fingerprint=fid,
                    copied_anchor_fingerprint=_fingerprint(plans[fid][key]),**origin));continue
            original=by_id[rid];qp=original["query_plan"]
            if (not qp or qp["query_plan_fingerprint"]!=origin["query_plan_fingerprint"]
                    or original["active_request"]["as_of"]!=origin["as_of"]
                    or plans[rid].get(key)!=plans[fid][key]
                    or markers.get(rid,{}).get(key,{}).get("kind")=="CARRIED_RECORDED_ANCHOR"):
                raise ValueError("anchor lineage does not match exact recorded original")
            missing.extend(verify(rid,key,stack|{fid}))
        memo[fid,key]=missing;return missing
    records=defaultdict(list);missing=[];copies=[]
    for fid,r in by_id.items():
        qp=r["query_plan"]
        for key,a in plans[fid].items():
            line=markers.get(fid,{}).get(key)
            gaps=verify(fid,key,set())
            for row in gaps:
                if row not in missing:missing.append(row)
            if line and line["kind"]=="CARRIED_RECORDED_ANCHOR":
                copies.append(dict(copy_round_fingerprint=fid,**line));continue
            if gaps:continue
            records[key].append(dict(anchor=a,origin_round_fingerprint=fid,
                query_plan_fingerprint=qp["query_plan_fingerprint"],as_of=r["active_request"]["as_of"]))
    return records,history,missing,copies


def _select_original_anchors(records,selections):
    """Retain all changed literal originals; use recorded chronology only.

    Caller-supplied research as_of is not authenticated owner intent. Legacy
    rounds may contain copied anchors. Equal recorded times with distinct
    latest variants are ambiguous; an exact supplied original can resolve
    that association without a new external search. Unchanged anchors retain
    their existing shape. No evidence or authority decision is made here.
    """
    selections=[] if selections is None else selections
    if not isinstance(selections,list) or len(selections)>512:
        raise ValueError("bounded exact original anchor selections required")
    chosen={}
    for item in selections:
        _fields(item,("task_id","alternative","origin_round_fingerprint"))
        t,a,f=item["task_id"],item["alternative"],item["origin_round_fingerprint"]
        if not isinstance(t,str) or (a is not None and not isinstance(a,str)) or not isinstance(f,str) or (t,a) in chosen:
            raise ValueError("unique exact original anchor selection required")
        chosen[t,a]=f
    anchors={};changes=[];ambiguous=set();lineages=[]
    for key,rows in records.items():
        variants={_fingerprint(r["anchor"]) for r in rows}
        rows=sorted(rows,key=lambda r:(_time(r["as_of"]),r["origin_round_fingerprint"]))
        if len(variants)==1:
            latest=_time(rows[-1]["as_of"]);selected=[r for r in rows if _time(r["as_of"])==latest]
            anchors[key]=rows[0]["anchor"]
            lineages.append(dict(task_id=key[0],alternative=key[1],kind="CARRIED_RECORDED_ANCHOR",
                origins=[{k:v for k,v in r.items() if k!="anchor"} for r in selected]));continue
        selected=[]
        if key in chosen:
            origin=chosen.pop(key)
            selected=[r for r in rows if r["origin_round_fingerprint"]==origin]
            if len(selected)!=1:raise ValueError("selected anchor must match an exact changed original association")
            status="EXPLICIT_ORIGINAL_ANCHOR_SELECTED"
        else:
            latest=_time(rows[-1]["as_of"])
            latest_rows=[r for r in rows if _time(r["as_of"])==latest]
            if len({_fingerprint(r["anchor"]) for r in latest_rows})==1:
                selected=latest_rows;status="LATEST_UNAMBIGUOUS_RECORDED_ANCHOR"
            else:
                ambiguous.add(key);status="AMBIGUOUS_EXPLICIT_ANCHOR_SELECTION_REQUIRED"
        if selected:
            anchors[key]=selected[0]["anchor"]
            lineages.append(dict(task_id=key[0],alternative=key[1],kind=("EXPLICIT_SELECTED_ORIGINAL_ANCHOR" if status=="EXPLICIT_ORIGINAL_ANCHOR_SELECTED" else "CARRIED_RECORDED_ANCHOR"),
                origins=[{k:v for k,v in r.items() if k!="anchor"} for r in selected]))
        changes.append(dict(task_id=key[0],alternative=key[1],selection_status=status,candidates=rows,
            selected_origin_round_fingerprints=[r["origin_round_fingerprint"] for r in selected]))
    if chosen:raise ValueError("selection must match a changed original literal anchor")
    return anchors,changes,ambiguous,lineages


def prepare_query_progress(request,waves,prior_rounds,*,max_queries,max_urls_per_association,
                           max_unique_urls,max_fresh_reads=None,retry_failed=False,anchor_selections=None,retry_failed_searches=False,continuation_allocation_policy=_LEGACY_POLICY,fresh_allocation_policy=_LEGACY_POLICY):
    return _prepare_query_progress(request,waves,prior_rounds,max_queries=max_queries,
        max_urls_per_association=max_urls_per_association,max_unique_urls=max_unique_urls,
        max_fresh_reads=max_fresh_reads,retry_failed=retry_failed,anchor_selections=anchor_selections,retry_failed_searches=retry_failed_searches,
        continuation_allocation_policy=continuation_allocation_policy,fresh_allocation_policy=fresh_allocation_policy)[0]

def _prepare_query_progress(request,waves,prior_rounds,*,max_queries,max_urls_per_association,
                           max_unique_urls,max_fresh_reads=None,retry_failed=False,anchor_selections=None,retry_failed_searches=False,continuation_allocation_policy=_LEGACY_POLICY,fresh_allocation_policy=_LEGACY_POLICY):
    if type(retry_failed_searches) is not bool:raise ValueError("explicit boolean failed search retry flag required")
    if type(max_queries) is not int or not 1<=max_queries<=36:
        raise ValueError("explicit bounded query budget required")
    if not isinstance(prior_rounds,list) or not 1<=len(prior_rounds)<=16:
        raise ValueError("explicit original rounds and literal anchor history required")
    budgets=dict(max_urls_per_association=max_urls_per_association,max_unique_urls=max_unique_urls,
                 max_fresh_reads=max_fresh_reads,retry_failed=retry_failed)
    if fresh_allocation_policy not in (_LEGACY_POLICY,*_RESIDUAL_QUERY_POLICIES):
        raise ValueError("explicit supported fresh-query allocation policy required")
    if continuation_allocation_policy not in (_LEGACY_POLICY,_RESIDUAL_POLICY,_RESIDUAL_EXCHANGE_POLICY):
        raise ValueError("explicit supported prior-lead continuation allocation policy required")
    if continuation_allocation_policy in (_RESIDUAL_POLICY,_RESIDUAL_EXCHANGE_POLICY):
        budgets["allocation_policy"]=continuation_allocation_policy
    bound,old,validated,_,_=_prepare_continuation(request,waves,prior_rounds,budgets,multi=True)
    plan=bound["continuation"];work=old["work"];merged=old["merged"]
    current_ids={t["task_id"] for t in work["tasks"]}
    records,query_history,missing,copies=_recorded_anchor_rows(prior_rounds,current_ids)
    if not query_history:raise ValueError("at least one exact prior query plan required")
    # A missing copied root cannot change the choice if a separate exact
    # recorded original already supplies the identical sole literal variant.
    # Preserve missing provenance, but do not hold unrelated/identical work.
    unresolved_lineage=defaultdict(set)
    for row in missing:unresolved_lineage[row["task_id"],row["alternative"]].add(row["copied_anchor_fingerprint"])
    missing_keys={k for k,variants in unresolved_lineage.items()
                  if not records.get(k) or {_fingerprint(r["anchor"]) for r in records[k]}!=variants or len(variants)!=1}
    anchors,changes,ambiguous,lineages=_select_original_anchors({k:v for k,v in records.items() if k not in missing_keys},anchor_selections)
    explicit={}
    for row in plan["origin_deferrals"]:
        if not row["resumed"]:
            key=(row["task_id"],row["alternative"])
            explicit[key]=dict(task_id=key[0],alternative=key[1])
    result=dict(protocol="goal5_retained_query_progress_v1",request_fingerprint=_fingerprint(request),
        history_fingerprint=_fingerprint(validated[0]),original_round_fingerprints=plan["prior_round_fingerprints"],
        original_query_fingerprints=query_history,original_literal_anchors=list(anchors.values()),
        explicit_deferrals=list(explicit.values()),continuation=bound,
        source_context_authenticated=False,execution_authorized=False,authority=NOT_AUTHORIZED)
    if continuation_allocation_policy in (_RESIDUAL_POLICY,_RESIDUAL_EXCHANGE_POLICY):
        # Exact options are needed to reproduce the nested retained-route
        # manifest. Do not change the fresh query/lead policy or imply that
        # a residual transport score is source or decision authentication.
        result["continuation_allocation_policy"]=continuation_allocation_policy
        result["continuation_options"]=budgets
    if fresh_allocation_policy in _RESIDUAL_QUERY_POLICIES:result["fresh_allocation_policy"]=fresh_allocation_policy
    if retry_failed_searches:result["retry_failed_searches"]=True
    if lineages:result["selected_literal_anchor_origins"]=lineages
    if copies:result["carried_literal_anchor_origins"]=copies
    if missing:result["missing_literal_anchor_origins"]=missing
    if lineages or copies or missing:
        result["query_anchor_lineage_limitation"]="Bound copy lineage commitment and exact original references are structurally checked, not full manifest replay or authenticated identity/intent. Unmarked legacy/ordinary rounds cannot distinguish copies from caller choices. An explicit selection persists in a returned bound round only when its association is present in that query plan."
    if changes:
        result["literal_anchor_changes"]=changes
        result["literal_anchor_selection_limitation"]="Original as_of is caller-recorded chronology, not authenticated owner intent or source freshness. Exact original selections only."
    prepared=None
    pending_prior=[r for r in plan["leads"] if r["status"] not in _PROGRESS_CLEAR]
    # A known failed read awaiting an explicit retry must not force a
    # redundant query or hold unrelated unknowns. Other retained work still
    # takes priority. This route carries only invocation-local query holds.
    failed_only=bool(pending_prior) and all(r["status"]=="FAILED_READ_EXPLICIT_RETRY_REQUIRED" for r in pending_prior)
    if plan["directives"] or plan.get("retained_review_plan",{}).get("batches") or (pending_prior and not failed_only):
        # Do not start a redundant new query while exact earlier leads still
        # need a read, review, retry permission, or another budget.
        action=bound["next_action"]
        if action=="REVIEW_DEFERRED_TASKS_AND_CONTEXT" and pending_prior:
            action="REVIEW_PRIOR_LEAD_BLOCKERS"
        result.update(next_action=action,round_preview=bound["round_preview"],next_round_options=None,
                      temporarily_reused_anchors=[],pending_prior_leads=pending_prior)
    else:
        body_index=_retained_body_index(validated,merged) if merged else ({},set())
        covered={(a["task_id"],a["alternative"]) for a in _covered_associations(merged,work,changed_urls=body_index[1])}
        pending={t["task_id"] for t in work["next_tasks"]}
        skipped=[a for k,a in anchors.items() if k in covered]
        active=[a for k,a in anchors.items() if k not in covered and k[0] in pending]
        # Only old exact literal anchors are carried. Covered anchors are
        # omitted, never made permanent deferrals, so expiry or changed body
        # in later validated waves can re-open them using the original round.
        options=dict(max_queries=max_queries,max_urls_per_association=max_urls_per_association,
            max_unique_urls=max_unique_urls,anchors=active,defer_associations=list(explicit.values()),
            max_fresh_reads=max_fresh_reads,query_policy=fresh_allocation_policy if fresh_allocation_policy in _RESIDUAL_QUERY_POLICIES else "BOUNDED_PRIORITY_TASK_COVERAGE",
            lead_policy=fresh_allocation_policy if fresh_allocation_policy in _RESIDUAL_QUERY_POLICIES else _LEGACY_POLICY)
        temporary=[]
        if failed_only:
            keys={(r["task_id"],r["alternative"]) for r in pending_prior}
            temporary=[dict(task_id=t,alternative=a) for t,a in sorted(keys,key=lambda k:(k[0],str(k[1])))]
        capture_index=_exact_query_captures(work,anchors,prior_rounds)
        clean_conflict_holds,incomplete_conflicts=_spent_disputed_queries(merged,work,anchors,capture_index,plan["leads"],body_index[1],explicit)
        incomplete_conflict_holds=[] if retry_failed_searches else incomplete_conflicts
        conflict_holds=clean_conflict_holds+[dict(task_id=x["task_id"],alternative=x["alternative"]) for x in incomplete_conflict_holds]
        excluded=set(explicit)|covered|{(x["task_id"],x["alternative"]) for x in temporary+conflict_holds}
        anchor_keys=ambiguous-excluded
        anchor_holds=[dict(task_id=t,alternative=a) for t,a in sorted(anchor_keys,key=lambda k:(k[0],str(k[1]))) if t in pending]
        lineage_holds=[dict(task_id=t,alternative=a) for t,a in sorted(missing_keys-excluded,key=lambda k:(k[0],str(k[1]))) if t in pending]
        excluded_queries,incomplete_excluded=_spent_excluded_queries(merged,work,capture_index,plan["leads"],body_index[1],excluded|ambiguous|missing_keys)
        incomplete_exclusion_holds=[] if retry_failed_searches else incomplete_excluded
        exclusion_holds=[dict(task_id=x["task_id"],alternative=x["alternative"]) for x in excluded_queries+incomplete_exclusion_holds]
        excluded|={(x["task_id"],x["alternative"]) for x in exclusion_holds}
        empty=_spent_empty_queries(work,capture_index,excluded|ambiguous|missing_keys)
        empty_holds=[dict(task_id=x["task_id"],alternative=x["alternative"]) for x in empty]
        failed_excluded=excluded|ambiguous|missing_keys|{(x["task_id"],x["alternative"]) for x in empty_holds}
        # Reviewed-ready query checks are opt-in. Keep a failed explicit
        # check visible, but never add READY scope to an ordinary new search.
        ready_excluded=set(explicit)|ambiguous|missing_keys|{(x["task_id"],x["alternative"])
            for x in temporary+conflict_holds+exclusion_holds+empty_holds}
        ready_keys=_ready_recheck_keys(work,capture_index,ready_excluded)
        prior_failed_searches=_spent_failed_searches(
            work,capture_index,failed_excluded,
            include_refresh_candidates=retry_failed_searches)
        prior_failed_searches+=_failed_ready_rechecks(capture_index,ready_keys)
        ready_failures=[x for x in prior_failed_searches if x.get("hold_reason")=="EXPLICIT_READY_RECHECK_RETRY_REQUIRED"]
        retry_ready={(x["task_id"],x["alternative"]) for x in ready_failures} if retry_failed_searches else set()
        if retry_ready:
            options["recheck_associations"]=[dict(task_id=t,alternative=a) for t,a in sorted(retry_ready,key=lambda k:(k[0],str(k[1])))]
            options["anchors"] += [a for k,a in anchors.items() if k in retry_ready and a not in options["anchors"]]
        # A successful distinct clean no-lead refresh repaired transport,
        # not the commercial unknown. Keep that association deferred under
        # the global failure-retry flag so it cannot starve unresolved peers.
        # An explicit ordinary new query/source remains available.
        recovered_no_lead_holds=[x for x in prior_failed_searches if
            x.get("hold_reason") in _RECOVERED_NO_LEAD_REASONS]
        retryable_failed_searches=[x for x in prior_failed_searches if x not in recovered_no_lead_holds]
        failed_searches=recovered_no_lead_holds if retry_failed_searches else prior_failed_searches
        failed_search_holds=[dict(task_id=x["task_id"],alternative=x["alternative"]) for x in failed_searches
                             if x not in ready_failures]
        prepared=_prepare_with_projection(merged,request,validated,[],temporary,conflict_holds,empty_holds,anchor_holds,lineage_holds,failed_search_holds,exclusion_holds,**options)
        rotation=None
        if retry_failed_searches:
            proposal=_retry_rotation_proposal(work,prepared["query_plan"],retryable_failed_searches)
            if proposal is None and ready_failures:
                proposal=_retry_rotation_proposal(work,prepared["query_plan"],ready_failures,
                    ready_only=True,identities=capture_index[1])
            if proposal:
                candidate=_prepare_with_projection(merged,request,validated,[],temporary,conflict_holds,empty_holds,
                    anchor_holds,lineage_holds,failed_search_holds+proposal["holds"],exclusion_holds,**options)
                rotation=_rotation_comparison(work,prepared["query_plan"],candidate["query_plan"],proposal)
                if rotation:
                    prepared=candidate
                    result["retry_rotation"]=rotation
        preview=_preview_prepared(prepared,validated)
        action=preview["next_action"]
        if temporary:
            # This bound path is the only way to reproduce temporary holds;
            # don't emit ordinary options that would mistake them for an
            # owner-supplied permanent deferral. Keep original failure rows.
            if not preview["search_phrases"]:
                action="REVIEW_PRIOR_LEAD_BLOCKERS";prepared=None
            result["temporary_prior_query_holds"]=temporary
        if clean_conflict_holds:
            result["temporary_conflict_query_holds"]=clean_conflict_holds
            if not preview["search_phrases"] and not temporary:
                action="SUPPLY_NEW_EXACT_CONFLICT_QUERY_OR_SOURCE";prepared=None
        if incomplete_conflict_holds:
            result["temporary_incomplete_conflict_query_holds"]=incomplete_conflict_holds
            if not preview["search_phrases"] and not temporary:
                action="RETRY_EXACT_FAILED_SEARCH_OR_NEW_QUERY";prepared=None
        if retry_failed_searches and incomplete_conflicts:
            result["explicit_incomplete_conflict_retry_candidates"]=incomplete_conflicts
        if lineage_holds:
            result["temporary_missing_anchor_lineage_holds"]=lineage_holds
            if action=="REVIEW_DEFERRED_TASKS_AND_CONTEXT" and not temporary and not conflict_holds:
                action="SUPPLY_EXACT_ORIGINAL_ANCHOR_LINEAGE";prepared=None
        if anchor_holds:
            result["temporary_ambiguous_anchor_query_holds"]=anchor_holds
            if action=="REVIEW_DEFERRED_TASKS_AND_CONTEXT" and not temporary and not conflict_holds:
                action="SELECT_EXACT_ORIGINAL_LITERAL_ANCHOR";prepared=None
        if empty:
            result["temporary_empty_query_holds"]=empty
            if action=="REVIEW_DEFERRED_TASKS_AND_CONTEXT" and not temporary and not conflict_holds:
                action="SUPPLY_NEW_EXACT_QUERY_OR_SOURCE_OR_EXPLICIT_REFRESH";prepared=None
        if excluded_queries:
            result["temporary_excluded_query_holds"]=excluded_queries
            if action=="REVIEW_DEFERRED_TASKS_AND_CONTEXT":
                action="SUPPLY_NEW_EXACT_QUERY_OR_SOURCE_OR_EXPLICIT_REFRESH";prepared=None
        if incomplete_exclusion_holds:
            result["temporary_incomplete_excluded_query_holds"]=incomplete_exclusion_holds
            if not preview["search_phrases"] and action in ("REVIEW_DEFERRED_TASKS_AND_CONTEXT","SUPPLY_NEW_EXACT_QUERY_OR_SOURCE_OR_EXPLICIT_REFRESH"):
                action="RETRY_EXACT_FAILED_SEARCH_OR_NEW_QUERY";prepared=None
        if retry_failed_searches and incomplete_excluded:
            result["explicit_incomplete_excluded_retry_candidates"]=incomplete_excluded
        if failed_searches:
            result["temporary_failed_search_query_holds"]=failed_searches
            if (action=="REVIEW_DEFERRED_TASKS_AND_CONTEXT" or
                    (ready_failures and action=="SUPPLY_NEW_EXACT_QUERY_OR_SOURCE_OR_EXPLICIT_REFRESH"
                     and not preview["search_phrases"])):
                action=("SUPPLY_NEW_EXACT_QUERY_OR_SOURCE_OR_EXPLICIT_REFRESH" if
                        all(x in recovered_no_lead_holds for x in failed_searches)
                        else "RETRY_EXACT_FAILED_SEARCH_OR_NEW_QUERY");prepared=None
        result.update(next_action=action,round_preview=preview,next_round_options=None if temporary or conflict_holds or empty or anchor_holds or lineage_holds or failed_searches or exclusion_holds or rotation else options,
                      temporarily_reused_anchors=skipped,pending_prior_leads=pending_prior if temporary else [])
        qp=preview["query_plan"]
        if retry_failed_searches and action=="IMPORT_EXACT_SEARCH_RESULT" and qp:
            # Only the exact selected previously held association/query can
            # bypass cache. Legacy no-lead holds keep their prior behavior;
            # incomplete conflict/exclusion captures require a distinct fresh receipt.
            held={(h["task_id"],h["alternative"],_provider_phrase_key(row["phrase"])) for h in retryable_failed_searches+incomplete_conflicts+incomplete_excluded
                  if "hold_reason" in h for row in h["attempts"]}
            refresh_ids=[q["query_id"] for q in qp["queries"] if any(
                (a["task_id"],a["alternative"],_provider_phrase_key(q["phrase"])) in held for a in q["associations"])]
            if refresh_ids:result["explicit_search_refresh_query_ids"]=refresh_ids
        if action=="IMPORT_EXACT_SEARCH_RESULT" and qp and qp["anchors"]:
            by_key={(r["task_id"],r["alternative"]):r for r in lineages}
            lines=[]
            for a in qp["anchors"]:
                key=(a["task_id"],a["alternative"])
                if key not in by_key:raise ValueError("exact selected anchor lineage missing before transport")
                lines.append(by_key[key])
            included={(r["task_id"],r["alternative"]) for r in lines}
            selected=[sel for sel in (anchor_selections or []) if (sel["task_id"],sel["alternative"]) in included]
            lineage=dict(protocol="goal5_bound_query_anchor_lineage_v1",
                active_request_fingerprint=_fingerprint(preview["active_request"]),original_round_fingerprints=plan["prior_round_fingerprints"],
                explicit_anchor_selections=selected,anchors=lines)
            # Literal selected origin rows belong to the caller. Commit the
            # checked lineage privately before any search/source callback,
            # rather than let a callback rewrite the already agreed origin.
            from execution_workbench_round import _isolate
            lineage=_isolate(lineage)
            result["bound_query_anchor_lineage"]=dict(lineage,lineage_fingerprint=_fingerprint(lineage))
    return dict(result,progress_fingerprint=_fingerprint(result)),prepared,validated

def _capture_bound_query_search(request,waves,prior_rounds,*,expected_fingerprint,max_queries,
                         max_urls_per_association,max_unique_urls,max_fresh_reads=None,retry_failed=False,anchor_selections=None,retry_failed_searches=False,
                         continuation_allocation_policy=_LEGACY_POLICY,fresh_allocation_policy=_LEGACY_POLICY,search_reader=None,search_result=None,
                         search_capture_origin="CALLER_SUPPLIED_SEARCH_READER"):
    manifest,prepared,validated=_prepare_query_progress(request,waves,prior_rounds,
        max_queries=max_queries,max_urls_per_association=max_urls_per_association,max_unique_urls=max_unique_urls,
        max_fresh_reads=max_fresh_reads,retry_failed=retry_failed,anchor_selections=anchor_selections,retry_failed_searches=retry_failed_searches,
        continuation_allocation_policy=continuation_allocation_policy,fresh_allocation_policy=fresh_allocation_policy)
    if manifest["progress_fingerprint"]!=expected_fingerprint:
        raise ValueError("stale or changed query progression preview")
    if prepared is None or manifest["next_action"]!="IMPORT_EXACT_SEARCH_RESULT":
        raise ValueError("query progression has no exact pending search; use retained route")
    if (search_reader is None)==(search_result is None):
        raise ValueError("one explicit search reader or exact imported receipt required")
    refresh_ids=manifest.get("explicit_search_refresh_query_ids",[])
    if search_result is None:
        search_result=_search_prepared(prepared,reader=search_reader,capture_origin=search_capture_origin,refresh_query_ids=refresh_ids)
    if refresh_ids:
        # Imports and caller transports are both untrusted. Refuse reuse of any
        # already retained route ID as proof of the requested new invocation.
        old_ids={row["acquisition"]["id"] for r in prior_rounds if r["search_result"]
                 for row in r["search_result"]["queries"] if row.get("acquisition")}
        rows=search_result.get("queries",[]) if isinstance(search_result,dict) else []
        new_ids=defaultdict(list)
        for r in rows:
            if isinstance(r,dict) and isinstance(r.get("acquisition"),dict) and isinstance(r["acquisition"].get("id"),str):
                new_ids[r["acquisition"]["id"]].append(r["acquisition"])
        for qid in refresh_ids:
            matches=[r for r in rows if isinstance(r,dict) and r.get("query_id")==qid]
            if len(matches)!=1:raise ValueError("exact refresh receipt query required")
            row=matches[0];meta=row.get("acquisition")
            if meta is None and row.get("error") and row.get("hits")==[]:
                # Preserve a failed transport as unresolved, never a fresh hit.
                continue
            if (not isinstance(meta,dict) or meta.get("mode")!="ACQUIRED" or
                    not isinstance(meta.get("id"),str) or meta["id"] in old_ids):
                raise ValueError("explicit refresh requires a distinct route invocation receipt")
            related=new_ids[meta["id"]]
            if (sum(m.get("mode")=="ACQUIRED" for m in related)!=1 or
                    any(m.get("provider_key")!=meta.get("provider_key") or
                        m.get("result_fingerprint")!=meta.get("result_fingerprint") for m in related)):
                raise ValueError("conflicting explicit refresh acquisition identity")
    _attach_result(prepared,search_result,max_urls_per_association,max_unique_urls)
    return manifest,prepared,validated,search_result


def _bound_search_checkpoint(manifest,prepared,validated,search_result,cache=None):
    from execution_workbench_round import _isolate
    result=dict(protocol="goal5_bound_query_search_checkpoint_v1",
        progress_fingerprint=manifest["progress_fingerprint"],search_result=search_result,
        round_preview=_preview_prepared(prepared,validated,cache),
        source_context_authenticated=False,execution_authorized=False,authority=NOT_AUTHORIZED)
    # Both intentional capture and pending-error recovery must retain the
    # checked receipt/preview without sharing mutable caller-owned inputs.
    result=_isolate(result)
    return dict(result,checkpoint_fingerprint=_fingerprint(result))


def capture_query_progress_search(request,waves,prior_rounds,**options):
    """Capture or replay exact scoped search, then expose page prerequisites.

    No page collection or semantic review. Preserve this search receipt and
    supply it to start_query_progress rather than running the search again.
    """
    return _bound_search_checkpoint(*_capture_bound_query_search(request,waves,prior_rounds,**options))


def start_query_progress(request,waves,prior_rounds,*,expected_fingerprint,max_queries,
                         max_urls_per_association,max_unique_urls,max_fresh_reads=None,retry_failed=False,anchor_selections=None,retry_failed_searches=False,
                         continuation_allocation_policy=_LEGACY_POLICY,fresh_allocation_policy=_LEGACY_POLICY,search_reader=None,source_reader=None,search_result=None,
                         search_capture_origin="CALLER_SUPPLIED_SEARCH_READER",
                         source_capture_origin="CALLER_SUPPLIED_READER"):
    """Run only the exact current approved-by-caller transport preview."""
    manifest,prepared,validated,search_result=_capture_bound_query_search(request,waves,prior_rounds,
        expected_fingerprint=expected_fingerprint,max_queries=max_queries,max_urls_per_association=max_urls_per_association,
        max_unique_urls=max_unique_urls,max_fresh_reads=max_fresh_reads,retry_failed=retry_failed,
        anchor_selections=anchor_selections,retry_failed_searches=retry_failed_searches,
        continuation_allocation_policy=continuation_allocation_policy,fresh_allocation_policy=fresh_allocation_policy,search_reader=search_reader,
        search_result=search_result,search_capture_origin=search_capture_origin)
    if source_reader is None and prepared["picked"] and search_result is None:
        checkpoint=_bound_search_checkpoint(manifest,prepared,validated,search_result)
        if checkpoint["round_preview"]["fresh_source_urls"]:
            raise SearchReceiptPending(checkpoint)
    # Carry exact lineage verbatim, never synthesize a new choice.
    lineage=manifest.get("bound_query_anchor_lineage")
    # The bound search above is already completed and attached. The second
    # stage is collection-only, not another acquisition using consumed keys.
    round_=_finish_start(prepared,validated,search_result,max_urls_per_association,max_unique_urls,
                         None,source_reader,search_capture_origin,source_capture_origin,
                         search_checkpoint=lambda p,v,c:_bound_search_checkpoint(manifest,p,v,p["search_result"],c))
    if lineage:
        round_["query_anchor_lineage"]=dict(lineage,bound_progress_fingerprint=manifest["progress_fingerprint"])
        round_["round_fingerprint"]=_fingerprint({k:v for k,v in round_.items() if k!="round_fingerprint"})
    return round_

