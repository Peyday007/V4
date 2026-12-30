"""Scope-bound implementation choice workbench, never provider recommendation.

Explicit alternatives only. Official public terms can narrow a question but
never establish actual authority, reliability, cost, cash or tool superiority.
The existing exact workbench and challenge own task/evidence identities.
"""
import json
import re
from execution_intelligence import NOT_AUTHORIZED,_fingerprint,_ids,_text
from execution_workbench import _fields,build
from execution_workbench_decisions import criterion_task,_challenge,_merge_child_assessments, _merge_parent_assessments, _attached_pending_recovery, _restore_criterion_request
from execution_workbench_retention import _validate_history,_project_history
from execution_workbench_automation import MANDATORY

PROFILE_FIELDS=("name","eligible_unit","effect_identity","additional_gates","required_output","workload","jurisdiction",
                "data_scope","quality_basis","latency_basis","cost_basis","recovery_requirement")
# Narrow evidence questions, not defaults for a business, service or vendor.
PUBLIC={
    "capability":("Supported operations and input output limits","Exact documented operation and supported version", "BLOCKING"),
    "provider_terms":("Operator access terms privacy and restrictions","Current authoritative terms, data handling, eligibility, exact jurisdiction and scope", "BLOCKING"),
    "quoted_pricing":("Published pricing fees and commitment terms","Exact advertised rate, included volume, period, minimums, setup, extras and commitments", "MATERIAL"),
    "published_limits":("Published capacity quota and availability limits","Exact documented quotas, version, concurrency and availability restrictions", "MATERIAL"),
    "integration_recovery":("Integration error retry idempotency and recovery documentation","Official versioned interface, failure ambiguity, duplicate prevention, recovery and data requirements", "MATERIAL"),
}
OTHER={
    "actual_permission":("Verify actual legal and operator permission","Independent exact plan, owner/action, platform/legal/access, privacy and suppression evidence","ACTUAL_PERMISSION_RECEIPT_REQUIRED"),
    "measured_quality":("Measure matched required output quality and reliability","Controlled same eligible population, truthful output, acceptance, errors, failures and nondelivery","CONTROLLED_MEASUREMENT_REQUIRED"),
    "measured_latency":("Measure end to end handling latency and capacity","Controlled same workload, all assigned units, queue time, worst cases, failures and recovery","CONTROLLED_MEASUREMENT_REQUIRED"),
    "total_cost":("Measure total incurred and committed cost","Complete actual cash, commitments, integration, unit allocation, maintenance, failures, retries, refunds and human minutes","ACTUAL_COST_RECEIPTS_REQUIRED"),
    "exceptions":("Measure human escalation and recovery handling","Controlled ambiguity, retries, duplicate effects, safe fallback, human handling and missed work","CONTROLLED_MEASUREMENT_REQUIRED"),
    "customer_cash":("Measure customer outcomes and cleared net cash","G3 verified matched preassigned eligible cohorts, complete cash, costs, commitments, no-sales/nondelivery, compliance, quality and customer outcomes","G3_AUTHENTICATED_OUTCOME_REQUIRED")
}
KINDS={"MANUAL","LOCAL","PROVIDER","HYBRID"}


def _profile(profile):
    _fields(profile,PROFILE_FIELDS)
    p={k:_text(profile[k]) for k in PROFILE_FIELDS if k!="additional_gates"}
    extra=_ids(profile["additional_gates"])
    if (len(extra)>32 or len(set(extra))!=len(extra) or set(extra)&set(MANDATORY)
        or any(not re.fullmatch("[a-z][a-z0-9_]{0,79}",x) for x in extra)):
        raise ValueError("unique exact additional gates required")
    p["additional_gates"]=extra
    if any(len(x)>1000 for x in p.values() if isinstance(x,str)):
        raise ValueError("bounded exact action scope text required")
    return p


def _implementations(implementations):
    if not isinstance(implementations,list) or not 2<=len(implementations)<=16:
        raise ValueError("two or more explicitly supplied competing implementations required")
    rows=[]
    for item in implementations:
        _fields(item,("name","kind","identity"))
        name,identity=_text(item["name"]),_text(item["identity"])
        if item["kind"] not in KINDS or len(name)>160 or len(identity)>500:
            raise ValueError("explicit bounded implementation identity and kind required")
        rows.append(dict(name=name,kind=item["kind"],identity=identity))
    if len({r["name"].casefold() for r in rows})!=len(rows) or len({(r["kind"],r["identity"].casefold()) for r in rows})!=len(rows):
        raise ValueError("distinct implementation names and exact identities required")
    return rows


