"""Exact scoped retry/selection handoff from the pinned research journal.

No new candidate or lead discovery, no source transport, no replacement of
original scope or history. A different assessment cutoff is explicit; original
captured pages and caller-supplied notes become native retained wave roots.
"""
from copy import deepcopy

from execution_intelligence import NOT_AUTHORIZED,_fingerprint,_time
from execution_evidence import _exact_fields
from execution_dry_run import _public_urls
from execution_workbench_retention import merge_context
import execution_workbench_source_population as sp
from execution_research_pipeline import _replay,_view

_ELIGIBLE=("EXPLICIT_PROPOSED_LEADS","EXPLICIT_BOUNDED_SELECTION_REQUIRED")


def _handoff(state):
    view=_view(state)
    originals={r["case_id"]:r for r in state["handoff"]["cases"]}
    bridge={r["case_id"]:r for r in state["bridge"]["cases"]}
    source_cases={r["case_id"]:r for r in state["bridge"]["source_cases"]}
    collections={r["case_id"]:r["collection"] for r in state["population"]["cases"]
        if r["status"]=="CONTEXT_ONLY"} if state["population"] else {}
    accepted={r["case_id"]:r["result"] for r in state["intake"]["cases"]
        if r["status"]=="PROVISIONAL_CONTEXT"} if state["intake"] else {}
    rows=[]
    for case in view["cases"]:
        cid=case["case_id"];original=originals[cid];collection=collections.get(cid)
        prior_status=("EXACT_ACCEPTED_WAVE" if cid in accepted else
            "EXPLICIT_EMPTY_NOTE_DEADLINE_REQUIRED" if collection else
            "ORIGINAL_CAPTURE_PENDING" if bridge[cid]["status"]=="CONTEXT_ONLY" else "NO_PREVIOUS_COLLECTION")
        selected={(d["task_id"],u) for d in source_cases[cid]["directives"] for u in d["urls"]} if bridge[cid]["status"]=="CONTEXT_ONLY" else set()
        missing={(m["task_id"],m["url"]) for m in collection["missing_reads"]} if collection else set()
        links=[]
        for link in original["result"]["question_links"] if original["result"] else []:
            task=link["task_id"]; urls=link["candidate_source_urls"]
            eligible=link["lead_status"] in _ELIGIBLE
            unselected=[u for u in urls if (task,u) not in selected]
            links.append(dict(deepcopy(link),missing_retry_urls=[u for u in urls if (task,u) in missing],
                captured_urls=[u for u in urls if (task,u) in selected and (task,u) not in missing] if collection else [],
                awaiting_original_capture_urls=[u for u in urls if (task,u) in selected] if not collection else [],
                unselected_urls=unselected if eligible and prior_status!="ORIGINAL_CAPTURE_PENDING" else [],
                held_unselected_urls=unselected if not eligible or prior_status=="ORIGINAL_CAPTURE_PENDING" else []))
        rows.append(dict(case_id=cid,status=case["status"],error=case["error"],
            handoff_fingerprint=case["handoff_fingerprint"],pending_question_ids=deepcopy(case["pending_question_ids"]),
            selected_question_ids=deepcopy(case["selected_question_ids"]),links=links,prior_wave_status=prior_status,
            original_collection_fingerprint=collection["collection_fingerprint"] if collection else None,
            original_captured_at=collection["captured_at"] if collection else None,
            accepted_recheck_by=accepted[cid]["recheck_by"] if cid in accepted else None))
    out=dict(protocol="goal5_pinned_pipeline_recovery_handoff_v1",journal_fingerprint=view["journal_fingerprint"],
        original_as_of=state["journal"]["as_of"],cases=rows,case_count=len(rows),
        missing_retry_association_count=sum(len(l["missing_retry_urls"]) for r in rows for l in r["links"]),
        unselected_association_count=sum(len(l["unselected_urls"]) for r in rows for l in r["links"]),
        source_reads=0,selection=None,source_context_authenticated=False,qualification_authenticated=False,
        independent_review_authenticated=False,execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Only original exact linked leads remain selectable. Prior captured bodies are not reread automatically; held, unavailable, deferred and original questions remain pending. Any retry requires explicit scope selection and new assessment cutoff.")
    return dict(out,recovery_fingerprint=_fingerprint(out))


def prepare_pipeline_recovery_handoff(ledger_bytes,cases,journal,*,expected_ledger_sha256,expected_journal_fingerprint):
    return _handoff(_replay(ledger_bytes,cases,journal,expected_ledger_sha256,expected_journal_fingerprint))


def _recovery_population(state,handoff,choices,expected_recovery_fingerprint,recovery_as_of):
    rebuilt=_handoff(state)
    if handoff!=rebuilt or rebuilt["recovery_fingerprint"]!=expected_recovery_fingerprint:
        raise ValueError("changed or out-of-scope original recovery handoff")
    if _time(recovery_as_of)<=_time(rebuilt["original_as_of"]):
        raise ValueError("recovery requires explicit later assessment cutoff")
    if not isinstance(choices,list) or not 1<=len(choices)<=sp.MAX_CASES:
        raise ValueError("bounded explicit recovery selections required")
    by_case={r["case_id"]:r for r in rebuilt["cases"]}
    originals={r["case_id"]:r for r in state["handoff"]["cases"]}
    old_cases={r["case_id"]:r for r in state["bridge"]["source_cases"]}
    old_collections={r["case_id"]:r["collection"] for r in state["population"]["cases"]
        if r["status"]=="CONTEXT_ONLY"} if state["population"] else {}
    accepted={r["case_id"]:r["result"] for r in state["intake"]["cases"]
        if r["status"]=="PROVISIONAL_CONTEXT"} if state["intake"] else {}
    supplied={r["case_id"]:r for r in state.get("_submissions",[])}
    by_choice={}
    for choice in choices:
        if not isinstance(choice,dict) or not isinstance(choice.get("case_id"),str):
            raise ValueError("each recovery selection needs its original case ID")
        cid=choice["case_id"]
        if cid not in by_case or cid in by_choice or originals[cid]["status"]!="CONTEXT_ONLY":
            raise ValueError("unknown, duplicate or invalid original recovery case")
        by_choice[cid]=choice
    rows=[];source_cases=[]
    for row in rebuilt["cases"]:
        cid=row["case_id"]
        result=dict(case_id=cid,original_status=row["status"],original_error=row["error"],
            pending_question_ids=deepcopy(row["pending_question_ids"]),status="RECOVERY_NOT_SELECTED",error=None,
            prior_waves=[],prior_intake_fingerprint=None,selected_associations=[])
        if cid in by_choice:
            try:
                choice=by_choice[cid];_exact_fields(choice,("case_id","directives","prior_recheck_by"))
                if row["prior_wave_status"]=="ORIGINAL_CAPTURE_PENDING":
                    raise ValueError("original selected capture must be resolved before a new wave")
                ds=choice["directives"];deadline=choice["prior_recheck_by"]
                if not isinstance(ds,list) or not 1<=len(ds)<=36:
                    raise ValueError("bounded explicit recovery directives required")
                eligible={l["task_id"]:l for l in row["links"]};picked=set();associations=[]
                for d in ds:
                    _exact_fields(d,("task_id","alternative","urls"))
                    task=d["task_id"]
                    if not isinstance(task,str) or task in picked or task not in eligible or d["alternative"] is not None:
                        raise ValueError("selection must bind an exact original recovery task")
                    urls=d["urls"]
                    if not isinstance(urls,list) or any(not isinstance(u,str) for u in urls):
                        raise ValueError("explicit exact recovery URLs required")
                    urls=_public_urls(urls)
                    link=eligible[task]
                    allowed=set(link["missing_retry_urls"]+link["unselected_urls"])
                    if len(set(urls))!=len(urls) or not set(urls)<=allowed:
                        raise ValueError("recovery URL outside original missing or unselected linked leads")
                    picked.add(task)
                    associations.extend(dict(question_id=link["question_id"],task_id=task,alternative=None,url=u,
                        reason="MISSING_SOURCE_RETRY" if u in link["missing_retry_urls"] else "UNSELECTED_ORIGINAL_LEAD") for u in urls)
                request=deepcopy(originals[cid]["result"]["workbench_request"])
                request["as_of"]=recovery_as_of
                waves=[]
                collection=old_collections.get(cid)
                if collection:
                    if cid in accepted:
                        if deadline is not None:raise ValueError("accepted original deadline cannot be replaced")
                        notes=supplied[cid]["notes"];deadline=accepted[cid]["recheck_by"]
                    else:
                        if deadline is None:raise ValueError("explicit original empty-note review cutoff required")
                        notes=[]
                    old=old_cases[cid]
                    waves=[dict(request=deepcopy(old["request"]),directives=deepcopy(old["directives"]),
                        collection=deepcopy(collection),notes=deepcopy(notes),
                        expected_fingerprint=collection["collection_fingerprint"],recheck_by=deadline)]
                    # Native exact archived wave validation and current-time scope projection.
                    request=merge_context(request,waves)["next_request"]
                elif deadline is not None:
                    raise ValueError("no prior wave to assign a review cutoff")
                # Native prepare remains the current task/prerequisite/alternative gate.
                sp.prepare(request,ds)
                source_cases.append(dict(case_id=cid,request=deepcopy(request),directives=deepcopy(ds)))
                result.update(status="RECOVERY_PLANNED",prior_waves=deepcopy(waves),
                    prior_intake_fingerprint=state["intake"]["intake_fingerprint"] if cid in accepted else None,
                    selected_associations=associations)
            except (KeyError,TypeError):
                result.update(status="RECOVERY_ERROR",error="malformed explicit recovery input")
            except ValueError as exc:
                result.update(status="RECOVERY_ERROR",error=str(exc))
        rows.append(result)
    source_plan=sp.prepare_source_population(source_cases) if source_cases else None
    out=dict(protocol="goal5_pinned_pipeline_recovery_population_v1",journal_fingerprint=rebuilt["journal_fingerprint"],
        handoff_fingerprint=expected_recovery_fingerprint,recovery_as_of=recovery_as_of,
        choices=deepcopy(choices),case_count=len(rows),context_count=sum(r["status"]=="RECOVERY_PLANNED" for r in rows),
        intake_error_count=sum(r["status"]=="RECOVERY_ERROR" for r in rows),cases=rows,source_cases=source_cases,
        source_plan=source_plan,source_reads=0,selection=None,source_context_authenticated=False,
        independent_review_authenticated=False,qualification_authenticated=False,execution_authorized=False,authority=NOT_AUTHORIZED)
    return dict(out,recovery_plan_fingerprint=_fingerprint(out))


def prepare_pipeline_recovery_population(ledger_bytes,cases,journal,handoff,choices,*,expected_ledger_sha256,
                                         expected_journal_fingerprint,expected_recovery_fingerprint,recovery_as_of):
    return _recovery_population(_replay(ledger_bytes,cases,journal,expected_ledger_sha256,expected_journal_fingerprint),
                                handoff,choices,expected_recovery_fingerprint,recovery_as_of)


def _rebuild_recovery_plan(state,plan,expected_recovery_plan_fingerprint):
    """Reconstruct exact plan from original journal and explicit choices."""
    if not isinstance(plan,dict):
        raise ValueError("exact original recovery plan required")
    try:
        h=_handoff(state)
        rebuilt=_recovery_population(state,h,plan["choices"],h["recovery_fingerprint"],plan["recovery_as_of"])
    except KeyError as exc:raise ValueError("incomplete exact recovery plan") from exc
    if rebuilt!=plan or rebuilt["recovery_plan_fingerprint"]!=expected_recovery_plan_fingerprint:
        raise ValueError("changed or out-of-scope exact recovery plan")
    return rebuilt


def _import_recovery_snapshots(state,plan,snapshots,captured_at):
    if not plan["context_count"] or plan["source_plan"] is None:
        raise ValueError("no exact selected recovery source population")
    # The original assessment was already a pinned historical checkpoint.
    # Never relabel prior bytes as a new successful capture. The caller's
    # timestamp is still unverified; no freshness/authentication implied.
    if not _time(state["journal"]["as_of"])<_time(captured_at)<=_time(plan["recovery_as_of"]):
        raise ValueError("recovery capture must postdate original assessment and not exceed new cutoff")
    source_plan=plan["source_plan"]
    pop=sp.import_source_population_snapshots(plan["source_cases"],source_plan,snapshots,
        expected_plan_fingerprint=source_plan["plan_fingerprint"],captured_at=captured_at)
    ws=sp._worksheet_from_verified_population(source_plan,pop)
    ws_by={row["case_id"]:row for row in ws["cases"]}
    rows=[]
    for item in plan["cases"]:
        cid=item["case_id"]
        row=dict(case_id=cid,original_status=item["original_status"],original_error=item["original_error"],
            pending_question_ids=deepcopy(item["pending_question_ids"]),status=item["status"],error=item["error"],
            prior_wave_fingerprints=[_fingerprint(w) for w in item["prior_waves"]],pending_source_obligations=None)
        if row["status"]=="RECOVERY_PLANNED":
            pending=ws_by[cid]
            row.update(status="AWAITING_RECOVERY_REVIEW" if pending["status"]=="CONTEXT_ONLY" else pending["status"],
                error=pending["error"],pending_source_obligations=deepcopy(pending))
        rows.append(row)
    out=dict(protocol="goal5_pinned_pipeline_recovery_snapshots_v1",journal_fingerprint=state["journal"]["journal_fingerprint"],
        recovery_plan_fingerprint=plan["recovery_plan_fingerprint"],recovery_as_of=plan["recovery_as_of"],
        captured_at=captured_at,population=pop,worksheet=ws,cases=rows,case_count=len(rows),
        context_count=pop["context_count"],intake_error_count=plan["intake_error_count"]+pop["intake_error_count"],
        missing_group_count=pop["missing_group_count"],source_reads=0,selection=None,
        source_context_authenticated=False,source_freshness_authenticated=False,qualification_authenticated=False,
        independent_review_authenticated=False,execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Explicit later snapshot bodies or unavailable dispositions only; original journal and prior waves are unchanged. Each later source association remains subject to its own exact review.")
    return dict(out,recovery_capture_fingerprint=_fingerprint(out))


def import_pipeline_recovery_snapshots(ledger_bytes,cases,journal,plan,snapshots,*,expected_ledger_sha256,
                                       expected_journal_fingerprint,expected_recovery_plan_fingerprint,captured_at):
    state=_replay(ledger_bytes,cases,journal,expected_ledger_sha256,expected_journal_fingerprint)
    rebuilt=_rebuild_recovery_plan(state,plan,expected_recovery_plan_fingerprint)
    return _import_recovery_snapshots(state,rebuilt,snapshots,captured_at)


def _rebuild_recovery_capture(state,plan,capture,expected_recovery_capture_fingerprint):
    if not isinstance(capture,dict):raise ValueError("exact original recovery capture required")
    try:
        rebuilt=_import_recovery_snapshots(state,plan,capture["population"]["snapshot_results"],capture["captured_at"])
    except KeyError as exc:raise ValueError("incomplete original recovery capture") from exc
    if rebuilt!=capture or rebuilt["recovery_capture_fingerprint"]!=expected_recovery_capture_fingerprint:
        raise ValueError("changed or out-of-scope exact recovery capture")
    return rebuilt


def _apply_recovery_reviews(state,plan,capture,submissions):
    """Complete explicitly reviewed later waves through native retained merge."""
    pop,ws=capture["population"],capture["worksheet"]
    intake=sp._apply_review_from_verified_population(plan["source_cases"],pop,ws,submissions)
    by_plan={r["case_id"]:r for r in plan["cases"]}
    by_case={r["case_id"]:r for r in plan["source_cases"]}
    by_collection={r["case_id"]:r["collection"] for r in pop["cases"] if r["status"]=="CONTEXT_ONLY"}
    by_intake={r["case_id"]:r for r in intake["cases"]}
    by_sub={r["case_id"]:r for r in submissions}
    rows=[]
    for prior in capture["cases"]:
        cid=prior["case_id"];original=by_plan[cid]
        row=dict(case_id=cid,original_status=prior["original_status"],original_error=prior["original_error"],
            pending_question_ids=deepcopy(prior["pending_question_ids"]),status=prior["status"],error=prior["error"],
            waves=deepcopy(original["prior_waves"]),merged=None,source_intake=None)
        if cid in by_intake:
            current=by_intake[cid]
            row.update(status=current["status"],error=current["error"],source_intake=deepcopy(current))
            if current["status"]=="PROVISIONAL_CONTEXT":
                sc,collection,sub=by_case[cid],by_collection[cid],by_sub[cid]
                wave=dict(request=deepcopy(sc["request"]),directives=deepcopy(sc["directives"]),
                    collection=deepcopy(collection),notes=deepcopy(sub["notes"]),
                    expected_fingerprint=collection["collection_fingerprint"],recheck_by=sub["recheck_by"])
                waves=[*row["waves"],wave]
                try:
                    # Identical to native round completion: validated original
                    # roots + new exact source wave, current active request.
                    merged=merge_context(sc["request"],waves)
                except ValueError as exc:
                    row.update(status="RECOVERY_MERGE_ERROR",error=str(exc))
                else:
                    row.update(status="PROVISIONAL_RECOVERY_CONTEXT",waves=deepcopy(waves),merged=deepcopy(merged))
        rows.append(row)
    out=dict(protocol="goal5_pinned_pipeline_recovery_review_v1",journal_fingerprint=state["journal"]["journal_fingerprint"],
        recovery_plan_fingerprint=plan["recovery_plan_fingerprint"],recovery_capture_fingerprint=capture["recovery_capture_fingerprint"],
        recovery_as_of=plan["recovery_as_of"],submissions=deepcopy(submissions),intake=intake,cases=rows,
        case_count=len(rows),context_count=capture["context_count"],
        provisional_case_count=sum(r["status"]=="PROVISIONAL_RECOVERY_CONTEXT" for r in rows),
        awaiting_review_count=intake["awaiting_case_count"],
        intake_error_count=capture["intake_error_count"]+intake["review_error_count"]+sum(r["status"]=="RECOVERY_MERGE_ERROR" for r in rows),
        missing_group_count=capture["missing_group_count"],source_reads=0,selection=None,
        source_context_authenticated=False,source_freshness_authenticated=False,qualification_authenticated=False,
        independent_review_authenticated=False,best_proven=False,execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Caller-reviewed provisional context only. Original journal, exact old waves, failed attempts, source capture and new submissions remain necessary lineage. Missing/contrary/uncertain information does not establish qualification.")
    return dict(out,recovery_review_fingerprint=_fingerprint(out))


def apply_pipeline_recovery_reviews(ledger_bytes,cases,journal,plan,capture,submissions,*,expected_ledger_sha256,
                                    expected_journal_fingerprint,expected_recovery_plan_fingerprint,
                                    expected_recovery_capture_fingerprint):
    state=_replay(ledger_bytes,cases,journal,expected_ledger_sha256,expected_journal_fingerprint)
    rebuilt=_rebuild_recovery_plan(state,plan,expected_recovery_plan_fingerprint)
    verified=_rebuild_recovery_capture(state,rebuilt,capture,expected_recovery_capture_fingerprint)
    return _apply_recovery_reviews(state,rebuilt,verified,submissions)


def _compact_checkpoint(state,plan,capture,review):
    out=dict(protocol="goal5_pinned_pipeline_recovery_checkpoint_v1",
        journal_fingerprint=state["journal"]["journal_fingerprint"],
        recovery_as_of=plan["recovery_as_of"],choices=deepcopy(plan["choices"]),
        captured_at=capture["captured_at"],snapshots=deepcopy(capture["population"]["snapshot_results"]),
        submissions=deepcopy(review["submissions"]),
        recovery_plan_fingerprint=plan["recovery_plan_fingerprint"],
        recovery_capture_fingerprint=capture["recovery_capture_fingerprint"],
        recovery_review_fingerprint=review["recovery_review_fingerprint"],
        case_count=review["case_count"],context_count=review["context_count"],
        missing_group_count=review["missing_group_count"],intake_error_count=review["intake_error_count"],
        provisional_case_count=review["provisional_case_count"],awaiting_review_count=review["awaiting_review_count"],
        source_reads=0,execution_authorized=False,authority=NOT_AUTHORIZED)
    return dict(out,recovery_checkpoint_fingerprint=_fingerprint(out))


def _prepare_checkpoint(state,plan,capture,review,plan_pin,capture_pin,review_pin):
    rebuilt=_rebuild_recovery_plan(state,plan,plan_pin)
    verified=_rebuild_recovery_capture(state,rebuilt,capture,capture_pin)
    if not isinstance(review,dict) or "submissions" not in review:
        raise ValueError("exact recovery review required")
    reconstructed=_apply_recovery_reviews(state,rebuilt,verified,review["submissions"])
    if reconstructed!=review or reconstructed["recovery_review_fingerprint"]!=review_pin:
        raise ValueError("changed or out-of-scope exact recovery review")
    return _compact_checkpoint(state,rebuilt,verified,reconstructed)


def prepare_pipeline_recovery_checkpoint(ledger_bytes,cases,journal,plan,capture,review,*,expected_ledger_sha256,
        expected_journal_fingerprint,expected_recovery_plan_fingerprint,expected_recovery_capture_fingerprint,
        expected_recovery_review_fingerprint):
    """Persist raw recovery inputs once; all derived stages must replay exactly."""
    state=_replay(ledger_bytes,cases,journal,expected_ledger_sha256,expected_journal_fingerprint)
    return _prepare_checkpoint(state,plan,capture,review,expected_recovery_plan_fingerprint,
        expected_recovery_capture_fingerprint,expected_recovery_review_fingerprint)


def _replay_checkpoint(state,checkpoint,pin):
    if not isinstance(checkpoint,dict) or checkpoint.get("recovery_checkpoint_fingerprint")!=pin:
        raise ValueError("exact pinned recovery checkpoint required")
    try:
        raw={k:v for k,v in checkpoint.items() if k!="recovery_checkpoint_fingerprint"}
        if _fingerprint(raw)!=pin or checkpoint["journal_fingerprint"]!=state["journal"]["journal_fingerprint"]:
            raise ValueError("changed recovery checkpoint or journal")
        h=_handoff(state)
        plan=_recovery_population(state,h,checkpoint["choices"],h["recovery_fingerprint"],checkpoint["recovery_as_of"])
        capture=_import_recovery_snapshots(state,plan,checkpoint["snapshots"],checkpoint["captured_at"])
        review=_apply_recovery_reviews(state,plan,capture,checkpoint["submissions"])
    except (KeyError,TypeError) as exc:
        raise ValueError("invalid exact recovery checkpoint inputs") from exc
    rebuilt=_compact_checkpoint(state,plan,capture,review)
    if rebuilt!=checkpoint or rebuilt["recovery_checkpoint_fingerprint"]!=pin:
        raise ValueError("recovery checkpoint replay mismatch")
    return dict(protocol="goal5_pinned_pipeline_recovery_replay_v1",checkpoint=rebuilt,journal_fingerprint=rebuilt["journal_fingerprint"],
        plan=plan,capture=capture,review=review,case_count=review["case_count"],
        context_count=review["context_count"],missing_group_count=review["missing_group_count"],
        intake_error_count=review["intake_error_count"],provisional_case_count=review["provisional_case_count"],
        awaiting_review_count=review["awaiting_review_count"],source_reads=0,execution_authorized=False,
        authority=NOT_AUTHORIZED)


def replay_pipeline_recovery_checkpoint(ledger_bytes,cases,journal,checkpoint,*,expected_ledger_sha256,
        expected_journal_fingerprint,expected_recovery_checkpoint_fingerprint):
    """Rebuild original stages including failures without any source transport."""
    state=_replay(ledger_bytes,cases,journal,expected_ledger_sha256,expected_journal_fingerprint)
    return _replay_checkpoint(state,checkpoint,expected_recovery_checkpoint_fingerprint)


_NEXT_REQUIRED=("max_queries","max_urls_per_association","max_unique_urls","anchors")
_NEXT_OPTIONAL=("defer_associations","lead_policy","max_fresh_reads","query_policy","recheck_associations","search_result")


def _prepare_recovery_next(state,checkpoint,pin,choices):
    """Project explicitly selected native next rounds from verified recovery roots."""
    return _native_next_from_replay(state,_replay_checkpoint(state,checkpoint,pin),choices)


def _next_assessment(request,choice):
    """Use a later explicitly selected cutoff, never restamp archive evidence."""
    if "assessment_as_of" not in choice:
        return request
    selected=choice["assessment_as_of"]
    if _time(selected)<=_time(request["as_of"]):
        raise ValueError("explicit assessment cutoff must be later than current case cutoff")
    return dict(request,as_of=selected)


def _native_next_from_replay(state,replay,choices,*,chain=None,overlays=None,retained_chain=None):
    from execution_workbench_round import preview,_check_imported_search_time
    review,plan,capture=replay["review"],replay["plan"],replay["capture"]
    pin=replay["checkpoint"]["recovery_checkpoint_fingerprint"]
    original={x["case_id"]:x for x in _handoff(state)["cases"]}
    source_cases={x["case_id"]:x for x in plan["source_cases"]}
    capture_rows={x["case_id"]:x for x in capture["cases"]}
    if not isinstance(choices,list) or not 1<=len(choices)<=sp.MAX_CASES:
        raise ValueError("bounded explicit recovery next-round choices required")
    requested={}
    for choice in choices:
        fields=("case_id","directives","round_options")
        _exact_fields(choice,(*fields,"assessment_as_of") if isinstance(choice,dict) and "assessment_as_of" in choice else fields)
        cid=choice["case_id"]
        if not isinstance(cid,str) or cid not in original or cid in requested:
            raise ValueError("unknown or duplicate recovery next-round case")
        requested[cid]=choice
    rows=[]
    for result in review["cases"]:
        cid=result["case_id"];sub=result["source_intake"]
        overlay=(overlays or {}).get(cid)
        waves=overlay["waves"] if overlay else result["waves"]
        request=overlay["next_request"] if overlay else source_cases.get(cid,{}).get("request")
        merged=merge_context(request,waves) if overlay else result["merged"]
        row=dict(case_id=cid,original_status=result["original_status"],original_error=result["original_error"],
            recovery_status=result["status"],recovery_error=result["error"],
            pending_question_ids=deepcopy(result["pending_question_ids"]),
            original_links=deepcopy(original[cid]["links"]),original_prior_wave_status=original[cid]["prior_wave_status"],
            history_fingerprint=_fingerprint(waves),
            recovery_pending=deepcopy(sub["pending"] if sub is not None else capture_rows[cid]["pending_source_obligations"]),
            retained_unresolved=deepcopy(merged["unresolved"] if merged else []),
            status="RECOVERY_NEXT_NOT_REQUESTED",error=None,preview=None)
        if retained_chain is not None:
            row["recovery_pending_is_historical"]=bool(overlay)
        if cid in requested:
            if result["status"]!="PROVISIONAL_RECOVERY_CONTEXT":
                # Do not plan around omitted/invalid intake or an unselected
                # case by rebuilding a history-free request. The exact
                # original journal and recovery checkpoint remain necessary.
                row.update(status="RECOVERY_NEXT_HELD",error="exact recovery context not yet available")
            else:
                choice=requested[cid];options=choice["round_options"]
                try:
                    if (not isinstance(options,dict) or not set(_NEXT_REQUIRED)<=options.keys()
                            or not options.keys()<=set(_NEXT_REQUIRED+_NEXT_OPTIONAL)):
                        raise ValueError("explicit bounded native round options required")
                    active_request=_next_assessment(request,choice)
                    _check_imported_search_time(active_request,options.get("search_result"))
                    active_merged=merge_context(active_request,waves) if "assessment_as_of" in choice else merged
                    planned=preview(active_request,waves,choice["directives"],**options)
                    if planned["active_request"]!=active_merged["next_request"]:
                        raise ValueError("native next preview changed recovered active request")
                    row.update(status="RECOVERY_NEXT_PREVIEW",preview=planned)
                    if "assessment_as_of" in choice:
                        row.update(previous_assessment_as_of=request["as_of"],assessment_as_of=active_request["as_of"],
                            retained_unresolved=deepcopy(active_merged["unresolved"]),
                            assessment_history=[{k:entry[k] for k in ("wave_fingerprint","status","recheck_by")}
                                for entry in active_merged["history"]])
                except (KeyError,TypeError):
                    row.update(status="RECOVERY_NEXT_ERROR",error="malformed explicit native round choice")
                except ValueError as exc:
                    row.update(status="RECOVERY_NEXT_ERROR",error=str(exc))
        rows.append(row)
    count=lambda status:sum(x["status"]==status for x in rows)
    previews=[x["preview"] for x in rows if x["preview"] is not None]
    out=dict(protocol="goal5_pinned_pipeline_recovery_next_v1",
        journal_fingerprint=state["journal"]["journal_fingerprint"],
        recovery_checkpoint_fingerprint=pin,recovery_review_fingerprint=review["recovery_review_fingerprint"],
        recovery_as_of=review["recovery_as_of"],choices=deepcopy(choices),cases=rows,case_count=len(rows),
        context_count=len(previews),recovered_context_count=review["provisional_case_count"],
        held_case_count=count("RECOVERY_NEXT_HELD"),next_error_count=count("RECOVERY_NEXT_ERROR"),
        intake_error_count=review["intake_error_count"]+count("RECOVERY_NEXT_ERROR"),
        missing_group_count=review["missing_group_count"],provisional_case_count=review["provisional_case_count"],
        awaiting_review_count=review["awaiting_review_count"],
        retained_batch_count=sum(len(x.get("retained_review_plan",{}).get("batches",[])) for x in previews),
        fresh_recheck_count=sum(len(x.get("retained_review_plan",{}).get("fresh_rechecks",[])) for x in previews),
        source_reads=0,selection=None,source_context_authenticated=False,qualification_authenticated=False,
        independent_review_authenticated=False,best_proven=False,execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Only explicit ready case round previews, from the pinned original journal and compact recovery checkpoint. Retained review, fresh candidates, and all held or unresolved original obligations are provisional research tasks, not permission or selection.")
    if chain is not None:
        out.update(review_delta_chain_fingerprint=chain["review_delta_chain_fingerprint"],
            root_checkpoint_fingerprint=chain["root_checkpoint_fingerprint"],review_delta_event_count=chain["event_count"])
    if retained_chain is not None:
        from execution_research_pipeline import MAX_RESUMES
        capacity=MAX_RESUMES-retained_chain["event_count"]
        out.update(retained_chain_fingerprint=retained_chain["retained_chain_fingerprint"],
            retained_event_count=retained_chain["event_count"],retained_chain_remaining_capacity=capacity,
            retained_append_allowed=bool(capacity),root_checkpoint_fingerprint=retained_chain["root_checkpoint_fingerprint"])
    return dict(out,recovery_next_fingerprint=_fingerprint(out))


def prepare_pipeline_recovery_next(ledger_bytes,cases,journal,checkpoint,choices,*,expected_ledger_sha256,
        expected_journal_fingerprint,expected_recovery_checkpoint_fingerprint):
    """Prepare exact native next-research tasks; no source or search readers."""
    state=_replay(ledger_bytes,cases,journal,expected_ledger_sha256,expected_journal_fingerprint)
    return _prepare_recovery_next(state,checkpoint,expected_recovery_checkpoint_fingerprint,choices)


_DELTA_PROTOCOL="goal5_pinned_recovery_review_delta_chain_v1"
_DELTA_EVENT_FIELDS=("parent_event_fingerprint","prior_checkpoint_fingerprint","prior_review_fingerprint",
                    "submissions","current_checkpoint_fingerprint","current_review_fingerprint","event_fingerprint")


def _apply_review_delta(state,prior,events,submissions,expected_review):
    from execution_research_pipeline import _combine_pending_review_submissions,_assert_accepted_review_prefix
    old=prior["review"]
    if expected_review!=old["recovery_review_fingerprint"]:
        raise ValueError("exact prior recovery review required")
    cumulative,touched=_combine_pending_review_submissions(old["intake"],old["submissions"],submissions)
    current=_apply_recovery_reviews(state,prior["plan"],prior["capture"],cumulative)
    by_old={r["case_id"]:r for r in old["intake"]["cases"]}
    for row in current["intake"]["cases"]:
        previous=by_old[row["case_id"]]
        if row["case_id"] not in touched and row!=previous:
            raise ValueError("unrelated recovery intake changed")
        _assert_accepted_review_prefix(previous,row)
    by_old_result={r["case_id"]:r for r in old["cases"]}
    for row in current["cases"]:
        previous=by_old_result[row["case_id"]]
        if row["case_id"] not in touched and row!=previous:
            raise ValueError("unrelated recovery context changed")
        if previous["status"]=="PROVISIONAL_RECOVERY_CONTEXT":
            if (row["status"]!="PROVISIONAL_RECOVERY_CONTEXT"
                    or row["waves"][:-1]!=previous["waves"][:-1]
                    or row["waves"][-1]["notes"][:len(previous["waves"][-1]["notes"])]!=previous["waves"][-1]["notes"]):
                raise ValueError("pending extension would erase native recovered context")
    compact=_compact_checkpoint(state,prior["plan"],prior["capture"],current)
    event=dict(parent_event_fingerprint=events[-1]["event_fingerprint"] if events else None,
        prior_checkpoint_fingerprint=prior["checkpoint"]["recovery_checkpoint_fingerprint"],
        prior_review_fingerprint=expected_review,submissions=deepcopy(submissions),
        current_checkpoint_fingerprint=compact["recovery_checkpoint_fingerprint"],
        current_review_fingerprint=current["recovery_review_fingerprint"])
    event["event_fingerprint"]=_fingerprint(event)
    return dict(checkpoint=compact,plan=prior["plan"],capture=prior["capture"],review=current),event


def _delta_chain(state,root,events,current):
    review=current["review"]
    out=dict(protocol=_DELTA_PROTOCOL,journal_fingerprint=state["journal"]["journal_fingerprint"],
        root_checkpoint=deepcopy(root),root_checkpoint_fingerprint=root["recovery_checkpoint_fingerprint"],
        events=deepcopy(events),event_count=len(events),
        current_checkpoint_fingerprint=current["checkpoint"]["recovery_checkpoint_fingerprint"],
        current_review_fingerprint=review["recovery_review_fingerprint"],
        case_count=review["case_count"],context_count=review["context_count"],
        intake_error_count=review["intake_error_count"],missing_group_count=review["missing_group_count"],
        provisional_case_count=review["provisional_case_count"],awaiting_review_count=review["awaiting_review_count"],
        source_reads=0,execution_authorized=False,authority=NOT_AUTHORIZED)
    return dict(out,review_delta_chain_fingerprint=_fingerprint(out))


def _restore_review_delta_chain(state,chain,pin):
    from execution_research_pipeline import MAX_RESUMES
    if (not isinstance(chain,dict) or chain.get("protocol")!=_DELTA_PROTOCOL
            or chain.get("review_delta_chain_fingerprint")!=pin
            or _fingerprint({k:v for k,v in chain.items() if k!="review_delta_chain_fingerprint"})!=pin
            or chain.get("journal_fingerprint")!=state["journal"]["journal_fingerprint"]):
        raise ValueError("exact pinned recovery review delta chain required")
    root=chain.get("root_checkpoint");events=chain.get("events")
    if not isinstance(events,list) or not 1<=len(events)<=MAX_RESUMES:
        raise ValueError("bounded nonempty recovery review delta sequence required")
    current=_replay_checkpoint(state,root,chain.get("root_checkpoint_fingerprint"))
    rebuilt=[]
    for event in events:
        _exact_fields(event,_DELTA_EVENT_FIELDS)
        current,new=_apply_review_delta(state,current,rebuilt,event["submissions"],event["prior_review_fingerprint"])
        if new!=event:
            raise ValueError("recovery review delta event replay mismatch")
        rebuilt.append(new)
    exact=_delta_chain(state,root,rebuilt,current)
    if exact!=chain or exact["review_delta_chain_fingerprint"]!=pin:
        raise ValueError("recovery review delta chain replay mismatch")
    return exact,current


def _append_review_delta(state,prior,pin,submissions,expected_review):
    from execution_research_pipeline import MAX_RESUMES
    if not isinstance(prior,dict):
        raise ValueError("explicit prior recovery checkpoint or delta chain required")
    if prior.get("protocol")==_DELTA_PROTOCOL:
        exact,current=_restore_review_delta_chain(state,prior,pin)
        root=exact["root_checkpoint"];events=exact["events"]
    else:
        current=_replay_checkpoint(state,prior,pin)
        root=current["checkpoint"];events=[]
    if len(events)>=MAX_RESUMES:
        raise ValueError("bounded recovery review delta capacity exhausted")
    latest,event=_apply_review_delta(state,current,events,submissions,expected_review)
    return _delta_chain(state,root,[*events,event],latest)


def append_pipeline_recovery_review_delta(ledger_bytes,cases,journal,prior,submissions,*,expected_ledger_sha256,
        expected_journal_fingerprint,expected_prior_fingerprint,expected_current_review_fingerprint):
    """Extend only pending note slots, retaining each accepted/rejected input."""
    state=_replay(ledger_bytes,cases,journal,expected_ledger_sha256,expected_journal_fingerprint)
    return _append_review_delta(state,prior,expected_prior_fingerprint,submissions,expected_current_review_fingerprint)


def _replay_review_deltas(state,chain,pin):
    exact,current=_restore_review_delta_chain(state,chain,pin)
    return dict(protocol="goal5_pinned_recovery_review_delta_replay_v1",chain=exact,
        current_checkpoint=current["checkpoint"],plan=current["plan"],capture=current["capture"],review=current["review"],
        journal_fingerprint=exact["journal_fingerprint"],case_count=exact["case_count"],context_count=exact["context_count"],
        intake_error_count=exact["intake_error_count"],missing_group_count=exact["missing_group_count"],
        provisional_case_count=exact["provisional_case_count"],awaiting_review_count=exact["awaiting_review_count"],
        source_reads=0,execution_authorized=False,authority=NOT_AUTHORIZED)


def replay_pipeline_recovery_review_deltas(ledger_bytes,cases,journal,chain,*,expected_ledger_sha256,
        expected_journal_fingerprint,expected_chain_fingerprint):
    """Verify immutable prior events and reconstruct current native context."""
    state=_replay(ledger_bytes,cases,journal,expected_ledger_sha256,expected_journal_fingerprint)
    return _replay_review_deltas(state,chain,expected_chain_fingerprint)


def _prepare_delta_next(state,chain,pin,choices):
    exact,current=_restore_review_delta_chain(state,chain,pin)
    return _native_next_from_replay(state,current,choices,chain=exact)


def prepare_pipeline_recovery_delta_next(ledger_bytes,cases,journal,chain,choices,*,expected_ledger_sha256,
        expected_journal_fingerprint,expected_chain_fingerprint):
    """Native next round from the full immutable recovery delta chain."""
    state=_replay(ledger_bytes,cases,journal,expected_ledger_sha256,expected_journal_fingerprint)
    return _prepare_delta_next(state,chain,expected_chain_fingerprint,choices)


def _prepare_recovery_pending(state,prior,pin):
    from execution_research_pipeline import _partition_pending_review_groups,MAX_RESUMES
    if isinstance(prior,dict) and prior.get("protocol")==_DELTA_PROTOCOL:
        chain,current=_restore_review_delta_chain(state,prior,pin)
        root_pin=chain["root_checkpoint_fingerprint"]
    else:
        chain=None;current=_replay_checkpoint(state,prior,pin);root_pin=pin
    review,capture=current["review"],current["capture"]
    ws,intake=capture["worksheet"],review["intake"]
    groups,accepted,used,remaining,missing=_partition_pending_review_groups(ws,intake)
    by_original={r["case_id"]:r for r in _handoff(state)["cases"]}
    rows=[]
    for result in review["cases"]:
        cid=result["case_id"];old=by_original[cid];sub=result["source_intake"];previous=accepted.get(cid)
        pend=sub["pending"] if sub is not None else {}
        merged=result["merged"]
        rows.append(dict(case_id=cid,original_status=result["original_status"],original_error=result["original_error"],
            recovery_status=result["status"],recovery_error=result["error"],pending_question_ids=deepcopy(result["pending_question_ids"]),
            original_links=deepcopy(old["links"]),original_prior_wave_status=old["prior_wave_status"],
            source_intake_status=sub["status"] if sub is not None else None,
            accepted_recheck_by=previous["recheck_by"] if previous else None,
            accepted_review_ids=[n["review_id"] for n in previous["source_review"]["reviewed"]] if previous else [],
            pending_review_obligation_count=pend.get("review_obligation_count",0),
            missing_obligation_count=pend.get("missing_obligation_count",0),
            unassigned_pending_tasks=deepcopy(pend.get("unassigned_pending_tasks",[])),
            retained_unresolved=deepcopy(merged["unresolved"] if merged else []),
            retained_findings=deepcopy(merged["next_request"]["findings"] if merged else []),
            history_fingerprint=_fingerprint(result["waves"])))
    if (remaining!=sum(r["pending_review_obligation_count"] for r in rows)
            or missing!=sum(r["missing_obligation_count"] for r in rows)):
        raise ValueError("pending recovery worksheet does not partition all exact obligations")
    remaining_capacity=MAX_RESUMES-(chain["event_count"] if chain else 0)
    next_action=("REVIEW_DELTA_CAPACITY_EXHAUSTED_RETAIN_PENDING" if remaining and not remaining_capacity else
        "APPLY_EXPLICIT_PENDING_REVIEW_DELTA" if remaining else
        "EXPLICIT_MISSING_SOURCE_RETRY_OR_HELD_REVIEW" if missing else
        "REVIEW_HELD_CASES_OR_PREPARE_NATIVE_NEXT")
    out=dict(protocol="goal5_pinned_recovery_pending_review_worksheet_v1",
        journal_fingerprint=state["journal"]["journal_fingerprint"],root_checkpoint_fingerprint=root_pin,
        recovery_checkpoint_fingerprint=current["checkpoint"]["recovery_checkpoint_fingerprint"],
        review_delta_chain_fingerprint=chain["review_delta_chain_fingerprint"] if chain else None,
        review_delta_event_count=chain["event_count"] if chain else 0,remaining_delta_capacity=remaining_capacity,
        recovery_review_fingerprint=review["recovery_review_fingerprint"],intake_fingerprint=intake["intake_fingerprint"],
        worksheet_fingerprint=ws["worksheet_fingerprint"],groups=groups,cases=rows,case_count=len(rows),
        context_count=review["context_count"],intake_error_count=review["intake_error_count"],
        missing_group_count=review["missing_group_count"],provisional_case_count=review["provisional_case_count"],
        awaiting_review_count=review["awaiting_review_count"],pending_review_obligation_count=remaining,
        omitted_reviewed_obligation_count=len(used),missing_obligation_count=missing,
        unassigned_pending_task_count=sum(len(r["unassigned_pending_tasks"]) for r in rows),
        next_action=next_action,source_reads=0,selection=None,source_context_authenticated=False,
        qualification_authenticated=False,independent_review_authenticated=False,best_proven=False,
        execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Only exact outstanding later capture review slots displayed; prior accepted notes, failed attempts, missing and held obligations remain in the pinned root and delta chain. No source access or execution permission.")
    return dict(out,pending_recovery_review_fingerprint=_fingerprint(out))


def prepare_pipeline_recovery_pending_review(ledger_bytes,cases,journal,prior,*,expected_ledger_sha256,
        expected_journal_fingerprint,expected_prior_fingerprint):
    """Read-free outstanding exact source review worksheet from root or delta chain."""
    state=_replay(ledger_bytes,cases,journal,expected_ledger_sha256,expected_journal_fingerprint)
    return _prepare_recovery_pending(state,prior,expected_prior_fingerprint)


def _prepare_retained_batch(state,prior,pin,selection):
    """Rebuild the exact chosen native retained review round, no source transport."""
    if isinstance(prior,dict) and prior.get("protocol")==_RETAINED_CHAIN_PROTOCOL:
        exact,current,chain,overlays=_restore_retained_chain(state,prior,pin)
        return _prepare_retained_from_current(state,current,chain,pin,selection,overlays=overlays,retained_chain=exact)
    current,chain=_restore_retained_base(state,prior,pin)
    return _prepare_retained_from_current(state,current,chain,pin,selection)


def _prepare_retained_from_current(state,current,chain,pin,selection,*,overlays=None,retained_chain=None):
    from execution_workbench_round import start_retained_review_round
    from execution_research_pipeline import MAX_RESUMES
    _exact_fields(selection,("case_id","choices","expected_next_fingerprint","batch_fingerprint"))
    if retained_chain is not None and retained_chain["event_count"]>=MAX_RESUMES:
        raise ValueError("bounded retained completion chain capacity exhausted")
    root=chain["root_checkpoint_fingerprint"] if chain else current["checkpoint"]["recovery_checkpoint_fingerprint"]
    next_view=_native_next_from_replay(state,current,selection["choices"],chain=chain,overlays=overlays,retained_chain=retained_chain)
    if next_view["recovery_next_fingerprint"]!=selection["expected_next_fingerprint"]:
        raise ValueError("changed or out-of-scope exact recovery next preview")
    cid=selection["case_id"]
    matched=[x for x in next_view["cases"] if x["case_id"]==cid and x["status"]=="RECOVERY_NEXT_PREVIEW"]
    if len(matched)!=1 or "retained_review_plan" not in matched[0]["preview"]:
        raise ValueError("explicit ready case with exact retained review worksheet required")
    original=next(x for x in current["plan"]["source_cases"] if x["case_id"]==cid)
    reviewed=next(x for x in current["review"]["cases"] if x["case_id"]==cid)
    overlay=(overlays or {}).get(cid)
    request=overlay["next_request"] if overlay else original["request"]
    waves=overlay["waves"] if overlay else reviewed["waves"]
    choice=next(x for x in selection["choices"] if x["case_id"]==cid)
    request=_next_assessment(request,choice)
    round_=start_retained_review_round(request,waves,
        matched[0]["preview"]["retained_review_plan"],selection["batch_fingerprint"],projection_at=request["as_of"])
    rows=[dict(case_id=x["case_id"],original_status=x["original_status"],original_error=x["original_error"],
        recovery_status=x["recovery_status"],recovery_error=x["recovery_error"],next_status=x["status"],
        next_error=x["error"],selected=x["case_id"]==cid,pending_question_ids=deepcopy(x["pending_question_ids"]),
        original_links=deepcopy(x["original_links"]),history_fingerprint=x["history_fingerprint"],
        preview_fingerprint=x["preview"]["preview_fingerprint"] if x["preview"] else None)
        for x in next_view["cases"]]
    out=dict(protocol="goal5_pinned_recovery_retained_batch_v1",journal_fingerprint=state["journal"]["journal_fingerprint"],
        prior_fingerprint=pin,root_checkpoint_fingerprint=root,
        recovery_checkpoint_fingerprint=current["checkpoint"]["recovery_checkpoint_fingerprint"],
        review_delta_chain_fingerprint=chain["review_delta_chain_fingerprint"] if chain else None,
        review_delta_event_count=chain["event_count"] if chain else 0,
        recovery_next_fingerprint=next_view["recovery_next_fingerprint"],selection=deepcopy(selection),
        round=round_,cases=rows,case_count=len(rows),context_count=1,
        intake_error_count=next_view["intake_error_count"],missing_group_count=next_view["missing_group_count"],
        provisional_case_count=next_view["provisional_case_count"],awaiting_review_count=next_view["awaiting_review_count"],
        source_reads=0,source_context_authenticated=False,qualification_authenticated=False,
        independent_review_authenticated=False,best_proven=False,execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Explicit selected retained original body only. Other native preview work and original obligations remain bound by the exact prior/next pins. No transport, independent evidence or action permission.")
    if retained_chain is not None:
        out.update(retained_chain_fingerprint=retained_chain["retained_chain_fingerprint"],retained_event_count=retained_chain["event_count"])
    return dict(out,retained_batch_fingerprint=_fingerprint(out))


def prepare_pipeline_recovery_retained_batch(ledger_bytes,cases,journal,prior,selection,*,expected_ledger_sha256,
        expected_journal_fingerprint,expected_prior_fingerprint):
    """Collect exact already-retained source versions for one explicit review batch."""
    state=_replay(ledger_bytes,cases,journal,expected_ledger_sha256,expected_journal_fingerprint)
    return _prepare_retained_batch(state,prior,expected_prior_fingerprint,selection)


def _complete_retained_batch(state,prior,pin,selection,notes,expected_batch):
    prepared=_prepare_retained_batch(state,prior,pin,selection)
    return _complete_prepared_retained(prepared,notes,expected_batch)


def _complete_prepared_retained(prepared,notes,expected_batch):
    from execution_workbench_round import complete
    if prepared["retained_batch_fingerprint"]!=expected_batch:
        raise ValueError("exact previously prepared retained review batch required")
    # The native retained-review path inherits the exact original cutoff;
    # never accept a later caller-supplied deadline.
    result=complete(prepared["round"],notes)
    out=dict(protocol="goal5_pinned_recovery_retained_completion_v1",
        journal_fingerprint=prepared["journal_fingerprint"],prior_fingerprint=prepared["prior_fingerprint"],
        root_checkpoint_fingerprint=prepared["root_checkpoint_fingerprint"],
        recovery_checkpoint_fingerprint=prepared["recovery_checkpoint_fingerprint"],
        review_delta_chain_fingerprint=prepared["review_delta_chain_fingerprint"],
        review_delta_event_count=prepared["review_delta_event_count"],
        recovery_next_fingerprint=prepared["recovery_next_fingerprint"],retained_batch_fingerprint=expected_batch,
        selection=deepcopy(prepared["selection"]),notes=deepcopy(notes),completed=deepcopy(result),
        cases=deepcopy(prepared["cases"]),case_count=prepared["case_count"],context_count=1,
        intake_error_count=prepared["intake_error_count"],missing_group_count=prepared["missing_group_count"],
        provisional_case_count=prepared["provisional_case_count"],awaiting_review_count=prepared["awaiting_review_count"],
        source_reads=0,source_context_authenticated=False,qualification_authenticated=False,
        independent_review_authenticated=False,best_proven=False,execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Native caller-note completion of one exact retained batch. The original journal and root/chain remain separately necessary immutable lineage. Replan current native waves; no claim of qualification or independent proof.")
    if "retained_chain_fingerprint" in prepared:
        out.update(retained_chain_fingerprint=prepared["retained_chain_fingerprint"],retained_event_count=prepared["retained_event_count"])
    return dict(out,retained_completion_fingerprint=_fingerprint(out))


def complete_pipeline_recovery_retained_batch(ledger_bytes,cases,journal,prior,selection,notes,*,expected_ledger_sha256,
        expected_journal_fingerprint,expected_prior_fingerprint,expected_retained_batch_fingerprint):
    """Reconstruct the exact batch and ingest only supplied scoped notes."""
    state=_replay(ledger_bytes,cases,journal,expected_ledger_sha256,expected_journal_fingerprint)
    return _complete_retained_batch(state,prior,expected_prior_fingerprint,selection,notes,expected_retained_batch_fingerprint)


_RETAINED_CHAIN_PROTOCOL="goal5_pinned_recovery_retained_chain_v1"
_RETAINED_EVENT_FIELDS=("parent_event_fingerprint","prior_fingerprint","selection","notes",
    "retained_batch_fingerprint","retained_completion_fingerprint","prior_history_fingerprint",
    "current_history_fingerprint","event_fingerprint")


def _restore_retained_base(state,prior,pin):
    if isinstance(prior,dict) and prior.get("protocol")==_DELTA_PROTOCOL:
        chain,current=_restore_review_delta_chain(state,prior,pin)
        return current,chain
    return _replay_checkpoint(state,prior,pin),None


def _retained_chain_receipt(state,base,base_pin,current,chain,events,overlays):
    review=current["review"]
    histories=[dict(case_id=x["case_id"],history_fingerprint=_fingerprint(
        overlays[x["case_id"]]["waves"] if x["case_id"] in overlays else x["waves"])) for x in review["cases"]]
    out=dict(protocol=_RETAINED_CHAIN_PROTOCOL,journal_fingerprint=state["journal"]["journal_fingerprint"],
        base_prior=deepcopy(base),base_prior_fingerprint=base_pin,
        root_checkpoint_fingerprint=chain["root_checkpoint_fingerprint"] if chain else base_pin,
        recovery_checkpoint_fingerprint=current["checkpoint"]["recovery_checkpoint_fingerprint"],
        review_delta_chain_fingerprint=chain["review_delta_chain_fingerprint"] if chain else None,
        events=deepcopy(events),event_count=len(events),case_histories=histories,
        case_count=review["case_count"],context_count=len(overlays),intake_error_count=review["intake_error_count"],
        missing_group_count=review["missing_group_count"],provisional_case_count=review["provisional_case_count"],
        awaiting_review_count=review["awaiting_review_count"],
        source_reads=0,execution_authorized=False,authority=NOT_AUTHORIZED)
    reused_events=[e for e in events if e.get("event_kind")=="REUSED_ASSOCIATION_COMPLETION"]
    if reused_events:
        out["reused_association_event_count"]=len(reused_events)
    fresh_events=[e for e in events if e.get("event_kind")=="FRESH_SNAPSHOT_COMPLETION"]
    if fresh_events:
        out.update(fresh_event_count=len(fresh_events),
            fresh_snapshot_observation_count=sum(len(e["snapshots"]) for e in fresh_events),
            fresh_unavailable_observation_count=sum(x["text"] is None for e in fresh_events for x in e["snapshots"]),
            last_fresh_unavailable_count=sum(x["text"] is None for x in fresh_events[-1]["snapshots"]))
    return dict(out,retained_chain_fingerprint=_fingerprint(out))


def _append_retained_event(state,current,chain,prior_pin,events,overlays,retained_chain,selection,notes,expected_batch,expected_completion):
    if not isinstance(notes,list) or not notes:
        raise ValueError("explicit nonempty retained review notes required before append")
    prepared=_prepare_retained_from_current(state,current,chain,prior_pin,selection,overlays=overlays,retained_chain=retained_chain)
    done=_complete_prepared_retained(prepared,notes,expected_batch)
    if done["retained_completion_fingerprint"]!=expected_completion:
        raise ValueError("exact pinned native retained completion required")
    result=done["completed"];prior_waves=prepared["round"]["prior_waves"]
    if len(result["waves"])!=len(prior_waves)+1 or result["waves"][:-1]!=prior_waves:
        raise ValueError("retained completion must append exactly one native wave")
    updated=dict(overlays);updated[selection["case_id"]]=deepcopy(result)
    event=dict(parent_event_fingerprint=events[-1]["event_fingerprint"] if events else None,
        prior_fingerprint=prior_pin,selection=deepcopy(selection),notes=deepcopy(notes),
        retained_batch_fingerprint=expected_batch,retained_completion_fingerprint=expected_completion,
        prior_history_fingerprint=_fingerprint(prior_waves),current_history_fingerprint=_fingerprint(result["waves"]))
    return updated,dict(event,event_fingerprint=_fingerprint(event))


_FRESH_EVENT_FIELDS=("event_kind","parent_event_fingerprint","prior_fingerprint","selection","snapshots","captured_at",
    "fresh_batch_fingerprint","notes","recheck_by","separate_deadlines","completion_fingerprint",
    "prior_history_fingerprint","current_history_fingerprint","event_fingerprint")


def _prepare_fresh_from_current(state,current,chain,pin,selection,snapshots,captured_at,*,overlays=None,retained_chain=None):
    from execution_research_pipeline import MAX_RESUMES
    _exact_fields(selection,("case_id","choices","expected_next_fingerprint"))
    if retained_chain is not None and retained_chain["event_count"]>=MAX_RESUMES:
        raise ValueError("bounded completion chain capacity exhausted")
    nxt=_native_next_from_replay(state,current,selection["choices"],chain=chain,overlays=overlays,retained_chain=retained_chain)
    return _prepare_fresh_from_verified_next(current,pin,selection,snapshots,captured_at,nxt,
        overlays=overlays,retained_chain=retained_chain)


def _prepare_fresh_from_verified_next(current,pin,selection,snapshots,captured_at,nxt,*,overlays=None,retained_chain=None):
    """Internal only: consume the exact native next view just built from this replay.

    The selected native importer still regenerates its own exact round preview
    and validates the asserted observation. No caller-supplied view is trusted.
    """
    from execution_workbench_round import import_round_snapshots
    from execution_research_pipeline import MAX_RESUMES
    _exact_fields(selection,("case_id","choices","expected_next_fingerprint"))
    if retained_chain is not None and retained_chain["event_count"]>=MAX_RESUMES:
        raise ValueError("bounded completion chain capacity exhausted")
    if nxt["recovery_next_fingerprint"]!=selection["expected_next_fingerprint"]:
        raise ValueError("changed or out-of-scope exact recovery next preview")
    cid=selection["case_id"]
    rows=[x for x in nxt["cases"] if x["case_id"]==cid and x["status"]=="RECOVERY_NEXT_PREVIEW"]
    if len(rows)!=1 or rows[0]["preview"]["next_action"] not in (
            "IMPORT_EXACT_FRESH_SOURCE_SNAPSHOTS","REVIEW_REUSED_SOURCE_ASSOCIATIONS"):
        raise ValueError("explicit selected case with exact fresh or cache-only source preview required")
    reuse_only=rows[0]["preview"]["next_action"]=="REVIEW_REUSED_SOURCE_ASSOCIATIONS"
    original=next(x for x in current["plan"]["source_cases"] if x["case_id"]==cid)
    reviewed=next(x for x in current["review"]["cases"] if x["case_id"]==cid)
    overlay=(overlays or {}).get(cid)
    request=overlay["next_request"] if overlay else original["request"]
    waves=overlay["waves"] if overlay else reviewed["waves"]
    choice=next(x for x in selection["choices"] if x["case_id"]==cid)
    request=_next_assessment(request,choice)
    round_=import_round_snapshots(request,waves,choice["directives"],snapshots,**choice["round_options"],
        expected_preview_fingerprint=rows[0]["preview"]["preview_fingerprint"],captured_at=captured_at)
    out=dict(protocol="goal5_pinned_recovery_fresh_batch_v1",journal_fingerprint=nxt["journal_fingerprint"],
        prior_fingerprint=pin,recovery_next_fingerprint=nxt["recovery_next_fingerprint"],selection=deepcopy(selection),
        round=round_,snapshot_count=len(snapshots),fresh_unavailable_count=sum(x["text"] is None for x in snapshots),
        case_count=nxt["case_count"],context_count=1,intake_error_count=nxt["intake_error_count"],
        missing_group_count=nxt["missing_group_count"],provisional_case_count=nxt["provisional_case_count"],
        awaiting_review_count=nxt["awaiting_review_count"],source_reads=0,
        source_context_authenticated=False,source_freshness_authenticated=False,
        qualification_authenticated=False,independent_review_authenticated=False,best_proven=False,
        execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Exact caller-supplied fresh source dispositions and asserted timestamp only; no reader, proof or permission. Original recovery counters describe pinned historical recovery.")
    if reuse_only:
        out.update(source_batch_kind="REUSED_ASSOCIATIONS_ONLY",capture_is_local_projection=True,
            limitation="Exact active retained bodies projected at the case assessment cutoff for new associations. No fresh source observations, transport, proof or permission; original cache timestamps and deadlines remain bound.")
    return dict(out,fresh_batch_fingerprint=_fingerprint(out))


def _fresh_prior(state,prior,pin):
    if isinstance(prior,dict) and prior.get("protocol")==_RETAINED_CHAIN_PROTOCOL:
        exact,current,chain,overlays=_restore_retained_chain(state,prior,pin)
        return exact,current,chain,overlays
    current,chain=_restore_retained_base(state,prior,pin)
    return None,current,chain,{}


def _prepare_fresh_batch(state,prior,pin,selection,snapshots,captured_at):
    exact,current,chain,overlays=_fresh_prior(state,prior,pin)
    return _prepare_fresh_from_current(state,current,chain,pin,selection,snapshots,captured_at,overlays=overlays,retained_chain=exact)


def prepare_pipeline_recovery_fresh_batch(ledger_bytes,cases,journal,prior,selection,snapshots,*,expected_ledger_sha256,
        expected_journal_fingerprint,expected_prior_fingerprint,captured_at):
    """Prepare exact native source associations; empty snapshots only for cache-only preview."""
    state=_replay(ledger_bytes,cases,journal,expected_ledger_sha256,expected_journal_fingerprint)
    return _prepare_fresh_batch(state,prior,expected_prior_fingerprint,selection,snapshots,captured_at)


def _append_fresh_event(state,current,chain,prior_pin,events,overlays,retained_chain,selection,snapshots,captured_at,
        expected_batch,notes,recheck_by,separate_deadlines):
    prepared=_prepare_fresh_from_current(state,current,chain,prior_pin,selection,snapshots,captured_at,
        overlays=overlays,retained_chain=retained_chain)
    return _append_prepared_fresh_event(prepared,prior_pin,events,overlays,selection,snapshots,captured_at,
        expected_batch,notes,recheck_by,separate_deadlines)


def _append_prepared_fresh_event(prepared,prior_pin,events,overlays,selection,snapshots,captured_at,
        expected_batch,notes,recheck_by,separate_deadlines):
    """Internal only: a native batch already reconstructed from exact current history."""
    from execution_workbench_round import complete
    _verify_fresh_append_scope(prepared,prior_pin,selection,expected_batch,notes)
    done=complete(prepared["round"],notes,recheck_by=recheck_by,separate_deadlines=separate_deadlines)
    return _record_verified_prepared_fresh_completion(prepared,prior_pin,events,overlays,selection,snapshots,captured_at,
        expected_batch,notes,recheck_by,separate_deadlines,done)


def _verify_fresh_append_scope(prepared,prior_pin,selection,expected_batch,notes):
    if (prepared["fresh_batch_fingerprint"]!=expected_batch or prepared["prior_fingerprint"]!=prior_pin
            or prepared["selection"]!=selection):
        raise ValueError("exact pinned native fresh snapshot batch required")
    if prepared.get("source_batch_kind")=="REUSED_ASSOCIATIONS_ONLY" and (not isinstance(notes,list) or not notes):
        raise ValueError("explicit nonempty cached-association review notes required before append")


def _record_verified_prepared_fresh_completion(prepared,prior_pin,events,overlays,selection,snapshots,captured_at,
        expected_batch,notes,recheck_by,separate_deadlines,done):
    """Internal only: exact native completion computed in this invocation."""
    _verify_fresh_append_scope(prepared,prior_pin,selection,expected_batch,notes)
    reused=prepared.get("source_batch_kind")=="REUSED_ASSOCIATIONS_ONLY"
    if done.get("round_fingerprint")!=prepared["round"]["round_fingerprint"] or done.get("execution_authorized") is not False:
        raise ValueError("exact native fresh completed round required")
    prior_waves=prepared["round"]["prior_waves"];waves=done["waves"]
    if len(waves)<=len(prior_waves) or waves[:len(prior_waves)]!=prior_waves:
        raise ValueError("fresh completion must append native waves without rewriting history")
    updated=dict(overlays);updated[selection["case_id"]]=deepcopy(done)
    event=dict(event_kind="REUSED_ASSOCIATION_COMPLETION" if reused else "FRESH_SNAPSHOT_COMPLETION",
        parent_event_fingerprint=events[-1]["event_fingerprint"] if events else None,prior_fingerprint=prior_pin,
        selection=deepcopy(selection),snapshots=deepcopy(snapshots),captured_at=captured_at,
        fresh_batch_fingerprint=expected_batch,notes=deepcopy(notes),recheck_by=recheck_by,separate_deadlines=separate_deadlines,
        completion_fingerprint=_fingerprint(done),prior_history_fingerprint=_fingerprint(prior_waves),
        current_history_fingerprint=_fingerprint(waves))
    return updated,dict(event,event_fingerprint=_fingerprint(event))


def _append_fresh_completion(state,prior,pin,selection,snapshots,captured_at,expected_batch,notes,recheck_by,separate_deadlines):
    from execution_research_pipeline import MAX_RESUMES
    exact,current,chain,overlays=_fresh_prior(state,prior,pin)
    base=exact["base_prior"] if exact else prior;base_pin=exact["base_prior_fingerprint"] if exact else pin
    events=exact["events"] if exact else []
    if len(events)>=MAX_RESUMES:
        raise ValueError("bounded completion capacity exhausted")
    updated,event=_append_fresh_event(state,current,chain,pin,events,overlays,exact,selection,snapshots,captured_at,
        expected_batch,notes,recheck_by,separate_deadlines)
    return _retained_chain_receipt(state,base,base_pin,current,chain,[*events,event],updated)


def append_pipeline_recovery_fresh_completion(ledger_bytes,cases,journal,prior,selection,snapshots,notes,*,expected_ledger_sha256,
        expected_journal_fingerprint,expected_prior_fingerprint,captured_at,expected_fresh_batch_fingerprint,
        recheck_by,separate_deadlines=False):
    state=_replay(ledger_bytes,cases,journal,expected_ledger_sha256,expected_journal_fingerprint)
    return _append_fresh_completion(state,prior,expected_prior_fingerprint,selection,snapshots,captured_at,
        expected_fresh_batch_fingerprint,notes,recheck_by,separate_deadlines)


def _restore_retained_chain(state,receipt,pin):
    from execution_research_pipeline import MAX_RESUMES
    if (not isinstance(receipt,dict) or receipt.get("protocol")!=_RETAINED_CHAIN_PROTOCOL
            or receipt.get("retained_chain_fingerprint")!=pin
            or _fingerprint({k:v for k,v in receipt.items() if k!="retained_chain_fingerprint"})!=pin
            or receipt.get("journal_fingerprint")!=state["journal"]["journal_fingerprint"]):
        raise ValueError("exact pinned retained completion chain required")
    events=receipt.get("events")
    if not isinstance(events,list) or not 1<=len(events)<=MAX_RESUMES:
        raise ValueError("bounded nonempty retained completion event sequence required")
    base=receipt.get("base_prior");base_pin=receipt.get("base_prior_fingerprint")
    current,chain=_restore_retained_base(state,base,base_pin)
    rebuilt=[];overlays={};prefix=None;prior_pin=base_pin
    for event in events:
        if isinstance(event,dict) and event.get("event_kind") in ("FRESH_SNAPSHOT_COMPLETION","REUSED_ASSOCIATION_COMPLETION"):
            _exact_fields(event,_FRESH_EVENT_FIELDS)
            overlays,new=_append_fresh_event(state,current,chain,prior_pin,rebuilt,overlays,prefix,event["selection"],event["snapshots"],
                event["captured_at"],event["fresh_batch_fingerprint"],event["notes"],event["recheck_by"],event["separate_deadlines"])
        else:
            _exact_fields(event,_RETAINED_EVENT_FIELDS)
            overlays,new=_append_retained_event(state,current,chain,prior_pin,rebuilt,overlays,prefix,event["selection"],event["notes"],
                event["retained_batch_fingerprint"],event["retained_completion_fingerprint"])
        if new!=event:
            raise ValueError("retained completion event replay mismatch")
        rebuilt.append(new)
        prefix=_retained_chain_receipt(state,base,base_pin,current,chain,rebuilt,overlays)
        prior_pin=prefix["retained_chain_fingerprint"]
    if prefix!=receipt or prior_pin!=pin:
        raise ValueError("retained completion chain replay mismatch")
    return prefix,current,chain,overlays


def _append_retained_completion(state,prior,pin,selection,notes,expected_batch,expected_completion):
    from execution_research_pipeline import MAX_RESUMES
    if isinstance(prior,dict) and prior.get("protocol")==_RETAINED_CHAIN_PROTOCOL:
        exact,current,chain,overlays=_restore_retained_chain(state,prior,pin)
        base=exact["base_prior"];base_pin=exact["base_prior_fingerprint"];events=exact["events"]
    else:
        exact=None;current,chain=_restore_retained_base(state,prior,pin)
        base=prior;base_pin=pin;events=[];overlays={}
    if len(events)>=MAX_RESUMES:
        raise ValueError("bounded retained completion capacity exhausted")
    updated,event=_append_retained_event(state,current,chain,pin,events,overlays,exact,selection,notes,expected_batch,expected_completion)
    return _retained_chain_receipt(state,base,base_pin,current,chain,[*events,event],updated)


def append_pipeline_recovery_retained_completion(ledger_bytes,cases,journal,prior,selection,notes,*,expected_ledger_sha256,
        expected_journal_fingerprint,expected_prior_fingerprint,expected_retained_batch_fingerprint,expected_retained_completion_fingerprint):
    """Persist explicit native retained review completion as one compact event."""
    state=_replay(ledger_bytes,cases,journal,expected_ledger_sha256,expected_journal_fingerprint)
    return _append_retained_completion(state,prior,expected_prior_fingerprint,selection,notes,
        expected_retained_batch_fingerprint,expected_retained_completion_fingerprint)


def _replay_retained_chain(state,receipt,pin):
    exact,current,chain,overlays=_restore_retained_chain(state,receipt,pin)
    return dict(protocol="goal5_pinned_recovery_retained_chain_replay_v1",chain=exact,
        completed_cases=[dict(case_id=x["case_id"],completed=deepcopy(overlays[x["case_id"]])) for x in current["review"]["cases"] if x["case_id"] in overlays],
        journal_fingerprint=exact["journal_fingerprint"],case_count=exact["case_count"],context_count=exact["context_count"],
        intake_error_count=exact["intake_error_count"],missing_group_count=exact["missing_group_count"],
        provisional_case_count=exact["provisional_case_count"],awaiting_review_count=exact["awaiting_review_count"],
        source_reads=0,execution_authorized=False,authority=NOT_AUTHORIZED)


def replay_pipeline_recovery_retained_chain(ledger_bytes,cases,journal,chain,*,expected_ledger_sha256,
        expected_journal_fingerprint,expected_chain_fingerprint):
    state=_replay(ledger_bytes,cases,journal,expected_ledger_sha256,expected_journal_fingerprint)
    return _replay_retained_chain(state,chain,expected_chain_fingerprint)


def _prepare_retained_next(state,receipt,pin,choices):
    exact,current,chain,overlays=_restore_retained_chain(state,receipt,pin)
    return _native_next_from_replay(state,current,choices,chain=chain,overlays=overlays,retained_chain=exact)


def prepare_pipeline_recovery_retained_next(ledger_bytes,cases,journal,chain,choices,*,expected_ledger_sha256,
        expected_journal_fingerprint,expected_chain_fingerprint):
    """Continue native research from all exact completed waves, not the old root."""
    state=_replay(ledger_bytes,cases,journal,expected_ledger_sha256,expected_journal_fingerprint)
    return _prepare_retained_next(state,chain,expected_chain_fingerprint,choices)


def _prepare_recovery_action_worksheet(state,prior,pin,choices):
    """One exact projection of current native choices, without transport or review."""
    exact,current,chain,overlays=_fresh_prior(state,prior,pin)
    nxt=_native_next_from_replay(state,current,choices,chain=chain,overlays=overlays,retained_chain=exact)
    return _action_worksheet_from_verified_next(current,pin,nxt,overlays)


def _action_worksheet_from_verified_next(current,pin,nxt,overlays):
    """Project only an internally reconstructed native next view."""
    from execution_workbench_round import _latest_physical_capture_times
    from execution_intelligence import research_packet
    allowed=nxt.get("retained_append_allowed",True)
    reviewed={x["case_id"]:x for x in current["review"]["cases"]}
    rows=[];groups={}
    for original in nxt["cases"]:
        row={k:deepcopy(v) for k,v in original.items() if k!="preview"}
        rows.append(row)
        pv=original["preview"]
        if pv is None:
            row["native"]=None
            continue
        cid=row["case_id"];req=pv["active_request"];scope=req["scope"]
        scope_packet=research_packet(scope)
        suffix=" Business:"+scope_packet["research"][0]["question"].partition(" Business:")[2]
        tasks=deepcopy(pv["task_worksheet"])
        for task in tasks:
            if task["question"].endswith(suffix):
                task["question"]=task["question"][:-len(suffix)]
                task["question_uses_scope_suffix"]=True
        action=pv["next_action"]
        native=dict(phase=pv["phase"],preview_fingerprint=pv["preview_fingerprint"],
            active_request_fingerprint=_fingerprint(req),scope=deepcopy(scope),origin=req["origin"],as_of=req["as_of"],
            question_scope_suffix=suffix,task_worksheet=tasks,unresolved=deepcopy(pv["unresolved"]),
            metrics=deepcopy(pv["metrics"]),next_action=action,changed_source_urls=deepcopy(pv["changed_source_urls"]),
            fresh_source_urls=deepcopy(pv["fresh_source_urls"]),reused_source_urls=deepcopy(pv["reused_source_urls"]),
            directives=deepcopy(pv["directives"]),lead_routing=deepcopy(pv["lead_routing"]),actions=[])
        row["native"]=native
        selector=dict(case_id=cid,expected_next_fingerprint=nxt["recovery_next_fingerprint"])
        if pv["query_plan"] is not None:
            qp=pv["query_plan"]
            native["query_plan"]=dict(query_plan_fingerprint=qp["query_plan_fingerprint"],
                queries=deepcopy(qp["queries"]),deferred_associations=deepcopy(qp["deferred_associations"]))
        if action=="IMPORT_EXACT_SEARCH_RESULT":
            native["actions"].append(dict(kind=action,operation="recovery_action_worksheet",
                required_result="exact native search result in round_options.search_result",choice_case_id=cid,
                status="CALLER_INPUT_REQUIRED" if allowed else "CHAIN_CAPACITY_EXHAUSTED",append_allowed=allowed))
        if action in ("IMPORT_EXACT_FRESH_SOURCE_SNAPSHOTS","REVIEW_REUSED_SOURCE_ASSOCIATIONS"):
            fresh=pv["fresh_source_urls"];waves=overlays[cid]["waves"] if cid in overlays else reviewed[cid]["waves"]
            lower=_latest_physical_capture_times(waves,scope_packet["scope_fingerprint"],req["origin"],fresh)
            impossible=any(_time(at)>=_time(req["as_of"]) for at in lower.values())
            eligible=allowed and not impossible
            status="ADVANCE_ASSESSMENT_REQUIRED" if impossible else "CHAIN_CAPACITY_EXHAUSTED" if not allowed else "CALLER_INPUT_REQUIRED"
            native["actions"].append(dict(kind=action,operation="recovery_fresh_batch",append_operation="recovery_fresh_append",
                selection=deepcopy(selector),status=status,append_allowed=eligible,
                captured_at_exact=req["as_of"] if not fresh else None,captured_at_at_most=req["as_of"],
                capture_after_exclusive_by_url=lower,exact_snapshot_urls=deepcopy(fresh)))
            for url in fresh:
                identity=dict(origin=req["origin"],as_of=req["as_of"],url=url)
                key=_fingerprint(identity)
                group=groups.setdefault(key,dict(group_id=key,**identity,consumers=[]))
                group["consumers"].append(dict(case_id=cid,preview_fingerprint=pv["preview_fingerprint"],
                    capture_after_exclusive=lower.get(url),eligible=eligible,
                    associations=[dict(task_id=d["task_id"],alternative=d["alternative"]) for d in pv["directives"] if url in d["urls"]]))
        if "retained_review_plan" in pv:
            retained=pv["retained_review_plan"]
            native["retained_review_plan"]={k:deepcopy(v) for k,v in retained.items() if k not in ("active_request","batches")}
            for batch in retained["batches"]:
                native["actions"].append(dict(kind="START_EXACT_RETAINED_REVIEW_ROUND",operation="recovery_retained_batch",
                    append_operation="recovery_retained_append",selection=dict(selector,batch_fingerprint=batch["batch_fingerprint"]),
                    status="CALLER_INPUT_REQUIRED" if allowed else "CHAIN_CAPACITY_EXHAUSTED",append_allowed=allowed,
                    batch=deepcopy(batch)))
        native["search_result_fingerprint"]=pv["search_result_fingerprint"]
    for g in groups.values():
        eligible=[c for c in g["consumers"] if c["eligible"]]
        bounds=[c["capture_after_exclusive"] for c in eligible if c["capture_after_exclusive"] is not None]
        g.update(eligible_consumer_count=len(eligible),capture_after_exclusive=max(bounds,key=_time) if bounds else None,
            capture_at_most=g["as_of"],independent_review_per_association=True)
    usable=[g for g in groups.values() if g["eligible_consumer_count"]]
    out={k:deepcopy(v) for k,v in nxt.items() if k not in ("protocol","cases","limitation")}
    out.update(protocol="goal5_pinned_recovery_action_worksheet_v1",prior_fingerprint=pin,
        cases=rows,fresh_capture_groups=list(groups.values()),
        eligible_fresh_capture_group_count=len(usable),
        avoided_duplicate_capture_requests=sum(g["eligible_consumer_count"]-1 for g in usable),
        native_task_count=sum(len(r["native"]["task_worksheet"]) for r in rows if r["native"]),
        limitation="Exact native next choices, not a selection or permission. Restore a factored task question by appending question_scope_suffix only when question_uses_scope_suffix is true. For a batch selection insert the top-level choices verbatim. Groups share asserted physical captures only, never semantic reviews; each append requires regenerated current pins. No reader or external action.")
    return dict(out,action_worksheet_fingerprint=_fingerprint(out))


def prepare_pipeline_recovery_action_worksheet(ledger_bytes,cases,journal,prior,choices,*,expected_ledger_sha256,
        expected_journal_fingerprint,expected_prior_fingerprint):
    state=_replay(ledger_bytes,cases,journal,expected_ledger_sha256,expected_journal_fingerprint)
    return _prepare_recovery_action_worksheet(state,prior,expected_prior_fingerprint,choices)


def _prepare_grouped_fresh_batch(state,prior,pin,selection,group_snapshots,worksheet_pin):
    """Translate shared physical snapshot assertions into one exact native batch."""
    _exact_fields(selection,("case_id","choices","expected_next_fingerprint"))
    exact,current,chain,overlays=_fresh_prior(state,prior,pin)
    nxt=_native_next_from_replay(state,current,selection["choices"],chain=chain,overlays=overlays,retained_chain=exact)
    worksheet=_action_worksheet_from_verified_next(current,pin,nxt,overlays)
    if (worksheet["action_worksheet_fingerprint"]!=worksheet_pin or
            worksheet["recovery_next_fingerprint"]!=selection["expected_next_fingerprint"]):
        raise ValueError("exact current recovery action worksheet and next pins required")
    return _grouped_batch_from_verified_next(current,pin,selection,group_snapshots,worksheet_pin,nxt,worksheet,overlays,exact)


def _grouped_batch_from_verified_next(current,pin,selection,group_snapshots,worksheet_pin,nxt,worksheet,overlays,exact):
    from execution_workbench_sources import _page_digest
    cid=selection["case_id"]
    row=next((x for x in worksheet["cases"] if x["case_id"]==cid),None)
    native=row["native"] if row else None
    action=next((a for a in native["actions"] if a["kind"]=="IMPORT_EXACT_FRESH_SOURCE_SNAPSHOTS"),None) if native else None
    if not action or not action["append_allowed"]:
        raise ValueError("explicit eligible exact fresh source batch required")
    groups={g["group_id"]:g for g in worksheet["fresh_capture_groups"] if g["eligible_consumer_count"]}
    required={g["url"]:gid for gid,g in groups.items() if any(x["case_id"]==cid and x["eligible"] for x in g["consumers"])}
    if set(required)!=set(action["exact_snapshot_urls"]):
        raise ValueError("exact complete native fresh group coverage required")
    if not isinstance(group_snapshots,list) or not 1<=len(group_snapshots)<=len(groups):
        raise ValueError("bounded explicit grouped snapshots required")
    # Verify already recorded physical observations from the exact current
    # history, including siblings. A group key names a capture window, not
    # permission to change the observation at the same asserted instant.
    prior_observations={};active_sources={(g["origin"],g["url"]) for g in groups.values()}
    for rr in current["review"]["cases"]:
        waves=overlays[rr["case_id"]]["waves"] if rr["case_id"] in overlays else rr["waves"]
        for wave in waves:
            collection=wave["collection"]
            reused={x["url"] for x in collection.get("reused_pages",[])}
            def remember(url,body,digest,error):
                source=(wave["request"]["origin"],url)
                if source in active_sources:
                    key=(*source,_time(collection["captured_at"]))
                    prior_observations.setdefault(key,set()).add((body,digest,error))
            for page in collection["pages"]:
                if page["url"] not in reused:remember(page["url"],page["text"],page["text_sha256"],None)
            for err in collection["retrieval_errors"]:
                remember(err["url"],None,None,err["error"])
    by_id={};size=0;supplied_observations={}
    for shot in group_snapshots:
        _exact_fields(shot,("group_id","captured_at","text","text_sha256","error"))
        gid=shot["group_id"]
        if not isinstance(gid,str) or gid not in groups or gid in by_id:
            raise ValueError("unknown, held or duplicate current fresh group")
        group=groups[gid];at=_time(shot["captured_at"])
        if at>_time(group["capture_at_most"]) or (group["capture_after_exclusive"] is not None and at<=_time(group["capture_after_exclusive"])):
            raise ValueError("group capture outside exact eligible consumer chronology")
        body=shot["text"];err=shot["error"]
        if body is None:
            if shot["text_sha256"] is not None or not isinstance(err,str) or not err.strip() or len(err)>180:
                raise ValueError("explicit bounded unavailable group disposition required")
        else:
            if not isinstance(body,str) or not body.strip() or err is not None or _page_digest(body)!=shot["text_sha256"]:
                raise ValueError("exact caller group body digest required")
            size+=len(body.encode("utf-8"))
            if size>sp.MAX_PROJECTED_BODY_BYTES:raise ValueError("bounded grouped snapshot bodies exceeded")
        identity=(group["origin"],group["url"],at)
        disposition=(body,shot["text_sha256"],err)
        recorded=prior_observations.get(identity,set())
        if recorded and recorded!={disposition}:
            raise ValueError("conflicting retained physical group observation at exact capture time")
        if identity in supplied_observations and supplied_observations[identity]!=disposition:
            raise ValueError("conflicting supplied physical group observation at exact capture time")
        supplied_observations[identity]=disposition
        by_id[gid]=shot
    if not set(required.values())<=by_id.keys():
        raise ValueError("all exact selected case snapshot groups required")
    chosen=[by_id[required[url]] for url in action["exact_snapshot_urls"]]
    times={s["captured_at"] for s in chosen}
    if len(times)!=1:
        raise ValueError("native exact batch requires one asserted capture timestamp; do not re-stamp distinct captures")
    captured_at=next(iter(times))
    snapshots=[dict(url=url,text=s["text"],text_sha256=s["text_sha256"],error=s["error"])
        for url,s in zip(action["exact_snapshot_urls"],chosen,strict=True)]
    batch=_prepare_fresh_from_verified_next(current,pin,selection,snapshots,captured_at,nxt,
        overlays=overlays,retained_chain=exact)
    out=dict({k:batch[k] for k in ("journal_fingerprint","case_count","context_count","intake_error_count","missing_group_count","provisional_case_count","awaiting_review_count","snapshot_count","fresh_unavailable_count","source_reads","source_context_authenticated","source_freshness_authenticated","qualification_authenticated","independent_review_authenticated","best_proven","execution_authorized","authority")},
        protocol="goal5_pinned_recovery_grouped_fresh_batch_v1",native_fresh_batch=batch,
        action_worksheet_fingerprint=worksheet_pin,selected_group_ids=[required[u] for u in action["exact_snapshot_urls"]],
        supplied_group_count=len(by_id),append_payload=dict(selection=deepcopy(selection),snapshots=deepcopy(snapshots),
            captured_at=captured_at,expected_fresh_batch_fingerprint=batch["fresh_batch_fingerprint"]),
        limitation="Only one explicit case's verified native batch. Shared snapshots are caller assertions; no transport or review. After any append regenerate current worksheet and selection pins; reuse unchanged eligible group observations without restamping. Native batch requires one asserted capture timestamp. Append requires separately supplied exact notes and deadline.")
    return dict(out,grouped_fresh_batch_fingerprint=_fingerprint(out))


def prepare_pipeline_recovery_grouped_fresh_batch(ledger_bytes,cases,journal,prior,selection,group_snapshots,*,
        expected_ledger_sha256,expected_journal_fingerprint,expected_prior_fingerprint,expected_action_worksheet_fingerprint):
    state=_replay(ledger_bytes,cases,journal,expected_ledger_sha256,expected_journal_fingerprint)
    return _prepare_grouped_fresh_batch(state,prior,expected_prior_fingerprint,selection,group_snapshots,expected_action_worksheet_fingerprint)



def _compatible_capture_windows(worksheet):
    """Plan conservative whole-case windows from an internally verified worksheet.

    Start with exact origin/cutoff blocks. Merge only when the common
    (exclusive lower, inclusive upper] interval is nonempty and at least one
    URL capture is saved. No timestamp or review is invented.
    """
    groups={g["group_id"]:g for g in worksheet["fresh_capture_groups"] if g["eligible_consumer_count"]}
    by_case={};base={}
    for gid,g in groups.items():
        block=base.setdefault((g["origin"],g["as_of"]),set())
        block.add(gid)
        for c in g["consumers"]:
            if c["eligible"]:by_case.setdefault(c["case_id"],set()).add(gid)

    def interval(ids):
        gs=[groups[g] for g in sorted(ids)]
        lower=[g["capture_after_exclusive"] for g in gs if g["capture_after_exclusive"] is not None]
        return (max(lower,key=_time) if lower else None,min((g["capture_at_most"] for g in gs),key=_time))

    def urls(ids):return {groups[g]["url"] for g in ids}
    def origin(ids):return groups[min(ids)]["origin"]
    blocks=[base[k] for k in sorted(base)]
    # Greedy no-worse-than-exact-cutoff grouping, not a minimum-read proof.
    while True:
        candidates=[]
        for i,a in enumerate(blocks):
            for j in range(i+1,len(blocks)):
                b=blocks[j]
                saved=len(urls(a)&urls(b))
                if not saved or origin(a)!=origin(b):continue
                low,high=interval(a|b)
                if low is None or _time(low)<_time(high):
                    candidates.append((-saved,i,j))
        if not candidates:break
        _,i,j=min(candidates)
        blocks[i]|=blocks[j];del blocks[j]

    def action_summary(a):
        out={k:a[k] for k in ("kind","status","append_allowed")}
        if "batch_fingerprint" in a.get("selection",{}):
            out["batch_fingerprint"]=a["selection"]["batch_fingerprint"]
        return out

    windows=[];covered=set();planned_cases=set()
    for ids in blocks:
        low,high=interval(ids)
        if low is not None and _time(low)>=_time(high):raise ValueError("empty exact whole-case capture window")
        assignments=[]
        for row in worksheet["cases"]:
            cid=row["case_id"]
            if not by_case.get(cid,set())&ids:continue
            if not by_case[cid]<=ids or cid in planned_cases:
                raise ValueError("atomic native case would cross physical capture windows")
            native=row["native"]
            if urls(by_case[cid])!=set(native["fresh_source_urls"]):
                raise ValueError("incomplete exact native case capture window")
            assignments.append(dict(case_id=cid,assessment_as_of=native["as_of"],
                preview_fingerprint=native["preview_fingerprint"],exact_group_ids=sorted(by_case[cid]),
                pending_question_ids=deepcopy(row["pending_question_ids"]),
                residual_actions=[action_summary(a) for a in native["actions"] if a["kind"]!="IMPORT_EXACT_FRESH_SOURCE_SNAPSHOTS"]))
            planned_cases.add(cid)
        slots=[dict(url=u,exact_group_ids=sorted(g for g in ids if groups[g]["url"]==u)) for u in sorted(urls(ids))]
        block=dict(origin=origin(ids),capture_after_exclusive=low,capture_at_most=high,
            case_assignments=assignments,source_slots=slots)
        windows.append(dict(block,window_fingerprint=_fingerprint(block)))
        if covered&ids:raise ValueError("duplicate exact group coverage")
        covered.update(ids)
    if covered!=groups.keys() or planned_cases!=by_case.keys():raise ValueError("incomplete exact capture window coverage")
    projected=sum(len(w["source_slots"]) for w in windows)
    if projected>len(groups):raise ValueError("compatible grouping increased capture slots")
    unplanned=[]
    for row in worksheet["cases"]:
        if row["case_id"] in planned_cases:continue
        n=row["native"]
        unplanned.append(dict(case_id=row["case_id"],status=row["status"],error=row["error"],recovery_status=row["recovery_status"],
            next_action=n["next_action"] if n else None,
            actions=[action_summary(a) for a in n["actions"]] if n else [],
            pending_question_ids=deepcopy(row["pending_question_ids"])))
    out=dict({k:worksheet[k] for k in ("journal_fingerprint","case_count","context_count","intake_error_count",
        "missing_group_count","provisional_case_count","awaiting_review_count","held_case_count","next_error_count")},
        protocol="goal5_pinned_compatible_capture_windows_v1",prior_fingerprint=worksheet["prior_fingerprint"],
        recovery_next_fingerprint=worksheet["recovery_next_fingerprint"],
        action_worksheet_fingerprint=worksheet["action_worksheet_fingerprint"],choices=deepcopy(worksheet["choices"]),
        exact_capture_group_count=len(groups),projected_capture_slot_count=projected,
        projected_avoided_capture_slots=len(groups)-projected,windows=windows,unplanned_cases=unplanned,
        source_reads=0,source_context_authenticated=False,source_freshness_authenticated=False,
        qualification_authenticated=False,independent_review_authenticated=False,best_proven=False,execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Conservative compatible windows for exact eligible fresh cases only; all native group IDs and independent semantic associations remain in the pinned worksheet. Capture bounds are not actual observation timestamps. All URLs for a selected case must use one explicitly asserted capture instant. Greedy merges are not a minimum-read proof. No source transport, selection or review.")
    return dict(out,capture_window_plan_fingerprint=_fingerprint(out))


def _prepare_capture_windows(state,prior,pin,choices):
    return _compatible_capture_windows(_prepare_recovery_action_worksheet(state,prior,pin,choices))


def prepare_pipeline_recovery_capture_windows(ledger_bytes,cases,journal,prior,choices,*,expected_ledger_sha256,
        expected_journal_fingerprint,expected_prior_fingerprint):
    state=_replay(ledger_bytes,cases,journal,expected_ledger_sha256,expected_journal_fingerprint)
    return _prepare_capture_windows(state,prior,expected_prior_fingerprint,choices)


def _prepare_window_fresh_batch(state,prior,pin,selection,window_snapshots,plan_pin):
    """Project caller-asserted physical observations to one exact native case."""
    _exact_fields(selection,("case_id","choices","expected_next_fingerprint","window_fingerprint"))
    exact,current,chain,overlays=_fresh_prior(state,prior,pin)
    nxt=_native_next_from_replay(state,current,selection["choices"],chain=chain,overlays=overlays,retained_chain=exact)
    worksheet=_action_worksheet_from_verified_next(current,pin,nxt,overlays)
    plan=_compatible_capture_windows(worksheet)
    if plan["capture_window_plan_fingerprint"]!=plan_pin or plan["recovery_next_fingerprint"]!=selection["expected_next_fingerprint"]:
        raise ValueError("exact current capture window plan and next pins required")
    w=next((w for w in plan["windows"] if w["window_fingerprint"]==selection["window_fingerprint"]),None)
    assignment=next((a for a in w["case_assignments"] if a["case_id"]==selection["case_id"]),None) if w else None
    if not assignment:raise ValueError("exact selected eligible case capture window required")
    slots={s["url"]:s["exact_group_ids"] for s in w["source_slots"]}
    required=set(assignment["exact_group_ids"])
    if not isinstance(window_snapshots,list) or not 1<=len(window_snapshots)<=len(slots):
        raise ValueError("bounded explicit window snapshots required")
    shots=[];seen=set();times=set()
    for shot in window_snapshots:
        _exact_fields(shot,("origin","url","captured_at","text","text_sha256","error"))
        url=shot["url"]
        if shot["origin"]!=w["origin"] or not isinstance(url,str) or url not in slots or url in seen:
            raise ValueError("unknown, wrong-origin or duplicate window source")
        at=_time(shot["captured_at"])
        if at>_time(w["capture_at_most"]) or (w["capture_after_exclusive"] is not None and at<=_time(w["capture_after_exclusive"])):
            raise ValueError("snapshot outside exact compatible capture window")
        times.add(shot["captured_at"]);seen.add(url)
        # One physical assertion per URL, mapped to the selected case's exact
        # cutoff group when relevant. Extras in this window are validated too.
        wanted=required.intersection(slots[url])
        if len(wanted)>1:raise ValueError("ambiguous exact selected group")
        gid=next(iter(wanted)) if wanted else slots[url][0]
        shots.append(dict(group_id=gid,**{k:shot[k] for k in ("captured_at","text","text_sha256","error")}))
    if len(times)!=1:raise ValueError("one asserted capture timestamp per compatible window required; do not re-stamp")
    if not required<={s["group_id"] for s in shots}:raise ValueError("all exact selected case window sources required")
    native_selection={k:selection[k] for k in ("case_id","choices","expected_next_fingerprint")}
    grouped=_grouped_batch_from_verified_next(current,pin,native_selection,shots,worksheet["action_worksheet_fingerprint"],
        nxt,worksheet,overlays,exact)
    out=dict({k:grouped[k] for k in ("journal_fingerprint","case_count","context_count","intake_error_count",
        "missing_group_count","provisional_case_count","awaiting_review_count","snapshot_count","fresh_unavailable_count",
        "source_context_authenticated","source_freshness_authenticated","qualification_authenticated","independent_review_authenticated","best_proven")},
        protocol="goal5_pinned_window_fresh_batch_v1",capture_window_plan_fingerprint=plan_pin,
        window_fingerprint=w["window_fingerprint"],grouped_batch=grouped,append_payload=deepcopy(grouped["append_payload"]),
        source_reads=0,execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Local projection only: exact grouped/native importer and separate review remain required. For another case regenerate current pins, reuse the same asserted physical snapshot values if within the new window; never change the capture instant.")
    return dict(out,window_fresh_batch_fingerprint=_fingerprint(out))


def prepare_pipeline_recovery_window_fresh_batch(ledger_bytes,cases,journal,prior,selection,window_snapshots,*,
        expected_ledger_sha256,expected_journal_fingerprint,expected_prior_fingerprint,expected_capture_window_plan_fingerprint):
    state=_replay(ledger_bytes,cases,journal,expected_ledger_sha256,expected_journal_fingerprint)
    return _prepare_window_fresh_batch(state,prior,expected_prior_fingerprint,selection,window_snapshots,expected_capture_window_plan_fingerprint)



def _catalog_observations(observations):
    """One exact physical observation assertion per origin/URL/instant."""
    from execution_workbench_sources import _page_digest
    if not isinstance(observations,list) or not 1<=len(observations)<=sp.MAX_CASES*36:
        raise ValueError("bounded explicit observation catalog required")
    indexed={};physical=set();size=0
    for shot in observations:
        _exact_fields(shot,("origin","url","captured_at","text","text_sha256","error"))
        if not isinstance(shot["origin"],str) or not isinstance(shot["url"],str):
            raise ValueError("explicit observation origin and URL required")
        identity=(shot["origin"],shot["url"],_time(shot["captured_at"]))
        if identity in physical:raise ValueError("duplicate or conflicting catalog physical observation")
        physical.add(identity)
        body=shot["text"];err=shot["error"]
        if body is None:
            if shot["text_sha256"] is not None or not isinstance(err,str) or not err.strip() or len(err)>180:
                raise ValueError("explicit bounded unavailable catalog disposition required")
        else:
            if not isinstance(body,str) or not body.strip() or err is not None or _page_digest(body)!=shot["text_sha256"]:
                raise ValueError("exact caller catalog body digest required")
            size+=len(body.encode("utf-8"))
            if size>sp.MAX_PROJECTED_BODY_BYTES:raise ValueError("bounded distinct catalog snapshot bodies exceeded")
        indexed[(shot["origin"],shot["url"],shot["captured_at"])]=dict(observation_id=_fingerprint(shot),**deepcopy(shot))
    return indexed


def _catalog_case_assignment(worksheet,selection,indexed):
    """Derive only the exact eligible native case's required observations."""
    _exact_fields(selection,("case_id","captured_at"))
    cid=selection["case_id"]
    if not isinstance(cid,str):raise ValueError("explicit catalog case ID required")
    at=_time(selection["captured_at"])
    row=next((r for r in worksheet["cases"] if r["case_id"]==cid),None)
    native=row["native"] if row else None
    action=next((a for a in native["actions"] if a["kind"]=="IMPORT_EXACT_FRESH_SOURCE_SNAPSHOTS"),None) if native else None
    if not action or not action["append_allowed"]:raise ValueError("catalog requires explicit eligible exact fresh case")
    groups={g["url"]:g for g in worksheet["fresh_capture_groups"] if
        any(c["case_id"]==cid and c["eligible"] for c in g["consumers"])}
    if set(groups)!=set(action["exact_snapshot_urls"]):raise ValueError("incomplete exact case observation groups")
    shots=[];ids=[]
    for url in action["exact_snapshot_urls"]:
        g=groups[url]
        if at>_time(g["capture_at_most"]) or (g["capture_after_exclusive"] is not None and at<=_time(g["capture_after_exclusive"])):
            raise ValueError("catalog capture outside exact eligible consumer chronology")
        item=indexed.get((g["origin"],url,selection["captured_at"]))
        if item is None:raise ValueError("missing exact selected case observation at asserted origin/URL/time")
        ids.append(item["observation_id"])
        shots.append(dict(group_id=g["group_id"],**{k:item[k] for k in ("captured_at","text","text_sha256","error")}))
    assignment=dict(case_id=cid,captured_at=selection["captured_at"],preview_fingerprint=native["preview_fingerprint"],
        active_request_fingerprint=native["active_request_fingerprint"],exact_group_ids=[s["group_id"] for s in shots],
        observation_ids=ids)
    return assignment,shots


def _catalog_plan_from_worksheet(worksheet,choices,selections,observations,exact):
    from execution_research_pipeline import MAX_RESUMES
    if not isinstance(selections,list) or not 1<=len(selections)<=min(sp.MAX_CASES,MAX_RESUMES-(exact["event_count"] if exact else 0)):
        raise ValueError("bounded explicit catalog case sequence within remaining chain capacity required")
    indexed=_catalog_observations(observations)
    assignments=[];by_case={};used=set()
    for selection in selections:
        assignment,shots=_catalog_case_assignment(worksheet,selection,indexed)
        cid=assignment["case_id"]
        if cid in by_case:raise ValueError("catalog case sequence requires distinct explicit cases; replan same-case follow-up")
        by_case[cid]=shots;assignments.append(assignment);used.update(assignment["observation_ids"])
    if used!={i["observation_id"] for i in indexed.values()}:
        raise ValueError("catalog requires exact selected observation coverage; unreferenced assertion")
    rows=[]
    for r in worksheet["cases"]:
        n=r["native"]
        actions=[dict(kind=a["kind"],status=a["status"],append_allowed=a["append_allowed"],
            **({"batch_fingerprint":a["selection"]["batch_fingerprint"]} if "batch_fingerprint" in a.get("selection",{}) else {}))
            for a in n["actions"]] if n else []
        rows.append(dict(case_id=r["case_id"],selected=r["case_id"] in by_case,status=r["status"],error=r["error"],
            pending_question_ids=deepcopy(r["pending_question_ids"]),next_action=n["next_action"] if n else None,actions=actions))
    out=dict(protocol="goal5_pinned_recovery_observation_catalog_v1",journal_fingerprint=worksheet["journal_fingerprint"],
        prior_fingerprint=worksheet["prior_fingerprint"],action_worksheet_fingerprint=worksheet["action_worksheet_fingerprint"],
        recovery_next_fingerprint=worksheet["recovery_next_fingerprint"],choices=deepcopy(choices),selections=deepcopy(selections),
        observations=deepcopy(observations),assignments=assignments,case_actions=rows,
        distinct_observation_count=len(indexed),scoped_observation_reference_count=sum(len(a["observation_ids"]) for a in assignments),
        source_reads=0,source_context_authenticated=False,source_freshness_authenticated=False,qualification_authenticated=False,
        independent_review_authenticated=False,best_proven=False,execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="One explicit untrusted observation catalog for distinct selected fresh cases; original worksheet and all native obligations remain pinned. Case order is caller supplied; no transport or semantic review. Each selected case requires one original asserted timestamp; no re-stamping.")
    return dict(out,catalog_plan_fingerprint=_fingerprint(out)),indexed,by_case


def _catalog_context(state,prior,pin,choices):
    exact,current,chain,overlays=_fresh_prior(state,prior,pin)
    nxt=_native_next_from_replay(state,current,choices,chain=chain,overlays=overlays,retained_chain=exact)
    worksheet=_action_worksheet_from_verified_next(current,pin,nxt,overlays)
    return exact,current,chain,overlays,nxt,worksheet


def _catalog_native_batch(current,pin,choices,assignment,shots,nxt,worksheet,overlays,exact):
    sel=dict(case_id=assignment["case_id"],choices=choices,expected_next_fingerprint=nxt["recovery_next_fingerprint"])
    return _grouped_batch_from_verified_next(current,pin,sel,shots,worksheet["action_worksheet_fingerprint"],
        nxt,worksheet,overlays,exact)


def _prepare_catalog_batches(state,prior,pin,choices,selections,observations):
    exact,current,chain,overlays,nxt,worksheet=_catalog_context(state,prior,pin,choices)
    plan,_,shots=_catalog_plan_from_worksheet(worksheet,choices,selections,observations,exact)
    return _catalog_batches_from_verified_context(current,pin,choices,plan,shots,nxt,worksheet,overlays,exact)[0]


def _catalog_batches_from_verified_context(current,pin,choices,plan,shots,nxt,worksheet,overlays,exact):
    rounds=[];first_grouped=None
    for assignment in plan["assignments"]:
        grouped=_catalog_native_batch(current,pin,choices,assignment,shots[assignment["case_id"]],nxt,worksheet,overlays,exact)
        if first_grouped is None:first_grouped=grouped
        batch=grouped["native_fresh_batch"]
        rounds.append(dict(case_id=assignment["case_id"],round=deepcopy(batch["round"]),
            expected_round_fingerprint=batch["round"]["round_fingerprint"],initial_fresh_batch_fingerprint=batch["fresh_batch_fingerprint"]))
    out=dict(protocol="goal5_pinned_recovery_catalog_review_batches_v1",catalog_plan=plan,review_batches=rounds,
        journal_fingerprint=worksheet["journal_fingerprint"],case_count=worksheet["case_count"],context_count=len(rounds),
        intake_error_count=worksheet["intake_error_count"],missing_group_count=worksheet["missing_group_count"],
        provisional_case_count=worksheet["provisional_case_count"],awaiting_review_count=worksheet["awaiting_review_count"],
        held_case_count=worksheet["held_case_count"],next_error_count=worksheet["next_error_count"],
        fresh_unavailable_count=sum(len(x["round"]["collection"]["retrieval_errors"]) for x in rounds),
        source_reads=0,source_context_authenticated=False,source_freshness_authenticated=False,
        qualification_authenticated=False,independent_review_authenticated=False,best_proven=False,execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Exact per-case native collected rounds; supply distinct caller notes and each round fingerprint before ordered append. Initial native batch pin changes as the chain advances; no case review, source access, or execution authorized.")
    return dict(out,catalog_review_batches_fingerprint=_fingerprint(out)),first_grouped


def prepare_pipeline_recovery_catalog_batches(ledger_bytes,cases,journal,prior,choices,selections,observations,*,
        expected_ledger_sha256,expected_journal_fingerprint,expected_prior_fingerprint):
    state=_replay(ledger_bytes,cases,journal,expected_ledger_sha256,expected_journal_fingerprint)
    return _prepare_catalog_batches(state,prior,expected_prior_fingerprint,choices,selections,observations)


def _append_catalog_completions(state,prior,pin,catalog_plan,plan_pin,completions,*,compact=None,compact_pin=None):
    """One local exact restoration; append caller-reviewed distinct cases in order."""
    if (not isinstance(catalog_plan,dict) or catalog_plan.get("protocol")!="goal5_pinned_recovery_observation_catalog_v1" or
            catalog_plan.get("catalog_plan_fingerprint")!=plan_pin or
            _fingerprint({k:v for k,v in catalog_plan.items() if k!="catalog_plan_fingerprint"})!=plan_pin or
            catalog_plan.get("prior_fingerprint")!=pin):
        raise ValueError("exact pinned current observation catalog plan required")
    if not all(k in catalog_plan for k in ("choices","selections","observations")):
        raise ValueError("exact catalog plan inputs required")
    choices=deepcopy(catalog_plan["choices"])
    exact,current,chain,overlays,nxt,worksheet=_catalog_context(state,prior,pin,choices)
    plan,indexed,shots_by_case=_catalog_plan_from_worksheet(worksheet,choices,catalog_plan["selections"],catalog_plan["observations"],exact)
    if plan!=catalog_plan:raise ValueError("exact catalog plan replay mismatch")
    initial_grouped=None;compact_rows=None;companions=[]
    if compact is not None:
        _require_compact_catalog_pin(compact,compact_pin)
        # Exact full original compact reproduction in the same restored
        # context. Do not use a caller-pinned current projection as a round.
        full,initial_grouped=_catalog_batches_from_verified_context(current,pin,choices,plan,shots_by_case,nxt,worksheet,overlays,exact)
        if _compact_catalog_review(full,reference_fresh_bodies=compact["protocol"]==_COMPACT_CATALOG_V2)!=compact:
            raise ValueError("exact compact catalog review replay mismatch")
        compact_rows={row["case_id"]:row for row in compact["review_batches"]}
    assignments=plan["assignments"]
    if not isinstance(completions,list) or len(completions)!=len(assignments):
        raise ValueError("explicit separate review completion for every selected catalog case required")
    for assignment,completion in zip(assignments,completions,strict=True):
        common=("case_id","expected_round_fingerprint","recheck_by","separate_deadlines")
        _exact_fields(completion,common+(("notes",) if compact is None else
            ("case_window_checkpoint","expected_case_window_checkpoint_fingerprint","selections")))
        if (completion["case_id"]!=assignment["case_id"] or type(completion["separate_deadlines"]) is not bool
                or not isinstance(completion["notes" if compact is None else "selections"],list)):
            raise ValueError("exact ordered case completion and separate explicit review inputs required")
    base=exact["base_prior"] if exact else prior;base_pin=exact["base_prior_fingerprint"] if exact else pin
    events=list(exact["events"]) if exact else []
    original_event_count=len(events);prefix=exact;new_rounds=[]
    for i,(original,selection,completion) in enumerate(zip(assignments,plan["selections"],completions,strict=True)):
        if i:
            nxt=_native_next_from_replay(state,current,choices,chain=chain,overlays=overlays,retained_chain=prefix)
            worksheet=_action_worksheet_from_verified_next(current,pin,nxt,overlays)
        assignment,shots=_catalog_case_assignment(worksheet,selection,indexed)
        if assignment!=original:raise ValueError("selected catalog case scope changed; explicit replan required")
        grouped=initial_grouped if i==0 and initial_grouped is not None else _catalog_native_batch(current,pin,choices,assignment,shots,nxt,worksheet,overlays,prefix)
        batch=grouped["native_fresh_batch"];payload=grouped["append_payload"]
        if batch["round"]["round_fingerprint"]!=completion["expected_round_fingerprint"]:
            raise ValueError("exact selected case collected round fingerprint required")
        if compact is None:
            overlays,event=_append_prepared_fresh_event(batch,pin,events,overlays,payload["selection"],payload["snapshots"],
                payload["captured_at"],payload["expected_fresh_batch_fingerprint"],completion["notes"],completion["recheck_by"],completion["separate_deadlines"])
        else:
            done,notes,companion=_complete_catalog_window_checkpoint(compact_pin,compact_rows[assignment["case_id"]],batch["round"],completion)
            overlays,event=_record_verified_prepared_fresh_completion(batch,pin,events,overlays,payload["selection"],payload["snapshots"],
                payload["captured_at"],payload["expected_fresh_batch_fingerprint"],notes,completion["recheck_by"],completion["separate_deadlines"],done)
            companion.update(event_fingerprint=event["event_fingerprint"])
            companions.append(dict(companion,companion_fingerprint=_fingerprint(companion)))
        events.append(event);prefix=_retained_chain_receipt(state,base,base_pin,current,chain,events,overlays)
        pin=prefix["retained_chain_fingerprint"]
        new_rounds.append(dict(case_id=assignment["case_id"],round_fingerprint=batch["round"]["round_fingerprint"],
            fresh_batch_fingerprint=batch["fresh_batch_fingerprint"],event_fingerprint=event["event_fingerprint"],chain_fingerprint=pin))
        # Only remove this completed case from the active choices. Its exact
        # original obligations and retained waves remain in the native view.
        choices=[c for c in choices if c["case_id"]!=assignment["case_id"]]
    out=dict(protocol="goal5_pinned_recovery_catalog_completion_v1",catalog_plan_fingerprint=plan_pin,chain=prefix,
        completed_rounds=new_rounds,remaining_choices=choices,prior_event_count=original_event_count,added_event_count=len(new_rounds),
        journal_fingerprint=prefix["journal_fingerprint"],case_count=prefix["case_count"],context_count=prefix["context_count"],
        intake_error_count=prefix["intake_error_count"]+sum(x["status"]=="RECOVERY_NEXT_ERROR" for x in plan["case_actions"]),
        missing_group_count=prefix["missing_group_count"],
        provisional_case_count=prefix["provisional_case_count"],awaiting_review_count=prefix["awaiting_review_count"],
        held_case_count=sum(x["status"]=="RECOVERY_NEXT_HELD" for x in plan["case_actions"]),
        next_error_count=sum(x["status"]=="RECOVERY_NEXT_ERROR" for x in plan["case_actions"]),
        fresh_unavailable_count=sum(s["text"] is None for e in events[original_event_count:] for s in e["snapshots"]),
        source_reads=0,source_context_authenticated=False,source_freshness_authenticated=False,
        qualification_authenticated=False,independent_review_authenticated=False,best_proven=False,execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="All-or-nothing local replay and completion of explicitly reviewed distinct case rounds; no partial output or transport. Existing native event chain remains exact, each case retains separate notes and unknowns. No authorization or independent evidence.")
    ordinary=dict(out,catalog_completion_fingerprint=_fingerprint(out))
    if compact is None:return ordinary
    # Preserve ordinary chain schema exactly; window histories are explicit
    # companions, not silently substituted for native event replay.
    wrapped={k:v for k,v in ordinary.items() if k not in ("protocol","catalog_completion_fingerprint","limitation","chain","completed_rounds","remaining_choices")}
    wrapped.update(protocol="goal5_pinned_recovery_catalog_window_completion_v1",
        compact_catalog_review_fingerprint=compact_pin,catalog_completion=ordinary,window_companions=companions,
        limitation="Exact full original-root compact replay and native ordered catalog completion. Retain this companion artifact alongside the ordinary chain; ordinary event replay alone does not retain caller-declared window result/failure/context journals. Both original scope and native selection gates enforced; no independent evidence or authorization.")
    return dict(wrapped,catalog_window_completion_fingerprint=_fingerprint(wrapped))


def append_pipeline_recovery_catalog_completions(ledger_bytes,cases,journal,prior,catalog_plan,completions,*,
        expected_ledger_sha256,expected_journal_fingerprint,expected_prior_fingerprint,expected_catalog_plan_fingerprint):
    state=_replay(ledger_bytes,cases,journal,expected_ledger_sha256,expected_journal_fingerprint)
    return _append_catalog_completions(state,prior,expected_prior_fingerprint,catalog_plan,expected_catalog_plan_fingerprint,completions)


_COMPACT_CATALOG_V1="goal5_pinned_recovery_catalog_compact_review_v1"
_COMPACT_CATALOG_V2="goal5_pinned_recovery_catalog_compact_review_v2"


def _reference_catalog_bodies(projection,assignment,observations_by_key):
    """Only exact current fresh pages, never cached bodies or unavailable rows."""
    import json
    collection=projection["collection"];origin=projection["active_request"]["origin"]
    captured=collection["captured_at"];reused={r["url"] for r in collection.get("reused_pages",[])}
    assigned=set(assignment["observation_ids"]);count=0
    if captured!=assignment["captured_at"]:
        raise ValueError("exact catalog collection and assignment capture time required")
    for page in collection["pages"]:
        if page["url"] in reused:continue
        entry=observations_by_key.get((origin,page["url"],captured))
        if entry is None:continue
        index,identity,shot=entry
        if (identity not in assigned or shot["error"] is not None or
                shot["text"]!=page["text"] or shot["text_sha256"]!=page["text_sha256"]):
            continue
        replacement={k:v for k,v in page.items() if k!="text"}
        replacement["text_reference"]=dict(observation_index=index,observation_id=identity)
        # Avoid inflating short inline bodies. Measure the serialized field
        # representation itself, not predicted human work or acquisition cost.
        size=lambda x:len(json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode("utf-8"))
        if size(replacement)<size(page):
            page.clear();page.update(replacement);count+=1
    return count


def _compact_catalog_review(full,*,reference_fresh_bodies=False):
    """Current review material only; exact retained waves remain in the pinned prior."""
    if type(reference_fresh_bodies) is not bool:raise ValueError("explicit boolean catalog reference mode required")
    rows=[];reference_count=0
    plan=full["catalog_plan"]
    assignments={a["case_id"]:a for a in plan["assignments"]}
    by_key={(s["origin"],s["url"],s["captured_at"]):(i,_fingerprint(s),s) for i,s in enumerate(plan["observations"])} if reference_fresh_bodies else {}
    for batch in full["review_batches"]:
        native=batch["round"];waves=native["prior_waves"]
        projection={k:deepcopy(v) for k,v in native.items() if k!="prior_waves"}
        if reference_fresh_bodies:
            reference_count+=_reference_catalog_bodies(projection,assignments[batch["case_id"]],by_key)
        rows.append(dict(case_id=batch["case_id"],expected_round_fingerprint=batch["expected_round_fingerprint"],
            initial_fresh_batch_fingerprint=batch["initial_fresh_batch_fingerprint"],
            current_round_projection=projection,prior_waves_reference=dict(wave_count=len(waves),history_fingerprint=_fingerprint(waves))))
    out={k:deepcopy(v) for k,v in full.items() if k not in ("protocol","review_batches","catalog_review_batches_fingerprint","limitation")}
    out.update(protocol=_COMPACT_CATALOG_V1,review_batches=rows,
        full_catalog_review_batches_fingerprint=full["catalog_review_batches_fingerprint"],
        limitation="Current round projection only, not a native collected round. Full prior waves require exact original ledger, journal and prior receipt. Current source bodies, review associations and unknowns remain intact. Reconstruct and verify full native rounds when historical context is needed. No source access, authentication or execution authority.")
    if reference_fresh_bodies:
        out.update(protocol=_COMPACT_CATALOG_V2,current_body_reference_count=reference_count,
            limitation="Current round projection only, not a native collected round. Exact selected fresh bodies may be referenced by catalog observation index and ID; resolve using the same receipt. Cached bodies, unavailable dispositions, review associations and unknowns remain intact. Full prior waves require exact original ledger, journal and prior receipt; expand for exact native replay. No source access, authentication or execution authority.")
    return dict(out,compact_catalog_review_fingerprint=_fingerprint(out))


def _prepare_compact_catalog_review(state,prior,pin,choices,selections,observations,*,reference_fresh_bodies=False):
    return _compact_catalog_review(_prepare_catalog_batches(state,prior,pin,choices,selections,observations),reference_fresh_bodies=reference_fresh_bodies)


def prepare_pipeline_recovery_compact_catalog_review(ledger_bytes,cases,journal,prior,choices,selections,observations,*,
        expected_ledger_sha256,expected_journal_fingerprint,expected_prior_fingerprint,reference_fresh_bodies=False):
    """Optional smaller private review handoff; default v1 retains inline current bodies."""
    state=_replay(ledger_bytes,cases,journal,expected_ledger_sha256,expected_journal_fingerprint)
    return _prepare_compact_catalog_review(state,prior,expected_prior_fingerprint,choices,selections,observations,reference_fresh_bodies=reference_fresh_bodies)


def _require_compact_catalog_pin(compact,compact_pin):
    if (not isinstance(compact,dict) or compact.get("protocol") not in (_COMPACT_CATALOG_V1,_COMPACT_CATALOG_V2)
            or compact.get("compact_catalog_review_fingerprint")!=compact_pin
            or _fingerprint({k:v for k,v in compact.items() if k!="compact_catalog_review_fingerprint"})!=compact_pin):
        raise ValueError("exact pinned compact catalog review required")


def _current_catalog_context(compact,compact_pin):
    """Validate and index only invocation-local caller-pinned current catalog input."""
    _require_compact_catalog_pin(compact,compact_pin)
    plan=compact.get("catalog_plan")
    if (not isinstance(plan,dict) or plan.get("protocol")!="goal5_pinned_recovery_observation_catalog_v1"
            or plan.get("catalog_plan_fingerprint")!=_fingerprint({k:v for k,v in plan.items() if k!="catalog_plan_fingerprint"})):
        raise ValueError("exact compact catalog plan required")
    try:
        raw_rows=compact["review_batches"];raw_assignments=plan["assignments"];selections=plan["selections"]
        if (not isinstance(raw_rows,list) or not isinstance(raw_assignments,list) or not isinstance(selections,list)
                or not 1<=len(raw_rows)<=sp.MAX_CASES or len(raw_rows)!=len(raw_assignments) or len(raw_rows)!=len(selections)):
            raise ValueError("bounded exact selected catalog review cases required")
        rows={};assignments={}
        for row,assignment,selection in zip(raw_rows,raw_assignments,selections,strict=True):
            cid=row["case_id"]
            if (not isinstance(cid,str) or not cid or cid in rows or assignment["case_id"]!=cid
                    or selection["case_id"]!=cid or selection["captured_at"]!=assignment["captured_at"]):
                raise ValueError("exact ordered distinct catalog review cases required")
            rows[cid]=row;assignments[cid]=assignment
        # Validate whole bounded physical assertion set once; resolve IDs using
        # that exact verified index, rather than rehashing shared bodies per case.
        raw_observations=plan["observations"];indexed=_catalog_observations(raw_observations)
        observations=[(s,indexed[(s["origin"],s["url"],s["captured_at"])]["observation_id"]) for s in raw_observations]
        all_ids={i for _,i in observations};used=set()
        for assignment in assignments.values():
            ids=assignment["observation_ids"]
            if not isinstance(ids,list) or not ids or len(set(ids))!=len(ids) or not set(ids)<=all_ids:
                raise ValueError("exact unique scoped catalog observation assignments required")
            used.update(ids)
        if used!=all_ids:raise ValueError("exact selected catalog observation coverage required")
    except (TypeError,KeyError,IndexError,AttributeError) as exc:
        raise ValueError("invalid compact catalog review context") from exc
    return rows,assignments,observations,{identity:shot for shot,identity in observations}


def _materialize_catalog_current_case(compact,case_id,compact_pin,context,*,window_options=None,checkpoint_selection=None):
    from execution_workbench_sources import _page_digest,review as validate_current_collection
    rows,assignments,observations,by_id=context
    if case_id not in rows:raise ValueError("explicit unique selected catalog case required")
    try:
        row=rows[case_id];assignment=assignments[case_id];projection=deepcopy(row["current_round_projection"])
        request=projection["active_request"];collection=projection["collection"]
        if (_fingerprint(request)!=assignment["active_request_fingerprint"] or collection["captured_at"]!=assignment["captured_at"]
                or projection["round_fingerprint"]!=row["expected_round_fingerprint"] or "prior_waves" in projection
                or compact.get("execution_authorized") is not False or projection.get("execution_authorized") is not False
                or projection.get("source_context_authenticated") is not False or projection.get("independent_review_authenticated") is not False):
            raise ValueError("exact scoped current catalog review projection required")
        reused={r["url"] for r in collection.get("reused_pages",[])}
        assigned=set(assignment["observation_ids"])
        seen=set()
        for page in collection["pages"]:
            if page["url"] in seen:raise ValueError("duplicate current catalog page")
            seen.add(page["url"])
            if "text_reference" not in page:
                _exact_fields(page,("url","text","text_sha256"))
                if not isinstance(page["text"],str) or _page_digest(page["text"])!=page["text_sha256"]:
                    raise ValueError("inline current source body identity mismatch")
                continue
            _exact_fields(page,("url","text_sha256","text_reference"))
            ref=page["text_reference"];_exact_fields(ref,("observation_index","observation_id"))
            i=ref["observation_index"]
            if (compact["protocol"]!=_COMPACT_CATALOG_V2 or type(i) is not int or not 0<=i<len(observations)
                    or page["url"] in reused):
                raise ValueError("exact fresh catalog reference required")
            shot,identity=observations[i]
            if (identity!=ref["observation_id"] or identity not in assigned or shot["origin"]!=request["origin"]
                    or shot["url"]!=page["url"] or shot["captured_at"]!=collection["captured_at"]
                    or shot["error"] is not None or shot["text"] is None or shot["text_sha256"]!=page["text_sha256"]):
                raise ValueError("catalog reference outside exact current scoped observation")
            page.pop("text_reference");page["text"]=shot["text"]
        # Every assigned fresh observation must correspond to this exact
        # collection, not just to a referenced long body. In particular a
        # swapped inline success/unavailable assertion cannot pass the local
        # gate merely because the overall catalog still has exact union coverage.
        scoped={}
        for identity in assigned:
            shot=by_id[identity]
            if (shot["origin"]!=request["origin"] or shot["captured_at"]!=collection["captured_at"]
                    or shot["url"] in scoped or shot["url"] in reused):
                raise ValueError("catalog assignment outside exact current scope")
            scoped[shot["url"]]=shot
        fresh={p["url"]:p for p in collection["pages"] if p["url"] not in reused}
        errors={e["url"]:e["error"] for e in collection["retrieval_errors"]}
        if set(scoped)!=set(fresh)|set(errors):
            raise ValueError("catalog assignment lacks exact current fresh disposition coverage")
        for url,shot in scoped.items():
            if url in fresh:
                page=fresh[url]
                if shot["error"] is not None or shot["text"]!=page["text"] or shot["text_sha256"]!=page["text_sha256"]:
                    raise ValueError("catalog assignment differs from exact current source body")
            elif shot["text"] is not None or shot["error"]!=errors[url]:
                raise ValueError("catalog assignment differs from exact current unavailable disposition")
        # Reuse the native deterministic route/collection gate after hydration.
        # Do not admit any semantic notes or claim the omitted root was replayed.
        if window_options is not None:
            from execution_workbench_sources import plan_review_windows
            # Native planning already performs the same deterministic empty
            # review gate. Do not validate the collection a second time.
            worksheet=plan_review_windows(request,projection["directives"],collection,
                expected_fingerprint=collection["collection_fingerprint"],require_reconcilable=True,**window_options)
            return dict(case_id=case_id,expected_round_fingerprint=row["expected_round_fingerprint"],
                prior_waves_reference=deepcopy(row["prior_waves_reference"]),worksheet=worksheet)
        if checkpoint_selection is not None:
            # The native checkpoint API replays collection scope and all
            # result/failure/context dispositions; avoid a duplicate review.
            return _update_catalog_case_window_checkpoint(compact_pin,row,projection,checkpoint_selection)
        validate_current_collection(request,projection["directives"],collection,[],expected_fingerprint=collection["collection_fingerprint"])
    except (TypeError,KeyError,IndexError,AttributeError) as exc:
        raise ValueError("invalid compact catalog review projection") from exc
    return dict(protocol="goal5_compact_catalog_current_case_projection_v1",case_id=case_id,
        compact_catalog_review_fingerprint=compact_pin,
        expected_round_fingerprint=row["expected_round_fingerprint"],prior_waves_reference=deepcopy(row["prior_waves_reference"]),
        current_round_projection=projection,source_reads=0,source_context_authenticated=False,source_freshness_authenticated=False,
        qualification_authenticated=False,independent_review_authenticated=False,best_proven=False,execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Caller-pinned current projection with exact local body references resolved; original root and full native round have not been replayed. Use expand for full replay, not this projection as a native completion.")



def materialize_catalog_review_current_case(compact,case_id,*,expected_compact_catalog_review_fingerprint):
    """Resolve one current review projection locally. This does not verify the original root."""
    if not isinstance(case_id,str) or not case_id:raise ValueError("explicit selected catalog case ID required")
    context=_current_catalog_context(compact,expected_compact_catalog_review_fingerprint)
    return _materialize_catalog_current_case(compact,case_id,expected_compact_catalog_review_fingerprint,context)


def materialize_catalog_review_current_cases(compact,case_ids,*,expected_compact_catalog_review_fingerprint):
    """One exact caller-pinned validation, explicit ordered subset, separate native current gates."""
    if (not isinstance(case_ids,list) or not 1<=len(case_ids)<=sp.MAX_CASES
            or any(not isinstance(cid,str) or not cid for cid in case_ids) or len(set(case_ids))!=len(case_ids)):
        raise ValueError("bounded distinct explicit catalog case IDs required")
    pin=expected_compact_catalog_review_fingerprint
    context=_current_catalog_context(compact,pin)
    if not set(case_ids)<=context[0].keys():raise ValueError("explicit selected catalog case IDs required")
    results=[_materialize_catalog_current_case(compact,cid,pin,context) for cid in case_ids]
    out=dict(protocol="goal5_compact_catalog_current_case_batch_projection_v1",
        compact_catalog_review_fingerprint=pin,selected_case_ids=deepcopy(case_ids),cases=results,
        unrequested_case_ids=[cid for cid in context[0] if cid not in case_ids],materialized_case_count=len(results),
        source_reads=0,source_context_authenticated=False,source_freshness_authenticated=False,qualification_authenticated=False,
        independent_review_authenticated=False,best_proven=False,execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="All-or-nothing local materialization of explicitly selected current case projections. Each has a separate native collection/route check; no semantic notes, original root replay, case completion or execution. Unrequested case projections remain unmaterialized.")
    return dict(out,current_case_batch_fingerprint=_fingerprint(out))


def plan_catalog_current_review_windows(compact,case_windows,*,expected_compact_catalog_review_fingerprint,max_chars,overlap_chars):
    """Explicit bounded current text tasks for selected cases; no root or semantic completion."""
    if (not isinstance(case_windows,list) or not 1<=len(case_windows)<=sp.MAX_CASES
            or type(max_chars) is not int or not 32<=max_chars<=65536
            or type(overlap_chars) is not int or not 0<=overlap_chars<=max_chars//2):
        raise ValueError("bounded explicit catalog review window selection required")
    ids=[];total=0
    for selected in case_windows:
        _exact_fields(selected,("case_id","start_window","max_windows"))
        cid=selected["case_id"];start=selected["start_window"];limit=selected["max_windows"]
        if (not isinstance(cid,str) or not cid or cid in ids or type(start) is not int or start<0
                or type(limit) is not int or not 1<=limit<=128):
            raise ValueError("distinct explicit catalog cases and bounded window cursors required")
        ids.append(cid);total+=limit
    if total>128:raise ValueError("at most 128 requested review windows across selected cases")
    if max_chars*total>sp.MAX_PROJECTED_BODY_BYTES:
        raise ValueError("bounded selected review window text budget exceeded")
    pin=expected_compact_catalog_review_fingerprint
    context=_current_catalog_context(compact,pin)
    if not set(ids)<=context[0].keys():raise ValueError("explicit selected catalog case IDs required")
    cases=[]
    for selected in case_windows:
        options=dict(max_chars=max_chars,overlap_chars=overlap_chars,start_window=selected["start_window"],max_windows=selected["max_windows"])
        cases.append(_materialize_catalog_current_case(compact,selected["case_id"],pin,context,window_options=options))
    out=dict(protocol="goal5_compact_catalog_current_review_windows_v1",
        compact_catalog_review_fingerprint=pin,selected_case_ids=ids,case_windows=deepcopy(case_windows),
        max_chars=max_chars,overlap_chars=overlap_chars,case_worksheets=cases,
        unrequested_case_ids=[cid for cid in context[0] if cid not in ids],
        returned_window_count=sum(len(row["worksheet"]["windows"]) for row in cases),
        source_reads=0,source_context_authenticated=False,source_freshness_authenticated=False,
        qualification_authenticated=False,independent_review_authenticated=False,best_proven=False,execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Bounded local current source text worksheets; exact original round pins and separate native associations, missing and unassigned tasks, omitted windows and cursors retained. No semantic notes or original root replay. Character/serialized payload bounds are not token, human, or commercial outcome measures. Full native round and ordinary review gates required for completion.")
    return dict(out,catalog_current_review_windows_fingerprint=_fingerprint(out))


def _catalog_case_window_checkpoint(compact_pin,row,native):
    out=dict(protocol="goal5_compact_catalog_current_case_window_checkpoint_v1",
        compact_catalog_review_fingerprint=compact_pin,case_id=row["case_id"],
        expected_round_fingerprint=row["expected_round_fingerprint"],
        prior_waves_reference=deepcopy(row["prior_waves_reference"]),native_checkpoint=native,
        source_reads=0,source_context_authenticated=False,source_freshness_authenticated=False,
        qualification_authenticated=False,independent_review_authenticated=False,best_proven=False,
        execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Caller-pinned local current-window progress only; original root and full native round have not been replayed. Native checkpoint preserves exact partial results, failures, repair and context obligations; original full-round gate required for evidence admission.")
    return dict(out,case_window_checkpoint_fingerprint=_fingerprint(out))


def _update_catalog_case_window_checkpoint(compact_pin,row,projection,selection):
    from execution_workbench_review_recovery_checkpoint import start_window_recovery_checkpoint,append_window_recovery_checkpoint
    if selection["expected_round_fingerprint"]!=row["expected_round_fingerprint"]:
        raise ValueError("exact selected catalog current round fingerprint required")
    request,directives,collection=(projection[k] for k in ("active_request","directives","collection"))
    if selection["operation"]=="START":
        options=selection["options"]
        if not isinstance(options,dict) or options.get("expected_fingerprint")!=collection["collection_fingerprint"]:
            raise ValueError("exact selected catalog current collection fingerprint required")
        native=start_window_recovery_checkpoint(request,directives,collection,options=options,batch=selection["batch"])
    else:
        prior=selection["prior_case_checkpoint"]
        if (not isinstance(prior,dict) or not isinstance(prior.get("native_checkpoint"),dict)
                or prior.get("case_window_checkpoint_fingerprint")!=selection["expected_case_window_checkpoint_fingerprint"]
                or _catalog_case_window_checkpoint(compact_pin,row,prior["native_checkpoint"])!=prior):
            raise ValueError("exact prior case-bound current window checkpoint required")
        old=prior["native_checkpoint"]
        # Native append replays the whole previous receipt even for identical
        # batches; the case wrapper is never a substitute for that proof.
        native=append_window_recovery_checkpoint(request,directives,collection,checkpoint=old,
            expected_checkpoint_fingerprint=old["checkpoint_fingerprint"],batch=selection["batch"])
    return _catalog_case_window_checkpoint(compact_pin,row,native)


def update_catalog_current_window_checkpoints(compact,case_updates,*,expected_compact_catalog_review_fingerprint):
    """Start or append explicit selected-case native window checkpoints locally."""
    if not isinstance(case_updates,list) or not 1<=len(case_updates)<=sp.MAX_CASES:
        raise ValueError("bounded explicit catalog window checkpoint updates required")
    ids=[];total_delta_rows=0
    for selected in case_updates:
        if not isinstance(selected,dict) or selected.get("operation") not in ("START","APPEND"):
            raise ValueError("explicit START or APPEND catalog window operation required")
        common=("operation","case_id","expected_round_fingerprint","batch")
        _exact_fields(selected,common+ (("options",) if selected["operation"]=="START" else
            ("prior_case_checkpoint","expected_case_window_checkpoint_fingerprint")))
        cid=selected["case_id"]
        if not isinstance(cid,str) or not cid or cid in ids:
            raise ValueError("distinct explicit catalog window checkpoint case IDs required")
        ids.append(cid)
        batch=selected["batch"]
        if not isinstance(batch,dict) or any(not isinstance(v,list) for v in batch.values()):
            raise ValueError("explicit native window checkpoint delta lists required")
        total_delta_rows+=sum(map(len,batch.values()))
    # Bound invocation-wide new work; native per-case limits and exact history
    # replay remain mandatory. No truncation or implicit dropped results.
    if total_delta_rows>8192:
        raise ValueError("bounded catalog window checkpoint aggregate delta exceeded")
    pin=expected_compact_catalog_review_fingerprint
    context=_current_catalog_context(compact,pin)
    if not set(ids)<=context[0].keys():raise ValueError("explicit selected catalog case IDs required")
    cases=[_materialize_catalog_current_case(compact,selected["case_id"],pin,context,checkpoint_selection=selected)
        for selected in case_updates]
    out=dict(protocol="goal5_compact_catalog_current_window_checkpoints_v1",
        compact_catalog_review_fingerprint=pin,selected_case_ids=ids,
        case_updates=[dict(case_id=s["case_id"],operation=s["operation"]) for s in case_updates],
        case_checkpoints=cases,unrequested_case_ids=[cid for cid in context[0] if cid not in ids],
        source_reads=0,source_context_authenticated=False,source_freshness_authenticated=False,
        qualification_authenticated=False,independent_review_authenticated=False,best_proven=False,
        execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="All-or-nothing local selected-case updates; each native checkpoint uses original exact collection scope and retained raw history. Unrequested case checkpoints are not projected; retain them separately. Original full-root and independent evidence gates unchanged.")
    return dict(out,catalog_window_checkpoints_fingerprint=_fingerprint(out))


def _complete_catalog_window_checkpoint(compact_pin,row,round_,completion):
    from execution_workbench_review_recovery_checkpoint import _assemble,_verify_checkpoint
    from execution_workbench_review_recovery_completion import _receipt
    from execution_workbench_round import complete_window_review_round
    wrapper=completion["case_window_checkpoint"]
    if (not isinstance(wrapper,dict) or not isinstance(wrapper.get("native_checkpoint"),dict)
            or wrapper.get("case_window_checkpoint_fingerprint")!=completion["expected_case_window_checkpoint_fingerprint"]
            or _catalog_case_window_checkpoint(compact_pin,row,wrapper["native_checkpoint"])!=wrapper):
        raise ValueError("exact case-bound window checkpoint required for original completion")
    old=wrapper["native_checkpoint"]
    native=_verify_checkpoint(round_["active_request"],round_["directives"],round_["collection"],old,old["checkpoint_fingerprint"])
    raw,_=_assemble(native["batches"]);options=native["options"];progress=native["recovery"]["canonical_progress"]
    done=complete_window_review_round(round_,raw["results"],completion["selections"],
        expected_round_fingerprint=completion["expected_round_fingerprint"],expected_progress_fingerprint=progress["progress_fingerprint"],
        max_chars=options["max_chars"],overlap_chars=options["overlap_chars"],max_next_windows=options["max_next_windows"],
        next_policy=options.get("next_policy","ORDERED"),context_resolutions=raw["context_resolutions"],
        recheck_by=completion["recheck_by"],separate_deadlines=completion["separate_deadlines"])
    window_receipt=done.pop("window_review_receipt")
    companion=dict(case_id=row["case_id"],expected_round_fingerprint=row["expected_round_fingerprint"],
        compact_catalog_review_fingerprint=compact_pin,case_window_checkpoint_fingerprint=wrapper["case_window_checkpoint_fingerprint"],
        window_review_receipt=window_receipt,window_recovery_receipt=_receipt(native,round_,window_receipt))
    return done,window_receipt["notes"],companion


def _append_catalog_window_completions(state,prior,pin,compact,compact_pin,completions):
    _require_compact_catalog_pin(compact,compact_pin)
    plan=compact.get("catalog_plan")
    if not isinstance(plan,dict):raise ValueError("exact compact catalog plan required")
    return _append_catalog_completions(state,prior,pin,plan,plan.get("catalog_plan_fingerprint"),completions,
        compact=compact,compact_pin=compact_pin)


def append_pipeline_recovery_catalog_window_completions(ledger_bytes,cases,journal,prior,compact,completions,*,
        expected_ledger_sha256,expected_journal_fingerprint,expected_prior_fingerprint,expected_compact_catalog_review_fingerprint):
    """Replay the full original compact and safe native window selection into the ordinary chain."""
    state=_replay(ledger_bytes,cases,journal,expected_ledger_sha256,expected_journal_fingerprint)
    return _append_catalog_window_completions(state,prior,expected_prior_fingerprint,compact,expected_compact_catalog_review_fingerprint,completions)


def _replay_catalog_window_completion(state,prior,pin,compact,compact_pin,artifact,artifact_pin):
    """Reconstruct completion inputs from retained native companions and replay the exact root."""
    _require_compact_catalog_pin(compact,compact_pin)
    try:
        if (not isinstance(artifact,dict) or artifact.get("protocol")!="goal5_pinned_recovery_catalog_window_completion_v1"
                or artifact.get("compact_catalog_review_fingerprint")!=compact_pin
                or artifact.get("catalog_window_completion_fingerprint")!=artifact_pin
                or _fingerprint({k:v for k,v in artifact.items() if k!="catalog_window_completion_fingerprint"})!=artifact_pin):
            raise ValueError("exact pinned combined catalog window completion required")
        rows=compact["review_batches"];companions=artifact["window_companions"]
        ordinary=artifact["catalog_completion"];rounds=ordinary["completed_rounds"];events=ordinary["chain"]["events"]
        start=ordinary["prior_event_count"];count=ordinary["added_event_count"]
        if (not all(isinstance(x,list) for x in (rows,companions,rounds,events))
                or type(start) is not int or type(count) is not int or start<0
                or not 1<=count<=sp.MAX_CASES or len(rows)!=count or len(companions)!=count
                or len(rounds)!=count or len(events)!=start+count):
            raise ValueError("bounded exact retained catalog window event scope required")
        completions=[]
        for row,companion,completed,event in zip(rows,companions,rounds,events[start:],strict=True):
            if (companion["case_id"]!=row["case_id"] or completed["case_id"]!=row["case_id"]
                    or companion["event_fingerprint"]!=event["event_fingerprint"]
                    or completed["event_fingerprint"]!=event["event_fingerprint"]
                    or companion["expected_round_fingerprint"]!=row["expected_round_fingerprint"]
                    or completed["round_fingerprint"]!=row["expected_round_fingerprint"]):
                raise ValueError("exact retained case round event binding required")
            native=companion["window_recovery_receipt"]["checkpoint"]
            wrapper=_catalog_case_window_checkpoint(compact_pin,row,native)
            if wrapper["case_window_checkpoint_fingerprint"]!=companion["case_window_checkpoint_fingerprint"]:
                raise ValueError("exact retained case window checkpoint binding required")
            completions.append(dict(case_id=row["case_id"],expected_round_fingerprint=row["expected_round_fingerprint"],
                case_window_checkpoint=wrapper,expected_case_window_checkpoint_fingerprint=wrapper["case_window_checkpoint_fingerprint"],
                selections=companion["window_review_receipt"]["selections"],recheck_by=event["recheck_by"],separate_deadlines=event["separate_deadlines"]))
        replayed=_append_catalog_window_completions(state,prior,pin,compact,compact_pin,completions)
        if replayed!=artifact:
            raise ValueError("exact combined catalog window completion replay mismatch")
        return replayed
    except (TypeError,KeyError,IndexError,AttributeError) as exc:
        raise ValueError("malformed retained catalog window completion") from exc


def replay_pipeline_recovery_catalog_window_completion(ledger_bytes,cases,journal,prior,compact,artifact,*,
        expected_ledger_sha256,expected_journal_fingerprint,expected_prior_fingerprint,
        expected_compact_catalog_review_fingerprint,expected_catalog_window_completion_fingerprint):
    """Independently replay the retained combined artifact, not merely its ordinary event chain."""
    state=_replay(ledger_bytes,cases,journal,expected_ledger_sha256,expected_journal_fingerprint)
    return _replay_catalog_window_completion(state,prior,expected_prior_fingerprint,compact,expected_compact_catalog_review_fingerprint,
        artifact,expected_catalog_window_completion_fingerprint)


def verify_pipeline_recovery_catalog_window_descendant(ledger_bytes,cases,journal,prior,compact,artifact,descendant,*,
        expected_ledger_sha256,expected_journal_fingerprint,expected_prior_fingerprint,
        expected_compact_catalog_review_fingerprint,expected_catalog_window_completion_fingerprint,expected_descendant_chain_fingerprint):
    """Verify the original companion scope and a later ordinary native chain without losing history."""
    state=_replay(ledger_bytes,cases,journal,expected_ledger_sha256,expected_journal_fingerprint)
    original=_replay_catalog_window_completion(state,prior,expected_prior_fingerprint,compact,
        expected_compact_catalog_review_fingerprint,artifact,expected_catalog_window_completion_fingerprint)
    prefix=original["catalog_completion"]["chain"]
    if (not isinstance(descendant,dict) or not isinstance(descendant.get("events"),list)
            or len(descendant["events"])<=len(prefix["events"])
            or descendant["events"][:len(prefix["events"])]!=prefix["events"]
            or descendant.get("base_prior")!=prefix["base_prior"]
            or descendant.get("base_prior_fingerprint")!=prefix["base_prior_fingerprint"]):
        raise ValueError("exact original native chain prefix and strictly later descendant required")
    replayed=_replay_retained_chain(state,descendant,expected_descendant_chain_fingerprint)
    out=dict(protocol="goal5_verified_catalog_window_descendant_v1",
        original_catalog_window_completion_fingerprint=expected_catalog_window_completion_fingerprint,
        original_chain_fingerprint=prefix["retained_chain_fingerprint"],original_event_count=len(prefix["events"]),
        original_companion_count=len(original["window_companions"]),
        descendant_event_count=len(replayed["chain"]["events"]),descendant_chain_fingerprint=expected_descendant_chain_fingerprint,
        retained_chain_replay=replayed,source_reads=0,source_context_authenticated=False,source_freshness_authenticated=False,
        qualification_authenticated=False,independent_review_authenticated=False,best_proven=False,execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Full original combined replay and full native descendant replay; only the original companion history is verified. Later events retain ordinary native history, not independent source authentication or later window companions. Retain original combined receipt separately.")
    return dict(out,catalog_window_descendant_fingerprint=_fingerprint(out))


def _expand_compact_catalog_review(state,prior,pin,compact,compact_pin):
    _require_compact_catalog_pin(compact,compact_pin)
    plan=compact.get("catalog_plan")
    if not isinstance(plan,dict) or plan.get("prior_fingerprint")!=pin or not all(k in plan for k in ("choices","selections","observations")):
        raise ValueError("exact original catalog and prior required")
    full=_prepare_catalog_batches(state,prior,pin,plan["choices"],plan["selections"],plan["observations"])
    if _compact_catalog_review(full,reference_fresh_bodies=compact["protocol"]==_COMPACT_CATALOG_V2)!=compact:
        raise ValueError("exact compact catalog review replay mismatch")
    return full


def expand_pipeline_recovery_compact_catalog_review(ledger_bytes,cases,journal,prior,compact,*,
        expected_ledger_sha256,expected_journal_fingerprint,expected_prior_fingerprint,expected_compact_catalog_review_fingerprint):
    """Reconstruct the original byte-equivalent native review from exact roots."""
    state=_replay(ledger_bytes,cases,journal,expected_ledger_sha256,expected_journal_fingerprint)
    return _expand_compact_catalog_review(state,prior,expected_prior_fingerprint,compact,expected_compact_catalog_review_fingerprint)


def _grouped_search_manifest_from_next(prior_pin,nxt,*,common_captured_at=None):
    """Exact native demands; optional single asserted capture compatible with all cutoffs."""
    common_at=_time(common_captured_at) if common_captured_at is not None else None
    groups={};consumers=[]
    for row in nxt["cases"]:
        pv=row["preview"]
        if pv is None or pv["next_action"]!="IMPORT_EXACT_SEARCH_RESULT":continue
        if not nxt.get("retained_append_allowed",True):continue
        req=pv["active_request"]; qp=pv["query_plan"]
        if common_at is not None and common_at>_time(req["as_of"]):
            raise ValueError("common capture postdates assessment cutoff")
        for q in qp["queries"]:
            identity=(dict(origin=req["origin"],as_of=req["as_of"],kind=q["kind"],phrase=q["phrase"])
                if common_at is None else dict(origin=req["origin"],common_captured_at=common_captured_at,kind=q["kind"],phrase=q["phrase"]))
            gid=_fingerprint(identity)
            g=groups.setdefault(gid,dict(group_id=gid,**identity,consumers=[]))
            consumer=dict(case_id=row["case_id"],preview_fingerprint=pv["preview_fingerprint"],
                query_plan_fingerprint=qp["query_plan_fingerprint"],query=deepcopy(q))
            if common_at is not None:consumer["assessment_as_of"]=req["as_of"]
            g["consumers"].append(consumer);consumers.append(consumer)
    out=dict(protocol="goal5_pinned_recovery_grouped_search_manifest_v1",prior_fingerprint=prior_pin,
        recovery_next_fingerprint=nxt["recovery_next_fingerprint"],journal_fingerprint=nxt["journal_fingerprint"],
        groups=list(groups.values()),consumer_query_count=len(consumers),physical_group_count=len(groups),
        case_dispositions=[dict(case_id=row["case_id"],status=row["status"],error=row["error"],
            next_action=row["preview"]["next_action"] if row["preview"] is not None else None,
            pending_question_ids=deepcopy(row["pending_question_ids"])) for row in nxt["cases"]],
        source_reads=0,source_context_authenticated=False,search_freshness_authenticated=False,
        execution_authorized=False,authority=NOT_AUTHORIZED)
    if common_at is not None:
        out.update(protocol="goal5_pinned_recovery_grouped_common_capture_manifest_v1",common_captured_at=common_captured_at)
    return dict(out,grouped_search_manifest_fingerprint=_fingerprint(out))


def prepare_pipeline_recovery_grouped_search_manifest(ledger_bytes,cases,journal,prior,choices,*,expected_ledger_sha256,
        expected_journal_fingerprint,expected_prior_fingerprint,common_captured_at=None):
    """Group only explicit identical origin/cutoff/kind/phrase native demands."""
    state=_replay(ledger_bytes,cases,journal,expected_ledger_sha256,expected_journal_fingerprint)
    return _prepare_grouped_search_manifest(state,prior,choices,expected_prior_fingerprint=expected_prior_fingerprint,common_captured_at=common_captured_at)


def _prepare_grouped_search_manifest(state,prior,choices,*,expected_prior_fingerprint,common_captured_at=None):
    exact,current,chain,overlays=_fresh_prior(state,prior,expected_prior_fingerprint)
    nxt=_native_next_from_replay(state,current,choices,chain=chain,overlays=overlays,retained_chain=exact)
    return _grouped_search_manifest_from_next(expected_prior_fingerprint,nxt,common_captured_at=common_captured_at)


def apply_pipeline_recovery_grouped_search_snapshots(ledger_bytes,cases,journal,prior,choices,manifest,observations,*,
        expected_ledger_sha256,expected_journal_fingerprint,expected_prior_fingerprint,expected_manifest_fingerprint,captured_at,common_captured_at=None):
    """Fan asserted literal observations into exact native untrusted search receipts and reroute."""
    state=_replay(ledger_bytes,cases,journal,expected_ledger_sha256,expected_journal_fingerprint)
    return _apply_grouped_search_snapshots(state,prior,choices,manifest,observations,expected_prior_fingerprint=expected_prior_fingerprint,
            expected_manifest_fingerprint=expected_manifest_fingerprint,captured_at=captured_at,common_captured_at=common_captured_at)


def _apply_grouped_search_snapshots(state,prior,choices,manifest,observations,*,expected_prior_fingerprint,
        expected_manifest_fingerprint,captured_at,common_captured_at=None):
    from execution_workbench_queries import _normalized_search_row,_search_result_from_rows
    exact,current,chain,overlays=_fresh_prior(state,prior,expected_prior_fingerprint)
    nxt=_native_next_from_replay(state,current,choices,chain=chain,overlays=overlays,retained_chain=exact)
    rebuilt=_grouped_search_manifest_from_next(expected_prior_fingerprint,nxt,common_captured_at=common_captured_at)
    if rebuilt!=manifest or rebuilt["grouped_search_manifest_fingerprint"]!=expected_manifest_fingerprint or not rebuilt["groups"]:
        raise ValueError("exact nonempty current grouped search manifest required")
    groups={g["group_id"]:g for g in rebuilt["groups"]}
    if not isinstance(observations,dict) or set(observations)!=set(groups):
        raise ValueError("one exact observation per grouped search required")
    normalized={}
    for gid,observation in observations.items():
        if isinstance(observation,list):
            normalized[gid]=(observation,None)
        else:
            _exact_fields(observation,("rows","error"))
            rows,error=observation["rows"],observation["error"]
            if not isinstance(rows,list) or not isinstance(error,str) or not error.strip() or len(error)>180:
                raise ValueError("explicit bounded pre-normalized search diagnostic and raw row list required")
            normalized[gid]=(rows,error)
    at=_time(captured_at)
    if common_captured_at is None:
        if any(at>_time(g["as_of"]) for g in groups.values()):raise ValueError("grouped search observation postdates assessment cutoff")
    else:
        if captured_at!=common_captured_at:raise ValueError("exact agreed common capture timestamp required")
        if any(at>_time(c["assessment_as_of"]) for g in groups.values() for c in g["consumers"]):
            raise ValueError("grouped search observation postdates assessment cutoff")
    # One caller assertion for the physical capture batch. No transport,
    # provider acquisition, refresh credential, or qualification is minted.
    lookup={(g["origin"],g["as_of"] if common_captured_at is None else g["common_captured_at"],g["kind"],g["phrase"]):gid for gid,g in groups.items()}
    updated=deepcopy(choices); chosen={x["case_id"]:x for x in updated};receipts={}
    for row in nxt["cases"]:
        pv=row["preview"]
        if pv is None or pv["next_action"]!="IMPORT_EXACT_SEARCH_RESULT":continue
        req=pv["active_request"];qp=pv["query_plan"]
        raw_rows=[_normalized_search_row(q,*normalized[lookup[(req["origin"],req["as_of"] if common_captured_at is None else common_captured_at,q["kind"],q["phrase"])]]) for q in qp["queries"]]
        receipt=_search_result_from_rows(qp["query_plan_fingerprint"],raw_rows,captured_at,"IMPORTED_EXPLICIT_SEARCH_SNAPSHOT")
        receipts[row["case_id"]]=receipt;chosen[row["case_id"]]["round_options"]["search_result"]=receipt
    ready=_native_next_from_replay(state,current,updated,chain=chain,overlays=overlays,retained_chain=exact)
    out=dict(protocol="goal5_pinned_recovery_grouped_search_intake_v1",manifest_fingerprint=expected_manifest_fingerprint,
        captured_at=captured_at,observations_fingerprint=_fingerprint(observations),consumer_query_count=rebuilt["consumer_query_count"],
        physical_group_count=rebuilt["physical_group_count"],native_receipts=receipts,choices=updated,
        worksheet=_action_worksheet_from_verified_next(current,expected_prior_fingerprint,ready,overlays),
        source_reads=0,search_freshness_authenticated=False,source_context_authenticated=False,
        qualification_authenticated=False,execution_authorized=False,authority=NOT_AUTHORIZED)
    return dict(out,grouped_search_intake_fingerprint=_fingerprint(out))
