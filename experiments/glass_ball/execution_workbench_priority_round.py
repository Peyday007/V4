"""Turn replayed priority research cells into exact supplemental questions.

New criterion work is scope-bound and can be mapped back only to the exact
parent/criterion/alternative. No copied semantic labels or plan approval.
"""
from collections import defaultdict

from execution_intelligence import NOT_AUTHORIZED, _fingerprint
from execution_workbench import build, _fields
from execution_workbench_decisions import criterion_task, _challenge, _attached_pending_recovery, _restore_criterion_request
from execution_workbench_priority_value import _prioritize, _policy_constraints
from execution_workbench_numeric import _compare, _extract_numeric_observations, _measure_definitions, _source_bodies
from execution_workbench_retention import _validate_history, _project_history
from execution_workbench_round import _start, _start_with_projection

DECISIVE_RETRIEVAL={"RETRIEVE_DECISIVE_CONTEXT","RETRIEVE_REMAINING_DECISIVE_BOUND"}
RETRIEVAL=DECISIVE_RETRIEVAL|{"RETRIEVE_UNSPECIFIED_CONTEXT"}


def prepare_priority(request,waves,task_id,criteria,mappings,measures,observations,policy,*,parent_candidate_reviews=None,include_bound_priority=False):
    return _prepare_priority(request,_validate_history(waves),task_id,criteria,mappings,measures,observations,policy,parent_candidate_reviews=parent_candidate_reviews,include_bound_priority=include_bound_priority)


def _prepare_priority(request,validated,task_id,criteria,mappings,measures,observations,policy,*,_handoff=None,_pending_handoff=None,parent_candidate_reviews=None,include_bound_priority=False):
    if type(include_bound_priority) is not bool:raise ValueError("explicit boolean bound priority option required")
    request=_restore_criterion_request(request,validated,task_id,criteria)
    merged=_project_history(request,validated) if validated[0] else None
    decision=_challenge(request,validated,task_id,criteria,mappings,retained=merged)
    bodies=_source_bodies(validated)
    numeric=_compare(decision,measures,observations,source_bodies=bodies,parent_candidate_reviews=parent_candidate_reviews)
    priority=_checked_priority(numeric,policy,bodies,parent_candidate_reviews,include_bound_priority)
    pending=_attached_pending_recovery(request,validated,merged,decision,
        location="priority.numeric_comparison.decision_challenge",dispatch_input="ORIGINAL_PREPARATION_REQUEST_AND_WAVES")
    if _pending_handoff is not None and pending is not None and pending["receipt"]["worksheet"] is not None:
        # Retain the exact pre-materialization projection. The expanded
        # priority request may contain new supplemental criteria; it is
        # not the request that generated this pending worksheet.
        _pending_handoff.append(merged)
    return _materialize_priority(request,validated,task_id,priority,
        original_projection=merged,_handoff=_handoff,pending_recovery=pending)


def _checked_priority(numeric,policy,bodies,parent_candidate_reviews,include_bound_priority):
    if include_bound_priority:
        from execution_workbench_bound_constraints import _priority_with_checked_bounds
        return _priority_with_checked_bounds(numeric,policy,bodies,parent_candidate_reviews)
    return _prioritize(numeric,policy)