def _add(spec,specs,known):
    if spec["key"] in known:
        if known[spec["key"]]!=spec:raise ValueError("changed generated implementation task")
        return True
    if len(specs)>=32:return False
    specs.append(spec);known[spec["key"]]=spec
    return True


def prepare_tool_choice(request,waves,profile,implementations,mappings):
    return _prepare_tool_choice(request,_validate_history(waves),profile,implementations,mappings)


def _prepare_tool_choice(request,validated,profile,implementations,mappings,*,_projection_cache=None):
    # Only internal callers may share this invocation-local cache. History
    # is validated once and fixed; exact request equality includes scope/time.
    def project(active):
        if _projection_cache is None:return _project_history(active,validated)
        for prior,projection in _projection_cache:
            if prior==active:return projection
        projection=_project_history(active,validated)
        _projection_cache.append((active,projection))
        return projection
    work=build(request); p=_profile(profile); impls=_implementations(implementations)
    names=[a["name"] for a in impls]
    kinds={a["name"]:a["kind"] for a in impls}
    # Full normalized scope in identity, not a broad generic "best tool" label.
    identity=_fingerprint({"scope":work["scope_fingerprint"],"profile":p,"implementations":impls})
    key="g5tool_"+identity[:32]
    specs=list(request.get("supplemental",[]));known={s["key"]:s for s in specs}
    descriptor=json.dumps({"profile":p,"implementations":impls},sort_keys=True,ensure_ascii=False,separators=(",",":"))
    # Complete descriptor is returned separately; exact digest binds task and
    # criteria without putting customer/workload detail in the search phrase.
    parent_spec=dict(key=key,lever="tooling",priority="MATERIAL",depends_on=[],
        question="Compare explicitly supplied scoped implementation paths",alternatives=names,
        decision="Review exact controlled implementation alternatives; never infer real permission or superiority.",
        evidence_needed="Exact action profile and implementation manifest "+identity)
    if not _add(parent_spec,specs,known):
        raise ValueError("supplemental capacity exhausted; preserve original history before changing task scope")
    expanded={**request,"supplemental":specs}
    parent=next(t for t in build(expanded)["tasks"] if t.get("key")==key)
    # Each criterion shares the exact same scope basis and immutable identity;
    # criterion IDs also change if the action, workload or supplied tool changes.
    criteria=[];links={};capacity=set()
    for name,(question,basis,route) in (*PUBLIC.items(),*OTHER.items()):
        c=dict(key=name,question=question,matched_basis=basis+"; exact action/workload manifest "+identity,
               decision_consequence="Retain unknowns and challenge applicability; no real authority or winner")
        criteria.append(c)
        if name in PUBLIC and any(a["kind"] in ("PROVIDER","HYBRID") for a in impls):
            spec=criterion_task(parent,c,route)
            if _add(spec,specs,known):links[name]=spec["key"]
            else:capacity.add(name)
    expanded=_restore_criterion_request({**request,"supplemental":specs},validated,parent["task_id"],criteria)
    initial_projection=project(expanded) if validated[0] else None
    current=initial_projection["next_request"] if initial_projection is not None else expanded
    work=initial_projection["workbench"] if initial_projection is not None else build(current)
    by_key={t.get("key"):t for t in work["tasks"]}
    ids={name:by_key[k]["task_id"] for name,k in links.items()}
    # If the first projection did not change the active request, rerunning it
    # would recompute the identical history and routing. Changed findings and
    # reconciled holds still require the original second projection.
    merged=(initial_projection if current==expanded else project(current)) if validated[0] else None
    decision=_challenge(current,validated,parent["task_id"],criteria,mappings,retained=merged)
    routes=[];public=[]
    for cell in decision["cells"]:
        name=cell["criterion"]["key"];a=cell["alternative"];tid=ids.get(name)
        unmapped=sorted(set(cell["available_child_review_ids"])-set(cell["review_ids"]))
        if name in OTHER:route=OTHER[name][2]
        elif kinds[a] not in ("PROVIDER","HYBRID"):
            route="LOCAL_SPEC_OR_ACTUAL_RECEIPT_REQUIRED"
        elif name in capacity:route="SUPPLEMENTAL_CAPACITY_DEFERRED"
        elif cell.get("pending_source_context"):route="RECOVER_PENDING_SOURCE_CONTEXT"
        elif unmapped:route="MAP_RETAINED_CONTEXT"
        elif cell.get("unmapped_parent_counterevidence_ids"):route="MAP_RETAINED_PARENT_COUNTEREVIDENCE"
        elif cell["status"]=="MISSING_ACTIVE_CONTEXT":route="PUBLIC_CONTEXT_NEEDED"
        elif cell["status"]=="CONTEXT_FOR_INDEPENDENT_REVIEW":route="INDEPENDENT_CONTEXT_REVIEW_REQUIRED"
        else:route="RESOLVE_CONTEXT_CONFLICT_OR_SCOPE"
        row=dict(criterion=name,alternative=a,task_id=tid,cell_id=cell["cell_id"],route=route,
                 unmapped_child_review_ids=unmapped,actual_proof="NOT_ESTABLISHED",resolved=False,nondeferrable=name in ("provider_terms","actual_permission"))
        if cell.get("pending_source_context"):row["pending_source_recovery_required"]=True
        if cell.get("unmapped_parent_counterevidence_ids"):
            row["unmapped_parent_counterevidence_ids"]=cell["unmapped_parent_counterevidence_ids"]
        routes.append(row)
        if route=="PUBLIC_CONTEXT_NEEDED":
            public.append(dict(criterion=name,alternative=a,task_id=tid,question=cell["criterion"]["question"]))
    allowed={(a["task_id"],a["alternative"]) for a in public}
    deferrals=[dict(task_id=t["task_id"],alternative=a) for t in work["next_tasks"]
              for a in t["alternatives"] or [None] if (t["task_id"],a) not in allowed]
    action={k:p[k] for k in ("name","eligible_unit","effect_identity","additional_gates")}
    out=dict(protocol="goal5_implementation_choice_research_v1",profile=p,implementations=impls,
        profile_fingerprint=identity,exact_manifest_json=descriptor,request=current,workbench=work,
        parent_task_id=parent["task_id"],criteria=criteria,criterion_links=ids,decision_challenge=decision,
        routes=routes,public_associations=public,query_deferrals=deferrals,
        automation_action=action,rehearsal_requirements={k:p[k] for k in PROFILE_FIELDS if k!="additional_gates"},
        selected_alternative=None,best_proven=False,actual_outcomes_authenticated=False,execution_authorized=False,
        authority=NOT_AUTHORIZED)
    recovery=_attached_pending_recovery(current,validated,merged,decision,
        location="decision_challenge",dispatch_input="CHOICE_REQUEST_AND_ORIGINAL_WAVES")
    if recovery is not None:out["pending_recovery"]=recovery
    return dict(out,tool_choice_fingerprint=_fingerprint(out))


