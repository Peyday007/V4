"""Exact granular scope dispositions, separate from legacy decision gates.

Use original retained quoted review versions and explicit caller assessments.
The worksheet distinguishes evidence retrieval from independent scope or
counterevidence adjudication; it does not authenticate a scope exclusion,
change a legacy mapping, admit economics, select an alternative, or authorize
anything. Past assessments remain verbatim and are not reattached to changed
criteria or review versions.
"""
from collections import defaultdict
from execution_intelligence import NOT_AUTHORIZED,_fingerprint,_text
from execution_workbench import _fields
from execution_workbench_decisions import (_challenge,criterion_task,SCOPE_MATCH,
    _parent_candidate_id,_parent_candidate_reviews,_parent_candidate_state)
from execution_workbench_numeric import _measure_definitions,_competing_parent_candidates,_source_bodies
from execution_workbench_retention import _validate_history,_project_history

MAX_SCOPE_RECORDS=16384

def prepare_scope_adjudication(request,waves,task_id,criteria,mappings,assessments,*,parent_candidate_reviews=None,numeric_measures=None):
    return _prepare_scope_adjudication(request,_validate_history(waves),task_id,criteria,mappings,assessments,
        parent_candidate_reviews=parent_candidate_reviews,numeric_measures=numeric_measures)


