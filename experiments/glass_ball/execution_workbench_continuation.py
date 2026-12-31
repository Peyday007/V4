"""Plan the next bounded source wave from exact previously returned leads.

This is transport planning, not source admission, new search, or business
selection. The original round and complete wave history remain the receipts.
"""
from collections import defaultdict
from threading import Lock
from execution_intelligence import _fingerprint, _time, NOT_AUTHORIZED
from execution_dry_run import _public_urls
from execution_workbench import build, _fields
from execution_workbench_sources import prepare
from execution_workbench_retention import _validate_history,_project_history
from execution_workbench_cache import _retained_body_index, _pending_review_plan
from execution_workbench_queries import _validated_route_candidates,_allocate_priority_coverage,_complete_lead_groups,_RESIDUAL_QUERY_POLICIES,_check
from execution_workbench_round import (_covered_associations,_active_reviewed_links,_prepare,_cache_plan,_preview_prepared,_collect_prepared,
                                        _collect_retained_review_batch,_isolate,_complete,_session_status,_recover_session_round,
                                        _source_attempt_prerequisites,_collect_ready)


def _prior_leads(round_):
    if (not isinstance(round_,dict) or round_.get("protocol")!="goal5_bounded_research_round_v1"
            or round_.get("execution_authorized") is not False
            or round_.get("round_fingerprint")!=_fingerprint({k:v for k,v in round_.items() if k!="round_fingerprint"})):
        raise ValueError("exact original research round required")
    prior=round_["active_request"]
    work=build(prior)
    if work!=round_["workbench"]:raise ValueError("original round task mismatch")
    tasks={t["task_id"]:t for t in work["tasks"]};rows={};explicit=set()
    recheck_candidates=defaultdict(set)
    def add(row,urls,source):
        key=(row["task_id"],row["alternative"])
        if key[0] not in tasks or key[1] not in (tasks[key[0]]["alternatives"] or [None]):
            raise ValueError("original lead association mismatch")
        if not isinstance(urls,list) or len(urls)>64:raise ValueError("invalid original lead list")
        for url in urls:
            _public_urls([url])
            sources=rows.setdefault((*key,url),[])
            if source not in sources:sources.append(source)
    qp=round_["query_plan"];sr=round_["search_result"]
    if qp is not None and qp.get("query_policy") in _RESIDUAL_QUERY_POLICIES:
        skipped={(x["task_id"],x["alternative"]) for x in qp["skip_associations"]}
        hold_reasons={"EXPLICIT_RESEARCH_DEFERRAL_RETAINED","PRIOR_LEAD_BLOCKER_TEMPORARY_QUERY_HOLD",
            "EXACT_DISPUTED_QUERY_NEEDS_NEW_EVIDENCE","EXACT_EMPTY_QUERY_NEEDS_EXPLICIT_REFRESH_OR_NEW_EVIDENCE",
            "AMBIGUOUS_ORIGINAL_LITERAL_ANCHOR_SELECTION_REQUIRED","MISSING_EXACT_ORIGINAL_ANCHOR_LINEAGE",
            "EXACT_NO_LEAD_SEARCH_RETRY_REQUIRED","EXACT_READY_RECHECK_RETRY_TEMPORARILY_DEFERRED",
            "EXACT_SCOPE_EXCLUDED_QUERY_NEEDS_NEW_SOURCE_OR_REFRESH",
            "QUERY_RETAINED_REVIEW_REQUIRED"}
        held={(x["task_id"],x["alternative"]) for x in round_["unresolved"] if x["reason"] in hold_reasons}&skipped
        if held!={(x["task_id"],x["alternative"]) for x in qp.get("residual_context",{}).get("excluded_associations",[])}:
            raise ValueError("residual original hold context mismatch")
        if sr is None:_check(prior,qp,prior_waves=round_["prior_waves"])
    if sr is not None:
        candidates,rejected=_validated_route_candidates(prior,qp,sr,max_urls_per_association=4,max_unique_urls=36,
            prior_waves=round_["prior_waves"])
        routing=round_["lead_routing"]
        # The rejected rows are part of the exact search-routing evidence,
        # not an independent caller assertion that a usable lead was absent.
        if routing.get("rejected_leads")!=rejected:
            raise ValueError("original rejected lead receipt mismatch")
        ledger=routing["lead_routing"]
        if len(ledger)!=len(candidates) or routing["search_result"]!=sr or routing["query_plan"]!=qp:
            raise ValueError("inconsistent original lead receipt")
        # Reconstruct the exclusions from the exact original history, not
        # from a caller's ledger assertion or current/future evidence.
        rechecked={(x["task_id"],x["alternative"]) for x in qp.get("recheck_associations",[])}
        excluded=set()
        if rechecked and round_["prior_waves"]:
            validated=_validate_history(round_["prior_waves"])
            merged=_project_history(prior,validated)
            changed=_retained_body_index(validated,merged)[1]
            excluded={x for x in _active_reviewed_links(merged,validated,changed_urls=changed) if x[:2] in rechecked}
        selected=[]
        for c,row in zip(candidates,ledger):
            assoc=c["association"];urls=row["selected_urls"]
            key=(assoc["task_id"],assoc["alternative"])
            previously=[u for u in c["safe"] if (*key,u) in excluded]
            available=[u for u in c["safe"] if u not in previously]
            if (row.get("already_reviewed_urls",[])!=previously or row["query_id"]!=c["query"]["query_id"] or row["task_id"]!=assoc["task_id"] or row["alternative"]!=assoc["alternative"]
                    or not isinstance(urls,list) or len(urls)>4 or len(set(urls))!=len(urls)
                    or any(u not in available for u in urls)
                    or row["remaining_urls"]!=[u for u in available if u not in urls]):
                raise ValueError("original search lead allocation mismatch")
            if urls:selected.append(dict(task_id=assoc["task_id"],alternative=assoc["alternative"],urls=urls))
            # Only exact novel links from an explicitly reopened query qualify;
            # retain already-reviewed hits in the original lead ledger unchanged.
            if key in rechecked:recheck_candidates[key].update(available)
            add(assoc,c["safe"],dict(kind="RETAINED_SEARCH_LEAD",query_id=row["query_id"],search_fingerprint=sr["search_fingerprint"]))
        # The original provider allocation is immutable, even when the
        # collection deferred a selected URL for exact retained review.
        if selected!=routing["directives"]:
            raise ValueError("original selected search links mismatch")
        withheld=set()
        admitted={(d["task_id"],d["alternative"],u) for d in selected for u in d["urls"]}
        retained={(d["task_id"],d["alternative"],u)
                  for b in round_.get("retained_review_plan",{}).get("batches",[])
                  for d in b["directives"] for u in d["urls"]}
        for d in round_["unresolved"]:
            if d["reason"]!="SEARCH_RETAINED_REVIEW_REQUIRED":continue
            _fields(d,("task_id","alternative","urls","reason"))
            if not isinstance(d["urls"],list) or not d["urls"]:raise ValueError("invalid retained search deferral")
            for u in d["urls"]:
                key=(d["task_id"],d["alternative"],u)
                if key not in admitted or key not in retained or key in withheld:
                    raise ValueError("unmatched retained search deferral")
                withheld.add(key)
        remaining=[]
        for d in selected:
            urls=[u for u in d["urls"] if (d["task_id"],d["alternative"],u) not in withheld]
            if urls:remaining.append(dict(d,urls=urls))
        if remaining!=round_["directives"]:
            raise ValueError("original selected direct links mismatch")
    elif qp and qp["queries"]:
        raise ValueError("prior round missing search response")
    else:
        for d in round_["directives"]:add(d,d["urls"],dict(kind="ORIGINAL_DIRECT_LEAD"))
    for d in round_["unresolved"]:
        reason=d["reason"]
        if reason=="EXPLICIT_RESEARCH_DEFERRAL_RETAINED":
            explicit.add((d["task_id"],d["alternative"]))
        elif reason in ("DIRECT_READ_BUDGET_DEFERRED","DIRECT_RETAINED_REVIEW_REQUIRED"):
            add(d,d["urls"],dict(kind="ORIGINAL_UNREAD_DIRECT_LEAD"))
        elif reason in ("EXPLICIT_DIRECT_LEAD_DEFERRAL_RETAINED","READY_OR_PREREQUISITE_DEFERRED") and "directive" in d:
            lead=d["directive"]
            add(lead,lead["urls"],dict(kind="ORIGINAL_DEFERRED_DIRECT_LEAD"))
            if reason=="EXPLICIT_DIRECT_LEAD_DEFERRAL_RETAINED":explicit.add((lead["task_id"],lead["alternative"]))
    return prior,rows,explicit,recheck_candidates