def start_tool_choice(request,waves,profile,implementations,mappings,*,directives,options,terms=None,
                      search_reader=None,source_reader=None,search_capture_origin="CALLER_SUPPLIED_SEARCH_READER",
                      source_capture_origin="CALLER_SUPPLIED_READER",search_result=None,capture_search_only=False):
    """Only exact pending public context cells and explicitly public anchors/leads.

    General workbench questions, private workload details, actual outcome
    checks and other tool-choice profiles must not implicitly reach a reader.
    An exact prior search receipt replays the current scoped query plan,
    not a new search or permission to bypass the current public-cell gates.
    """
    from execution_workbench_round import _start_with_projection
    if search_result is not None and search_reader is not None:
        raise ValueError("choose exact captured search receipt or search reader, not both")
    _fields(options,("max_queries","max_urls_per_association","max_unique_urls","anchors")+
            tuple(k for k in ("query_policy","lead_policy","max_fresh_reads") if k in options))
    validated=_validate_history(waves)
    projection_cache=[]
    choice=_prepare_tool_choice(request,validated,profile,implementations,mappings,_projection_cache=projection_cache)
    allowed={(a["task_id"],a["alternative"]) for a in choice["public_associations"]}
    if (not isinstance(directives,list) or len(directives)>36 or
        not isinstance(options["anchors"],list) or len(options["anchors"])>512):
        raise ValueError("explicit scoped implementation research leads and anchors required")
    anchored=set()
    for row in options["anchors"]:
        _fields(row,("task_id","alternative","scope_anchor","alternative_anchor","intent"))
        key=(row["task_id"],row["alternative"])
        if key not in allowed or key in anchored:
            raise ValueError("query anchor must belong to an exact unresolved public implementation cell")
        anchored.add(key)
    direct=set()
    for row in directives:
        _fields(row,("task_id","alternative","urls"))
        if not isinstance(row["urls"],list) or not row["urls"]:
            raise ValueError("nonempty explicit public lead list required")
        key=(row["task_id"],row["alternative"])
        if key not in allowed or key in direct:
            raise ValueError("unique direct lead must belong to an exact unresolved public implementation cell")
        direct.add(key)
    supplied=anchored|direct
    conditional=None;conditional_keys=set();deferred_directives=[];deferred_anchors=[]
    if terms is not None:
        _fields(terms,("measures","observations","policy"))
        conditional=_compare_tool_terms(choice,terms["measures"],terms["observations"],terms["policy"],validated=validated)
        conditional_keys={(r["task_id"],r["alternative"]) for r in conditional["routes"]
                          if r["route"]=="DEFER_PENDING_BLOCKER_REVIEW"}
        deferred_directives=[d for d in directives if (d["task_id"],d["alternative"]) in conditional_keys]
        deferred_anchors=[a for a in options["anchors"] if (a["task_id"],a["alternative"]) in conditional_keys]
        directives=[d for d in directives if d not in deferred_directives]
        options={**options,"anchors":[a for a in options["anchors"] if a not in deferred_anchors]}
        direct-=conditional_keys;anchored-=conditional_keys
    # Even allowed public cells are not queried without a supplied literal
    # public anchor. Direct lead priority and reuse remain in the shared round.
    defer=[dict(task_id=t["task_id"],alternative=a)
           for t in choice["workbench"]["next_tasks"] for a in t["alternatives"] or [None]
           if (t["task_id"],a) not in anchored|direct]
    # An exact public-context-needed cell may retain expired mapped evidence
    # even though its refinement has newer support and is already review-ready.
    # Only a still-selected literal public anchor can recheck that exact cell;
    # normal ready cells, semantic holds and conditional deferrals stay closed.
    ready={t["task_id"] for t in choice["workbench"]["review_queue"]}
    inactive={(c["criterion_task_id"],c["alternative"]) for c in choice["decision_challenge"]["cells"]
              if c["inactive_review_ids"] and c["status"]=="MISSING_ACTIVE_CONTEXT"}
    rechecks=[dict(task_id=a["task_id"],alternative=a["alternative"]) for a in options["anchors"]
              if a["task_id"] in ready and (a["task_id"],a["alternative"]) in inactive]
    retained=next((projection for active,projection in projection_cache if active==choice["request"]),None)
    round_=_start_with_projection(retained,choice["request"],validated,directives,**options,defer_associations=defer,
        recheck_associations=rechecks or None,
        search_reader=search_reader,source_reader=source_reader,search_capture_origin=search_capture_origin,
        source_capture_origin=source_capture_origin,search_result=search_result,capture_search_only=capture_search_only)
    if capture_search_only:return round_
    out=dict(protocol="goal5_scoped_implementation_round_v1",choice=choice,round=round_,
        conditional_terms=conditional,deferred_directives=deferred_directives,deferred_anchors=deferred_anchors,
        unanchored_public_associations=[r for r in choice["public_associations"]
            if (r["task_id"],r["alternative"]) not in supplied],
        execution_authorized=False,authority=NOT_AUTHORIZED)
    return dict(out,tool_choice_round_fingerprint=_fingerprint(out))


