"""Bounded read-only research round combining existing G5 tools.

Use explicitly supplied leads first, then unresolved scoped associations
through G1 search, original-body reuse, and exact review. No automatic
semantic classification, permission, action, or commercial recommendation.
"""
from collections import defaultdict
from copy import deepcopy
from inspect import getattr_static
from threading import Lock

from execution_intelligence import _fingerprint, _time, NOT_AUTHORIZED
from execution_workbench import build, _fields
from execution_workbench_retention import merge_context, _validate_history, _project_history, _association_pending, _capture_times, _extend_validated_wave, _RETAINED_SUMMARY
from execution_workbench_archive import MAX_RETAINED_WAVES
from execution_workbench_sources import _prepare_from_work, _collect_packet, Sources, ExactRoundSnapshotReader
from execution_workbench_cache import _plan_reuse, _collect_from_plan, _retained_body_index, _pending_review_plan, _collect_selected_versions
from execution_workbench_queries import (ExactRoundSearchSnapshotReader, _plan_from_work, _query_associations, _ordered_route, search, route, route_coverage,
    route_bounded_coverage, route_bounded_complete_coverage, route_refined_complete_coverage, route_exchange_complete_coverage, route_residual_coverage, _residual_query_context,
    _RESIDUAL_QUERY_POLICY, _RESIDUAL_EXCHANGE_QUERY_POLICY, _RESIDUAL_QUERY_POLICIES, _REFINED_QUERY_POLICY, _EXCHANGE_QUERY_POLICY, _complete_lead_groups, _allocate_priority_coverage, _priority_route, _QUERY_POLICIES, _search_checked_plan, _priority_route_checked_residual)

_LEAD_POLICIES={"ORDERED":route,"GREEDY_PRIORITY_COVERAGE":route_coverage,
                "BOUNDED_PRIORITY_COVERAGE":route_bounded_coverage,
                "BOUNDED_PRIORITY_COMPLETE_TASK_COVERAGE":route_bounded_complete_coverage,
                _REFINED_QUERY_POLICY:route_refined_complete_coverage,
                _EXCHANGE_QUERY_POLICY:route_exchange_complete_coverage,
                _RESIDUAL_QUERY_POLICY:route_residual_coverage,
                _RESIDUAL_EXCHANGE_QUERY_POLICY:route_residual_coverage}

class SearchReceiptPending(ValueError):
    """A completed search whose original receipt can resume page collection."""
    def __init__(self,capture,reason="explicit fresh source reader required"):
        super().__init__(reason+"; preserve captured search receipt")
        self.capture=capture
        self.reason=reason


class _SourceConfigurationError(ValueError):
    """Deterministic pre-collection source configuration, never callback failure."""


def _exact_local_conflict(task, active, now):
    """Recognize only adverse findings attributable to active exact reviews.

    Reuse is scheduling only. The complete conflict, adverse notes, uncovered
    alternatives and independent-review requirement remain in the workbench.
    A broad/unattributed finding or an unresolved status is not localized.
    """
    rows=defaultdict(list)
    for alt in task["alternatives"]:
        for n in active[task["task_id"],alt]:rows[n["review_id"]].append(n)
    conflicts=[]
    for f in task["source_context"]:
        if _time(f["valid_until"])<=now:continue
        if f["status"]=="UNRESOLVED":return False
        if f["status"]!="CONFLICT":continue
        ids=f["source_ids"]
        if (f["summary"]!=_RETAINED_SUMMARY or not ids or not set(ids)<=rows.keys()
                or not any(n["classification"]=="CONTRADICTS" for i in ids for n in rows[i])):
            return False
        # A retained finding is bound to the earliest cutoff of its notes.
        # If the same review ID was captured in multiple waves, require an
        # exact eligible cutoff combination rather than infer provenance.
        cutoff=_time(f["valid_until"])
        if (not all(any(_time(n["recheck_by"])>=cutoff for n in rows[i]) for i in ids)
                or not any(_time(n["recheck_by"])==cutoff for i in ids for n in rows[i])):
            return False
        conflicts.append(f)
    return bool(conflicts)


def _active_review_rows(merged):
    active=defaultdict(list)
    for h in merged["history"]:
        if h["status"]=="ACTIVE":
            for n in h["review"]["reviewed"]:
                active[n["task_id"],n["alternative"]].append({**n,"recheck_by":h["recheck_by"]})
    return active


def _covered_associations(merged, current, *, changed_urls=()):
    if not merged:return []
    active=_active_review_rows(merged)
    pending={(r["task_id"],p["alternative"]) for r in merged["unresolved"] for p in r["pending"]}
    result=[]
    for t in current["next_tasks"]:
        if t["route"]=="RESOLVE_CONFLICT":
            if (current.get("conflict_policy") not in {"FOCUS_EXACT_RETAINED_CONFLICT","FOCUS_NEW_CONFLICT_EVIDENCE"}
                    or not t["alternatives"]
                    or not _exact_local_conflict(t,active,_time(current["as_of"]))):
                continue
        for a in t["alternatives"] or [None]:
            key=(t["task_id"],a)
            rows=active[key]
            states={n["classification"] for n in rows}
            # Match retention's coverage semantics for an independently scoped,
            # explicitly excluded source. Exclusion alone never covers a task;
            # conflicting interpretations of the same captured quote still
            # require review rather than mechanically suppressing research.
            support={(n["url"],n["text_sha256"],n["quote"]) for n in rows
                     if n["classification"]=="SUPPORTS_CONTEXT"}
            excluded={(n["url"],n["text_sha256"],n["quote"]) for n in rows
                      if n["classification"]=="OUT_OF_SCOPE"}
            disputed_ids=({n["review_id"] for n in rows if n["classification"]=="SUPPORTS_CONTEXT"}
                          & {n["review_id"] for n in rows if n["classification"]=="OUT_OF_SCOPE"})
            if ("SUPPORTS_CONTEXT" in states and states <= {"SUPPORTS_CONTEXT","OUT_OF_SCOPE"}
                    and not support.intersection(excluded) and not disputed_ids and key not in pending):
                # Different active bodies on any same URL still need review.
                versions=defaultdict(set)
                for n in rows:versions[n["url"]].add(n["text_sha256"])
                if all(len(v)==1 for v in versions.values()) and not set(versions).intersection(changed_urls):
                    result.append({"task_id":key[0],"alternative":key[1]})
    return result


def _active_reviewed_links(merged,validated=None,*,changed_urls=()):
    """Reviewed exact associations within active waves, not a URL-wide claim.
    Supplied new URLs/alternatives retain separate review; ambiguous versions
    and missing/unreviewed links cannot be suppressed by a prior positive.
    """
    if not merged:return set()
    rows=defaultdict(list);missing=set();unreviewed=set()
    def association(n):return n["task_id"],n["alternative"],n["url"]
    def body(n):return (*association(n),n["text_sha256"])
    history=[h for h in merged["history"] if h["status"]=="ACTIVE"]
    if validated is not None:
        times,roots=_capture_times(validated[1])
        m,u=_association_pending(history,times,roots)
        unresolved={(tid,*k) for tid,links in m.items() for k in links}
        unresolved.update((tid,*k[:2]) for tid,links in u.items() for k in links)
        for h in history:
            for n in h["review"]["reviewed"]:rows[association(n)].append(n)
    else:
        # Private ordered helper fallback for synthetic unit-level receipts.
        for h in history:
            for n in h["review"]["reviewed"]:
                key=association(n)
                rows[key].append(n)
                missing.discard(key)
                unreviewed.discard(body(n))
            missing.update(association(n) for n in h["review"]["missing_reads"])
            unreviewed.update(body(n) for n in h["review"]["unreviewed"])
        unresolved=missing|{x[:3] for x in unreviewed}
    return {key for key,notes in rows.items() if key not in unresolved and key[2] not in changed_urls
            and all(n["classification"]=="SUPPORTS_CONTEXT" for n in notes)
            and len({n["text_sha256"] for n in notes})==1}



def start(request,waves,directives,*,max_queries,max_urls_per_association,max_unique_urls,anchors,
          search_reader=None,source_reader=None,search_capture_origin="CALLER_SUPPLIED_SEARCH_READER",
          source_capture_origin="CALLER_SUPPLIED_READER",defer_associations=None,search_result=None,lead_policy="ORDERED",max_fresh_reads=None,query_policy="ORDERED",recheck_associations=None,capture_search_only=False):
    return _start(request,_validate_history(waves),directives,max_queries=max_queries,
        max_urls_per_association=max_urls_per_association,max_unique_urls=max_unique_urls,anchors=anchors,
        search_reader=search_reader,source_reader=source_reader,search_capture_origin=search_capture_origin,
        source_capture_origin=source_capture_origin,defer_associations=defer_associations,search_result=search_result,lead_policy=lead_policy,max_fresh_reads=max_fresh_reads,query_policy=query_policy,recheck_associations=recheck_associations,capture_search_only=capture_search_only)


def _prepare(request,validated,directives,*,max_queries,max_urls_per_association,max_unique_urls,anchors,
             defer_associations=None,search_result=None,lead_policy="ORDERED",max_fresh_reads=None,query_policy="ORDERED",recheck_associations=None):
    return _prepare_with_projection(None,request,validated,directives,max_queries=max_queries,
        max_urls_per_association=max_urls_per_association,max_unique_urls=max_unique_urls,anchors=anchors,
        defer_associations=defer_associations,search_result=search_result,lead_policy=lead_policy,
        max_fresh_reads=max_fresh_reads,query_policy=query_policy,recheck_associations=recheck_associations)