def _continuation_inputs(waves,prior_round,*,multi,keep_archive=False):
    """Resolve full originals or explicit selectors against the same exact archive.

    Do not re-decode the archive for history validation or accept a precomputed
    decision/manifest as an original. The existing current-scope, exact closed
    wave and lead validation still runs on the selected originals.
    """
    bound_archive=None
    if isinstance(prior_round,dict) and ("archive_fingerprint" in prior_round or multi):
        from execution_workbench_archive import _select_archive_context,_validate_round_selectors,_resolve_archive_input,_window_receipts
        key="round_fingerprints" if multi else "round_fingerprint"
        _fields(prior_round,("archive_fingerprint",key))
        ids=prior_round[key] if multi else [prior_round[key]]
        _validate_round_selectors(ids,prior_round["archive_fingerprint"])
        archive=_resolve_archive_input(waves)
        waves,selected,originals=_select_archive_context(archive,ids,expected_fingerprint=prior_round["archive_fingerprint"])
        if keep_archive:
            bound_archive=(prior_round["archive_fingerprint"],waves,originals,_window_receipts(archive))
        prior_round=selected if multi else selected[0]
    elif keep_archive and isinstance(waves,dict):
        # Only isolated in-memory archives reach this private session path.
        from execution_workbench_archive import _decode,_window_receipts
        archive=waves
        root=archive.get("archive_fingerprint")
        waves,originals=_decode(archive)
        bound_archive=(root,waves,originals,_window_receipts(archive))
    return _validate_history(waves),prior_round,bound_archive


_RESIDUAL_POLICY="BOUNDED_PRIORITY_RESIDUAL_COMPLETE_TASK_COVERAGE"
_RESIDUAL_EXCHANGE_POLICY="BOUNDED_PRIORITY_RESIDUAL_EXCHANGE_COMPLETE_TASK_COVERAGE"
_LEGACY_POLICY="BOUNDED_PRIORITY_COVERAGE"
_RESIDUAL_BASIS="CURRENT_ACTIVE_CONTEXT_PLUS_ALL_REMAINING_NAMED_ALTERNATIVE_LEADS_NOT_EVIDENCE"


def _residual_groups(keys,rows,held,covered,pending,ready,ready_rechecks):
    """Credit only active scoped context for pending tasks, never a held/reopened scope.

    Selected leads still need independent review. No decision is completed
    merely by scheduling all remaining named associations.
    """
    keyed=set(keys);scope_ids={tid for tid,_,_ in rows}
    tasks={};credits=[];scopes=[]
    for tid,t in {**pending,**{tid:t for tid,t in ready.items() if any(k[0]==tid for k in ready_rechecks)}}.items():
        if tid not in scope_ids:continue
        named=t["alternatives"] or [None]
        credited=[a for a in named if tid in pending and t["route"]!="RESOLVE_CONFLICT" and
                  (tid,a) in covered and (tid,a) not in held and (tid,a) not in keyed]
        remaining=[a for a in named if a not in credited]
        if not remaining:continue # already context-covered; not newly completed
        tasks[tid]={**t,"alternatives":remaining}
        credits.extend(dict(task_id=tid,alternative=a) for a in credited)
        scopes.append(dict(task_id=tid,previous_active_context_alternatives=credited,
                           remaining_named_alternatives=remaining))
    return _complete_lead_groups(keys,tasks),credits,scopes


def plan_continuation(request,waves,prior_round,*,max_urls_per_association,max_unique_urls,
                      retry_failed=False,resume_associations=None,max_fresh_reads=None,allocation_policy=_LEGACY_POLICY):
    """Recompute from the original round as the exact append-only history grows."""
    validated,prior_round,_=_continuation_inputs(waves,prior_round,multi=False)
    return _plan_continuation(request,validated,prior_round,
        max_urls_per_association=max_urls_per_association,max_unique_urls=max_unique_urls,
        retry_failed=retry_failed,resume_associations=resume_associations,max_fresh_reads=max_fresh_reads,allocation_policy=allocation_policy)