def map_tool_choice_parent_counterevidence_context(request,waves,profile,implementations,mappings,assessments):
    """Use the same exact current parent-cell assessment for tool choices."""
    validated=_validate_history(waves)
    projection_cache=[]
    choice=_prepare_tool_choice(request,validated,profile,implementations,mappings,_projection_cache=projection_cache)
    result,conflicts=_merge_parent_assessments(choice["decision_challenge"],mappings,assessments)
    updated=_prepare_tool_choice(choice["request"],validated,profile,implementations,result,_projection_cache=projection_cache)
    out=dict(protocol="goal5_exact_tool_parent_counterevidence_mapping_v1",prior_mappings=mappings,
             assessments=assessments,mappings=result,assessment_conflicts=conflicts,choice=updated,
             matched_scope_authenticated=False,execution_authorized=False,authority=NOT_AUTHORIZED)
    return dict(out,context_mapping_fingerprint=_fingerprint(out))


def map_tool_choice_context(request,waves,profile,implementations,mappings,assessments):
    """Derive evidence routing from exact active child IDs, never applicability.

    Mixed assessments cannot silently upgrade the cell's shared scope status.
    Original mappings and assessments remain separately visible for challenge.
    """
    validated=_validate_history(waves)
    projection_cache=[]
    choice=_prepare_tool_choice(request,validated,profile,implementations,mappings,_projection_cache=projection_cache)
    result,conflicts=_merge_child_assessments(choice["decision_challenge"],mappings,assessments)
    updated=_prepare_tool_choice(choice["request"],validated,profile,implementations,result,_projection_cache=projection_cache)
    out=dict(protocol="goal5_exact_child_scope_mapping_v1",prior_mappings=mappings,assessments=assessments,
        mappings=result,assessment_conflicts=conflicts,choice=updated,matched_scope_authenticated=False,
        execution_authorized=False,authority=NOT_AUTHORIZED)
    return dict(out,context_mapping_fingerprint=_fingerprint(out))