def _prepare_scope_adjudication(request,validated,task_id,criteria,mappings,assessments,*,retained=None,
                                parent_candidate_reviews=None,numeric_measures=None):
    decision=_challenge(request,validated,task_id,criteria,mappings,retained=retained)
    if not isinstance(assessments,list) or len(assessments)>MAX_SCOPE_RECORDS:
        raise ValueError("bounded explicit per-review scope assessments required")
    by_assessment=defaultdict(list);seen_assessments=set()
    for a in assessments:
        _fields(a,("assessment_id","scope_match","reason"))
        aid=_text(a["assessment_id"])
        if len(aid)!=64 or any(c not in "0123456789abcdef" for c in aid):
            raise ValueError("exact scope-assessment digest required")
        if not isinstance(a["scope_match"],str) or a["scope_match"] not in SCOPE_MATCH:
            raise ValueError("explicit supported scope disposition required")
        _text(a["reason"])
        # Exact raw identity preserves whitespace, distinct reasons and
        # conflicting dispositions without scanning the preceding group.
        identity=(a["assessment_id"],a["scope_match"],a["reason"])
        if identity not in seen_assessments:
            seen_assessments.add(identity);by_assessment[aid].append(a)
    parent_candidate_reviews,by_candidate=_parent_candidate_reviews(parent_candidate_reviews)
    competing=({} if numeric_measures is None else
        _competing_parent_candidates(decision,_measure_definitions(decision,numeric_measures),by_candidate,_source_bodies(validated)))
    # Index active exact review versions once. A review ID may recur with a
    # changed quote or interpretation, so bind each scope assessment to its
    # entire reviewed note, not merely its collection-level identifier.
    active=defaultdict(dict)
    for history in decision["retained_wave_history"]:
        if history["status"]!="ACTIVE":continue
        for note in history["review"]["reviewed"]:
            active[note["review_id"]][_fingerprint(note)]=note
    parent_positive=defaultdict(list)
    for rid,versions in active.items():
        for digest,note in versions.items():
            if note["task_id"]==task_id and note["classification"]=="SUPPORTS_CONTEXT":
                parent_positive[note["alternative"]].append((rid,digest,note))
    research_routes={"MISSING_MATCHED_CONTEXT","MATCHED_CONTEXT_INCOMPLETE","REFRESH_INACTIVE_MAPPED_CONTEXT"}
    cells=[];current_ids=set();candidate_ids=set()
    for cell in decision["cells"]:
        relevant=set(cell["review_ids"])|set(cell["available_child_review_ids"])|set(cell.get("unmapped_parent_counterevidence_ids",[]))
        records=[];unassessed=[];matched=[];excluded=[];adverse=[];incomplete=[]
        for rid in sorted(relevant):
            for digest,note in sorted(active[rid].items()):
                aid=_fingerprint(dict(scope=decision["scope_fingerprint"],task_id=task_id,
                    criterion=cell["criterion"],alternative=cell["alternative"],
                    review_id=rid,note_fingerprint=digest))
                if aid in current_ids:raise ValueError("ambiguous exact scope review association")
                current_ids.add(aid)
                if len(current_ids)+len(candidate_ids)>MAX_SCOPE_RECORDS:raise ValueError("bounded exact scope review worksheet required")
                supplied=by_assessment[aid]
                states={a["scope_match"] for a in supplied}
                status=("UNASSESSED" if not states else "CONFLICT" if len(states)>1 else next(iter(states)))
                record=dict(assessment_id=aid,note_fingerprint=digest,review_id=rid,note=note,
                    assessment_status=status,assessments=list(supplied))
                records.append(record)
                if status=="MISMATCH":excluded.append(aid)
                elif status!="MATCHED_CONTEXT":unassessed.append(aid)
                elif note["classification"]=="CONTRADICTS":adverse.append(aid)
                elif note["classification"]=="SUPPORTS_CONTEXT":matched.append(aid)
                else:incomplete.append(aid)
        if cell.get("pending_source_context"):
            route="PENDING_RETAINED_SOURCE_REVIEW"
        elif unassessed:
            route="EXACT_SCOPE_ASSESSMENT_REQUIRED"
        elif adverse:
            route="MATCHED_COUNTEREVIDENCE_REVIEW"
        elif incomplete:
            route="MATCHED_CONTEXT_INCOMPLETE"
        elif cell["inactive_review_ids"]:
            route="REFRESH_INACTIVE_MAPPED_CONTEXT"
        elif not matched:
            route="MISSING_MATCHED_CONTEXT"
        elif decision["blocked_by"]:
            route="PREREQUISITES_UNRESOLVED"
        elif excluded:
            route="INDEPENDENT_SCOPE_EXCLUSION_REVIEW"
        else:
            route="CONTEXT_FOR_INDEPENDENT_REVIEW"
        # Retained parent-positive quotes do not have a criterion identity.
        # Offer them only as candidates, never as matched support. An explicit
        # non-relevance finding is required before skipping this cheaper route,
        # unless another already-mapped context settles the research need.
        candidates=[]
        for rid,digest,note in sorted(parent_positive[cell["alternative"]],key=lambda x:x[:2]):
            if rid in relevant:continue
            aid=_parent_candidate_id(decision,cell,note)
            if aid in candidate_ids:raise ValueError("ambiguous parent candidate identity")
            candidate_ids.add(aid)
            if len(candidate_ids)+len(current_ids)>MAX_SCOPE_RECORDS:
                raise ValueError("bounded exact scope and parent candidate worksheet required")
            supplied=by_candidate.get(aid,[])
            state=_parent_candidate_state(supplied)
            candidates.append(dict(candidate_id=aid,review_id=rid,note_fingerprint=digest,note=note,
                                   disposition_status=state,reviews=list(supplied),admitted_as_support=False))
        needed=[x["candidate_id"] for x in candidates if x["disposition_status"]!="NOT_RELEVANT"]
        numeric_needed=[c["candidate_id"] for c in competing.get(cell["cell_id"],[])
                        if c["disposition_status"]!="NOT_RELEVANT"]
        if route in research_routes and needed:
            route="EXACT_PARENT_CANDIDATE_MAPPING_REVIEW"
        elif route in ("CONTEXT_FOR_INDEPENDENT_REVIEW","INDEPENDENT_SCOPE_EXCLUSION_REVIEW") and numeric_needed:
            route="EXACT_PARENT_CANDIDATE_MAPPING_REVIEW"
            needed=numeric_needed
        cells.append(dict(cell_id=cell["cell_id"],criterion=cell["criterion"],
            alternative=cell["alternative"],legacy_status=cell["status"],route=route,
            scope_records=records,scope_assessment_required=unassessed,
            scope_exclusions=excluded,matched_support=matched,matched_counterevidence=adverse,
            matched_incomplete=incomplete,inactive_mapped_review_ids=cell["inactive_review_ids"],
            pending_source_context=cell.get("pending_source_context",[]),
            unmapped_parent_support_candidates=candidates,
            parent_candidate_mapping_required=needed if route=="EXACT_PARENT_CANDIDATE_MAPPING_REVIEW" else [],
            independent_review_required=True,decision_gate_unchanged=True))
    # Return all historical assessments even when scope/expiry changes. Never
    # promote an inactive or foreign exact assessment to usable context.
    unmatched=[a for a in assessments if a["assessment_id"] not in current_ids]
    work=[]
    for c in cells:
        for e in c["scope_records"]:
            if e["assessment_id"] in c["scope_assessment_required"]:
                work.append(dict(assessment_id=e["assessment_id"],cell_id=c["cell_id"],
                    alternative=c["alternative"],criterion=c["criterion"],review_id=e["review_id"],
                    note_fingerprint=e["note_fingerprint"],quote=e["note"]["quote"],
                    url=e["note"]["url"],action="ASSESS_EXACT_QUOTE_AGAINST_MATCHED_BASIS"))
    # Give callers an actionable, disjoint next-work queue. Research uses
    # the existing stable criterion refinement identity; review-only work
    # must not be mistaken for an automatic new source fetch. No executor
    # or approval is dispatched by this worksheet.
    parent=next(t for t in decision["all_execution_tasks"] if t["task_id"]==task_id)
    actions=[];candidate_work=[];legacy_mapping_work=[]
    legacy_cells={c["cell_id"]:c for c in decision["cells"]}
    for c in cells:
        route=c["route"]
        row=dict(cell_id=c["cell_id"],criterion=c["criterion"],alternative=c["alternative"],
            action=route,assessment_ids=[e["assessment_id"] for e in c["scope_records"]],
            independent_review_required=True)
        # A new child quote is not automatically a legacy criterion mapping.
        # Expose exact existing mapper inputs only after every active reviewed
        # version has an explicit consistent disposition. Retain prior whole-
        # cell assessments unchanged and require independent review of conflicts.
        old=legacy_cells[c["cell_id"]]
        unmapped=set(old["available_child_review_ids"])-set(old["review_ids"])
        by_review=defaultdict(list)
        for e in c["scope_records"]:
            if e["review_id"] in unmapped:by_review[e["review_id"]].append(e)
        if by_review:
            row["legacy_child_mapping_review_ids"]=list(by_review)
            disagreements=[e["assessment_id"] for e in c["scope_records"] if e["review_id"] in old["review_ids"]
                           and e["assessment_status"] not in ("UNASSESSED","CONFLICT",old["scope_match"])]
            for rid,versions in by_review.items():
                states={v["assessment_status"] for v in versions}
                status=("EXACT_SCOPE_ASSESSMENT_REQUIRED" if states.intersection({"UNASSESSED","CONFLICT"})
                        else "REVIEW_VERSION_SCOPE_CONFLICT" if len(states)!=1 else "EXPLICIT_LEGACY_MAPPING_REVIEW")
                legacy_mapping_work.append(dict(cell_id=c["cell_id"],criterion=c["criterion"],alternative=c["alternative"],
                    review_id=rid,scope_versions=[dict(assessment_id=v["assessment_id"],note_fingerprint=v["note_fingerprint"],
                                                      disposition=v["assessment_status"]) for v in versions],
                    prior_legacy_status=old["status"],prior_legacy_scope_match=old["scope_match"],
                    prior_legacy_review_ids=old["review_ids"],prior_legacy_scope_disagreement_ids=disagreements,
                    action=status,operation="map_criterion_context",
                    mapper_assessment=(dict(review_id=rid,scope_match=next(iter(states))) if status=="EXPLICIT_LEGACY_MAPPING_REVIEW" else None),
                    requires_explicit_reviewer_application=True,independent_review_required=True,execution_authorized=False))
        if route in research_routes:
            spec=criterion_task(parent,c["criterion"])
            row.update(work_type="EXACT_MATCHED_CONTEXT_RESEARCH",criterion_refinement=spec,
                       required_association=dict(task_key=spec["key"],alternative=c["alternative"]))
        elif route=="PENDING_RETAINED_SOURCE_REVIEW":
            row.update(work_type="RETAINED_SOURCE_RECOVERY",recovery_cell_id=c["cell_id"])
        elif route=="EXACT_SCOPE_ASSESSMENT_REQUIRED":
            row.update(work_type="EXISTING_QUOTE_SCOPE_ASSESSMENT",required_assessment_ids=c["scope_assessment_required"])
        elif route=="EXACT_PARENT_CANDIDATE_MAPPING_REVIEW":
            row.update(work_type="EXACT_PARENT_CANDIDATE_MAPPING_REVIEW",
                       required_candidate_ids=c["parent_candidate_mapping_required"])
            for e in c["unmapped_parent_support_candidates"]:
                if e["candidate_id"] in c["parent_candidate_mapping_required"]:
                    candidate_work.append(dict(candidate_id=e["candidate_id"],cell_id=c["cell_id"],
                        criterion=c["criterion"],alternative=c["alternative"],review_id=e["review_id"],
                        note_fingerprint=e["note_fingerprint"],quote=e["note"]["quote"],url=e["note"]["url"],
                        action="CHECK_RELEVANCE_AND_EXPLICIT_CRITERION_MAPPING_OR_RECORD_NON_RELEVANCE"))
        elif route=="PREREQUISITES_UNRESOLVED":
            row.update(work_type="PREREQUISITE_RESEARCH",prerequisites=decision["blocked_by"])
        else:
            row.update(work_type="INDEPENDENT_ADJUDICATION")
        actions.append(row)
    out=dict(protocol="goal5_exact_scope_adjudication_worksheet_v1",
        decision_challenge=decision,cells=cells,scope_worklist=work,next_actions=actions,
        assessment_history=assessments,inactive_or_unmatched_assessments=unmatched,
        parent_candidate_worklist=candidate_work,parent_candidate_review_history=parent_candidate_reviews,
        inactive_or_unmatched_parent_candidate_reviews=[a for a in parent_candidate_reviews if a["candidate_id"] not in candidate_ids],
        matched_scope_authenticated=False,source_context_authenticated=False,
        independent_review_authenticated=False,selected_alternative=None,best_proven=False,
        execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Scope dispositions are explicit caller assertions for routing only. Review exclusions and all actual counterevidence independently; legacy commercial, numeric, qualification and execution gates remain unchanged. No search exhaustiveness or commercial performance established.")
    if legacy_mapping_work:out["legacy_child_mapping_worklist"]=legacy_mapping_work
    if numeric_measures is not None:
        out["numeric_measures"]=numeric_measures
        out["competing_parent_numeric_candidates"]=competing
    return dict(out,scope_adjudication_fingerprint=_fingerprint(out))


def prepare_scope_research_round(request,waves,task_id,criteria,mappings,assessments,*,
                                 directives,anchors,max_queries,max_urls_per_association,
                                 max_unique_urls,max_fresh_reads=None,max_batches=4,
                                 cell_ids=None,parent_candidate_reviews=None,numeric_measures=None):
    """Materialize only exact retrieval cells; preserve all other work.

    Recovery is a separate original-source worksheet, never a fresh query.
    Read/search budgets are explicit. Call start_scope_research_round with
    the exact preparation fingerprint to dispatch through the existing round.
    """
    return _prepare_scope_research_round(request,_validate_history(waves),task_id,criteria,mappings,assessments,
        directives=directives,anchors=anchors,max_queries=max_queries,max_urls_per_association=max_urls_per_association,
        max_unique_urls=max_unique_urls,max_fresh_reads=max_fresh_reads,max_batches=max_batches,cell_ids=cell_ids,
        parent_candidate_reviews=parent_candidate_reviews,numeric_measures=numeric_measures)


def _prepare_scope_research_round(request,validated,task_id,criteria,mappings,assessments,*,
                                  directives,anchors,max_queries,max_urls_per_association,
                                  max_unique_urls,max_fresh_reads=None,max_batches=4,
                                  cell_ids=None,parent_candidate_reviews=None,numeric_measures=None,_return_prepared=False):
    # This snapshot is validated from original caller receipts once in each
    # public invocation. Reuse only exact internal projections, never an
    # external validation token or a projection for a changed request.
    from execution_workbench import build
    from execution_workbench_decisions import _pending_recovery_from_challenge,_restore_criterion_request
    from execution_workbench_round import _prepare,_preview_prepared,_cache_plan
    request=_restore_criterion_request(request,validated,task_id,criteria)
    merged=_project_history(request,validated) if validated[0] else None
    worksheet=_prepare_scope_adjudication(request,validated,task_id,criteria,mappings,assessments,retained=merged,
                               parent_candidate_reviews=parent_candidate_reviews,numeric_measures=numeric_measures)
    by_id={a["cell_id"]:a for a in worksheet["next_actions"]}
    if cell_ids is None:
        selected=list(by_id)
    elif (not isinstance(cell_ids,list) or any(not isinstance(x,str) or x not in by_id for x in cell_ids)
          or len(set(cell_ids))!=len(cell_ids)):
        raise ValueError("exact current scope cell IDs required")
    else:selected=list(cell_ids)
    if type(max_batches) is not int or not 0<=max_batches<=36:
        raise ValueError("bounded retained review batch count required")
    if (type(max_queries) is not int or not 0<=max_queries<=36
        or type(max_urls_per_association) is not int or not 1<=max_urls_per_association<=4
        or type(max_unique_urls) is not int or not 1<=max_unique_urls<=36
        or (max_fresh_reads is not None and (type(max_fresh_reads) is not int or not 0<=max_fresh_reads<=max_unique_urls))):
        raise ValueError("explicit bounded research budgets required")
    retrieval=[by_id[c] for c in selected if by_id[c]["work_type"]=="EXACT_MATCHED_CONTEXT_RESEARCH"]
    recovery_ids=[c for c in selected if by_id[c]["work_type"]=="RETAINED_SOURCE_RECOVERY"]
    recovery=_pending_recovery_from_challenge(request,validated,merged,worksheet["decision_challenge"],
                     cell_ids=recovery_ids,max_batches=max_batches) if recovery_ids else None
    specs=list(request.get("supplemental",[]));by_key={s["key"]:s for s in specs}
    linked=[];held=[]
    for row in retrieval:
        spec=row["criterion_refinement"];key=spec["key"]
        if key in by_key and by_key[key]!=spec:
            # Priority is scheduling metadata; never overwrite an existing
            # exact refinement or any other caller-supplied declaration.
            if {k:v for k,v in by_key[key].items() if k!="priority"}!={k:v for k,v in spec.items() if k!="priority"}:
                raise ValueError("existing refinement identity conflicts with exact criterion")
        if key not in by_key:
            if len(specs)>=32:
                held.append(dict(cell_id=row["cell_id"],reason="REFINEMENT_CAPACITY_DEFERRED"));continue
            specs.append(spec);by_key[key]=spec
        linked.append(row)
    expanded={**request,"supplemental":specs}
    retained=(merged if expanded==request else _project_history(expanded,validated)) if validated[0] else None
    current=retained["next_request"] if retained else expanded
    work=retained["workbench"] if retained else build(current)
    keyed={t["key"]:t for t in work["tasks"] if t.get("key")}
    pending={t["task_id"] for t in work["next_tasks"]}
    allowed=set();links=[];rechecks=[]
    ready={t["task_id"] for t in work["review_queue"]}
    cells={c["cell_id"]:c for c in worksheet["cells"]}
    for row in linked:
        t=keyed[row["required_association"]["task_key"]];alt=row["alternative"]
        # A legacy positive is not sufficient when its exact child quote
        # was explicitly excluded by the current criterion's scope review.
        # This is a read-only recheck, not an admission or route promotion.
        wrong_scope=any(e["assessment_status"]=="MISMATCH" and
                        e["note"]["task_id"]==t["task_id"] and
                        e["note"]["classification"]=="SUPPORTS_CONTEXT"
                        for e in cells[row["cell_id"]]["scope_records"])
        refresh_inactive=(row["action"]=="REFRESH_INACTIVE_MAPPED_CONTEXT" and
                          bool(cells[row["cell_id"]]["inactive_mapped_review_ids"]))
        refresh_incomplete=(row["action"]=="MATCHED_CONTEXT_INCOMPLETE" and
                            bool(cells[row["cell_id"]]["matched_incomplete"]))
        explicit_recheck=(wrong_scope or refresh_inactive or refresh_incomplete) and t["task_id"] in ready
        if t["task_id"] not in pending and not explicit_recheck:
            held.append(dict(cell_id=row["cell_id"],reason="REFINEMENT_REVIEW_OR_PREREQUISITE_REQUIRED",
                             task_id=t["task_id"],route=t["route"]));continue
        allowed.add((t["task_id"],alt))
        if wrong_scope or explicit_recheck:
            rechecks.append(dict(task_id=t["task_id"],alternative=alt))
        links.append(dict(cell_id=row["cell_id"],task_id=t["task_id"],alternative=alt))
    for rows,fields in ((directives,("task_id","alternative","urls")),
                        (anchors,("task_id","alternative","scope_anchor","alternative_anchor","intent"))):
        if not isinstance(rows,list):raise ValueError("explicit scoped leads and anchors required")
        for row in rows:
            _fields(row,fields)
            if (row["task_id"],row["alternative"]) not in allowed:
                raise ValueError("lead or anchor outside ready exact scope retrieval")
    deferrals=[dict(task_id=t["task_id"],alternative=a)
        for t in work["next_tasks"]+work["review_queue"] for a in t["alternatives"] or [None]
        if (t["task_id"],a) not in allowed]
    options=dict(max_queries=max_queries,max_urls_per_association=max_urls_per_association,
                 max_unique_urls=max_unique_urls,anchors=anchors,defer_associations=deferrals,
                 lead_policy="BOUNDED_PRIORITY_COVERAGE",query_policy="BOUNDED_PRIORITY_TASK_COVERAGE",
                 max_fresh_reads=max_fresh_reads)
    if rechecks:options["recheck_associations"]=rechecks
    prepared=_prepare(current,validated,directives,**options) if allowed else None
    cache=_cache_plan(prepared,validated) if prepared is not None and prepared["waves"] and prepared["picked"] else None
    planned=_preview_prepared(prepared,validated,cache) if prepared is not None else None
    out=dict(protocol="goal5_exact_scope_research_round_v1",scope_worksheet=worksheet,
             selected_cell_ids=selected,request=current,criterion_links=links,
             held_retrieval_cells=held,other_associations_retained=deferrals,
             retained_source_recovery=recovery,round_preview=planned,round_options=options,
             directives=directives,execution_authorized=False,authority=NOT_AUTHORIZED)
    report=dict(out,scope_research_fingerprint=_fingerprint(out))
    if _return_prepared:
        # Search attachment changes the private unresolved list in place.
        # Keep the exact reviewed preparation separate from execution state
        # and any caller-owned references available to reader callbacks.
        from execution_workbench_round import _isolate
        return _isolate(report),prepared,cache
    return report


def _checked_scope_prepared(request,waves,task_id,criteria,mappings,assessments,expected_fingerprint,options):
    validated=_validate_history(waves)
    report,prepared,cache=_prepare_scope_research_round(request,validated,task_id,criteria,mappings,assessments,
                                                        _return_prepared=True,**options)
    if report["scope_research_fingerprint"]!=expected_fingerprint:
        raise ValueError("scope research preparation changed; review exact current work first")
    return report,prepared,validated,cache


def _attach_scope_search_result(report,prepared,search_result):
    from execution_workbench_round import _attach_result,_isolate,_assert_prepared_request
    if prepared is None or not isinstance(search_result,dict):
        raise ValueError("exact pending scope search receipt required")
    _assert_prepared_request(prepared)
    o=report["round_options"]
    # Normal round routing independently checks the exact current query
    # plan and captured receipt. No new search or authority is supplied.
    _attach_result(prepared,_isolate(search_result),o["max_urls_per_association"],o["max_unique_urls"])


def preview_scope_research_search_receipt(request,waves,task_id,criteria,mappings,assessments,*,
                                          expected_fingerprint,search_result,**options):
    """Route an already captured search under the original exact scope.
    No transport: return the exact required fresh sources before import.
    """
    p,prepared,validated,_=_checked_scope_prepared(request,waves,task_id,criteria,mappings,assessments,
                                                 expected_fingerprint,options)
    return _scope_search_receipt_report(p,prepared,validated,search_result)


def _scope_search_receipt_report(p,prepared,validated,search_result):
    from execution_workbench_round import _preview_prepared,_isolate
    _attach_scope_search_result(p,prepared,search_result)
    out=dict(protocol="goal5_scope_research_search_receipt_v1",preparation=p,
             search_result=prepared["search_result"],round_preview=_preview_prepared(prepared,validated),
             source_context_authenticated=False,execution_authorized=False,authority=NOT_AUTHORIZED)
    # The receipt was detached on attachment, but the preparation and preview
    # can still reference mutable caller request/anchor data.
    out=_isolate(out)
    return dict(out,checkpoint_fingerprint=_fingerprint(out))


def capture_scope_research_search(request,waves,task_id,criteria,mappings,assessments,*,
                                  expected_fingerprint,search_reader,
                                  search_capture_origin="CALLER_SUPPLIED_SEARCH_READER",**options):
    """Capture only the explicitly supplied, fingerprint-checked query plan.
    Return its original untrusted receipt and exact source worksheet even
    when there are zero fresh URLs. No page collection or execution occurs.
    """
    from execution_workbench_round import _search_prepared
    p,prepared,validated,_=_checked_scope_prepared(request,waves,task_id,criteria,mappings,assessments,
                                                 expected_fingerprint,options)
    if (prepared is None or not prepared["query_plan"] or not prepared["query_plan"]["queries"]
            or prepared["search_result"] is not None or search_reader is None):
        raise ValueError("exact pending scope query and explicit reader required")
    search_result=_search_prepared(prepared,reader=search_reader,capture_origin=search_capture_origin)
    return _scope_search_receipt_report(p,prepared,validated,search_result)


def start_scope_research_round(request,waves,task_id,criteria,mappings,assessments,*,
                               expected_fingerprint,search_reader=None,source_reader=None,search_result=None,
                               search_capture_origin="CALLER_SUPPLIED_SEARCH_READER",
                               source_capture_origin="CALLER_SUPPLIED_READER",**options):
    from execution_workbench_round import _finish_start
    p,prepared,validated,cache=_checked_scope_prepared(request,waves,task_id,criteria,mappings,assessments,
                                                    expected_fingerprint,options)
    if search_result is not None:
        if search_reader is not None:
            raise ValueError("import exact search receipt or supply reader, not both")
        _attach_scope_search_result(p,prepared,search_result)
        cache=None  # The attached result determines the new exact source selection.
    if p["round_preview"] is None:
        return dict(preparation=p,round=None,next_action=("REVIEW_EXACT_RETAINED_SOURCE_RECOVERY" if p["retained_source_recovery"] else "REVIEW_OR_SUPPLY_SCOPE"),execution_authorized=False)
    # The verified preview and dispatch use this same invocation-local plan;
    # original receipts were validated before preparing it.
    o=p["round_options"]
    r=_finish_start(prepared,validated,prepared["search_result"],o["max_urls_per_association"],o["max_unique_urls"],
                    search_reader,source_reader,search_capture_origin,source_capture_origin,cache=cache)
    return dict(preparation=p,round=r,execution_authorized=False)


def complete_scope_research_round(request,waves,task_id,criteria,mappings,assessments,*,
                                  expected_fingerprint,expected_round_fingerprint,round_,notes,recheck_by,
                                  separate_deadlines=False,**options):
    """Bind an original collected round to its exact scope, then review quotes.

    No transport, new source, automatic scope match or independent admission.
    Retain the original preparation/round and ordinary wave schema unchanged.
    Opt-in deadline grouping links each criterion to the exact derived waves,
    including failed reads; it does not change the original review IDs.
    """
    from execution_workbench_round import (_validate_collected_round,_collected_round_receipt,
                                           _complete,_isolate)
    _validate_collected_round(round_)
    if round_["round_fingerprint"]!=expected_round_fingerprint:
        raise ValueError("exact original collected round fingerprint required")
    p,prepared,validated,_=_checked_scope_prepared(request,waves,task_id,criteria,mappings,assessments,
                                                  expected_fingerprint,options)
    if prepared is None:
        raise ValueError("exact pending scope retrieval required")
    r=_isolate(round_)
    if r["search_result"] is not None:
        _attach_scope_search_result(p,prepared,r["search_result"])
    if (not prepared["picked"] or
            (prepared["query_plan"] and prepared["query_plan"]["queries"] and prepared["search_result"] is None) or
            _collected_round_receipt(prepared,r["collection"])!=r):
        raise ValueError("collected round does not match exact scope preparation and route")
    completed=_complete(r,_isolate(notes),recheck_by=recheck_by,validated=validated,
                        separate_deadlines=separate_deadlines)
    by_assoc={}
    for row in r["collection"]["review_items"]:
        by_assoc.setdefault((row["task_id"],row["alternative"]),[]).append(row["review_id"])
    links=[dict(link,review_ids=by_assoc.get((link["task_id"],link["alternative"]),[]))
           for link in p["criterion_links"]]
    if separate_deadlines:
        # Only newly generated waves belong to this exact scope completion.
        # A group with failed reads still has an association in its directives.
        groups={}
        for wave in completed["waves"][len(r["prior_waves"]):]:
            collection=wave["collection"]
            for d in wave["directives"]:
                assoc=(d["task_id"],d["alternative"])
                groups.setdefault(assoc,[]).append(dict(
                    collection_fingerprint=collection["collection_fingerprint"],
                    recheck_by=wave["recheck_by"],
                    review_ids=[row["review_id"] for row in collection["review_items"]
                                if (row["task_id"],row["alternative"])==assoc],
                    missing_reads=[row for row in collection["missing_reads"]
                                   if (row["task_id"],row["alternative"])==assoc]))
        links=[dict(link,deadline_group_links=_isolate(groups.get((link["task_id"],link["alternative"]),[])))
               for link in links]
    out=dict(protocol="goal5_scope_research_completion_v2" if separate_deadlines else "goal5_scope_research_completion_v1",
             scope_research_fingerprint=p["scope_research_fingerprint"],
             round_fingerprint=expected_round_fingerprint,criterion_review_links=links,
             completed=completed,scope_context_authenticated=False,
             independent_review_authenticated=False,execution_authorized=False,authority=NOT_AUTHORIZED)
    return dict(out,completion_fingerprint=_fingerprint(out))