def _check_continuation_budget(max_urls_per_association,max_unique_urls,retry_failed,max_fresh_reads,allocation_policy):
    if allocation_policy not in (_LEGACY_POLICY,_RESIDUAL_POLICY,_RESIDUAL_EXCHANGE_POLICY):raise ValueError("explicit supported continuation allocation policy required")
    if (type(max_urls_per_association) is not int or not 1<=max_urls_per_association<=4
        or type(max_unique_urls) is not int or not 1<=max_unique_urls<=36 or type(retry_failed) is not bool
        or (max_fresh_reads is not None and (type(max_fresh_reads) is not int or not 0<=max_fresh_reads<=max_unique_urls))):
        raise ValueError("explicit bounded continuation budgets required")


def _checked_origin(request,records,prior_round):
    prior,rows,explicit,rechecks=_prior_leads(prior_round)
    old=prior_round["prior_waves"]
    if records[:len(old)]!=old:raise ValueError("original round history not preserved")
    if prior_round["collection"] is not None:
        # The original round must have been closed into a validated wave, even
        # if review was partial or all reads failed. No implied successful read.
        if len(records)<=len(old) or any(records[len(old)][k]!=v for k,v in (
                ("request",prior),("directives",prior_round["directives"]),("collection",prior_round["collection"]))):
            from execution_workbench_round_deadlines import _assert_partition_closes_round
            _assert_partition_closes_round(records,prior_round)
    if (build(request)["scope_fingerprint"]!=build(prior)["scope_fingerprint"]
            or request["origin"]!=prior["origin"] or _time(request["as_of"])<_time(prior["as_of"])):
        raise ValueError("continuation requires current original opportunity scope")
    # The original prefix and as_of distinguish a new exact review from
    # earlier support or a duplicate/reordered historical wave.
    groups=[(key,frozenset(urls),len(old),_time(prior["as_of"]),
             _time(prior_round["search_result"]["captured_at"]))
            for key,urls in rechecks.items() if urls]
    return rows,explicit,groups


def _plan_continuation(request,validated,prior_round,*,max_urls_per_association,max_unique_urls,
                       retry_failed=False,resume_associations=None,max_fresh_reads=None,allocation_policy=_LEGACY_POLICY):
    _check_continuation_budget(max_urls_per_association,max_unique_urls,retry_failed,max_fresh_reads,allocation_policy)
    rows,explicit,rechecks=_checked_origin(request,validated[0],prior_round)
    resume_associations=[] if resume_associations is None else resume_associations
    if not isinstance(resume_associations,list) or len(resume_associations)>1024:
        raise ValueError("bounded explicit resumption required")
    resume=set()
    for a in resume_associations:
        _fields(a,("task_id","alternative"))
        key=(a["task_id"],a["alternative"])
        if key not in explicit or key in resume:raise ValueError("resume must match unique original explicit deferral")
        resume.add(key)
    return _plan_merged_leads(request,validated,rows,explicit-resume,rechecks=rechecks,
        receipt_fields=dict(protocol="goal5_exact_prior_lead_continuation_v1",
            prior_round_fingerprint=prior_round["round_fingerprint"],prior_unresolved=prior_round["unresolved"]),
        max_urls_per_association=max_urls_per_association,max_unique_urls=max_unique_urls,
        retry_failed=retry_failed,max_fresh_reads=max_fresh_reads,allocation_policy=allocation_policy)


def plan_multi_continuation(request,waves,prior_rounds,*,max_urls_per_association,max_unique_urls,
                            retry_failed=False,resume_origins=None,max_fresh_reads=None,allocation_policy=_LEGACY_POLICY):
    """Union bounded exact original lead receipts, then allocate one shared budget.

    A repeated URL/association is one opportunity to review, with every original
    attribution intact. Deferrals remain held until each declaring origin is
    explicitly resumed. No search or semantic adjudication is performed.
    """
    validated,prior_rounds,_=_continuation_inputs(waves,prior_rounds,multi=True)
    return _plan_multi_continuation(request,validated,prior_rounds,
        max_urls_per_association=max_urls_per_association,max_unique_urls=max_unique_urls,
        retry_failed=retry_failed,resume_origins=resume_origins,max_fresh_reads=max_fresh_reads,allocation_policy=allocation_policy)


def _plan_multi_continuation(request,validated,prior_rounds,pending_policy=None,/,*,max_urls_per_association,max_unique_urls,
                             retry_failed=False,resume_origins=None,max_fresh_reads=None,allocation_policy=_LEGACY_POLICY):
    _check_continuation_budget(max_urls_per_association,max_unique_urls,retry_failed,max_fresh_reads,allocation_policy)
    if not isinstance(prior_rounds,list) or not 1<=len(prior_rounds)<=16:
        raise ValueError("one to sixteen explicit original rounds required")
    rows={};origin_ids=[];unresolved=[];deferrals=[];rechecks=[]
    for r in prior_rounds:
        original,explicit,groups=_checked_origin(request,validated[0],r)
        rechecks.extend(groups)
        fid=r["round_fingerprint"]
        if fid in origin_ids:raise ValueError("unique original rounds required")
        origin_ids.append(fid)
        unresolved.append(dict(origin_round_fingerprint=fid,unresolved=r["unresolved"]))
        deferrals.extend((fid,t,a) for t,a in sorted(explicit,key=lambda k:(k[0],str(k[1]))))
        for key,sources in original.items():
            rows.setdefault(key,[]).extend(dict(source,origin_round_fingerprint=fid) for source in sources)
    allowed=set(deferrals);resumed=set()
    resume_origins=[] if resume_origins is None else resume_origins
    if not isinstance(resume_origins,list) or len(resume_origins)>1024:
        raise ValueError("bounded explicit origin resumption required")
    for item in resume_origins:
        _fields(item,("origin_round_fingerprint","task_id","alternative"))
        key=(item["origin_round_fingerprint"],item["task_id"],item["alternative"])
        if key not in allowed or key in resumed:
            raise ValueError("resume must match unique original explicit deferral")
        resumed.add(key)
    held={(t,a) for fid,t,a in allowed-resumed}
    origin_deferrals=[dict(origin_round_fingerprint=fid,task_id=t,alternative=a,resumed=(fid,t,a) in resumed)
                     for fid,t,a in deferrals]
    barrier=pending_policy(origin_deferrals) if pending_policy is not None else None
    return _plan_merged_leads(request,validated,rows,held,rechecks=rechecks,additional_retained_barrier=barrier,
        receipt_fields=dict(protocol="goal5_exact_multi_prior_lead_continuation_v1",
            prior_round_fingerprints=origin_ids,prior_unresolved_by_origin=unresolved,origin_deferrals=origin_deferrals),
        max_urls_per_association=max_urls_per_association,max_unique_urls=max_unique_urls,
        retry_failed=retry_failed,max_fresh_reads=max_fresh_reads,allocation_policy=allocation_policy)