def compare_tool_terms(request,waves,profile,implementations,mappings,measures,observations,policy):
    """Explicit matched advertised quote/limit arithmetic, not actual costs.

    Uses existing numeric engine and decision-value routing. A necessary
    conditional breach may defer only another explicitly constrained public
    quote/limit lookup, never actual measurement, permission or unknown scope.
    """
    validated=_validate_history(waves)
    return _compare_tool_terms(_prepare_tool_choice(request,validated,profile,implementations,mappings),measures,observations,policy,validated=validated)


def _compare_tool_terms(choice,measures,observations,policy,*,validated):
    from execution_workbench_numeric import _compare,_basis,_source_bodies
    from execution_workbench_priority_value import _prioritize
    allowed={"quoted_pricing","published_limits"}
    if not isinstance(measures,list) or not 1<=len(measures)<=2:
        raise ValueError("explicit published price or capacity measures required")
    for m in measures:
        _fields(m,("criterion","basis","baseline"))
        if m["criterion"] not in allowed or (_basis(m["basis"])["unit"]=="currency")!=(m["criterion"]=="quoted_pricing"):
            raise ValueError("only literal quoted price and noncurrency published limits may be compared here")
    eligible={a["name"] for a in choice["implementations"] if a["kind"] in ("PROVIDER","HYBRID")}
    valid_ids={}
    for entry in choice["decision_challenge"]["retained_wave_history"]:
        for n in entry["review"]["reviewed"]:
            valid_ids.setdefault(n["review_id"],set()).add((n["task_id"],n["alternative"]))
    if not isinstance(observations,list) or len(observations)>512:
        raise ValueError("bounded explicit quoted observations required")
    for o in observations:
        _fields(o,("criterion","alternative","review_id","basis","value"))
        if (o["criterion"] not in allowed or o["alternative"] not in eligible or
            valid_ids.get(o["review_id"])!={(choice["criterion_links"].get(o["criterion"]),o["alternative"])}):
            raise ValueError("quoted term must bind exact provider/hybrid criterion child evidence, not actual or general terms")
    if not isinstance(policy,dict) or not { "objective","constraints"}<=set(policy)<={"objective","constraints","nondeferrable_criteria"}:
        raise ValueError("explicit necessary conditions for scoped terms required")
    protected=_ids(policy.get("nondeferrable_criteria",[]))
    if len(set(protected))!=len(protected):raise ValueError("duplicate nondeferrable criteria")
    policy={**policy,"nondeferrable_criteria":sorted(set(protected)|{"provider_terms","actual_permission",*OTHER})}
    numeric=_prioritize(_compare(choice["decision_challenge"],measures,observations,source_bodies=_source_bodies(validated)),policy)
    by_key={(r["criterion"]["key"],r["alternative"]):r for r in numeric["queue"]}
    measured={m["criterion"] for m in measures}
    routes=[]
    for row in choice["routes"]:
        k=(row["criterion"],row["alternative"]);n=by_key[k];r=dict(row)
        if k[0] in measured and k[1] in eligible:
            r.update(numeric_route=n["route"],numeric_constraint_tests=n["constraint_tests"])
            if row["route"]=="PUBLIC_CONTEXT_NEEDED" and n["route"]=="DEFER_PENDING_BLOCKER_REVIEW":
                r.update(route=n["route"],reopen_on=n["reopen_on"])
        routes.append(r)
    out=dict(protocol="goal5_conditional_implementation_terms_v1",choice=choice,numeric_priority=numeric,routes=routes,
        actual_cost_proven=False,actual_performance_proven=False,independent_review_authenticated=False,
        best_proven=False,selected_alternative=None,execution_authorized=False,authority=NOT_AUTHORIZED)
    return dict(out,tool_terms_fingerprint=_fingerprint(out))