def _materialize_priority(request,validated,task_id,priority,*,pending_recovery=None,original_projection=None,_handoff=None):
    parent=next(t for t in priority["all_execution_tasks"] if t["task_id"]==task_id)
    groups=defaultdict(list)
    for row in priority["queue"]:groups[row["criterion"]["key"]].append(row)
    specs=list(request.get("supplemental",[]))
    known={s["key"]:i for i,s in enumerate(specs)}
    links={};capacity=[]
    for key,rows in groups.items():
        retrieve=[r for r in rows if r["route"] in RETRIEVAL]
        spec=criterion_task(parent,rows[0]["criterion"],"BLOCKING" if any(r["route"] in DECISIVE_RETRIEVAL for r in retrieve) else "MATERIAL")
        if spec["key"] in known:
            specs[known[spec["key"]]]=spec
        elif retrieve:
            if len(specs)>=32:
                capacity.extend(retrieve)
                continue
            known[spec["key"]]=len(specs);specs.append(spec)
        else:continue
        links[key]={"key":spec["key"],"criterion":key,"parent_task_id":task_id,
                    "source_cell_ids":[r["cell_id"] for r in rows]}
    expanded={**request,"supplemental":specs}
    # Replay before preparing, so active existing evidence is not searched again.
    if validated[0]:
        # Existing exact supplemental questions do not change the projection.
        # New/changed questions must still be replayed against original waves.
        retained=original_projection if original_projection is not None and expanded==request else _project_history(expanded,validated)
        current=retained["next_request"]
        # Only the exact unchanged request can reuse this projection during
        # dispatch. New findings/holds must be replayed against current input.
        if _handoff is not None and current==expanded:_handoff.append((current,retained))
    else:current=expanded
    work=retained["workbench"] if validated[0] else build(current)
    by_key={t.get("key"):t for t in work["tasks"] if t.get("key")}
    pending={t["task_id"] for t in work["next_tasks"]}
    skips=[]
    for key,link in links.items():
        task=by_key[link["key"]];link["task_id"]=task["task_id"]
        if task["task_id"] in pending:
            skips.extend({"task_id":task["task_id"],"alternative":r["alternative"]}
                         for r in groups[key] if r["route"] not in RETRIEVAL)
    return {"protocol":"goal5_decision_value_round_preparation_v1","request":current,"priority":priority,
            "workbench":work,"criterion_links":links,"query_deferrals":skips,"capacity_deferred":capacity,
            "execution_authorized":False,"authority":NOT_AUTHORIZED,
            **({"pending_recovery":pending_recovery} if pending_recovery is not None else {})}


def prepare_literal_priority(request,waves,task_id,criteria,mappings,measures,policy,*,parent_candidate_reviews=None,include_bound_priority=False):
    """Scoped deterministic extraction and existing priority worklist in one replay.

    A capacity hold retains the full literal candidates and original challenge,
    validates policy but never materializes a partial downstream worklist.
    """
    return _prepare_literal_priority(request,_validate_history(waves),task_id,criteria,mappings,measures,policy,parent_candidate_reviews=parent_candidate_reviews,include_bound_priority=include_bound_priority)


def _prepare_literal_priority(request,validated,task_id,criteria,mappings,measures,policy,*,_handoff=None,parent_candidate_reviews=None,include_bound_priority=False):
    if type(include_bound_priority) is not bool:raise ValueError("explicit boolean bound priority option required")
    request=_restore_criterion_request(request,validated,task_id,criteria)
    merged=_project_history(request,validated) if validated[0] else None
    decision=_challenge(request,validated,task_id,criteria,mappings,retained=merged)
    bodies=_source_bodies(validated)
    extraction=_extract_numeric_observations(decision,measures,source_bodies=bodies,parent_candidate_reviews=parent_candidate_reviews)
    comparison=extraction["comparison"]
    if comparison is None:
        _policy_constraints(decision,_measure_definitions(decision,measures),policy)
        preparation=None
        status="OBSERVATION_CAPACITY_DEFERRED"
    else:
        preparation=_materialize_priority(request,validated,task_id,_checked_priority(comparison,policy,bodies,parent_candidate_reviews,include_bound_priority),
            original_projection=merged,_handoff=_handoff,pending_recovery=_attached_pending_recovery(request,validated,merged,decision,location="priority.numeric_comparison.decision_challenge",dispatch_input="ORIGINAL_PREPARATION_REQUEST_AND_WAVES"))
        status="UNTRUSTED_PRIORITY_PREPARED"
    # The full comparison resides in preparation.priority.numeric_comparison.
    # Keep the exact original extraction fingerprint and all other fields
    # rather than returning a second copy of the full original wave history.
    out=dict(protocol="goal5_literal_priority_preparation_v1",status=status,
        extraction={k:v for k,v in extraction.items() if k!="comparison"},
        extraction_comparison_location="preparation.priority.numeric_comparison" if preparation else None,
        preparation=preparation,execution_authorized=False,authority=NOT_AUTHORIZED)
    return dict(out,literal_priority_fingerprint=_fingerprint(out))