def _source_retry_rotation(validated,merged,keys,eligible,tasks,pending,picked,metrics,complete_groups,
                           cached,max_urls_per_association,max_unique_urls,max_fresh_reads,*,exchange=False):
    """One bounded allocation tie-break over active exact failed collections.

    Distinct caller-recorded collection hashes are scheduling inputs, not
    independently verified network invocations. Count a physical URL once
    per collection, never once per link or repeated review of that receipt.
    """
    selected={u for urls in picked for u in urls}
    if not merged or not selected:return None
    active={h["wave_fingerprint"] for h in merged["history"] if h["status"]=="ACTIVE"}
    failures=defaultdict(set)
    for wave,wid,receipt,*_ in validated[1]:
        if wid in active:
            for row in receipt["missing_reads"]:
                failures[row["url"]].add(wave["collection"]["collection_fingerprint"])
    count=lambda u:len(failures.get(u,()))
    tiers=("BLOCKING","MATERIAL","LATER")
    rank=[tiers.index(tasks[k[0]].get("priority","MATERIAL")) for k in keys]
    tier_candidates=defaultdict(set)
    for k,t in zip(keys,rank):
        tier_candidates[t].update(eligible[k])
    # Do not re-run allocation unless an equally urgent fresh URL really
    # has fewer recorded failures than a currently selected fresh URL.
    if not any(count(u)>count(v) for i,urls in enumerate(picked) for u in urls if u not in cached and count(u)
        for v in tier_candidates[rank[i]]-selected-cached):return None
    # Even without an explicit fresh budget, the collection owner reuses
    # eligible retained bodies. Never swap away a free retained body for
    # a new actual read merely because allocation did not count caching.
    reusable=(cached if max_fresh_reads is not None else
              frozenset(_retained_body_index(validated,merged,urls=set().union(*tier_candidates.values()))[0]))
    order=sorted(range(len(keys)),key=lambda i:min(count(u) for u in eligible[keys[i]]))
    if complete_groups is None:groups=None
    else:
        # Reindex exactly the same named group masks; no eligibility or
        # residual context credit is removed to manufacture a better score.
        groups=[(tid,t,sum(1<<j for j,i in enumerate(order) if mask&(1<<i)),required)
                for tid,t,mask,required in complete_groups]
    lists=[sorted(eligible[keys[i]],key=count) for i in order]
    alternative,am,ao=_allocate_priority_coverage(lists,[rank[i] for i in order],max_urls_per_association,
        max_unique_urls,bounded=True,cached_urls=cached,max_fresh_reads=max_fresh_reads,complete_groups=groups,
        refine_complete=exchange,exchange_complete=exchange)
    candidate=[[] for _ in keys]
    for i,urls in zip(order,alternative):
        # Retain original exact association/link output order; only the
        # previously tied selected subset changes.
        candidate[i]=[u for u in eligible[keys[i]] if u in urls]
    new={u for urls in candidate for u in urls}
    if (len(new)!=len(selected) or new&reusable!=selected&reusable or
            sum(map(count,new))>=sum(map(count,selected))):return None
    # Preserve distinct tasks, covered associations and selected links per
    # tier and pending/READY route. Do not trade a known coverage objective
    # for balancing attempts, even under a capped allocator fallback.
    def coverage(rows):
        return [v for t in range(3) for is_pending in (True,False)
            for ixs in [[i for i,k in enumerate(keys) if rank[i]==t and (k[0] in pending)==is_pending and rows[i]]]
            for v in (len({keys[i][0] for i in ixs}),len(ixs),sum(len(rows[i]) for i in ixs))]
    old,newscore=coverage(picked),coverage(candidate)
    if any(a<b for a,b in zip(newscore,old)):return None
    if complete_groups is not None and any(a<b for a,b in zip(am["priority_complete_score"],metrics["priority_complete_score"])):
        return None
    # Require the actual new selection to contain a lower-attempt peer
    # within the same priority tier and route, not a cross-tier substitution.
    if not any(count(v)<count(u) for i,urls in enumerate(picked) for u in urls if u in selected-new
               for j,other in enumerate(candidate) if rank[j]==rank[i] and
               ((keys[i][0] in pending)==(keys[j][0] in pending)) for v in other if v in new-selected):
        return None
    return candidate,am,ao,dict(
        baseline_selected_failure_receipt_count=sum(map(count,selected)),
        selected_failure_receipt_count=sum(map(count,new)),
        baseline_priority_route_task_association_link_counts=old,priority_route_task_association_link_counts=newscore,
        earlier_failed_sources=[dict(url=u,collection_fingerprints=sorted(failures[u])) for u in sorted(selected-new) if count(u)],
        newly_selected_sources=[dict(url=u,recorded_failure_collection_count=count(u)) for u in sorted(new-selected)],
        limitation="One invocation-local exact retained-lead allocation tie-break; counts distinct caller-recorded active missing-body collections per URL, not authenticated network calls, evidence, or commercial outcomes.")


