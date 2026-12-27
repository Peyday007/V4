"""Prepare next research query wave from immutable, explicitly supplied rounds.

Preserve literal query choices, not a perpetual fresh-search override.
Use existing original-lead and exact retained-review routing first. A reused
anchor may be deferred only while its own exact supported context is active
and uncontested. Keep the original rounds to reopen expired/changed context.
No readers, inferred evidence, or execution authority.
"""
from collections import defaultdict
from execution_intelligence import _fingerprint,_time,NOT_AUTHORIZED
from execution_workbench_continuation import _prepare_continuation
from execution_workbench_round import _covered_associations,_active_review_rows,_exact_local_conflict,_prepare_with_projection,_preview_prepared,_finish_start,_attach_result
from execution_workbench_cache import _retained_body_index

_PROGRESS_CLEAR={"BODY_ALREADY_REVIEWED","ACTIVE_CONTEXT_PRESENT",
                 "CURRENT_TASK_DEFERRED_OR_CHANGED","EXPLICIT_DEFERRAL_RETAINED"}

def _spent_disputed_queries(merged,work,anchors,prior_rounds,leads,changed_urls,explicit):
    """Stop only automatic repetition of exact, already-reviewed disputed leads.

    An active unresolved conflict remains a conflict. A fresh explicit anchor
    or source can still be supplied to ordinary research rounds; this does not
    mark a search exhaustive or permit any decision. Missing/partial/changed
    bodies and unattributed adverse findings never enter this hold.
    """
    if not merged or work.get("conflict_policy")!="FOCUS_NEW_CONFLICT_EVIDENCE":return []
    active=_active_review_rows(merged)
    pending={(r["task_id"],p["alternative"]) for r in merged["unresolved"] for p in r["pending"]}
    # Only previously executed queries carrying the same exact literal anchor
    # qualify. Original rounds have already passed exact receipt replay.
    queried=defaultdict(set)
    for r in prior_rounds:
        qp=r["query_plan"]
        if qp is None or r["search_result"] is None:continue
        bound={(a["task_id"],a["alternative"]):a for a in qp["anchors"]}
        for query in qp["queries"]:
            for a in query["associations"]:
                key=(a["task_id"],a["alternative"])
                if key in bound and bound[key]==anchors.get(key):
                    queried[key].add((r["round_fingerprint"],query["query_id"]))
    by_assoc=defaultdict(list)
    for row in leads:by_assoc[row["task_id"],row["alternative"]].append(row)
    result=[]
    for task in work["next_tasks"]:
        if task["route"]!="RESOLVE_CONFLICT" or not _exact_local_conflict(task,active,_time(work["as_of"])):continue
        for alt in task["alternatives"]:
            key=(task["task_id"],alt);rows=active[key];known=by_assoc[key]
            if key in explicit or key in pending or not queried[key] or not rows or not known:continue
            states={n["classification"] for n in rows}
            if "CONTRADICTS" not in states or not states<={"SUPPORTS_CONTEXT","CONTRADICTS"}:continue
            versions=defaultdict(set)
            for n in rows:versions[n["url"]].add(n["text_sha256"])
            if any(len(v)!=1 for v in versions.values()) or set(versions).intersection(changed_urls):continue
            if not all(l["status"]=="BODY_ALREADY_REVIEWED" for l in known):continue
            if not any((src.get("origin_round_fingerprint"),src.get("query_id")) in queried[key]
                       and src.get("kind")=="RETAINED_SEARCH_LEAD" for l in known for src in l["sources"]):continue
            result.append(dict(task_id=key[0],alternative=alt))
    return result