def _priority_search_input(options,search_result,search_reader):
    if not isinstance(options,dict):raise ValueError("explicit round options required")
    opts=dict(options)
    if "search_result" in opts:
        # Preserve the existing nested import but normalize it into the same
        # explicit receipt gate; neither source can silently override another.
        if search_result is not None:raise ValueError("one exact priority search receipt required")
        search_result=opts.pop("search_result")
        if not isinstance(search_result,dict):raise ValueError("exact priority search receipt required")
    if search_result is not None:
        if not isinstance(search_result,dict):raise ValueError("exact priority search receipt required")
        if search_reader is not None:raise ValueError("choose exact priority search receipt or search reader, not both")
    return opts,search_result


def start_priority(request,waves,task_id,criteria,mappings,measures,observations,policy,*,
                   directives,options,search_reader=None,source_reader=None,search_result=None,
                   search_capture_origin="CALLER_SUPPLIED_SEARCH_READER",
                   source_capture_origin="CALLER_SUPPLIED_READER",parent_candidate_reviews=None,include_bound_priority=False):
    options,search_result=_priority_search_input(options,search_result,search_reader)
    validated=_validate_history(waves)
    handoff=[]
    prepared=_prepare_priority(request,validated,task_id,criteria,mappings,measures,observations,policy,_handoff=handoff,parent_candidate_reviews=parent_candidate_reviews,include_bound_priority=include_bound_priority)
    return {**prepared,**_dispatch_prepared_priority(prepared,validated,handoff,directives=directives,options=options,
        search_reader=search_reader,source_reader=source_reader,search_capture_origin=search_capture_origin,
        source_capture_origin=source_capture_origin,search_result=search_result)}


def start_literal_priority(request,waves,task_id,criteria,mappings,measures,policy,*,
                           directives,options,search_reader=None,source_reader=None,search_result=None,
                           search_capture_origin="CALLER_SUPPLIED_SEARCH_READER",
                           source_capture_origin="CALLER_SUPPLIED_READER",parent_candidate_reviews=None,include_bound_priority=False):
    """Extract and dispatch the explicitly focused priority slice in one replay.

    All original literal candidates and the preparation receipt remain intact;
    capacity holds never reach the transport or materialize a partial queue.
    No caller-supplied preparation or trust token is accepted.
    """
    options,search_result=_priority_search_input(options,search_result,search_reader)
    if options.get("dispatch_scope")!="EXACT_PRIORITY_CRITERIA":
        raise ValueError("explicit EXACT_PRIORITY_CRITERIA dispatch scope required")
    validated=_validate_history(waves)
    handoff=[]
    literal=_prepare_literal_priority(request,validated,task_id,criteria,mappings,measures,policy,_handoff=handoff,parent_candidate_reviews=parent_candidate_reviews,include_bound_priority=include_bound_priority)
    prepared=literal["preparation"]
    if prepared is None:
        if directives!=[] or options.get("anchors")!=[] or search_result is not None:
            raise ValueError("no focused transport permitted while observation capacity held")
        dispatch=None
    else:
        dispatch=_dispatch_prepared_priority(prepared,validated,handoff,directives=directives,options=options,
            search_reader=search_reader,source_reader=source_reader,search_capture_origin=search_capture_origin,
            source_capture_origin=source_capture_origin,search_result=search_result)
    out=dict(protocol="goal5_literal_priority_round_v1",literal_priority=literal,dispatch=dispatch,
             execution_authorized=False,authority=NOT_AUTHORIZED)
    return dict(out,literal_priority_round_fingerprint=_fingerprint(out))