def _checked_receipt(receipt,protocol,field):
    if (not isinstance(receipt,dict) or receipt.get("protocol")!=protocol or
            receipt.get("execution_authorized") is not False or receipt.get("authority")!=NOT_AUTHORIZED or
            receipt.get(field)!=_fingerprint({k:v for k,v in receipt.items() if k!=field})):
        raise ValueError("exact non-authorizing receipt and matching content fingerprint required")


def _strip_terms(terms,choice,*,omit_choice):
    _checked_receipt(terms,"goal5_conditional_implementation_terms_v1","tool_terms_fingerprint")
    if terms["choice"]!=choice:
        raise ValueError("tool choice copies differ")
    priority=terms["numeric_priority"];comparison=priority["numeric_comparison"]
    if comparison["decision_challenge"]!=choice["decision_challenge"]:
        raise ValueError("decision challenge copies differ")
    packed={**terms,"numeric_priority":{**priority,"numeric_comparison":{
        k:v for k,v in comparison.items() if k!="decision_challenge"}}}
    if omit_choice:del packed["choice"]
    return packed


def _compact_tool_receipt(full,*,is_round):
    if is_round:
        _checked_receipt(full,"goal5_scoped_implementation_round_v1","tool_choice_round_fingerprint")
        if full["conditional_terms"] is None:
            raise ValueError("compact priority round requires explicit terms")
        packed={**full,"conditional_terms":_strip_terms(full["conditional_terms"],full["choice"],omit_choice=True)}
    else:
        packed=_strip_terms(full,full["choice"],omit_choice=False)
    result=dict(protocol="goal5_compact_tool_receipt_v1",kind="PRIORITY_ROUND" if is_round else "TERMS",
                receipt=packed,decision_challenge_location="receipt.choice.decision_challenge",
                execution_authorized=False,authority=NOT_AUTHORIZED)
    return dict(result,compact_fingerprint=_fingerprint(result))


def compare_tool_terms_compact(*args,**kwargs):
    """Opt-in smaller transport, computed by the unchanged full decision path."""
    return _compact_tool_receipt(compare_tool_terms(*args,**kwargs),is_round=False)


def start_tool_choice_compact(*args,**kwargs):
    """Opt-in priority round; same exact authorization and dispatch gates."""
    if kwargs.get("terms") is None:
        raise ValueError("compact priority round requires explicit terms")
    result=start_tool_choice(*args,**kwargs)
    if kwargs.get("capture_search_only",False):return result
    return _compact_tool_receipt(result,is_round=True)


def expand_tool_receipt(compact):
    """Reconstruct full content and verify hashes, not authenticity or authority.

    This read-only decoder cannot qualify evidence or authorize any action.
    Self-asserted content fingerprints are not independent receipts.
    """
    _fields(compact,("protocol","kind","receipt","decision_challenge_location","execution_authorized",
                     "authority","compact_fingerprint"))
    _checked_receipt(compact,"goal5_compact_tool_receipt_v1","compact_fingerprint")
    if compact["decision_challenge_location"]!="receipt.choice.decision_challenge" or compact["kind"] not in ("TERMS","PRIORITY_ROUND"):
        raise ValueError("unknown compact receipt layout")
    is_round=compact["kind"]=="PRIORITY_ROUND"
    try:
        packed=compact["receipt"];choice=packed["choice"]
        _checked_receipt(choice,"goal5_implementation_choice_research_v1","tool_choice_fingerprint")
        terms=packed["conditional_terms"] if is_round else packed
        if is_round and "choice" in terms:raise ValueError("ambiguous duplicated tool choice")
        priority=terms["numeric_priority"];comparison=priority["numeric_comparison"]
        if "decision_challenge" in comparison:raise ValueError("ambiguous duplicated decision challenge")
        restored_priority={**priority,"numeric_comparison":{**comparison,"decision_challenge":choice["decision_challenge"]}}
        _checked_receipt(restored_priority,"goal5_untrusted_decision_value_queue_v1","priority_fingerprint")
        restored_terms={**terms,"choice":choice,"numeric_priority":restored_priority}
        _checked_receipt(restored_terms,"goal5_conditional_implementation_terms_v1","tool_terms_fingerprint")
        if not is_round:return restored_terms
        result={**packed,"conditional_terms":restored_terms}
        _checked_receipt(result,"goal5_scoped_implementation_round_v1","tool_choice_round_fingerprint")
        return result
    except (KeyError,TypeError,AttributeError) as exc:
        raise ValueError("malformed compact receipt") from exc