def _prepare_with_projection(retained,request,validated,directives,temporary_query_holds=(),temporary_conflict_holds=(),temporary_empty_holds=(),temporary_anchor_holds=(),temporary_lineage_holds=(),temporary_failed_search_holds=(),temporary_exclusion_holds=(),/,*,max_queries,max_urls_per_association,max_unique_urls,anchors,
             defer_associations=None,search_result=None,lead_policy="ORDERED",max_fresh_reads=None,query_policy="ORDERED",recheck_associations=None,refresh_active_direct=False):
    # Positional-only invocation-local projection, never a public option.
    if not isinstance(lead_policy,str) or lead_policy not in _LEAD_POLICIES:
        raise ValueError("explicit supported lead allocation policy required")
    if query_policy not in _QUERY_POLICIES:raise ValueError("explicit supported query allocation policy required")
    if ((lead_policy in _RESIDUAL_QUERY_POLICIES)!=(query_policy in _RESIDUAL_QUERY_POLICIES)
            or (query_policy in _RESIDUAL_QUERY_POLICIES and lead_policy!=query_policy)):
        raise ValueError("residual query and lead allocation must use the same exact policy")
    if query_policy in _RESIDUAL_QUERY_POLICIES and (directives or not max_queries):
        raise ValueError("residual fresh-query policy requires query work; use exact prior-lead continuation for direct leads")
    waves=validated[0]
    if len(waves)>=MAX_RETAINED_WAVES:
        raise ValueError("bounded retained waves; preserve full history and checkpoint before another collection")
    if (type(max_queries) is not int or not 0<=max_queries<=36 or
        type(max_urls_per_association) is not int or not 1<=max_urls_per_association<=4 or
        type(max_unique_urls) is not int or not 1<=max_unique_urls<=36):
        raise ValueError("explicit bounded search/read budgets required")
    if max_fresh_reads is not None and (lead_policy=="ORDERED" or type(max_fresh_reads) is not int
            or not 0<=max_fresh_reads<=max_unique_urls):
        raise ValueError("fresh-read budget requires explicit priority policy and bounded integer budget")
    merged=(retained if retained is not None else _project_history(request,validated)) if waves else None
    body_index=(_retained_body_index(validated,merged) if waves else ({},set())) if max_fresh_reads is not None else None
    cached_urls=frozenset(body_index[0]) if body_index is not None else frozenset()
    current=merged["next_request"] if merged else request
    # _project_history has just built the exact updated request in this
    # invocation; no reader or external receipt intervenes here.
    work=merged["workbench"] if merged else build(current)
    pending={t["task_id"]:t for t in work["next_tasks"]}
    all_tasks={t["task_id"]:t for t in work["tasks"]}
    ready={t["task_id"]:t for t in work["review_queue"]}
    query_active=_query_associations(work,recheck_associations)
    rechecked={(x["task_id"],x["alternative"]) for x in (recheck_associations or [])}
    if merged and (ready or rechecked or (pending and directives)):
        # Never suppress an old association when another active task captured
        # a changed body at the same URL. Reuse the existing global body
        # conflict index, even when a fresh-read budget is not selected.
        if body_index is None:body_index=_retained_body_index(validated,merged)
        active_links=_active_reviewed_links(merged,validated,changed_urls=body_index[1])
    else:active_links=set()
    excluded_recheck_links=frozenset(x for x in active_links if x[:2] in rechecked)
    if not isinstance(directives,list) or len(directives)>36:
        raise ValueError("bounded explicit direct leads required")
    if refresh_active_direct:
        # This private option is only used by the explicit history-bound
        # entrypoint. Never convert ordinary direct leads into fresh reads.
        if not merged or max_queries or max_fresh_reads is None or search_result is not None:
            raise ValueError("active source refresh requires original history and explicit fresh-only budget")
        packet=_prepare_from_work(current,directives,work)
        links={(j["task_id"],j["alternative"],u) for j in packet["work_items"] for u in j["urls"]}
        if not links<=active_links:
            raise ValueError("refresh must select exact currently active reviewed source associations")
        urls={u for _,_,u in links}
        if (len(urls)>max_fresh_reads or len(urls)>max_unique_urls or
                any(len(j["urls"])>max_urls_per_association for j in packet["work_items"])):
            raise ValueError("explicit active refresh exceeds read budget; select a smaller batch")
        body_index=({u:hit for u,hit in body_index[0].items() if u not in urls},body_index[1])
        cached_urls=frozenset(body_index[0])
    unresolved=[]; known=[]
    defer_associations=[] if defer_associations is None else defer_associations
    if not isinstance(defer_associations,list) or len(defer_associations)>1024:
        raise ValueError("bounded research deferrals required")
    explicit_skip=[]
    for a in defer_associations:
        _fields(a,("task_id","alternative"))
        t=all_tasks.get(a["task_id"])
        if t is None or a["alternative"] not in (t["alternatives"] or [None]):
            raise ValueError("deferred association must match current task")
        if (a["task_id"],a["alternative"]) in query_active and a not in explicit_skip:explicit_skip.append(a)
        unresolved.append({**a,"reason":"EXPLICIT_RESEARCH_DEFERRAL_RETAINED"})
    if not isinstance(anchors,list) or len(anchors)>512:
        raise ValueError("bounded explicit query anchors required")
    current_anchors=[]
    for anchor in anchors:
        _fields(anchor,("task_id","alternative","scope_anchor","alternative_anchor","intent"))
        if anchor["task_id"] not in all_tasks:
            raise ValueError("query anchor not bound to current opportunity task")
        if anchor["task_id"] in pending or (anchor["task_id"],anchor["alternative"]) in query_active:current_anchors.append(anchor)
        else:unresolved.append({"anchor":anchor,"reason":"READY_OR_PREREQUISITE_DEFERRED"})
    for d in directives:
        _fields(d,("task_id","alternative","urls"))
        if d["task_id"] not in all_tasks:
            raise ValueError("direct lead not bound to current opportunity task")
        if d["task_id"] not in pending and d["task_id"] not in ready:
            unresolved.append({"directive":d,"reason":"READY_OR_PREREQUISITE_DEFERRED"})
        elif {"task_id":d["task_id"],"alternative":d["alternative"]} in defer_associations:
            # Validate the supplied lead, retain it verbatim, and never read it.
            _prepare_from_work(current,[d],work)
            unresolved.append({"directive":d,"reason":"EXPLICIT_DIRECT_LEAD_DEFERRAL_RETAINED"})
        elif d["task_id"] in ready or (active_links and d["task_id"] in pending
                and pending[d["task_id"]]["route"]!="RESOLVE_CONFLICT"):
            # A still-pending task can have a completely reviewed alternative
            # or exact link. Repeating that link does not resolve the remaining
            # unknowns. Preserve distinct pending/review links and do not
            # suppress anything when genuine conflict resolution is routed.
            _prepare_from_work(current,[d],work)
            repeated=[] if refresh_active_direct else [u for u in d["urls"] if (d["task_id"],d["alternative"],u) in active_links]
            fresh=[u for u in d["urls"] if u not in repeated]
            if repeated:unresolved.append({"task_id":d["task_id"],"alternative":d["alternative"],
                            "urls":repeated,"reason":"EXACT_ACTIVE_ASSOCIATION_ALREADY_REVIEWED"})
            if fresh:known.append({**d,"urls":fresh})
        else:known.append(d)
    # Ordinary direct rounds must not reread an ambiguous URL just to
    # recover an already captured original. A unique active cache hit can
    # still use the existing zero-read path; exact competing originals need
    # the worksheet and its separate, original-cutoff review batches.
    retained_plan=None;retained_first=False
    if merged and known and any(r["pending"] for r in merged["unresolved"]):
        _prepare_from_work(current,known,work)
        excluded={(a["task_id"],a["alternative"]) for a in defer_associations}
        retained_plan=_pending_review_plan(current,validated,merged,excluded=excluded)
        links={(d["task_id"],d["alternative"],u)
               for batch in retained_plan["batches"]+retained_plan["deferred_batches"]
               for d in batch["directives"] for u in d["urls"]}
        if body_index is None:body_index=_retained_body_index(validated,merged)
        remaining=[]
        for d in known:
            withheld=[u for u in d["urls"] if (d["task_id"],d["alternative"],u) in links
                      and u not in body_index[0]]
            if withheld:
                retained_first=True
                unresolved.append(dict(task_id=d["task_id"],alternative=d["alternative"],
                    urls=withheld,reason="DIRECT_RETAINED_REVIEW_REQUIRED"))
            urls=[u for u in d["urls"] if u not in withheld]
            if urls:remaining.append(dict(d,urls=urls))
        known=remaining
    picked=[]; used=set();direct_allocation=None
    if known:
        prepared=_prepare_from_work(current,known,work)
        jobs=prepared["work_items"];allocated=None
        if lead_policy!="ORDERED":
            tiers=("BLOCKING","MATERIAL","LATER")
            tier=[tiers.index(all_tasks[j["task_id"]].get("priority","MATERIAL")) for j in jobs]
            complete_groups=None
            if lead_policy in ("BOUNDED_PRIORITY_COMPLETE_TASK_COVERAGE",_REFINED_QUERY_POLICY,_EXCHANGE_QUERY_POLICY):
                tasks={tid:t for (tid,_),t in query_active.items()}
                tasks.update({j["task_id"]:all_tasks[j["task_id"]] for j in jobs})
                complete_groups=_complete_lead_groups([(j["task_id"],j["alternative"]) for j in jobs],tasks)
            allocated,metrics,optimization=_allocate_priority_coverage([j["urls"] for j in jobs],tier,
                max_urls_per_association,max_unique_urls,bounded=lead_policy!="GREEDY_PRIORITY_COVERAGE",
                cached_urls=cached_urls,max_fresh_reads=max_fresh_reads,complete_groups=complete_groups,
                refine_complete=lead_policy in (_REFINED_QUERY_POLICY,_EXCHANGE_QUERY_POLICY),
                exchange_complete=lead_policy==_EXCHANGE_QUERY_POLICY)
            direct_allocation=dict(metrics=metrics,first_cover_optimization=optimization,
                limitation="Coverage of supplied unverified leads only; separate evidence review required.")
        for i,j in enumerate(jobs):
            urls=[]; deferred=[]
            if allocated is not None:
                urls=allocated[i];deferred=[url for url in j["urls"] if url not in urls]
            else:
                for url in j["urls"]:
                    if len(urls)<max_urls_per_association and (url in used or len(used)<max_unique_urls):
                        urls.append(url);used.add(url)
                    else:deferred.append(url)
            if urls:picked.append({"task_id":j["task_id"],"alternative":j["alternative"],"urls":urls})
            if deferred:unresolved.append({"task_id":j["task_id"],"alternative":j["alternative"],
                                         "urls":deferred,"reason":"DIRECT_READ_BUDGET_DEFERRED"})
    query_plan=None; routed=None; phase="NO_WORK"
    if picked:
        phase="DIRECT_LEADS"
        # Do not pay/search for more leads before using explicit known ones.
        selected_keys={(d["task_id"],d["alternative"]) for d in picked}
        unresolved.extend({"task_id":tid,"alternative":a,"reason":"DIRECT_LEADS_FIRST"}
                          for tid,a in query_active if (tid,a) not in selected_keys)
    elif retained_first:
        phase="RETAINED_REVIEW_PENDING"
        unresolved.extend({"task_id":tid,"alternative":a,"reason":"RETAINED_REVIEW_FIRST"}
                          for tid,a in query_active)
    elif max_queries and query_active:
        phase="SEARCH_LEADS"
        # Already reviewed context is not permission to ignore changed
        # evidence. For an unanchored association with an eligible exact
        # retained review and no fresh-only barrier, defer the search for
        # ONE wave instead of rediscovering the same evidence. Explicit
        # anchors and all independently unresolved associations still route.
        if merged is not None and body_index is None:
            body_index=_retained_body_index(validated,merged)
        anchored={(a["task_id"],a["alternative"]) for a in current_anchors}
        skip=[a for a in _covered_associations(merged,work,changed_urls=body_index[1] if body_index is not None else ())
              if (a["task_id"],a["alternative"]) not in anchored|rechecked]
        skip+= [a for a in explicit_skip if a not in skip]
        # Invocation-local holds from exact previous failed/disputed/empty attempts or ambiguous anchors.
        # Keep separate from explicit owner deferrals; a later separately
        # authorized retry or changed evidence may re-open this association.
        held_keys=set()
        for item,reason in [(x,"PRIOR_LEAD_BLOCKER_TEMPORARY_QUERY_HOLD") for x in temporary_query_holds]+[(x,"EXACT_DISPUTED_QUERY_NEEDS_NEW_EVIDENCE") for x in temporary_conflict_holds]+[(x,"EXACT_EMPTY_QUERY_NEEDS_EXPLICIT_REFRESH_OR_NEW_EVIDENCE") for x in temporary_empty_holds]+[(x,"AMBIGUOUS_ORIGINAL_LITERAL_ANCHOR_SELECTION_REQUIRED") for x in temporary_anchor_holds]+[(x,"MISSING_EXACT_ORIGINAL_ANCHOR_LINEAGE") for x in temporary_lineage_holds]+[(x,"EXACT_NO_LEAD_SEARCH_RETRY_REQUIRED") for x in temporary_failed_search_holds]+[(x,"EXACT_SCOPE_EXCLUDED_QUERY_NEEDS_NEW_SOURCE_OR_REFRESH") for x in temporary_exclusion_holds]:
            _fields(item,("task_id","alternative"))
            tid,alt=item["task_id"],item["alternative"]
            ready_retry=(reason=="EXACT_NO_LEAD_SEARCH_RETRY_REQUIRED" and tid in ready
                         and (tid,alt) in rechecked and (tid,alt) in query_active)
            if (tid,alt) in held_keys or not (ready_retry or
                    tid in pending and alt in (pending[tid]["alternatives"] or [None])):
                raise ValueError("temporary prior lead hold must match unique current pending association or explicit READY retry")
            if ready_retry:reason="EXACT_READY_RECHECK_RETRY_TEMPORARILY_DEFERRED"
            held_keys.add((tid,alt))
            if item not in skip:skip.append(item)
            unresolved.append(dict(item,reason=reason))
        if merged and any(r["pending"] for r in merged["unresolved"]):
            excluded={(a["task_id"],a["alternative"]) for a in defer_associations}
            retained_plan=retained_plan or _pending_review_plan(current,validated,merged,excluded=excluded)
            fresh_only={(r["task_id"],r["alternative"]) for r in retained_plan["fresh_rechecks"]}
            for b in retained_plan["batches"]:
                for d in b["directives"]:
                    tid,alt=d["task_id"],d["alternative"];assoc=dict(task_id=tid,alternative=alt)
                    if tid in pending and (tid,alt) not in anchored|fresh_only and assoc not in skip:
                        skip.append(assoc);retained_first=True
                        unresolved.append(dict(assoc,reason="QUERY_RETAINED_REVIEW_REQUIRED"))
        query_options=dict(max_queries=max_queries,anchors=current_anchors,skip_associations=skip,
                           query_policy=query_policy,recheck_associations=recheck_associations)
        if query_policy in _RESIDUAL_QUERY_POLICIES:
            hold_keys=held_keys|{(a["task_id"],a["alternative"]) for a in explicit_skip}
            hold_keys|={(a["task_id"],a["alternative"]) for a in unresolved if a["reason"]=="QUERY_RETAINED_REVIEW_REQUIRED"}
            exclusions=[a for a in skip if (a["task_id"],a["alternative"]) in hold_keys]
            query_options["_residual_context"]=_residual_query_context(work,validated,merged,skip,exclusions,recheck_associations,body_index=body_index)
        query_plan=_plan_from_work(current,work,**query_options)
        if (query_policy not in _RESIDUAL_QUERY_POLICIES and isinstance(search_result,dict) and
                search_result.get("query_plan_fingerprint")!=query_plan["query_plan_fingerprint"]):
            # A retained search checkpoint captured before the provider-key
            # correction must not force another provider request. Only an
            # exact reconstructed historical plan can route that original
            # result; normal routing still verifies the complete receipt.
            historical=_plan_from_work(current,work,**query_options,_legacy_casefold=True)
            if search_result.get("query_plan_fingerprint")==historical["query_plan_fingerprint"]:
                query_plan=historical
        if query_plan["queries"] and search_result is not None:
            routed=_route_with_budget(current,query_plan,search_result,lead_policy,max_urls_per_association,
                max_unique_urls,cached_urls,max_fresh_reads,excluded_recheck_links,
                prepared_residual=query_policy in _RESIDUAL_QUERY_POLICIES,prior_waves=waves)
            picked=routed["directives"];unresolved+=routed["unresolved_associations"]
        elif not query_plan["queries"]:
            unresolved+=query_plan["deferred_associations"]
            if retained_first:phase="RETAINED_REVIEW_PENDING"
    else:
        unresolved.extend({"task_id":tid,"alternative":a,"reason":"NO_SEARCH_BUDGET"}
                          for tid,a in query_active)
    if search_result is not None and routed is None:
        raise ValueError("search receipt supplied without exact pending queries")
    p=dict(waves=waves,merged=merged,current=current,work=work,
                prepared_request_fingerprint=_fingerprint(current),picked=picked,query_plan=query_plan,
                search_result=search_result,routed=routed,unresolved=unresolved,phase=phase,
                lead_policy=lead_policy,direct_allocation=direct_allocation,body_index=body_index,
                cached_urls=cached_urls,max_fresh_reads=max_fresh_reads,
                retained_plan=retained_plan,retained_first=retained_first,excluded_recheck_links=excluded_recheck_links)
    if query_plan is not None and query_plan.get("query_policy") in _RESIDUAL_QUERY_POLICIES:
        p["prepared_residual_plan_fingerprint"]=query_plan["query_plan_fingerprint"]
    if routed is not None:_defer_retained_search(p)
    return p