def _dispatch_prepared_priority(prepared,validated,handoff,/,*,directives,options,search_reader,source_reader,
                                search_capture_origin,source_capture_origin,search_result=None):
    if not isinstance(options,dict):
        raise ValueError("explicit round options required")
    opts=dict(options)
    if "capture_search_only" in opts:
        raise ValueError("capture only is not a priority dispatch option")
    scope=opts.pop("dispatch_scope","GENERAL_WORKBENCH")
    if scope not in ("GENERAL_WORKBENCH","EXACT_PRIORITY_CRITERIA"):
        raise ValueError("unknown priority dispatch scope")
    deferrals=list(prepared["query_deferrals"])
    focus=None
    if scope=="EXACT_PRIORITY_CRITERIA":
        links=prepared["criterion_links"]
        pending={t["task_id"] for t in prepared["workbench"]["next_tasks"]}
        allowed={(links[row["criterion"]["key"]]["task_id"],row["alternative"])
                 for row in prepared["priority"]["queue"]
                 if row["route"] in RETRIEVAL and row["criterion"]["key"] in links
                 and links[row["criterion"]["key"]]["task_id"] in pending}
        # Reject an out-of-focus explicit anchor or lead instead of silently
        # using its budget. Other initial tasks remain in the workbench.
        for supplied,fields in ((directives,("task_id","alternative","urls")),
                                (opts["anchors"],("task_id","alternative","scope_anchor","alternative_anchor","intent"))):
            if not isinstance(supplied,list):
                raise ValueError("explicit scoped directives and anchors required")
            for row in supplied:
                _fields(row,fields)
                if (row["task_id"],row["alternative"]) not in allowed:
                    raise ValueError("lead or anchor outside exact priority retrieval scope")
        for t in prepared["workbench"]["next_tasks"]+prepared["workbench"]["review_queue"]:
            for alt in t["alternatives"] or [None]:
                row={"task_id":t["task_id"],"alternative":alt}
                if (t["task_id"],alt) not in allowed and row not in deferrals:
                    deferrals.append(row)
        focus=dict(dispatch_scope=scope,allowed_associations=[dict(task_id=t,alternative=a) for t,a in sorted(allowed)],
                   other_associations_retained=deferrals,execution_authorized=False)
    retained=next((projection for active,projection in handoff if active==prepared["request"]),None)
    args=(prepared["request"],validated,directives)
    dispatch_options=dict(**opts,search_reader=search_reader,source_reader=source_reader,search_result=search_result,
            search_capture_origin=search_capture_origin,source_capture_origin=source_capture_origin,
            defer_associations=deferrals)
    r=_start(*args,**dispatch_options) if retained is None else _start_with_projection(retained,*args,**dispatch_options)
    return {"round":r,"execution_authorized":False,**({"focused_dispatch":focus} if focus else {})}