def _spent_empty_queries(work,anchors,prior_rounds,excluded):
    """Suppress another automatic identical attempt, not the unanswered question.

    Only exact replayed original query receipts can establish an attempted
    search. The same task ID, scope and literal anchor (or unchanged default)
    bind the same phrase. Do not mistake malformed rows, overflow, transport
    errors or a nonempty result for a successful empty response. If any
    matching original attempt is not cleanly empty, preserve existing routing.
    Explicit ordinary search rounds remain free to refresh or change the query.
    Neither receipt freshness nor absence of external evidence is authenticated.
    """
    pending={(t["task_id"],a) for t in work["next_tasks"] for a in t["alternatives"] or [None]}
    attempts=defaultdict(list);uncertain=set()
    for r in prior_rounds:
        qp,sr=r["query_plan"],r["search_result"]
        if qp is None or sr is None:continue
        bound={(a["task_id"],a["alternative"]):a for a in qp["anchors"]}
        # Exact query/result association and fingerprint already replayed by
        # the continuation owner; keep every original attempt as provenance.
        for query,row in zip(qp["queries"],sr["queries"]):
            clean=(row["hits"]==[] and row.get("error",False) is None
                   and type(row.get("invalid_row_count")) is int and row["invalid_row_count"]==0
                   and type(row.get("overflow_count")) is int and row["overflow_count"]==0)
            for a in query["associations"]:
                key=(a["task_id"],a["alternative"])
                if key not in pending or key in excluded or bound.get(key)!=anchors.get(key):continue
                if not clean:
                    uncertain.add(key);continue
                attempts[key].append(dict(origin_round_fingerprint=r["round_fingerprint"],
                    search_fingerprint=sr["search_fingerprint"],query_id=query["query_id"],
                    phrase=query["phrase"],captured_at=sr["captured_at"]))
    return [dict(task_id=t,alternative=a,attempts=rows) for (t,a),rows in attempts.items()
            if (t,a) not in uncertain]


def prepare_query_progress(request,waves,prior_rounds,*,max_queries,max_urls_per_association,
                           max_unique_urls,max_fresh_reads=None,retry_failed=False):
    return _prepare_query_progress(request,waves,prior_rounds,max_queries=max_queries,
        max_urls_per_association=max_urls_per_association,max_unique_urls=max_unique_urls,
        max_fresh_reads=max_fresh_reads,retry_failed=retry_failed)[0]