def preview(request,waves,directives,*,max_queries,max_urls_per_association,max_unique_urls,anchors,
            defer_associations=None,search_result=None,lead_policy="ORDERED",max_fresh_reads=None,query_policy="ORDERED",recheck_associations=None):
    """Show exact next search/read keys and every current task, without a reader."""
    validated=_validate_history(waves)
    p=_prepare(request,validated,directives,max_queries=max_queries,max_urls_per_association=max_urls_per_association,
               max_unique_urls=max_unique_urls,anchors=anchors,defer_associations=defer_associations,search_result=search_result,lead_policy=lead_policy,max_fresh_reads=max_fresh_reads,query_policy=query_policy,recheck_associations=recheck_associations)
    return _preview_prepared(p,validated)


def _check_imported_search_time(request,receipt):
    """Bound caller-supplied query observation to the exact assessment time."""
    if receipt is not None and (not isinstance(receipt,dict) or
            _time(receipt.get("captured_at"))>_time(request["as_of"])):
        raise ValueError("exact caller search receipt cannot postdate active assessment cutoff")


def _latest_physical_capture_times(waves,scope_fingerprint,origin,urls):
    """Exact original page/error observations, not local cache projections."""
    wanted=set(urls); latest={}
    for wave in waves:
        prior=wave["collection"]
        if prior["scope_fingerprint"]!=scope_fingerprint or wave["request"]["origin"]!=origin:
            continue
        reused={x["url"] for x in prior.get("reused_pages",[])}
        physical={x["url"] for x in prior["pages"] if x["url"] not in reused}
        physical.update(x["url"] for x in prior["retrieval_errors"])
        at=prior["captured_at"]
        for url in physical & wanted:
            if url not in latest or _time(at)>_time(latest[url]):
                latest[url]=at
    return latest