def _prepare_bound_priority_continuation(request,waves,task_id,criteria,mappings,measures,observations,policy,*,
                                         prior_rounds,continuation_options,parent_candidate_reviews=None,keep_archive=False):
    """Compose current exact priority with original lead continuation, no readers.

    The derived hold is an invocation-local scheduling origin, not a historical
    approval or a new source. Recompute it on every invocation; callers retain
    the actual original lead receipts, not this temporary origin as a new hold.
    """
    from execution_workbench_continuation import _continuation_inputs,_prepare_continuation_checked
    if not isinstance(continuation_options,dict):raise ValueError("explicit continuation options required")
    validated,origins,archive=_continuation_inputs(waves,prior_rounds,multi=True,keep_archive=keep_archive)
    if not isinstance(origins,list) or not 1<=len(origins)<=15:
        raise ValueError("one to fifteen explicit original rounds required; current priority uses one additional origin")
    if any(isinstance(r,dict) and any(k in r for k in (
        "priority_continuation_ephemeral_hold","priority_continuation_derived_round")) for r in origins):
        raise ValueError("retain original lead origins and closed source waves; derived priority continuation rounds are not new lead origins")
    handoff=[];pending_handoff=[]
    priority=_prepare_priority(request,validated,task_id,criteria,mappings,measures,observations,policy,
        _handoff=handoff,_pending_handoff=pending_handoff,parent_candidate_reviews=parent_candidate_reviews,include_bound_priority=True)
    hold=_dispatch_prepared_priority(priority,validated,handoff,directives=[],
        options=dict(dispatch_scope="EXACT_PRIORITY_CRITERIA",max_queries=0,max_fresh_reads=0,
            max_urls_per_association=1,max_unique_urls=1,anchors=[],lead_policy="BOUNDED_PRIORITY_COVERAGE"),
        search_reader=None,source_reader=None,search_capture_origin="CALLER_SUPPLIED_SEARCH_READER",
        source_capture_origin="CALLER_SUPPLIED_READER")["round"]
    if hold["collection"] is not None or hold["directives"] or hold["search_result"] is not None:
        raise ValueError("current priority hold must have no transport")
    # Tag the ordinary round before re-fingerprinting: even an older
    # generated hold must not become a persistent explicit origin after
    # changed evidence. Ordinary caller-created holds are still supported.
    hold={k:v for k,v in hold.items() if k!="round_fingerprint"}
    hold["priority_continuation_ephemeral_hold"]=True
    hold["round_fingerprint"]=_fingerprint(hold)
    hold_id=hold["round_fingerprint"]
    resumes=continuation_options.get("resume_origins")
    if resumes is not None and isinstance(resumes,list) and any(
        isinstance(r,dict) and r.get("origin_round_fingerprint")==hold_id for r in resumes):
        raise ValueError("current checked priority hold cannot be explicitly resumed; recompute with changed evidence")
    pending_fields={};pending_projection=[]
    has_pending=bool(priority.get("pending_recovery")) and any(
        row["route"]=="RECOVER_PENDING_SOURCE_CONTEXT" for row in priority["priority"]["queue"])
    tiers=("BLOCKING","MATERIAL","LATER")
    def pending_policy(origin_deferrals):
        # Called only after native exact original-origin/resume validation.
        # Supply a scheduling barrier, never a generic retained worksheet.
        recovery=priority["pending_recovery"]["receipt"]
        worksheet=recovery["worksheet"]
        if worksheet is None:
            pending_fields.update(pending_fresh_worklist=[],pending_retained_review_status="EXCLUSION_CAPACITY_DEFERRED")
            return None
        from execution_workbench_cache import _pending_review_plan
        from execution_workbench_decisions import _pending_fresh_groups
        if len(pending_handoff)!=1 or pending_handoff[0]["next_request"]!=worksheet["active_request"]:
            raise ValueError("exact current pending recovery projection required")
        projection=pending_handoff[0]
        relevant={(r["task_id"],r["alternative"]) for r in recovery["association_links"]}
        held=[r for r in origin_deferrals if r["origin_round_fingerprint"]!=hold_id and not r["resumed"]
              and (r["task_id"],r["alternative"]) in relevant]
        excluded={(r["task_id"],r["alternative"]) for r in worksheet["excluded_associations"]}
        combined=excluded|{(r["task_id"],r["alternative"]) for r in held}
        if len(combined)>1024:
            pending_fields.update(pending_retained_review_plan=None,pending_original_deferrals=held,
                pending_retained_review_status="EXCLUSION_CAPACITY_DEFERRED",pending_fresh_worklist=[])
            return None
        plan=worksheet if combined==excluded else _pending_review_plan(worksheet["active_request"],validated,
            projection,max_batches=worksheet["max_batches"],excluded=combined)
        links={(r["task_id"],r["alternative"]):r for r in recovery["association_links"]}
        pending_fields.update(pending_retained_review_plan=plan,pending_original_deferrals=held,
            pending_retained_review_status="EXACT_PENDING_WORKSHEET",pending_fresh_worklist=_pending_fresh_groups(plan,links))
        pending_projection.append(projection)
        if not plan["batches"]:return None
        tasks={t["task_id"]:t for t in projection["workbench"]["next_tasks"]+projection["workbench"]["review_queue"]}
        associations=sorted({(d["task_id"],d["alternative"]) for b in plan["batches"] for d in b["directives"]},
                            key=lambda k:(k[0],str(k[1])))
        return dict(worksheet_fingerprint=plan["worksheet_fingerprint"],
                    best_priority=tiers[min(tiers.index(tasks[t]["priority"]) for t,_ in associations)],
                    associations=[dict(task_id=t,alternative=a) for t,a in associations])
    inner,p,validated,cache,_=_prepare_continuation_checked(priority["request"],validated,[*origins,hold],
        continuation_options,multi=True,pending_policy=pending_policy if has_pending else None)
    next_action=inner["next_action"]
    if pending_projection:
        p["priority_pending_projection"]=pending_projection[0]
        pending_fields["pending_fresh_priority_gate"]=_pending_fresh_priority_gate(inner,p,pending_fields["pending_fresh_worklist"])
    if has_pending:
        barrier=inner["continuation"].get("additional_retained_review_barrier")
        if next_action=="REVIEW_DEFERRED_TASKS_AND_CONTEXT":
            next_action="REVIEW_CURRENT_PRIORITY_PENDING_SOURCE_CONTEXT"
        elif barrier is not None and next_action=="START_EXACT_RETAINED_REVIEW_ROUND":
            # Both routes may have admitted bodies. Use the same priority tiers
            # as native lead allocation; leave higher-priority generic review
            # first, and choose dedicated review on an equal/lower generic tier.
            generic=inner["continuation"].get("retained_review_plan")
            tasks={t["task_id"]:t for t in p["work"]["next_tasks"]+p["work"]["review_queue"]}
            ranks=[tiers.index(tasks[d["task_id"]]["priority"]) for b in (generic or {}).get("batches",[]) for d in b["directives"]]
            if not ranks or tiers.index(barrier["best_priority"])<=min(ranks):
                next_action="REVIEW_CURRENT_PRIORITY_PENDING_SOURCE_CONTEXT"
    manifest=dict(protocol="goal5_bound_priority_prior_lead_continuation_v1",
        decision_inputs_fingerprint=_fingerprint([request,task_id,criteria,mappings,measures,observations,policy,parent_candidate_reviews]),
        priority_preparation=priority,priority_hold_round=hold,continuation_manifest=inner,
        next_action=next_action,source_context_authenticated=False,execution_authorized=False,authority=NOT_AUTHORIZED,
        **pending_fields,
        limitation="Current checked priority holds are recomputed, not persisted as original lead origins. "
                   "Continuation collections yield no new leads: close into exact waves and reuse original lead origins. "
                   "Original explicit deferrals still require exact origin resumption. No new search, source admission or authority.")
    return dict(manifest,manifest_fingerprint=_fingerprint(manifest)),p,validated,cache,archive