def _prepare_query_progress(request,waves,prior_rounds,*,max_queries,max_urls_per_association,
                           max_unique_urls,max_fresh_reads=None,retry_failed=False):
    if type(max_queries) is not int or not 1<=max_queries<=36:
        raise ValueError("explicit bounded query budget required")
    if not isinstance(prior_rounds,list) or not 1<=len(prior_rounds)<=16:
        raise ValueError("explicit original rounds and literal anchor history required")
    budgets=dict(max_urls_per_association=max_urls_per_association,max_unique_urls=max_unique_urls,
                 max_fresh_reads=max_fresh_reads,retry_failed=retry_failed)
    bound,old,validated,_,_=_prepare_continuation(request,waves,prior_rounds,budgets,multi=True)
    plan=bound["continuation"];work=old["work"];merged=old["merged"]
    current_ids={t["task_id"] for t in work["tasks"]}
    anchors={};explicit={};query_history=[]
    for r in prior_rounds:
        if {t["task_id"] for t in r["workbench"]["tasks"]}!=current_ids:
            raise ValueError("changed execution questions require explicit new scope mapping")
        qp=r["query_plan"]
        if qp is not None:
            query_history.append(qp["query_plan_fingerprint"])
            for a in qp["anchors"]:
                key=(a["task_id"],a["alternative"])
                if key in anchors and anchors[key]!=a:
                    raise ValueError("changed literal anchor requires explicit new selection")
                anchors[key]=a
    if not query_history:raise ValueError("at least one exact prior query plan required")
    for row in plan["origin_deferrals"]:
        if not row["resumed"]:
            key=(row["task_id"],row["alternative"])
            explicit[key]=dict(task_id=key[0],alternative=key[1])
    result=dict(protocol="goal5_retained_query_progress_v1",request_fingerprint=_fingerprint(request),
        history_fingerprint=_fingerprint(validated[0]),original_round_fingerprints=plan["prior_round_fingerprints"],
        original_query_fingerprints=query_history,original_literal_anchors=list(anchors.values()),
        explicit_deferrals=list(explicit.values()),continuation=bound,
        source_context_authenticated=False,execution_authorized=False,authority=NOT_AUTHORIZED)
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
            max_fresh_reads=max_fresh_reads,query_policy="BOUNDED_PRIORITY_TASK_COVERAGE",
            lead_policy="BOUNDED_PRIORITY_COVERAGE")
        temporary=[]
        if failed_only:
            keys={(r["task_id"],r["alternative"]) for r in pending_prior}
            temporary=[dict(task_id=t,alternative=a) for t,a in sorted(keys,key=lambda k:(k[0],str(k[1])))]
        conflict_holds=_spent_disputed_queries(merged,work,anchors,prior_rounds,plan["leads"],body_index[1],explicit)
        excluded=set(explicit)|covered|{(x["task_id"],x["alternative"]) for x in temporary+conflict_holds}
        empty=_spent_empty_queries(work,anchors,prior_rounds,excluded)
        empty_holds=[dict(task_id=x["task_id"],alternative=x["alternative"]) for x in empty]
        prepared=_prepare_with_projection(merged,request,validated,[],temporary,conflict_holds,empty_holds,**options)
        preview=_preview_prepared(prepared,validated)
        action=preview["next_action"]
        if temporary:
            # This bound path is the only way to reproduce temporary holds;
            # don't emit ordinary options that would mistake them for an
            # owner-supplied permanent deferral. Keep original failure rows.
            if not preview["search_phrases"]:
                action="REVIEW_PRIOR_LEAD_BLOCKERS";prepared=None
            result["temporary_prior_query_holds"]=temporary
        if conflict_holds:
            result["temporary_conflict_query_holds"]=conflict_holds
            if not preview["search_phrases"] and not temporary:
                action="SUPPLY_NEW_EXACT_CONFLICT_QUERY_OR_SOURCE";prepared=None
        if empty:
            result["temporary_empty_query_holds"]=empty
            if action=="REVIEW_DEFERRED_TASKS_AND_CONTEXT" and not temporary and not conflict_holds:
                action="SUPPLY_NEW_EXACT_QUERY_OR_SOURCE_OR_EXPLICIT_REFRESH";prepared=None
        result.update(next_action=action,round_preview=preview,next_round_options=None if temporary or conflict_holds or empty else options,
                      temporarily_reused_anchors=skipped,pending_prior_leads=pending_prior if temporary else [])
    return dict(result,progress_fingerprint=_fingerprint(result)),prepared,validated

def start_query_progress(request,waves,prior_rounds,*,expected_fingerprint,max_queries,
                         max_urls_per_association,max_unique_urls,max_fresh_reads=None,retry_failed=False,
                         search_reader=None,source_reader=None,search_result=None,
                         search_capture_origin="CALLER_SUPPLIED_SEARCH_READER",
                         source_capture_origin="CALLER_SUPPLIED_READER"):
    """Run only the exact current approved-by-caller transport preview.

    This is not independent evidence approval or business authorization.
    Retained-only/no-query routes use their existing separate controls.
    """
    manifest,prepared,validated=_prepare_query_progress(request,waves,prior_rounds,
        max_queries=max_queries,max_urls_per_association=max_urls_per_association,max_unique_urls=max_unique_urls,
        max_fresh_reads=max_fresh_reads,retry_failed=retry_failed)
    if manifest["progress_fingerprint"]!=expected_fingerprint:
        raise ValueError("stale or changed query progression preview")
    if prepared is None or manifest["next_action"]!="IMPORT_EXACT_SEARCH_RESULT":
        raise ValueError("query progression has no exact pending search; use retained route")
    if (search_reader is None)==(search_result is None):
        raise ValueError("one explicit search reader or exact imported receipt required")
    if search_result is not None:
        _attach_result(prepared,search_result,max_urls_per_association,max_unique_urls)
    return _finish_start(prepared,validated,search_result,max_urls_per_association,max_unique_urls,
                         search_reader,source_reader,search_capture_origin,source_capture_origin)