def _plan_merged_leads(request,validated,rows,held,*,rechecks=(),receipt_fields,max_urls_per_association,max_unique_urls,
                       retry_failed,max_fresh_reads,allocation_policy,additional_retained_barrier=None):
    records=validated[0]
    merged=_project_history(request,validated) if records else None
    current=merged["next_request"] if merged else request
    work=merged["workbench"] if merged else build(current);pending={t["task_id"]:t for t in work["next_tasks"]}
    ready={t["task_id"]:t for t in work["review_queue"]}
    tasks={**pending,**ready}
    residual=allocation_policy in (_RESIDUAL_POLICY,_RESIDUAL_EXCHANGE_POLICY)
    exchange=allocation_policy==_RESIDUAL_EXCHANGE_POLICY
    body_index=_retained_body_index(validated,merged) if merged and (residual or max_fresh_reads is not None) else ({},set())
    covered={(a["task_id"],a["alternative"]) for a in _covered_associations(merged,work,
        changed_urls=body_index[1] if residual else ())}
    # Keep explicit recheck intent only for its exact originally returned
    # novel links. A substantive post-origin support review completes that
    # original scope; do not keep collecting READY alternatives indefinitely.
    # Earlier search/capture metadata or duplicate waves, other scopes and
    # future context cannot close the requested recheck. Supplied reviews remain unauthenticated context.
    opened_rechecks=set();completed_rechecks=set()
    if rechecks and merged:
        states={h["wave_fingerprint"]:h["status"] for h in merged["history"]}
        positions={}
        for i,w in enumerate(records):positions.setdefault(id(w),i)
        supports=defaultdict(list)
        for w,wid,receipt,_,at,captured in validated[1]:
            if states[wid] not in ("ACTIVE","EXPIRED"):continue
            for item in receipt["reviewed"]:
                if item["classification"]=="SUPPORTS_CONTEXT":
                    supports[(item["task_id"],item["alternative"],item["url"])].append((positions[id(w)],at,captured))
        for key,urls,prefix,as_of,search_at in rechecks:
            links={(*key,url) for url in urls}
            done=any(i>=prefix and at>=as_of and captured>=search_at
                     for link in links for i,at,captured in supports[link])
            (completed_rechecks if done else opened_rechecks).update(links)
    elif rechecks:
        opened_rechecks={(*key,url) for key,urls,_,_,_ in rechecks for url in urls}
    recheck_links=opened_rechecks|completed_rechecks
    ready_recheck_keys={k[:2] for k in recheck_links if k[0] in ready}
    active_bodies=defaultdict(set);reviewed=defaultdict(set);missing=set();pending_observations=defaultdict(list)
    if merged:
        for row in merged["unresolved"]:
            for item in row["pending"]:
                pending_observations[(row["task_id"],item["alternative"],item["url"])].append(item)
        for h in merged["history"]:
            if h["status"]!="ACTIVE":continue
            for row in h["review"]["reviewed"]:
                k=(row["task_id"],row["alternative"],row["url"]);reviewed[k].add(row["text_sha256"])
            for row in h["review"]["unreviewed"]:
                k=(row["task_id"],row["alternative"],row["url"]);active_bodies[k].add(row["text_sha256"])
            for row in h["review"]["missing_reads"]:missing.add((row["task_id"],row["alternative"],row["url"]))
    retained_plan=(_pending_review_plan(current,validated,merged,excluded=held)
                   if merged and any(r["pending"] for r in merged["unresolved"]) else None)
    retained_links=set();fresh_links=set()
    if retained_plan:
        retained_links={(d["task_id"],d["alternative"],u)
                        for b in [*retained_plan["batches"],*retained_plan["deferred_batches"]]
                        for d in b["directives"] for u in d["urls"]}
        fresh_links={(d["task_id"],d["alternative"],d["url"]) for d in retained_plan["fresh_rechecks"]}
    leads=[];eligible=defaultdict(list)
    for (tid,alt,url),sources in rows.items():
        k=(tid,alt,url);key=k[:2]
        observations=pending_observations[k]
        fresh_required=k in fresh_links or any("text_sha256" not in x for x in observations)
        t=pending.get(tid)
        if t is None and (k in opened_rechecks or (fresh_required and k in recheck_links)):
            t=ready.get(tid)
        if key in held:status="EXPLICIT_DEFERRAL_RETAINED"
        # A later original may satisfy the retry without a read; leave its
        # fresh-only competing barriers on the same worksheet, then replan.
        elif k in retained_links:status="BODY_CAPTURED_REVIEW_REQUIRED"
        elif fresh_required:
            if t is None or alt not in (t["alternatives"] or [None]):status="CURRENT_TASK_DEFERRED_OR_CHANGED"
            elif not retry_failed:status="FAILED_READ_EXPLICIT_RETRY_REQUIRED"
            else:status="CONTINUATION_BUDGET_DEFERRED";eligible[key].append(url)
        elif observations:status="BODY_CAPTURED_REVIEW_REQUIRED"
        elif active_bodies[k]-reviewed[k]:status="BODY_CAPTURED_REVIEW_REQUIRED"
        elif reviewed[k]:status="BODY_ALREADY_REVIEWED"
        elif k in completed_rechecks and k not in opened_rechecks and tid in ready:status="ACTIVE_CONTEXT_PRESENT"
        elif t is None or alt not in (t["alternatives"] or [None]):status="CURRENT_TASK_DEFERRED_OR_CHANGED"
        elif key in covered and k not in opened_rechecks:status="ACTIVE_CONTEXT_PRESENT"
        elif k in missing and not retry_failed:status="FAILED_READ_EXPLICIT_RETRY_REQUIRED"
        else:
            status="CONTINUATION_BUDGET_DEFERRED";eligible[key].append(url)
        leads.append(dict(task_id=tid,alternative=alt,url=url,sources=sources,status=status,
                          **({"pending_observations":observations} if observations else {})))
    tiers=("BLOCKING","MATERIAL","LATER")
    # Review actual admitted retained bodies before spending a read on a
    # novel lead for the same association, or on lower-priority work. Do
    # not infer that the retained bytes support the proposition. Replan
    # after exact semantic review, retaining every original lead.
    # A separate known failed/changed observation must still be resolved;
    # reviewing one URL cannot erase another observed barrier.
    ready_retained=set();retained_ranks=[]
    if retained_plan and retained_plan["batches"]:
        retained_tasks={t["task_id"]:t for t in work["next_tasks"]+work["review_queue"]}
        ready_retained={(d["task_id"],d["alternative"])
                        for batch in retained_plan["batches"] for d in batch["directives"]}
        retained_ranks.extend(tiers.index(retained_tasks[tid].get("priority","MATERIAL")) for tid,_ in ready_retained)
    if additional_retained_barrier is not None:
        ready_retained.update((r["task_id"],r["alternative"]) for r in additional_retained_barrier["associations"])
        retained_ranks.append(tiers.index(additional_retained_barrier["best_priority"]))
    if retained_ranks:
        best_retained_tier=min(retained_ranks)
        for row in leads:
            if row["status"]!="CONTINUATION_BUDGET_DEFERRED":continue
            key=(row["task_id"],row["alternative"]);url=row["url"]
            rank=tiers.index(tasks[key[0]].get("priority","MATERIAL"))
            if (rank>best_retained_tier or
                    (key in ready_retained and not row.get("pending_observations") and (*key,url) not in missing)):
                eligible[key].remove(url)
                row["status"]="DEFERRED_PENDING_EXACT_RETAINED_REVIEW"
    keys=[k for k,urls in eligible.items() if urls]
    cached=frozenset(body_index[0]) if merged and max_fresh_reads is not None else frozenset()
    complete_groups=None
    if residual:
        complete_groups,credits,scopes=_residual_groups(keys,rows,held,covered,pending,ready,ready_recheck_keys)
    picked,metrics,optimization=_allocate_priority_coverage([eligible[k] for k in keys],
        [tiers.index(tasks[k[0]].get("priority","MATERIAL")) for k in keys],max_urls_per_association,max_unique_urls,
        bounded=True,cached_urls=cached,max_fresh_reads=max_fresh_reads,complete_groups=complete_groups,
        refine_complete=exchange,exchange_complete=exchange)
    rotation=None
    if retry_failed:
        proposed=_source_retry_rotation(validated,merged,keys,eligible,tasks,pending,picked,metrics,complete_groups,
            cached,max_urls_per_association,max_unique_urls,max_fresh_reads,exchange=exchange)
        if proposed:picked,metrics,optimization,rotation=proposed
    if residual:
        metrics.update(complete_coverage_basis=_RESIDUAL_BASIS,
            retained_context_credited_association_count=len(credits),
            retained_context_credited_associations=credits,residual_task_scopes=scopes)
        optimization["complete_coverage_basis"]=_RESIDUAL_BASIS
    directives=[dict(task_id=k[0],alternative=k[1],urls=urls) for k,urls in zip(keys,picked) if urls]
    if directives:prepare(current,directives)
    admitted={(d["task_id"],d["alternative"],u) for d in directives for u in d["urls"]}
    for row in leads:
        if (row["task_id"],row["alternative"],row["url"]) in admitted:row["status"]="SELECTED_FOR_NEXT_REVIEW_WAVE"
    deferred=[dict(task_id=t,alternative=a) for t,a in sorted(held,key=lambda k:(k[0],str(k[1])))
              if (t in pending and a in (pending[t]["alternatives"] or [None])) or (t,a) in ready_recheck_keys]
    options=dict(max_queries=0,max_urls_per_association=max_urls_per_association,max_unique_urls=max_unique_urls,
                 anchors=[],lead_policy="BOUNDED_PRIORITY_COMPLETE_TASK_COVERAGE" if residual else _LEGACY_POLICY,defer_associations=deferred)
    if max_fresh_reads is not None:options["max_fresh_reads"]=max_fresh_reads
    result=dict(**receipt_fields,
        active_request=current,directives=directives,next_round_options=options,leads=leads,
        allocation_metrics=metrics,first_cover_optimization=optimization,search_calls=0,
        source_context_authenticated=False,execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Explicit already returned leads only; independent review still required. Keep original round and exact history to replan remaining leads, not a claim of source freshness or relevance.")
    if residual:result["allocation_policy"]=allocation_policy
    if rotation:result["source_retry_rotation"]=rotation
    if retained_plan is not None:
        result["retained_review_plan"]=retained_plan
    if additional_retained_barrier is not None:
        result["additional_retained_review_barrier"]=additional_retained_barrier
    return dict(result,continuation_fingerprint=_fingerprint(result))

def _prepare_continuation(request,waves,prior_round,options,*,multi=False,keep_archive=False):
    """One invocation-local history validation for planning and preview/collection."""
    validated,prior_round,bound_archive=_continuation_inputs(waves,prior_round,multi=multi,keep_archive=keep_archive)
    return _prepare_continuation_checked(request,validated,prior_round,options,multi=multi,bound_archive=bound_archive)


def _prepare_continuation_checked(request,validated,prior_round,options,*,multi,bound_archive=None,pending_policy=None):
    """Invocation-local checked history, never a caller-provided trust token."""
    plan=(_plan_multi_continuation(request,validated,prior_round,pending_policy,**options) if multi else
          _plan_continuation(request,validated,prior_round,**options))
    prepared=_prepare(request,validated,plan["directives"],**plan["next_round_options"])
    cache=_cache_plan(prepared,validated) if prepared["picked"] and prepared["waves"] else None
    preview=_preview_prepared(prepared,validated,cache)
    if preview["search_phrases"]:
        raise ValueError("prior-lead continuation cannot initiate search")
    retained=plan.get("retained_review_plan")
    action=preview["next_action"]
    if not preview["directives"] and retained and retained["batches"]:
        action="START_EXACT_RETAINED_REVIEW_ROUND"
    manifest=dict(protocol="goal5_bound_multi_prior_lead_continuation_v1" if multi else "goal5_bound_prior_lead_continuation_v1",
        request_fingerprint=_fingerprint(request),history_fingerprint=_fingerprint(validated[0]),
        options_fingerprint=_fingerprint(options),
        continuation=plan,round_preview=preview,next_action=action,
        source_context_authenticated=False,execution_authorized=False,authority=NOT_AUTHORIZED)
    return dict(manifest,manifest_fingerprint=_fingerprint(manifest)),prepared,validated,cache,bound_archive


def prepare_continuation_round(request,waves,prior_round,**options):
    """Prepare exact already-returned leads and read/reuse requirements; no readers."""
    return _prepare_continuation(request,waves,prior_round,options)[0]


def prepare_multi_continuation_round(request,waves,prior_rounds,**options):
    """Prepare one exact bounded round from multiple retained origin receipts."""
    return _prepare_continuation(request,waves,prior_rounds,options,multi=True)[0]


def start_multi_continuation_round(request,waves,prior_rounds,*,expected_fingerprint,source_reader=None,
                                   source_capture_origin="CALLER_SUPPLIED_READER",**options):
    """Validate and start only the exact current multi-origin manifest; no search."""
    return _start_bound_continuation(request,waves,prior_rounds,options,multi=True,
        expected_fingerprint=expected_fingerprint,source_reader=source_reader,source_capture_origin=source_capture_origin)


def start_continuation_round(request,waves,prior_round,*,expected_fingerprint,source_reader=None,
                             source_capture_origin="CALLER_SUPPLIED_READER",**options):
    """Dispatch only the exact current preview of a prior-lead continuation.

    No search reader, new lead selection, inferred review, or authorization.
    If no collection is available, the explicit retained worksheet or deferred
    task review is the next action, not a new empty round.
    """
    return _start_bound_continuation(request,waves,prior_round,options,multi=False,
        expected_fingerprint=expected_fingerprint,source_reader=source_reader,source_capture_origin=source_capture_origin)


def _start_bound_continuation(request,waves,prior_round,options,*,multi,expected_fingerprint,source_reader,source_capture_origin):
    manifest,p,validated,cache,_=_prepare_continuation(request,waves,prior_round,options,multi=multi)
    return _dispatch_bound_direct(manifest,p,validated,cache,multi=multi,expected_fingerprint=expected_fingerprint,
        source_reader=source_reader,source_capture_origin=source_capture_origin)


def _dispatch_bound_direct(manifest,p,validated,cache,*,multi,expected_fingerprint,source_reader,
                           source_capture_origin,claim=None):
    if manifest["manifest_fingerprint"]!=expected_fingerprint:
        raise ValueError("exact current continuation manifest required before reads")
    if not p["picked"]:
        raise ValueError("no direct continuation collection; follow current manifest next action")
    if claim is None:
        round_=_collect_prepared(p,validated,source_reader=source_reader,
                                source_capture_origin=source_capture_origin,cache=cache)
    else:
        cache=_source_attempt_prerequisites(p,validated,source_reader,source_capture_origin,cache)
        claim()
        round_=_collect_ready(p,source_reader=source_reader,source_capture_origin=source_capture_origin,cache=cache)
    return _bind_continuation_round(round_,manifest,multi=multi)


def start_continuation_retained_review_round(request,waves,prior_round,*,expected_fingerprint,batch_fingerprint,**options):
    """Dispatch an explicitly chosen local batch from an exact retained-first manifest."""
    return _start_bound_retained(request,waves,prior_round,options,multi=False,
        expected_fingerprint=expected_fingerprint,batch_fingerprint=batch_fingerprint)


def start_multi_continuation_retained_review_round(request,waves,prior_rounds,*,expected_fingerprint,batch_fingerprint,**options):
    """Same retained-only dispatch, bound to every exact original round."""
    return _start_bound_retained(request,waves,prior_rounds,options,multi=True,
        expected_fingerprint=expected_fingerprint,batch_fingerprint=batch_fingerprint)


def _start_bound_retained(request,waves,prior_round,options,*,multi,expected_fingerprint,batch_fingerprint):
    manifest,p,validated,_,_=_prepare_continuation(request,waves,prior_round,options,multi=multi)
    return _dispatch_bound_retained(manifest,p,validated,multi=multi,expected_fingerprint=expected_fingerprint,
        batch_fingerprint=batch_fingerprint)


def _dispatch_bound_retained(manifest,p,validated,*,multi,expected_fingerprint,batch_fingerprint,claim=None):
    if manifest["manifest_fingerprint"]!=expected_fingerprint:
        raise ValueError("exact current continuation manifest required before review collection")
    plan=manifest["continuation"].get("retained_review_plan")
    if manifest["next_action"]!="START_EXACT_RETAINED_REVIEW_ROUND" or not plan:
        raise ValueError("current manifest does not route to retained review")
    if sum(b["batch_fingerprint"]==batch_fingerprint for b in plan["batches"])!=1:
        raise ValueError("one exact currently admitted worksheet batch required")
    # The manifest and worksheet were generated from the same immutable
    # invocation-local history. No caller-provided worksheet or reader.
    if claim is not None:claim()
    round_=_collect_retained_review_batch(validated,p["merged"],plan,batch_fingerprint)
    return _bind_continuation_round(round_,manifest,multi=multi)


class ContinuationRoundSession:
    """One immutable invocation-local continuation preview and dispatch.

    Only in-memory exact input snapshots are accepted here. A live file
    descriptor needs standalone revalidation or an explicitly loaded immutable
    snapshot. No cross-process cache, caller-asserted validation, implicit
    selection, search, semantic review or execution authority.
    """
    def __init__(self,request,waves,prior_round,*,multi=False,**options):
        if type(multi) is not bool:
            raise ValueError("explicit single/multi selection required")
        if isinstance(waves,dict) and "archive_path" in waves:
            raise ValueError("session requires an explicit in-memory archive snapshot")
        request,waves,prior_round,options=_isolate([request,waves,prior_round,options])
        self.__initialize(_prepare_continuation(request,waves,prior_round,options,multi=multi,keep_archive=True),
            multi=multi,priority=False)

    @classmethod
    def for_bound_priority(cls,request,waves,task_id,criteria,mappings,measures,observations,policy,*,
                           prior_rounds,continuation_options,parent_candidate_reviews=None):
        """One exact checked-priority preview, then single collection/completion.

        The outer manifest pins the current decision inputs and original leads.
        Collect returns the same tagged raw round as the stateless result's
        "round"; original lead IDs remain in preview's inner continuation
        (excluding the final ephemeral priority hold). For changed inputs or
        a fresh observation, open a new session with the original receipts.
        """
        from execution_workbench_priority_round import _prepare_bound_priority_continuation
        if isinstance(waves,dict) and "archive_path" in waves:
            raise ValueError("session requires an explicit in-memory archive snapshot")
        args,origins,opts,reviews=_isolate([[request,waves,task_id,criteria,mappings,measures,observations,policy],
            prior_rounds,continuation_options,parent_candidate_reviews])
        prepared=_prepare_bound_priority_continuation(*args,prior_rounds=origins,continuation_options=opts,
            parent_candidate_reviews=reviews,keep_archive=True)
        session=cls.__new__(cls)
        session.__initialize(prepared,multi=True,priority=True)
        return session

    def __initialize(self,prepared,*,multi,priority):
        self.__manifest,self.__prepared,self.__validated,self.__cache,self.__archive=prepared
        self.__multi=multi
        self.__priority=priority
        self.__attempted=False
        self.__failed=False
        self.__collected=None
        self.__completed=False
        self.__claim_lock=Lock()

    def preview(self):
        return _isolate(self.__manifest)

    def __claim(self):
        # No retry after an actual collection attempt, even on exception.
        # Wrong manifest/route/batch validation occurs before this claim.
        with self.__claim_lock:
            if self.__attempted:
                raise ValueError("continuation session already attempted; retain original result")
            self.__attempted=True

    def status(self):
        with self.__claim_lock:
            return _session_status(self.__attempted,self.__failed,self.__collected,self.__completed)

    def recover_collected(self,*,expected_round_fingerprint):
        with self.__claim_lock:
            return _recover_session_round(self.__collected,expected_round_fingerprint)

    def __run_collection(self,dispatch,*args,**kwargs):
        # Only the caller which successfully claimed the attempt can mark it
        # failed; stale or concurrent rejected callers cannot change status.
        claimed=False
        def claim():
            nonlocal claimed
            self.__claim()
            claimed=True
        try:
            result=dispatch(*args,**kwargs,claim=claim)
        except BaseException:
            if claimed:
                with self.__claim_lock:self.__failed=True
            raise
        return self.__retain(result["round"] if self.__priority else result)

    def collect(self,*,expected_fingerprint,source_reader=None,source_capture_origin="CALLER_SUPPLIED_READER"):
        if self.__priority:
            from execution_workbench_priority_round import _dispatch_bound_priority_direct
            return self.__run_collection(_dispatch_bound_priority_direct,self.__manifest,self.__prepared,self.__validated,self.__cache,
                expected_fingerprint=expected_fingerprint,source_reader=source_reader,source_capture_origin=source_capture_origin)
        return self.__run_collection(_dispatch_bound_direct,self.__manifest,self.__prepared,self.__validated,self.__cache,
            multi=self.__multi,expected_fingerprint=expected_fingerprint,source_reader=source_reader,
            source_capture_origin=source_capture_origin)

    def collect_retained(self,*,expected_fingerprint,batch_fingerprint):
        if self.__priority:
            from execution_workbench_priority_round import _dispatch_bound_priority_retained
            return self.__run_collection(_dispatch_bound_priority_retained,self.__manifest,self.__prepared,self.__validated,
                expected_fingerprint=expected_fingerprint,batch_fingerprint=batch_fingerprint)
        return self.__run_collection(_dispatch_bound_retained,self.__manifest,self.__prepared,self.__validated,
            multi=self.__multi,expected_fingerprint=expected_fingerprint,batch_fingerprint=batch_fingerprint)

    def collect_pending_fresh(self,*,expected_fingerprint,fresh_work_fingerprints,options,source_reader=None,
                              source_capture_origin="CALLER_SUPPLIED_READER"):
        """Explicit bounded fresh recovery in the currently scoped priority worksheet."""
        if not self.__priority:raise ValueError("bound priority continuation session required")
        from execution_workbench_priority_round import _dispatch_bound_priority_pending_fresh
        return self.__run_collection(_dispatch_bound_priority_pending_fresh,self.__manifest,self.__prepared,self.__validated,
            expected_fingerprint=expected_fingerprint,fresh_work_fingerprints=fresh_work_fingerprints,options=options,
            source_reader=source_reader,source_capture_origin=source_capture_origin)

    def __retain(self,round_):
        with self.__claim_lock:
            self.__collected=round_
        return _isolate(round_)

    def __check_completion(self,expected_round_fingerprint):
        if self.__collected is None or self.__completed:
            raise ValueError("one collected and not completed session round required")
        if self.__collected["round_fingerprint"]!=expected_round_fingerprint:
            raise ValueError("exact collected session round fingerprint required")

    def __completion(self,notes,recheck_by,separate_deadlines=False):
        return _complete(self.__collected,_isolate(notes),recheck_by=recheck_by,
                         validated=self.__validated,separate_deadlines=separate_deadlines)

    def complete(self,notes,*,expected_round_fingerprint,recheck_by=None,separate_deadlines=False):
        """Complete one exact collected round with explicit review notes."""
        with self.__claim_lock:
            self.__check_completion(expected_round_fingerprint)
            result=_isolate(self.__completion(notes,recheck_by,separate_deadlines))
            self.__completed=True
            return result

    def complete_and_archive(self,notes,*,expected_round_fingerprint,expected_archive_fingerprint,recheck_by=None,separate_deadlines=False):
        """Complete and append to the exact in-memory archive bound at preparation.

        Explicitly pin both immutable inputs. Preserve every old original
        (including unselected and repeated records); use the existing complete
        pack validation. No file writes, live archive claims or action authority.
        """
        from execution_workbench_archive import _bounded,_bounded_rounds,pack,_with_window_receipts
        with self.__claim_lock:
            self.__check_completion(expected_round_fingerprint)
            if self.__archive is None or self.__archive[0]!=expected_archive_fingerprint:
                raise ValueError("exact session archive parent fingerprint required")
            _,old,originals,window_receipts=self.__archive
            if self.__collected["prior_waves"]!=old:
                raise ValueError("round must use exact current archive history")
            _bounded([*old,None])
            all_originals=_bounded_rounds([*(originals or []),self.__collected])
            result=self.__completion(notes,recheck_by,separate_deadlines)
            updated=_with_window_receipts(pack(result["waves"],rounds=all_originals),window_receipts)
            detached=_isolate(result)
            self.__completed=True
            return {"archive":updated,"completion":detached,"execution_authorized":False}


def _bind_continuation_round(round_,manifest,*,multi):
    original={k:v for k,v in round_.items() if k!="round_fingerprint"}
    original["continuation_manifest_fingerprint"]=manifest["manifest_fingerprint"]
    if multi:
        original["continuation_origin_round_fingerprints"]=manifest["continuation"]["prior_round_fingerprints"]
    else:
        original["continuation_origin_round_fingerprint"]=manifest["continuation"]["prior_round_fingerprint"]
    return dict(original,round_fingerprint=_fingerprint(original))