def prepare_bound_priority_continuation(request,waves,task_id,criteria,mappings,measures,observations,policy,*,
                                         prior_rounds,continuation_options,parent_candidate_reviews=None):
    """Prepare focused current bound-aware continuation of exact prior leads."""
    return _prepare_bound_priority_continuation(request,waves,task_id,criteria,mappings,measures,observations,policy,
        prior_rounds=prior_rounds,continuation_options=continuation_options,parent_candidate_reviews=parent_candidate_reviews)[0]


def start_bound_priority_continuation(request,waves,task_id,criteria,mappings,measures,observations,policy,*,
                                      prior_rounds,continuation_options,expected_fingerprint,source_reader=None,
                                      source_capture_origin="CALLER_SUPPLIED_READER",parent_candidate_reviews=None):
    """Collect only the exact current checked manifest's retained-lead selection."""
    manifest,p,validated,cache,_=_prepare_bound_priority_continuation(request,waves,task_id,criteria,mappings,measures,observations,policy,
        prior_rounds=prior_rounds,continuation_options=continuation_options,parent_candidate_reviews=parent_candidate_reviews)
    return _dispatch_bound_priority_direct(manifest,p,validated,cache,expected_fingerprint=expected_fingerprint,
        source_reader=source_reader,source_capture_origin=source_capture_origin)


def _dispatch_bound_priority_direct(manifest,p,validated,cache,*,expected_fingerprint,source_reader,source_capture_origin,claim=None):
    from execution_workbench_continuation import _dispatch_bound_direct
    if expected_fingerprint!=manifest["manifest_fingerprint"]:
        raise ValueError("exact current bound priority continuation manifest required before reads")
    if manifest["next_action"]=="REVIEW_CURRENT_PRIORITY_PENDING_SOURCE_CONTEXT":
        raise ValueError("current priority pending context must be explicitly reviewed before direct collection")
    inner=manifest["continuation_manifest"]
    round_=_dispatch_bound_direct(inner,p,validated,cache,multi=True,expected_fingerprint=inner["manifest_fingerprint"],
        source_reader=source_reader,source_capture_origin=source_capture_origin,claim=claim)
    return _bind_priority_continuation_result(round_,manifest)