def import_round_snapshots(request,waves,directives,snapshots,*,expected_preview_fingerprint,captured_at,
        max_queries,max_urls_per_association,max_unique_urls,anchors,defer_associations=None,search_result=None,
        lead_policy="ORDERED",max_fresh_reads=None,query_policy="ORDERED",recheck_associations=None):
    """Import exact caller-declared fresh dispositions or project cache-only associations.

    Native preview and cache policy decide exact fresh URLs. Capture dates,
    bodies and errors are assertions, not source authenticity. Empty snapshots
    are valid only for the exact cache-only next action at the assessment cutoff.
    Reused originals retain their own physical capture times and review deadlines.
    """
    from execution_workbench_sources import _assemble_collection,_page_digest
    from execution_workbench_cache import _collection_with_reuse
    from execution_workbench_source_population import MAX_PROJECTED_BODY_BYTES
    _check_imported_search_time(request,search_result)
    validated=_validate_history(waves)
    p=_prepare(request,validated,directives,max_queries=max_queries,max_urls_per_association=max_urls_per_association,
        max_unique_urls=max_unique_urls,anchors=anchors,defer_associations=defer_associations,search_result=search_result,
        lead_policy=lead_policy,max_fresh_reads=max_fresh_reads,query_policy=query_policy,recheck_associations=recheck_associations)
    cache=_cache_plan(p,validated) if p["picked"] else None
    exact=_preview_prepared(p,validated,cache=cache)
    if exact["preview_fingerprint"]!=expected_preview_fingerprint:
        raise ValueError("exact native round preview fingerprint required")
    fresh=exact["fresh_source_urls"]
    reuse_only=(exact["next_action"]=="REVIEW_REUSED_SOURCE_ASSOCIATIONS" and fresh==[]
        and cache is not None and bool(cache["hits"]))
    if not reuse_only and (not fresh or exact["next_action"]!="IMPORT_EXACT_FRESH_SOURCE_SNAPSHOTS"):
        raise ValueError("exact fresh or cache-only source association work required; pending search or retained-version review uses its own route")
    captured=_time(captured_at)
    current=p["current"]
    if reuse_only and captured_at!=current["as_of"]:
        raise ValueError("cache-only local projection time must equal exact active assessment cutoff")
    if captured>_time(current["as_of"]):
        raise ValueError("snapshot cannot postdate active assessment cutoff")
    packet=cache["work"] if cache is not None else _prepare_from_work(current,p["picked"],p["work"])
    # A retry must be an actual new observation, not a cache projection.
    latest=_latest_physical_capture_times(validated[0],packet["scope_fingerprint"],current["origin"],fresh)
    if any(captured<=_time(at) for at in latest.values()):
        raise ValueError("fresh retry capture must postdate exact earlier physical observation")
    if not isinstance(snapshots,list) or len(snapshots)!=len(fresh):
        raise ValueError("one exact snapshot or unavailable disposition per planned fresh URL required")
    by_url={};size=0
    for row in snapshots:
        _fields(row,("url","text","text_sha256","error"))
        url=row["url"];body=row["text"];err=row["error"]
        if not isinstance(url,str) or url not in fresh or url in by_url:
            raise ValueError("unknown or duplicate exact fresh URL")
        if body is None:
            if row["text_sha256"] is not None or not isinstance(err,str) or not err.strip() or len(err)>180:
                raise ValueError("explicit bounded unavailable source disposition required")
        else:
            if not isinstance(body,str) or not body.strip() or err is not None or _page_digest(body)!=row["text_sha256"]:
                raise ValueError("exact caller snapshot body digest required")
            size+=len(body.encode("utf-8"))
            if size>MAX_PROJECTED_BODY_BYTES:
                raise ValueError("bounded fresh snapshot bodies exceeded")
        by_url[url]=deepcopy(row)
    hits={h["page"]["url"]:deepcopy(h["page"]) for h in cache["hits"]} if cache is not None else {}
    pages=[];errors=[]
    for url in dict.fromkeys(u for w in packet["work_items"] for u in w["urls"]):
        if url in hits:
            pages.append(hits[url])
        elif by_url[url]["text"] is None:
            errors.append(dict(url=url,error=by_url[url]["error"]))
        else:
            pages.append({k:by_url[url][k] for k in ("url","text","text_sha256")})
    if p.get("prepared_residual_plan_fingerprint") is not None:_assert_prepared_residual_plan(p)
    result=_assemble_collection(packet,pages,errors,captured_at=captured_at,capture_origin="IMPORTED_EXPLICIT_SNAPSHOT")
    if cache is not None:result=_collection_with_reuse(result,cache,"IMPORTED_EXPLICIT_SNAPSHOT")
    return deepcopy(_collected_round_receipt(p,result))