def start_bound_priority_continuation_retained_review(request,waves,task_id,criteria,mappings,measures,observations,policy,*,
                                      prior_rounds,continuation_options,expected_fingerprint,batch_fingerprint,
                                      parent_candidate_reviews=None):
    """Review one explicit current retained batch without initiating any source read."""
    manifest,p,validated,_,_=_prepare_bound_priority_continuation(request,waves,task_id,criteria,mappings,measures,observations,policy,
        prior_rounds=prior_rounds,continuation_options=continuation_options,parent_candidate_reviews=parent_candidate_reviews)
    return _dispatch_bound_priority_retained(manifest,p,validated,expected_fingerprint=expected_fingerprint,
        batch_fingerprint=batch_fingerprint)


def _exact_priority_retained_route(pending,generic,batch_fingerprint):
    """Exactly one admitted batch across current checked worksheets.

    A batch hash identifies body/association work, not its worksheet.
    Reject ambiguous membership rather than silently choosing provenance.
    Deferred batches are never selectable.
    """
    counts=[sum(b["batch_fingerprint"]==batch_fingerprint for b in (plan or {}).get("batches",[]))
            for plan in (pending,generic)]
    if sum(counts)!=1:raise ValueError("one unambiguous currently admitted retained review batch required")
    return "PENDING" if counts[0] else "GENERIC"


def _dispatch_bound_priority_retained(manifest,p,validated,*,expected_fingerprint,batch_fingerprint,claim=None):
    from execution_workbench_continuation import _dispatch_bound_retained
    if expected_fingerprint!=manifest["manifest_fingerprint"]:
        raise ValueError("exact current bound priority continuation manifest required before retained review")
    inner=manifest["continuation_manifest"]
    plan=manifest.get("pending_retained_review_plan")
    generic=inner["continuation"].get("retained_review_plan")
    route=_exact_priority_retained_route(plan,generic,batch_fingerprint)
    if route=="PENDING":
        from execution_workbench_round import _collect_retained_review_batch
        projection=p.get("priority_pending_projection")
        if projection is None:
            raise ValueError("exact current priority pending retained projection required")
        if claim is not None:claim()
        round_=_collect_retained_review_batch(validated,projection,plan,batch_fingerprint)
        # This is the dedicated decision worksheet, not a batch chosen by
        # the inner generic lead continuation. Preserve its true provenance;
        # the outer fingerprint binds the priority receipt and original holds.
        return _bind_priority_continuation_result(round_,manifest)
    round_=_dispatch_bound_retained(inner,p,validated,multi=True,expected_fingerprint=inner["manifest_fingerprint"],
        batch_fingerprint=batch_fingerprint,claim=claim)
    return _bind_priority_continuation_result(round_,manifest)



def start_bound_priority_continuation_pending_fresh(request,waves,task_id,criteria,mappings,measures,observations,policy,*,
                                      prior_rounds,continuation_options,expected_fingerprint,fresh_work_fingerprints,options,
                                      source_reader=None,source_capture_origin="CALLER_SUPPLIED_READER",parent_candidate_reviews=None):
    """Collect explicitly selected fresh recovery groups in the scoped current priority worksheet."""
    manifest,p,validated,_,_=_prepare_bound_priority_continuation(request,waves,task_id,criteria,mappings,measures,observations,policy,
        prior_rounds=prior_rounds,continuation_options=continuation_options,parent_candidate_reviews=parent_candidate_reviews)
    return _dispatch_bound_priority_pending_fresh(manifest,p,validated,expected_fingerprint=expected_fingerprint,
        fresh_work_fingerprints=fresh_work_fingerprints,options=options,source_reader=source_reader,source_capture_origin=source_capture_origin)


def _pending_fresh_priority_gate(inner,p,worklist):
    """Exact optional retry eligibility alongside generic continuation.

    Compare the original pending projection against both admitted retained
    worksheets; their task priorities may differ after materialization.
    Deferred batches are not admitted bodies. Preserve every lower retry
    fingerprint for a later explicit replan.
    """
    tiers=("BLOCKING","MATERIAL","LATER")
    continuation=inner["continuation"];ranks=[]
    barrier=continuation.get("additional_retained_review_barrier")
    if barrier is not None:ranks.append(tiers.index(barrier["best_priority"]))
    generic=continuation.get("retained_review_plan")
    if generic and generic["batches"]:
        tasks={t["task_id"]:t for t in p["work"]["next_tasks"]+p["work"]["review_queue"]}
        ranks.extend(tiers.index(tasks[d["task_id"]]["priority"])
            for b in generic["batches"] for d in b["directives"])
    best=min(ranks) if ranks else None
    tasks={t["task_id"]:t for t in p["priority_pending_projection"]["workbench"]["next_tasks"]+
           p["priority_pending_projection"]["workbench"]["review_queue"]}
    eligible=[];deferred=[]
    for group in worklist:
        target=deferred if best is not None and tiers.index(tasks[group["task_id"]]["priority"])>best else eligible
        target.append(group["fresh_work_fingerprint"])
    return dict(best_admitted_retained_priority=tiers[best] if best is not None else None,
        eligible_fingerprints=eligible,deferred_fingerprints=deferred,
        limitation="Optional explicit retry groups, subject to exact current pin and separate read budget. No automatic retry.")


def _dispatch_bound_priority_pending_fresh(manifest,p,validated,*,expected_fingerprint,fresh_work_fingerprints,options,
                                           source_reader,source_capture_origin,claim=None):
    from execution_workbench_decisions import _pending_fresh_directives
    from execution_workbench_round import _prepare_with_projection,_collection_prerequisites,_source_attempt_prerequisites,_collect_ready,_isolate
    fresh_work_fingerprints,options=_isolate([fresh_work_fingerprints,options])
    if expected_fingerprint!=manifest["manifest_fingerprint"]:
        raise ValueError("exact current bound priority continuation manifest required before fresh recovery")
    plan=manifest.get("pending_retained_review_plan");projection=p.get("priority_pending_projection")
    gate=manifest.get("pending_fresh_priority_gate")
    if plan is None or projection is None or gate is None:
        raise ValueError("current manifest has no exact dedicated pending context")
    directives,deferred=_pending_fresh_directives(manifest["pending_fresh_worklist"],projection,fresh_work_fingerprints,options)
    # The separate explicit fresh budget cannot expand the pinned continuation
    # budget. The native collector can still reuse exact retained originals.
    limits=manifest["continuation_manifest"]["continuation"]["next_round_options"]
    if any(options[k]>limits[k] for k in ("max_urls_per_association","max_unique_urls")):
        raise ValueError("fresh recovery budget exceeds current continuation budget")
    if not set(fresh_work_fingerprints)<=set(gate["eligible_fingerprints"]):
        raise ValueError("higher priority admitted retained context must be reviewed first")
    prepared=_prepare_with_projection(projection,plan["active_request"],validated,directives,max_queries=0,anchors=[],
        defer_associations=deferred,**options)
    if not prepared["picked"]:
        raise ValueError("selected fresh recovery has no currently collectible association")
    cache=(_collection_prerequisites(prepared,validated,source_reader) if claim is None else
           _source_attempt_prerequisites(prepared,validated,source_reader,source_capture_origin))
    if cache is not None and limits.get("max_fresh_reads") is not None and len(cache["fresh_urls"])>limits["max_fresh_reads"]:
        raise ValueError("fresh recovery exceeds current continuation fresh read budget")
    if claim is not None:claim()
    round_=_collect_ready(prepared,source_reader=source_reader,source_capture_origin=source_capture_origin,cache=cache)
    # Pin explicit chosen groups in the exact round, not merely its wrapper.
    body={k:v for k,v in round_.items() if k!="round_fingerprint"}
    body["priority_pending_fresh_work_fingerprints"]=list(fresh_work_fingerprints)
    return _bind_priority_continuation_result(dict(body,round_fingerprint=_fingerprint(body)),manifest)


def _bind_priority_continuation_result(round_,manifest):
    # The closed collection remains valid evidence history. Its carried
    # deferrals, however, derive from the invocation-local hold and must
    # never become permanent new original-lead requirements on a later run.
    body={k:v for k,v in round_.items() if k!="round_fingerprint"}
    body["priority_continuation_derived_round"]=manifest["manifest_fingerprint"]
    round_=dict(body,round_fingerprint=_fingerprint(body))
    return dict(priority_continuation_manifest_fingerprint=manifest["manifest_fingerprint"],round=round_,
                original_lead_round_fingerprints=manifest["continuation_manifest"]["continuation"]["prior_round_fingerprints"][:-1],
                execution_authorized=False,authority=NOT_AUTHORIZED)