def _prepare_active_source_refresh(request,waves,directives,*,max_urls_per_association,max_unique_urls):
    validated=_validate_history(waves)
    # All exact directives must fit the caller's budget. An explicit early
    # refresh is never an arbitrary new lead, automatic query or override of
    # unresolved original-body adjudication.
    p=_prepare_with_projection(None,request,validated,directives,max_queries=0,
        max_urls_per_association=max_urls_per_association,max_unique_urls=max_unique_urls,anchors=[],
        lead_policy="BOUNDED_PRIORITY_COVERAGE",max_fresh_reads=max_unique_urls,refresh_active_direct=True)
    if p["picked"]!=directives:
        raise ValueError("exact active refresh requires all selected links; resolve retained blockers first")
    p["phase"]="EXPLICIT_ACTIVE_SOURCE_REFRESH"
    cache=_cache_plan(p,validated) if p["picked"] and p["waves"] else None
    preview=_preview_prepared(p,validated,cache)
    out=dict(protocol="goal5_explicit_active_source_refresh_v1",history_fingerprint=_fingerprint(validated[0]),
        round_preview=preview,source_context_authenticated=False,execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Explicit early refresh of exact active reviewed links only; supplied new bodies and times are untrusted and require independent review.")
    return dict(out,manifest_fingerprint=_fingerprint(out)),p,validated,cache


def prepare_active_source_refresh(request,waves,directives,*,max_urls_per_association,max_unique_urls):
    """Preview a caller-selected early fresh read without changing ordinary reuse."""
    return _prepare_active_source_refresh(request,waves,directives,max_urls_per_association=max_urls_per_association,
        max_unique_urls=max_unique_urls)[0]


def start_active_source_refresh(request,waves,directives,*,expected_fingerprint,max_urls_per_association,
                                max_unique_urls,source_reader=None,source_capture_origin="CALLER_SUPPLIED_READER"):
    """Collect only bound fresh exact URLs using the existing review-round owner."""
    manifest,p,validated,cache=_prepare_active_source_refresh(request,waves,directives,
        max_urls_per_association=max_urls_per_association,max_unique_urls=max_unique_urls)
    if expected_fingerprint!=manifest["manifest_fingerprint"]:
        raise ValueError("exact current active source refresh fingerprint required")
    from execution_workbench_sources import Sources,_NATIVE_SOURCE_READ
    if (isinstance(source_reader,Sources) and
            getattr(getattr(source_reader,"read",None),"__func__",None) is _NATIVE_SOURCE_READ and
            any(source_reader.prepared_page({"kind":"web","url":u}) is not None
                for u in manifest["round_preview"]["fresh_source_urls"])):
        raise ValueError("native prepared body cannot satisfy explicit fresh refresh; provide a fresh reader or exact imported snapshot")
    return _collect_prepared(p,validated,source_reader=source_reader,source_capture_origin=source_capture_origin,cache=cache)


def _route_with_budget(current,qp,result,policy,per_assoc,total,cached_urls,fresh_budget,excluded_links=frozenset(),*,prior_waves=None,prepared_residual=False):
    if policy in _RESIDUAL_QUERY_POLICIES:
        if prepared_residual:
            return _priority_route_checked_residual(current,qp,result,max_urls_per_association=per_assoc,max_unique_urls=total,
                cached_urls=cached_urls,max_fresh_reads=fresh_budget,excluded_links=excluded_links)
        return _priority_route(current,qp,result,max_urls_per_association=per_assoc,max_unique_urls=total,
            bounded=True,cached_urls=cached_urls,max_fresh_reads=fresh_budget,excluded_links=excluded_links,
            complete_tasks=True,residual=True,prior_waves=prior_waves)
    if excluded_links and policy=="ORDERED":
        return _ordered_route(current,qp,result,max_urls_per_association=per_assoc,max_unique_urls=total,
                              excluded_links=excluded_links)
    if fresh_budget is None and not excluded_links:
        return _LEAD_POLICIES[policy](current,qp,result,max_urls_per_association=per_assoc,max_unique_urls=total)
    return _priority_route(current,qp,result,max_urls_per_association=per_assoc,max_unique_urls=total,
        bounded=policy!="GREEDY_PRIORITY_COVERAGE",cached_urls=cached_urls,max_fresh_reads=fresh_budget,excluded_links=excluded_links,
        complete_tasks=policy in ("BOUNDED_PRIORITY_COMPLETE_TASK_COVERAGE",_REFINED_QUERY_POLICY,_EXCHANGE_QUERY_POLICY),
        refine_complete=policy in (_REFINED_QUERY_POLICY,_EXCHANGE_QUERY_POLICY),
        exchange_complete=policy==_EXCHANGE_QUERY_POLICY)


def _assert_prepared_request(p):
    # Freshly built private work may only be reused for the exact request.
    # A caller-supplied search adapter can intervene after preparation.
    if p["prepared_request_fingerprint"]!=_fingerprint(p["current"]):
        raise ValueError("request changed after exact round preparation")


def _assert_prepared_residual_plan(p):
    """Check private plan pins after callbacks, never trust a caller receipt."""
    _assert_prepared_request(p)
    qp=p["query_plan"];expected=p.get("prepared_residual_plan_fingerprint")
    if (qp.get("query_policy") not in _RESIDUAL_QUERY_POLICIES or not expected
            or qp["query_plan_fingerprint"]!=expected
            or _fingerprint({k:v for k,v in qp.items() if k!="query_plan_fingerprint"})!=expected
            or qp["residual_context"]["history_fingerprint"]!=_fingerprint(p["waves"])):
        raise ValueError("prepared residual query plan or original history changed")


def _search_prepared(p,*,reader,capture_origin,refresh_query_ids=()):
    qp=p["query_plan"]
    if qp.get("query_policy") in _RESIDUAL_QUERY_POLICIES:
        _assert_prepared_residual_plan(p)
        return _search_checked_plan(p["current"],qp,reader=reader,capture_origin=capture_origin,refresh_query_ids=refresh_query_ids)
    return search(p["current"],qp,reader=reader,capture_origin=capture_origin,refresh_query_ids=refresh_query_ids,prior_waves=p["waves"])


def _cache_plan(p,validated):
    _assert_prepared_request(p)
    plan=_plan_reuse(p["current"],p["picked"],validated,p["merged"],index=p["body_index"],
                     current_work=p["work"]) if p["waves"] else None
    fresh=len(plan["fresh_urls"]) if plan is not None else len({url for d in p["picked"] for url in d["urls"]})
    if p["max_fresh_reads"] is not None and fresh>p["max_fresh_reads"]:
        raise ValueError("fresh read budget exceeded after exact retained-body validation")
    return plan


def _preview_prepared(p,validated,cache=None):
    search_result=p["search_result"]
    current=p["current"];work=p["work"];picked=p["picked"];qp=p["query_plan"]
    needs_search=bool(qp and qp["queries"] and search_result is None)
    fresh=None if needs_search else [];reused=[];changed=[]
    if picked:
        if p["waves"]:
            if cache is None:cache=_cache_plan(p,validated)
            fresh=cache["fresh_urls"];reused=[h["page"]["url"] for h in cache["hits"]];changed=cache["changed_body_urls"]
        else:
            _cache_plan(p,validated)
            fresh=list(dict.fromkeys(url for d in picked for url in d["urls"]))
    by_task=defaultdict(list)
    if qp:
        for q in qp["queries"]:
            for a in q["associations"]:by_task[a["task_id"]].append(dict(alternative=a["alternative"],query_id=q["query_id"],phrase=q["phrase"]))
    direct=defaultdict(list)
    for d in picked:direct[d["task_id"]].append(dict(alternative=d["alternative"],urls=d["urls"]))
    deferred=defaultdict(list)
    for row in p["unresolved"]+(qp["deferred_associations"] if needs_search else []):
        tid=row.get("task_id") or row.get("directive",{}).get("task_id") or row.get("anchor",{}).get("task_id")
        if tid:deferred[tid].append(row)
    worksheet=[]
    for t in work["tasks"]:
        tid=t["task_id"]
        worksheet.append(dict(task_id=tid,lever=t["lever"],key=t.get("key",t["lever"]),route=t["route"],
            blocked_by=t["blocked_by"],question=t["question"],decision=t["decision"],evidence_needed=t["evidence_needed"],
            alternatives=t["alternatives"],query_links=by_task[tid],source_links=direct[tid],deferred=deferred[tid],
            source_context_ids=sorted({rid for f in t["source_context"] for rid in f["source_ids"]}),
            independent_review_required=True))
    out=dict(protocol="goal5_research_round_preview_v1",phase=p["phase"],active_request=current,
        query_plan=qp,search_phrases=[q["phrase"] for q in qp["queries"]] if needs_search else [],
        search_result_fingerprint=None if search_result is None else search_result["search_fingerprint"],
        directives=picked,lead_routing=p["routed"],fresh_source_urls=fresh,reused_source_urls=reused,changed_source_urls=changed,
        task_worksheet=worksheet,unresolved=p["unresolved"],metrics=work["metrics"],
        next_action=("IMPORT_EXACT_SEARCH_RESULT" if needs_search else "IMPORT_EXACT_FRESH_SOURCE_SNAPSHOTS" if fresh
                     else "REVIEW_REUSED_SOURCE_ASSOCIATIONS" if picked else "START_EXACT_RETAINED_REVIEW_ROUND"
                     if p["retained_first"] else "REVIEW_DEFERRED_TASKS_AND_CONTEXT"),
        execution_authorized=False,source_context_authenticated=False,best_proven=False,authority=NOT_AUTHORIZED)
    if p["merged"] and any(r["pending"] for r in p["merged"]["unresolved"]):
        excluded={(row["task_id"],row["alternative"]) for row in p["unresolved"]
                  if row.get("reason")=="EXPLICIT_RESEARCH_DEFERRAL_RETAINED"}
        out["retained_review_plan"]=p["retained_plan"] or _pending_review_plan(current,validated,p["merged"],excluded=excluded)
    if p["lead_policy"]!="ORDERED":out.update(lead_policy=p["lead_policy"],direct_allocation=p["direct_allocation"])
    if p["max_fresh_reads"] is not None:out["max_fresh_reads"]=p["max_fresh_reads"]
    return dict(out,preview_fingerprint=_fingerprint(out))


def _start(request,validated,directives,*,max_queries,max_urls_per_association,max_unique_urls,anchors,
          search_reader=None,source_reader=None,search_capture_origin="CALLER_SUPPLIED_SEARCH_READER",
          source_capture_origin="CALLER_SUPPLIED_READER",defer_associations=None,search_result=None,lead_policy="ORDERED",max_fresh_reads=None,query_policy="ORDERED",recheck_associations=None,capture_search_only=False):
    p=_prepare(request,validated,directives,max_queries=max_queries,max_urls_per_association=max_urls_per_association,
               max_unique_urls=max_unique_urls,anchors=anchors,defer_associations=defer_associations,search_result=search_result,lead_policy=lead_policy,max_fresh_reads=max_fresh_reads,query_policy=query_policy,recheck_associations=recheck_associations)
    return _finish_start(p,validated,search_result,max_urls_per_association,max_unique_urls,search_reader,source_reader,
                         search_capture_origin,source_capture_origin,capture_search_only=capture_search_only)


def _start_with_projection(retained,request,validated,directives,/,*,max_queries,max_urls_per_association,max_unique_urls,anchors,
          search_reader=None,source_reader=None,search_capture_origin="CALLER_SUPPLIED_SEARCH_READER",
          source_capture_origin="CALLER_SUPPLIED_READER",defer_associations=None,search_result=None,lead_policy="ORDERED",max_fresh_reads=None,query_policy="ORDERED",recheck_associations=None,capture_search_only=False):
    p=_prepare_with_projection(retained,request,validated,directives,max_queries=max_queries,max_urls_per_association=max_urls_per_association,
        max_unique_urls=max_unique_urls,anchors=anchors,defer_associations=defer_associations,search_result=search_result,
        lead_policy=lead_policy,max_fresh_reads=max_fresh_reads,query_policy=query_policy,recheck_associations=recheck_associations)
    return _finish_start(p,validated,search_result,max_urls_per_association,max_unique_urls,search_reader,source_reader,
                         search_capture_origin,source_capture_origin,capture_search_only=capture_search_only)


def _round_search_checkpoint(p,validated,cache=None):
    captured=dict(protocol="goal5_round_search_checkpoint_v1",search_result=p["search_result"],
        query_plan_fingerprint=p["query_plan"]["query_plan_fingerprint"],round_preview=_preview_prepared(p,validated,cache),
        source_context_authenticated=False,execution_authorized=False,authority=NOT_AUTHORIZED)
    # Checkpoint custody must not alias mutable caller-owned receipt or
    # prepared preview fields after validated capture has returned.
    captured=_isolate(captured)
    return dict(captured,checkpoint_fingerprint=_fingerprint(captured))


def _finish_start(p,validated,search_result,max_urls_per_association,max_unique_urls,search_reader,source_reader,
                  search_capture_origin,source_capture_origin,*,cache=None,search_checkpoint=None,capture_search_only=False):
    query_plan=p["query_plan"]
    if type(capture_search_only) is not bool:
        raise ValueError("explicit boolean capture_search_only required")
    if capture_search_only:
        if not query_plan or not query_plan["queries"]:
            raise ValueError("capture only requires a current nonempty query plan")
        if source_reader is not None:
            raise ValueError("capture only does not accept a source reader")
        if search_result is not None and search_reader is not None:
            raise ValueError("choose exact captured search receipt or search reader, not both")
    pending_search=bool(query_plan and query_plan["queries"] and search_result is None)
    if type(search_reader) is ExactRoundSearchSnapshotReader and not pending_search and search_reader.snapshots:
        raise ValueError("no fresh search snapshots required for current checked round")
    if pending_search:
        if search_reader is None:raise ValueError("explicit scoped search reader required")
        result=_search_prepared(p,reader=search_reader,capture_origin=search_capture_origin)
        _attach_result(p,result,max_urls_per_association,max_unique_urls)
        # Search routing may choose different associations or URLs. Never
        # reuse a pre-attachment source plan for that changed selection.
        cache=None
    if capture_search_only:
        return _round_search_checkpoint(p,validated,cache)
    if p["search_result"] is not None:
        # A completed exact search must not be repeated on a correctable
        # source configuration error. Only the native deterministic preflight
        # can produce this checkpoint: never catch an actual reader attempt.
        if cache is None and p["picked"] and p["waves"]:cache=_cache_plan(p,validated)
        try:
            cache=_source_attempt_prerequisites(p,validated,source_reader,source_capture_origin,cache)
        except _SourceConfigurationError as exc:
            if search_checkpoint is None:
                captured=_round_search_checkpoint(p,validated,cache)
            else:captured=search_checkpoint(p,validated,cache)
            reason="explicit fresh source reader required" if str(exc)=="explicit source reader required" else str(exc)
            raise SearchReceiptPending(captured,reason) from exc
        return _collect_ready(p,source_reader=source_reader,source_capture_origin=source_capture_origin,cache=cache)
    return _collect_prepared(p,validated,source_reader=source_reader,source_capture_origin=source_capture_origin,cache=cache)


def _attach_result(p,result,max_urls_per_association,max_unique_urls):
    qp=p["query_plan"]
    if not qp or not qp["queries"] or p["search_result"] is not None:
        raise ValueError("exact pending query receipt required")
    prepared_residual=qp.get("query_policy") in _RESIDUAL_QUERY_POLICIES
    if prepared_residual:_assert_prepared_residual_plan(p)
    routed=_route_with_budget(p["current"],qp,result,p["lead_policy"],max_urls_per_association,
        max_unique_urls,p["cached_urls"],p["max_fresh_reads"],p.get("excluded_recheck_links",frozenset()),
        prior_waves=p["waves"],prepared_residual=prepared_residual)
    p["search_result"]=result;p["routed"]=routed;p["picked"]=routed["directives"]
    p["unresolved"]+=routed["unresolved_associations"]
    _defer_retained_search(p)


def _defer_retained_search(p):
    # Preserve the exact provider allocation receipt. The collection list
    # alone may defer a returned URL in favor of original-body adjudication.
    plan=p["retained_plan"]
    if not plan or not p["picked"]:return
    links={(d["task_id"],d["alternative"],u) for b in plan["batches"]
           for d in b["directives"] for u in d["urls"]}
    hits=p["body_index"][0] if p["body_index"] is not None else {}
    collect_now=[]
    for d in p["picked"]:
        withheld=[u for u in d["urls"] if (d["task_id"],d["alternative"],u) in links and u not in hits]
        if withheld:
            p["retained_first"]=True
            p["unresolved"].append(dict(task_id=d["task_id"],alternative=d["alternative"],urls=withheld,
                                        reason="SEARCH_RETAINED_REVIEW_REQUIRED"))
        remaining=[u for u in d["urls"] if u not in withheld]
        if remaining:collect_now.append(dict(d,urls=remaining))
    p["picked"]=collect_now
    if not collect_now and p["retained_first"]:p["phase"]="RETAINED_REVIEW_PENDING"


def _collection_prerequisites(p,validated,source_reader,cache=None):
    """Validate deterministic prerequisites before consuming a transport attempt."""
    query_plan=p["query_plan"]
    if query_plan and query_plan["queries"] and p["search_result"] is None:
        raise ValueError("exact pending search receipt required before collection")
    if p["picked"]:
        if p["waves"]:
            if cache is None:cache=_cache_plan(p,validated)
            else:
                # Reuse only a private invocation-local plan. Even if a
                # preview reader/policy hook intervened, verify the exact
                # prepared request and unchanged fresh-read budget first.
                _assert_prepared_request(p)
                if p["max_fresh_reads"] is not None and len(cache["fresh_urls"])>p["max_fresh_reads"]:
                    raise ValueError("fresh read budget exceeded after exact retained-body validation")
            if cache["fresh_urls"] and source_reader is None:raise _SourceConfigurationError("explicit fresh source reader required")
        else:
            _cache_plan(p,validated)
            if source_reader is None:raise _SourceConfigurationError("explicit source reader required")
    # Only the known offline adapter has a static caller-supplied key set.
    # No arbitrary reader introspection or duplicate plan/cache preparation.
    if type(source_reader) is ExactRoundSnapshotReader:
        expected=(set(cache["fresh_urls"]) if p["picked"] and cache is not None else
                  {url for d in p["picked"] for url in d["urls"]})
        if set(source_reader.snapshots)!=expected:
            raise _SourceConfigurationError("provide exact fresh source snapshots for current checked round")
    return cache


def _source_attempt_prerequisites(p,validated,source_reader,source_capture_origin,cache=None):
    """Reject deterministic configuration errors without spending the one attempt.

    Preserve ordinary direct/no-search stateless capture behavior. A cache-only collection has
    no need for a fresh adapter. Do not evaluate a caller's descriptor or
    dynamic lookup before the claim: indeterminate reader behavior belongs to
    the real collection attempt, not validation.
    """
    cache=_collection_prerequisites(p,validated,source_reader,cache)
    if not p["picked"]:return cache
    if type(source_capture_origin) is not str or source_capture_origin not in ("CALLER_SUPPLIED_READER","IMPORTED_EXPLICIT_SNAPSHOT"):
        raise _SourceConfigurationError("unrecognized caller-declared source acquisition")
    if p["current"]["origin"]=="FIXTURE" and issubclass(type(source_reader),Sources):
        raise _SourceConfigurationError("fixture may not use live research transport")
    if not p["waves"] or cache["fresh_urls"]:
        cls=type(source_reader)
        dynamic=(getattr_static(cls,"__getattr__",None) is not None or
                 getattr_static(cls,"__getattribute__",None) is not object.__getattribute__)
        method=getattr_static(source_reader,"read",None)
        if not dynamic and not callable(method) and getattr_static(type(method),"__get__",None) is None:
            raise _SourceConfigurationError("explicit source adapter with read method required")
    return cache


def _collect_prepared(p,validated,*,source_reader,source_capture_origin,cache=None):
    cache=_collection_prerequisites(p,validated,source_reader,cache)
    return _collect_ready(p,source_reader=source_reader,source_capture_origin=source_capture_origin,cache=cache)


def _collect_ready(p,*,source_reader,source_capture_origin,cache):
    """Only a prepared invocation whose deterministic prerequisites passed."""
    residual=p.get("prepared_residual_plan_fingerprint") is not None
    if residual:_assert_prepared_residual_plan(p)
    # Every returned round is an exact original, including no-hit, held,
    # and cache-only rounds with no callback. Keep mutable result fields
    # independent of the caller before collection/return, sharing only the
    # already private validated wave archive (no extra history replay/copy).
    keys=("current","work","picked","query_plan","routed","unresolved","search_result","retained_plan","direct_allocation")
    memo={}
    p={**p,**_isolate({k:p[k] for k in keys},memo)}
    cache=_isolate(cache,memo)
    waves=p["waves"];current=p["current"];work=p["work"];picked=p["picked"]
    collection=None
    if picked:
        if waves:
            collection=_collect_from_plan(current,picked,cache,reader=source_reader,capture_origin=source_capture_origin)
        else:
            _assert_prepared_request(p)
            packet=_prepare_from_work(current,picked,work)
            collection=_collect_packet(current,packet,reader=source_reader,capture_origin=source_capture_origin)
    return _collected_round_receipt(p,collection)


def _collected_round_receipt(p,collection):
    """Reconstruct the exact normal round envelope without transport."""
    result={"protocol":"goal5_bounded_research_round_v1","phase":p["phase"],"active_request":p["current"],
            "prior_waves":p["waves"],"workbench":p["work"],"directives":p["picked"],"query_plan":p["query_plan"],
            "search_result":p["search_result"],"lead_routing":p["routed"],"collection":collection,
            "unresolved":p["unresolved"],"source_context_authenticated":False,
            "independent_review_authenticated":False,"execution_authorized":False,"authority":NOT_AUTHORIZED,
            "next_step":"Bind exact quote notes to every new review receipt; use complete_round with original history. No inferred semantic review."}
    if p["retained_first"]:
        result["retained_review_plan"]=p["retained_plan"]
        if not p["picked"]:result["next_step"]="Start a current exact retained review batch and replan; no fresh collection required yet."
    if p["lead_policy"]!="ORDERED":result.update(lead_policy=p["lead_policy"],direct_allocation=p["direct_allocation"])
    if p["max_fresh_reads"] is not None:result["max_fresh_reads"]=p["max_fresh_reads"]
    return dict(result,round_fingerprint=_fingerprint(result))



def _isolate(value, memo=None):
    """Fast exact built-in container copy; preserve aliases and fallback copy semantics.

    The common receipt tree is JSON-shaped. Do not serialize/normalize away
    Python types or aliases, and do not share mutable caller/session objects.
    """
    kind=type(value)
    if kind in (str,int,float,bool,type(None)):
        return value
    if memo is None:memo={}
    key=id(value)
    if key in memo:return memo[key]
    if kind is dict:
        result={};memo[key]=result
        for k,v in value.items():result[_isolate(k,memo)]=_isolate(v,memo)
        return result
    if kind is list:
        result=[];memo[key]=result
        result.extend(_isolate(v,memo) for v in value)
        return result
    return deepcopy(value,memo)


def _session_status(attempted,failed,round_,completed):
    """Read-only invocation-local recovery state, never a persisted proof."""
    if completed:
        state,action="COMPLETED","RETAIN_COMPLETION_OR_RECOVER_ORIGINAL_FOR_READ_ONLY_REPLAY"
    elif round_ is not None:
        state,action=(("COLLECTED","RECOVER_EXACT_ROUND_AND_BIND_EXPLICIT_REVIEW") if round_["collection"] is not None
                      else ("RETURNED_NO_COLLECTION","RECOVER_EXACT_ROUND_AND_FOLLOW_PREVIEW_NEXT_ACTION"))
    elif failed:
        state,action="FAILED_NO_ROUND","RECONCILE_ATTEMPT_BEFORE_ANY_EXPLICIT_NEW_SESSION"
    elif attempted:
        state,action="IN_FLIGHT","AWAIT_OR_RECONCILE_CURRENT_ATTEMPT"
    else:
        state,action="PREPARED","CHECK_CURRENT_PREVIEW_AND_PREREQUISITES"
    return dict(protocol="goal5_invocation_session_status_v1",state=state,next_action=action,
                attempt_consumed=attempted,round_fingerprint=None if round_ is None else round_["round_fingerprint"],
                collection_receipt_available=round_ is not None and round_["collection"] is not None,
                execution_authorized=False)


def _recover_session_round(round_,expected_round_fingerprint):
    if round_ is None or round_["round_fingerprint"]!=expected_round_fingerprint:
        raise ValueError("exact returned session round required; no recovery without original receipt")
    return _isolate(round_)


class ResearchRoundSession:
    """Invocation-local, single-collection coordinator over immutable input copies.

    Only internal validated history and freshly replayed exact search receipts
    are used. External serialized receipts continue to require full validation.
    """
    def __init__(self,request,waves,directives,*,max_queries,max_urls_per_association,max_unique_urls,anchors,defer_associations=None,lead_policy="ORDERED",max_fresh_reads=None,query_policy="ORDERED",recheck_associations=None):
        self.__validated=_validate_history(waves)
        self.__p=_prepare(_isolate(request),self.__validated,_isolate(directives),max_queries=max_queries,
            max_urls_per_association=max_urls_per_association,max_unique_urls=max_unique_urls,anchors=_isolate(anchors),
            defer_associations=_isolate(defer_associations),lead_policy=lead_policy,max_fresh_reads=max_fresh_reads,query_policy=query_policy,recheck_associations=_isolate(recheck_associations))
        self.__limits=(max_urls_per_association,max_unique_urls);self.__cache=None
        self.__attempted=False;self.__failed=False;self.__result=None;self.__completed=False
        self.__lock=Lock()

    def __cache_plan(self):
        p=self.__p
        if self.__cache is None and p["picked"] and p["waves"]:
            self.__cache=_cache_plan(p,self.__validated)
        return self.__cache

    def preview(self):
        with self.__lock:
            return _isolate(_preview_prepared(self.__p,self.__validated,self.__cache_plan()))

    def status(self):
        with self.__lock:
            return _session_status(self.__attempted,self.__failed,self.__result,self.__completed)

    def recover_collected(self,*,expected_round_fingerprint):
        with self.__lock:
            return _recover_session_round(self.__result,expected_round_fingerprint)

    def attach_search_result(self,result):
        with self.__lock:
            if self.__attempted:raise ValueError("research session already attempted; retain original result")
            _attach_result(self.__p,_isolate(result),*self.__limits)
            self.__cache=None

    def collect(self,*,source_reader=None,source_capture_origin="CALLER_SUPPLIED_READER",expected_preview_fingerprint=None):
        with self.__lock:
            if self.__attempted:raise ValueError("research session already attempted; retain original result")
            cache=self.__cache_plan()
            if expected_preview_fingerprint is not None:
                p=_preview_prepared(self.__p,self.__validated,cache)
                if p["preview_fingerprint"]!=expected_preview_fingerprint:
                    raise ValueError("exact current research preview required before reads")
            cache=_source_attempt_prerequisites(self.__p,self.__validated,source_reader,source_capture_origin,cache)
            # Claim only after deterministic prerequisites. Release the lock
            # before transport, but prohibit another collection or attachment
            # even if the reader or construction raises after a real read.
            self.__attempted=True
        try:
            result=_collect_ready(self.__p,source_reader=source_reader,
                                  source_capture_origin=source_capture_origin,cache=cache)
        except BaseException:
            with self.__lock:self.__failed=True
            raise
        with self.__lock:
            self.__result=result
        return _isolate(result)

    def complete(self,notes,*,expected_round_fingerprint,recheck_by=None,separate_deadlines=False):
        """Bind explicit notes to this session's exact collected private round."""
        with self.__lock:
            if self.__result is None or self.__completed:
                raise ValueError("one collected and not completed research session round required")
            if self.__result["round_fingerprint"]!=expected_round_fingerprint:
                raise ValueError("exact collected research session round fingerprint required")
            result=_isolate(_complete(self.__result,_isolate(notes),recheck_by=recheck_by,
                                     validated=self.__validated,separate_deadlines=separate_deadlines))
            self.__completed=True
            return result


def start_retained_review_round(request,waves,worksheet,batch_fingerprint,*,projection_at=None):
    """Rebuild a current generated worksheet, then collect only its selected local batch.

    A caller's fingerprint is an integrity selector, not independent authority.
    No search or source reader exists on this path. All other observations and
    explicitly deferred associations remain pending against original history.
    """
    if not isinstance(worksheet,dict) or worksheet.get("protocol")!="goal5_exact_retained_review_worksheet_v1":
        raise ValueError("exact generated retained-review worksheet required")
    validated=_validate_history(waves)
    if not validated[0] or len(validated[0])>=MAX_RETAINED_WAVES:
        raise ValueError("bounded retained review archive required")
    merged=_project_history(request,validated)
    current=merged["next_request"];work=merged["workbench"]
    exclusions=worksheet.get("excluded_associations")
    if not isinstance(exclusions,list) or len(exclusions)>1024:
        raise ValueError("bounded explicit retained review deferrals required")
    excluded=set()
    for a in exclusions:
        _fields(a,("task_id","alternative"))
        if (not isinstance(a["task_id"],str) or not a["task_id"] or
            (a["alternative"] is not None and not isinstance(a["alternative"],str))):
            raise ValueError("exact deferred task and alternative required")
        excluded.add((a["task_id"],a["alternative"]))
    plan=_pending_review_plan(current,validated,merged,max_batches=worksheet.get("max_batches"),excluded=excluded)
    if plan!=worksheet:
        raise ValueError("retained review worksheet no longer matches current request, history and deferrals")
    return _collect_retained_review_batch(validated,merged,plan,batch_fingerprint,projection_at=projection_at)


def _collect_retained_review_batch(validated,merged,plan,batch_fingerprint,*,projection_at=None):
    """Collect only an invocation-local generated/verified exact worksheet.

    Public callers must regenerate and bind the worksheet before this helper.
    No transport, review semantics or extension of the original cutoff.
    """
    if (not validated[0] or len(validated[0])>=MAX_RETAINED_WAVES or merged is None
            or plan["active_request"]!=merged["next_request"]
            or plan["history_fingerprint"]!=_fingerprint(validated[0])):
        raise ValueError("exact current retained review context required")
    current=merged["next_request"];work=merged["workbench"]
    excluded={(a["task_id"],a["alternative"]) for a in plan["excluded_associations"]}
    batches=[b for b in plan["batches"] if b["batch_fingerprint"]==batch_fingerprint]
    if len(batches)!=1:
        raise ValueError("one exact currently admitted worksheet batch required")
    b=batches[0]
    collected=_collect_selected_versions(current,b["directives"],validated,merged,b["selections"],current_work=work,projection_at=projection_at)
    unresolved=[dict(task_id=t,alternative=a,reason="EXPLICIT_RESEARCH_DEFERRAL_RETAINED")
                for t,a in sorted(excluded,key=lambda k:(k[0],str(k[1])))]
    unresolved.extend(dict(reason="RETAINED_REVIEW_BATCH_PENDING",batch_fingerprint=x["batch_fingerprint"],
                           selections=x["selections"],directives=x["directives"])
                      for x in [*plan["batches"],*plan["deferred_batches"]] if x!=b)
    unresolved.extend(dict(reason="RETAINED_REVIEW_FRESH_RECHECK_REQUIRED",**x) for x in plan["fresh_rechecks"])
    unresolved.extend(dict(reason="RETAINED_REVIEW_OBSERVATION_DEFERRED",**x) for x in plan["deferred_observations"])
    result=dict(protocol="goal5_bounded_research_round_v1",phase="EXACT_RETAINED_REVIEW",active_request=current,
        prior_waves=validated[0],workbench=work,directives=b["directives"],query_plan=None,search_result=None,
        lead_routing=None,collection=collected,unresolved=unresolved,source_context_authenticated=False,
        independent_review_authenticated=False,execution_authorized=False,authority=NOT_AUTHORIZED,
        retained_review_selection=dict(worksheet_fingerprint=plan["worksheet_fingerprint"],
            batch_fingerprint=batch_fingerprint,recheck_by=b["recheck_by"]),
        next_step="Review each exact quote; complete with original cutoff and replan. No inferred semantic review.")
    return dict(result,round_fingerprint=_fingerprint(result))


def _continuation_references(round_):
    """Retain transport selectors across completion; never authenticate them.

    Exact original receipts remain required by the next continuation. Do not
    change the existing wave schema or treat a caller-controlled hash as proof.
    """
    manifest="continuation_manifest_fingerprint"
    single="continuation_origin_round_fingerprint"
    multi="continuation_origin_round_fingerprints"
    present={k for k in (manifest,single,multi) if k in round_}
    if not present:return {}
    def digest(value):
        return isinstance(value,str) and len(value)==64 and all(c in "0123456789abcdef" for c in value)
    if present not in ({manifest,single},{manifest,multi}) or not digest(round_[manifest]):
        raise ValueError("complete bound continuation references required")
    if single in present:
        if not digest(round_[single]):raise ValueError("exact original round fingerprint required")
    else:
        ids=round_[multi]
        if (not isinstance(ids,list) or not 1<=len(ids)<=16 or not all(digest(x) for x in ids)
                or len(set(ids))!=len(ids)):
            raise ValueError("unique bounded original round fingerprints required")
    result={k:deepcopy(round_[k]) for k in (manifest,single,multi) if k in present}
    if round_.get("phase")=="EXACT_RETAINED_REVIEW":
        selection=round_.get("retained_review_selection")
        if (not isinstance(selection,dict) or set(selection)!={"worksheet_fingerprint","batch_fingerprint","recheck_by"}
                or not digest(selection["worksheet_fingerprint"]) or not digest(selection["batch_fingerprint"])
                or not isinstance(selection["recheck_by"],str)):
            raise ValueError("exact bound retained batch reference required")
        c=round_["collection"];roots=c.get("reused_pages",[])
        if (not roots or len(roots)!=len(c["pages"])
                or {r["original_recheck_by"] for r in roots}!={selection["recheck_by"]}):
            raise ValueError("selected worksheet cutoff mismatch")
        result["retained_review_selection"]=deepcopy(selection)
    return result


def complete(round_,notes,*,recheck_by=None,separate_deadlines=False):
    return _complete(round_,notes,recheck_by=recheck_by,separate_deadlines=separate_deadlines)


def _validate_collected_round(round_):
    if (not isinstance(round_,dict) or round_.get("protocol")!="goal5_bounded_research_round_v1"
            or round_.get("round_fingerprint")!=_fingerprint({k:v for k,v in round_.items() if k!="round_fingerprint"})
            or round_.get("execution_authorized") is not False or round_.get("collection") is None):
        raise ValueError("exact round with collected review context required")


def complete_window_review_round(round_,results,selections,*,expected_round_fingerprint,
                                 expected_progress_fingerprint,max_chars,overlap_chars,
                                 max_next_windows,recheck_by=None,next_policy="ORDERED",context_resolutions=None,
                                 separate_deadlines=False):
    """Complete through the existing original-wave gate using explicit window evidence.

    The caller must retain the returned window receipt alongside the original
    round and ordinary archive; the ordinary wave schema remains unchanged.
    Do not turn a partially seen or contrary source into a supportive review.
    These are caller declarations, not independent source or claim admission.
    """
    from execution_workbench_sources import reconcile_review_windows
    _validate_collected_round(round_)
    if round_["round_fingerprint"]!=expected_round_fingerprint:
        raise ValueError("exact original round fingerprint required")
    c=round_["collection"]
    progress=reconcile_review_windows(round_["active_request"],round_["directives"],c,
        expected_fingerprint=c["collection_fingerprint"],max_chars=max_chars,
        overlap_chars=overlap_chars,results=results,max_next_windows=max_next_windows,next_policy=next_policy,
        context_resolutions=context_resolutions)
    if progress["progress_fingerprint"]!=expected_progress_fingerprint:
        raise ValueError("changed exact window review progress")
    by_id={r["review_id"]:r for r in progress["associations"]}
    by_obs={o["observation_id"]:o for o in progress["observations"]}
    if not isinstance(selections,list) or len(selections)>len(by_id):
        raise ValueError("bounded explicit final observation selections required")
    notes, chosen={}, {}
    for selection in selections:
        _fields(selection,("review_id","observation_id"))
        rid,oid=selection["review_id"],selection["observation_id"]
        if (not isinstance(rid,str) or not isinstance(oid,str) or rid in chosen
                or rid not in by_id or oid not in by_obs or by_obs[oid]["review_id"]!=rid):
            raise ValueError("unknown, duplicate or mismatched exact observation selection")
        row,o=by_id[rid],by_obs[oid]
        classification=o["classification"]
        if row["contrary_observations"] and classification!="CONTRADICTS":
            raise ValueError("contrary window context requires explicit contrary selection before completion")
        if (row["unseen_windows"] or row["context_hold_windows"]) and classification not in (
                "CONTRADICTS","PARTIAL","UNKNOWN"):
            raise ValueError("unresolved window context cannot become supportive or scope-complete review")
        chosen[rid]=dict(selection)
        notes[rid]={k:o[k] for k in ("review_id","quote","classification","claim","decision_effect")}
    if any(row["contrary_observations"] and rid not in chosen for rid,row in by_id.items()):
        # The ordinary wave archive does not include this auxiliary receipt.
        # Do not permit a caller to complete that wave while omitting a known
        # adverse classification, even if all other associations stay pending.
        raise ValueError("known contrary window context requires explicit contrary selection before completion")
    order=[r["review_id"] for r in progress["unreviewed"]]
    selected_notes=[notes[rid] for rid in order if rid in notes]
    receipt=dict(protocol="goal5_untrusted_window_round_completion_v1",
                 round_fingerprint=expected_round_fingerprint,progress=progress,
                 selections=[chosen[rid] for rid in order if rid in chosen],
                 notes=deepcopy(selected_notes),unselected_review_ids=[rid for rid in order if rid not in chosen],
                 independent_review_authenticated=False,source_context_authenticated=False,
                 best_proven=False,execution_authorized=False,authority=NOT_AUTHORIZED,
                 limitation="Keep this caller-declared window receipt with the original round and ordinary "
                            "review waves; normal archive stores the original wave, not this auxiliary receipt. "
                            "Independent source/scope/semantic review is still required.")
    if progress["metrics"]["duplicate_results"]:
        # The normalized journal omits duplicate submissions; preserve raw
        # inputs when necessary to reproduce the exact approved progress hash.
        receipt["submitted_results"]=deepcopy(results)
    done=complete(deepcopy(round_),selected_notes,recheck_by=recheck_by,separate_deadlines=separate_deadlines)
    if separate_deadlines:
        receipt.update(protocol="goal5_untrusted_window_round_completion_v2",
            recheck_by=done["deadline_partition"]["requested_recheck_by"],
            wave_fingerprints=[_fingerprint(w) for w in done["waves"][len(round_["prior_waves"]):]],
            deadline_partition=deepcopy(done["deadline_partition"]),
            limitation="Keep this caller-declared window receipt with the exact original round and all "
                       "derived ordinary waves; independent source/scope/semantic review is still required.")
    else:
        receipt["recheck_by"]=done["waves"][-1]["recheck_by"]
        receipt["wave_fingerprint"]=_fingerprint(done["waves"][-1])
    receipt["receipt_fingerprint"]=_fingerprint(receipt)
    return {**done,"window_review_receipt":receipt}


def _complete(round_,notes,*,recheck_by=None,validated=None,separate_deadlines=False):
    if type(separate_deadlines) is not bool:raise ValueError("explicit boolean deadline separation required")
    _validate_collected_round(round_)
    continuation=_continuation_references(round_)
    c=round_["collection"]
    if recheck_by is None:
        if round_.get("phase")!="EXACT_RETAINED_REVIEW":
            raise ValueError("explicit original review cutoff required")
        roots=c.get("reused_pages",[])
        if not roots or len(roots)!=len(c["pages"]) or len({r["original_recheck_by"] for r in roots})!=1:
            raise ValueError("exact shared original cutoff required")
        recheck_by=roots[0]["original_recheck_by"]
        if round_.get("retained_review_selection",{}).get("recheck_by")!=recheck_by:
            raise ValueError("selected worksheet cutoff mismatch")
    if separate_deadlines:
        from execution_workbench_round_deadlines import _partition_round_waves,_partition_receipt
        added,mappings=_partition_round_waves(round_,notes,recheck_by)
        if len(round_["prior_waves"])+len(added)>MAX_RETAINED_WAVES:
            raise ValueError("bounded retained waves; all exact deadline groups required")
        if validated is None:validated=_validate_history(round_["prior_waves"])
        elif round_["prior_waves"]!=validated[0]:raise ValueError("exact session prior history required")
        for item in added:validated=_extend_validated_wave(validated,item)
        merged=_project_history(round_["active_request"],validated)
        result={**merged,"waves":validated[0],"round_fingerprint":round_["round_fingerprint"],
            "original_unresolved":round_["unresolved"],"execution_authorized":False,**continuation}
        return dict(result,deadline_partition=_partition_receipt(round_,notes,recheck_by,added,mappings))
    wave={"request":round_["active_request"],"directives":round_["directives"],"collection":c,
          "notes":notes,"expected_fingerprint":c["collection_fingerprint"],"recheck_by":recheck_by}
    waves=[*round_["prior_waves"],wave]
    if validated is None:
        merged=merge_context(round_["active_request"],waves)
    else:
        if round_["prior_waves"]!=validated[0]:
            raise ValueError("exact session prior history required")
        merged=_project_history(round_["active_request"],_extend_validated_wave(validated,wave))
    return {**merged,"waves":waves,"round_fingerprint":round_["round_fingerprint"],
            "original_unresolved":round_["unresolved"],"execution_authorized":False,**continuation}
