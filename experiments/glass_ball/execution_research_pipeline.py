"""Resumable exact-input, read-free execution research pipeline.

The journal retains explicit selections, captured snapshots and scoped review
submissions once. Every resume reconstructs the canonical stage receipts from
the original pinned ledger/cases. Neither a hash nor a supplied note
authenticates source context, commercial qualification or execution authority.
"""
from copy import deepcopy

from execution_intelligence import NOT_AUTHORIZED,_fingerprint
from execution_evidence import (_exact_fields,prepare_workbench_handoff_batch,
                                _handoff_source_population_from_rebuild)
import execution_workbench_source_population as sp

PROTOCOL="goal5_pinned_execution_research_pipeline_v1"
STAGES=("LEADS_SELECTED","SNAPSHOTS_IMPORTED","REVIEWS_APPLIED")
RESUME_STAGE="REVIEWS_RESUMED"
MAX_RESUMES=32
JOURNAL_FIELDS=("protocol","ledger_sha256","cases_fingerprint","as_of",
                "selections","events","journal_fingerprint")
EVENT_FIELDS=("stage","parent_event_fingerprint","payload","receipts","event_fingerprint")


def _append(state,stage,payload,receipts):
    previous=state["journal"]
    events=previous["events"]
    event=dict(stage=stage,parent_event_fingerprint=events[-1]["event_fingerprint"] if events else None,
               payload=deepcopy(payload),receipts=deepcopy(receipts))
    event["event_fingerprint"]=_fingerprint(event)
    j={k:deepcopy(v) for k,v in previous.items() if k!="journal_fingerprint"}
    j["events"].append(event)
    j["journal_fingerprint"]=_fingerprint(j)
    state["journal"]=j


def _initial(ledger,cases,selections,ledger_sha,as_of,handoff_pin,handoff=None):
    rebuilt=prepare_workbench_handoff_batch(ledger,cases,expected_ledger_sha256=ledger_sha,as_of=as_of)
    if handoff_pin!=rebuilt["batch_fingerprint"] or (handoff is not None and handoff!=rebuilt):
        raise ValueError("changed or out-of-scope exact handoff population")
    bridge=_handoff_source_population_from_rebuild(rebuilt,selections)
    state=dict(journal=dict(protocol=PROTOCOL,ledger_sha256=ledger_sha,
               cases_fingerprint=_fingerprint(cases),as_of=as_of,
               selections=deepcopy(selections),events=[]),handoff=rebuilt,bridge=bridge,
               population=None,worksheet=None,intake=None)
    _append(state,STAGES[0],{},dict(handoff_batch_fingerprint=rebuilt["batch_fingerprint"],
                                  bridge_fingerprint=bridge["bridge_fingerprint"]))
    return state


def _snapshot(state,snapshots,captured_at):
    bridge=state["bridge"]
    if len(state["journal"]["events"])!=1 or not bridge["context_count"]:
        raise ValueError("snapshots require an exact selected source population with no prior import")
    cases,plan=bridge["source_cases"],bridge["source_plan"]
    pop=sp.import_source_population_snapshots(cases,plan,snapshots,
        expected_plan_fingerprint=plan["plan_fingerprint"],captured_at=captured_at)
    ws=sp._worksheet_from_verified_population(plan,pop)
    state.update(population=pop,worksheet=ws)
    _append(state,STAGES[1],dict(snapshots=deepcopy(snapshots),captured_at=captured_at),
            dict(population_fingerprint=pop["population_fingerprint"],
                 worksheet_fingerprint=ws["worksheet_fingerprint"]))


def _review(state,submissions):
    if len(state["journal"]["events"])!=2:
        raise ValueError("review requires one exact prior snapshot import with no prior intake")
    bridge,pop,ws=state["bridge"],state["population"],state["worksheet"]
    intake=sp._apply_review_from_verified_population(bridge["source_cases"],pop,ws,submissions)
    state["intake"]=intake
    state["_submissions"]=deepcopy(submissions)
    _append(state,STAGES[2],dict(submissions=deepcopy(submissions)),
            dict(intake_fingerprint=intake["intake_fingerprint"]))


def _combine_pending_review_submissions(prior,prior_submissions,submissions):
    """Canonical pending-note rules shared by the original and recovery journals."""
    if not isinstance(submissions,list) or not 1<=len(submissions)<=sp.MAX_CASES:
        raise ValueError("explicit nonempty bounded pending case review submissions required")
    by_case={r["case_id"]:r for r in prior["cases"]}
    combined={r["case_id"]:deepcopy(r) for r in prior_submissions}
    touched=set()
    for sub in submissions:
        _exact_fields(sub,("case_id","notes","recheck_by"))
        cid=sub["case_id"]
        if not isinstance(cid,str) or cid in touched or cid not in by_case:
            raise ValueError("unknown or duplicate pending review case")
        touched.add(cid)
        row=by_case[cid]
        if not isinstance(sub["notes"],list) or not sub["notes"]:
            raise ValueError("explicit nonempty pending review notes required")
        if row["status"]=="PROVISIONAL_CONTEXT":
            previous=combined[cid]
            if previous["recheck_by"]!=sub["recheck_by"]:
                raise ValueError("accepted prior note deadline cannot be changed")
            pending={r["review_id"] for r in row["result"]["source_review"]["unreviewed"]}
            picked=set()
            for note in sub["notes"]:
                _exact_fields(note,("review_id","quote","classification","claim","decision_effect"))
                rid=note["review_id"]
                if not isinstance(rid,str) or rid not in pending or rid in picked:
                    raise ValueError("resume accepts only exact unused prior review obligations")
                picked.add(rid)
            combined[cid]=dict(deepcopy(previous),notes=deepcopy(previous["notes"]+sub["notes"]))
        elif row["status"] in ("AWAITING_REVIEW","REVIEW_ERROR"):
            if cid in combined and combined[cid]==sub:
                raise ValueError("unchanged rejected submission is not a repair")
            combined[cid]=deepcopy(sub)
        else:
            raise ValueError("case has no pending scoped source review")
    cumulative=[combined[r["case_id"]] for r in prior["cases"] if r["case_id"] in combined]
    return cumulative,touched


def _assert_accepted_review_prefix(old,new):
    if old["status"]=="PROVISIONAL_CONTEXT":
        if new["status"]!="PROVISIONAL_CONTEXT":
            raise ValueError("invalid pending extension would erase accepted context")
        old_review=old["result"]["source_review"]
        new_review=new["result"]["source_review"]
        if new_review["reviewed"][:len(old_review["reviewed"])]!=old_review["reviewed"]:
            raise ValueError("accepted prior review notes must remain identical")


def _resume_review(state,submissions,expected_intake_fingerprint):
    """Extend only explicitly pending notes; never revise accepted context.

    An earlier rejected input can be replaced in the *derived* current intake,
    not in history. Accepted partial submissions may append unused review IDs
    under their original deadline only. Any invalid attempted extension of
    accepted context fails closed rather than replacing its valid prior notes.
    """
    prior=state["intake"]
    events=state["journal"]["events"]
    if (len(events)<3 or len(events)>=len(STAGES)+MAX_RESUMES or not prior
            or prior["intake_fingerprint"]!=expected_intake_fingerprint):
        raise ValueError("exact prior review intake and bounded resume capacity required")
    cumulative,touched=_combine_pending_review_submissions(prior,state["_submissions"],submissions)
    by_case={r["case_id"]:r for r in prior["cases"]}
    bridge,pop,ws=state["bridge"],state["population"],state["worksheet"]
    # Every canonical prior row was rebuilt in this invocation. Only touched
    # cases need a new exact ingest; untouched rows cannot change without a
    # new selection, source population or explicit note, all prohibited here.
    partial=sp._apply_review_from_verified_population(bridge["source_cases"],pop,ws,
        [sub for sub in cumulative if sub["case_id"] in touched])
    rows=[]
    for r in partial["cases"]:
        old=by_case[r["case_id"]]
        if r["case_id"] not in touched:
            rows.append(deepcopy(old))
            continue
        _assert_accepted_review_prefix(old,r)
        rows.append(r)
    result=sp._intake_from_verified_rows(pop,ws,rows)
    state["intake"]=result
    state["_submissions"]=cumulative
    _append(state,RESUME_STAGE,dict(submissions=deepcopy(submissions),
            expected_intake_fingerprint=expected_intake_fingerprint),
            dict(intake_fingerprint=result["intake_fingerprint"]))


def _replay(ledger,cases,journal,ledger_sha,journal_pin):
    _exact_fields(journal,JOURNAL_FIELDS)
    if (journal["protocol"]!=PROTOCOL or journal["ledger_sha256"]!=ledger_sha
            or journal["cases_fingerprint"]!=_fingerprint(cases)
            or journal["journal_fingerprint"]!=journal_pin
            or _fingerprint({k:v for k,v in journal.items() if k!="journal_fingerprint"})!=journal_pin):
        raise ValueError("changed or out-of-scope pipeline journal or original inputs")
    events=journal["events"]
    if not isinstance(events,list) or not 1<=len(events)<=len(STAGES)+MAX_RESUMES:
        raise ValueError("bounded pipeline stage sequence required")
    for idx,event in enumerate(events):
        _exact_fields(event,EVENT_FIELDS)
        if event["stage"]!=(STAGES[idx] if idx<len(STAGES) else RESUME_STAGE):
            raise ValueError("unexpected pipeline stage")
        if idx==0:
            _exact_fields(event["receipts"],("handoff_batch_fingerprint","bridge_fingerprint"))
            _exact_fields(event["payload"],())
        elif idx==1:
            _exact_fields(event["payload"],("snapshots","captured_at"))
        elif idx==2:
            _exact_fields(event["payload"],("submissions",))
        else:
            _exact_fields(event["payload"],("submissions","expected_intake_fingerprint"))
    state=_initial(ledger,cases,journal["selections"],ledger_sha,journal["as_of"],
                   events[0]["receipts"]["handoff_batch_fingerprint"])
    if len(events)>1:_snapshot(state,**events[1]["payload"])
    if len(events)>2:_review(state,**events[2]["payload"])
    for event in events[3:]:_resume_review(state,**event["payload"])
    if state["journal"]!=journal:
        raise ValueError("pipeline journal does not reconstruct to exact stage receipts")
    return state


def _view(state):
    j,bridge,pop,ws,intake=(state[k] for k in ("journal","bridge","population","worksheet","intake"))
    rows=deepcopy(bridge["cases"])
    by_intake={r["case_id"]:r for r in intake["cases"]} if intake else {}
    by_ws={r["case_id"]:r for r in ws["cases"]} if ws else {}
    for row in rows:
        if row["status"]!="CONTEXT_ONLY":continue
        cid=row["case_id"]
        if intake:
            r=by_intake[cid]
            row.update(status=r["status"],error=r["error"],pending_source_obligations=deepcopy(r["pending"]))
        elif ws:
            r=by_ws[cid]
            row.update(status="AWAITING_REVIEW" if r["status"]=="CONTEXT_ONLY" else r["status"],
                       error=r["error"],pending_source_obligations=deepcopy(r))
        else:row["status"]="AWAITING_SNAPSHOT"
    count=lambda *statuses:sum(r["status"] in statuses for r in rows)
    stage=j["events"][-1]["stage"]
    reviewable=any(r.get("pending_source_obligations",{}).get("review_obligation_count",0)
                   for r in rows)
    next_action=(
        "REVIEW_SELECTION_ERRORS_OR_AWAIT_EXPLICIT_SELECTION" if not bridge["context_count"] and bridge["intake_error_count"]
        else "AWAIT_EXPLICIT_SELECTION" if not bridge["context_count"]
        else "IMPORT_EXACT_SOURCE_SNAPSHOTS" if stage==STAGES[0]
        else "APPLY_EXPLICIT_SCOPE_REVIEWS" if stage==STAGES[1] and reviewable
        else "RESUME_PENDING_SCOPE_REVIEWS" if (stage!=STAGES[1] and reviewable
              and len(j["events"])<len(STAGES)+MAX_RESUMES)
        else "CONTINUE_UNRESOLVED_RESEARCH")
    return dict({k:v for k,v in state.items() if not k.startswith("_")},protocol=PROTOCOL,stage=stage,journal_fingerprint=j["journal_fingerprint"],
                cases=rows,case_count=len(rows),context_count=bridge["context_count"],
                intake_error_count=count("INTAKE_ERROR","SELECTION_ERROR","REVIEW_ERROR"),
                awaiting_selection_count=count("AWAITING_EXPLICIT_SELECTION"),
                awaiting_review_count=count("AWAITING_REVIEW"),
                provisional_case_count=count("PROVISIONAL_CONTEXT"),
                missing_group_count=pop["missing_group_count"] if pop else 0,
                next_action=next_action,selection=None,source_reads=0,
                source_admission_authenticated=False,qualification_authenticated=False,
                independent_review_authenticated=False,best_proven=False,execution_authorized=False,
                authority=NOT_AUTHORIZED)


def start_research_pipeline(ledger_bytes,cases,handoff,selections,*,expected_ledger_sha256,
                            expected_handoff_batch_fingerprint,as_of):
    if not isinstance(handoff,dict):raise ValueError("exact original handoff receipt required")
    return _view(_initial(ledger_bytes,cases,selections,expected_ledger_sha256,as_of,
                         expected_handoff_batch_fingerprint,handoff))


def inspect_research_pipeline(ledger_bytes,cases,journal,*,expected_ledger_sha256,expected_journal_fingerprint):
    return _view(_replay(ledger_bytes,cases,journal,expected_ledger_sha256,expected_journal_fingerprint))


def append_pipeline_snapshots(ledger_bytes,cases,journal,snapshots,*,expected_ledger_sha256,
                              expected_journal_fingerprint,captured_at):
    state=_replay(ledger_bytes,cases,journal,expected_ledger_sha256,expected_journal_fingerprint)
    _snapshot(state,snapshots,captured_at)
    return _view(state)


def append_pipeline_reviews(ledger_bytes,cases,journal,submissions,*,expected_ledger_sha256,
                            expected_journal_fingerprint):
    state=_replay(ledger_bytes,cases,journal,expected_ledger_sha256,expected_journal_fingerprint)
    _review(state,submissions)
    return _view(state)


def resume_pipeline_reviews(ledger_bytes,cases,journal,submissions,*,expected_ledger_sha256,
                            expected_journal_fingerprint,expected_intake_fingerprint):
    state=_replay(ledger_bytes,cases,journal,expected_ledger_sha256,expected_journal_fingerprint)
    _resume_review(state,submissions,expected_intake_fingerprint)
    return _view(state)


def _partition_pending_review_groups(ws,intake):
    """Exact original-body/association partition shared by both journals."""
    accepted={r["case_id"]:r["result"] for r in intake["cases"]
              if r["status"]=="PROVISIONAL_CONTEXT"} if intake else {}
    # The existing canonical quote intake accepts normalized review IDs while
    # retaining raw note text. Match only the canonical ID, preserve raw history.
    used={(cid,n["review_id"].strip()) for cid,result in accepted.items()
          for n in result["source_review"]["reviewed"]}
    groups=[]
    for group in ws["groups"]:
        obligations=[o for o in group["obligations"] if o["status"]!="UNREVIEWED"
                     or (o["case_id"],o["review_id"]) not in used]
        if obligations:groups.append(dict(deepcopy(group),obligations=deepcopy(obligations)))
    remaining=sum(o["status"]=="UNREVIEWED" for g in groups for o in g["obligations"])
    missing=sum(o["status"]=="MISSING_SOURCE" for g in groups for o in g["obligations"])
    if remaining+len(used)!=ws["review_obligation_count"] or missing!=ws["missing_obligation_count"]:
        raise ValueError("pending source worksheet does not partition exact original obligations")
    return groups,accepted,used,remaining,missing


def _pending_review_from_state(state):
    """Project only still-reviewable source slots from one verified replay.

    Prior decisions remain in the journal and original intake; the pending
    worksheet does not re-present accepted note slots or their unused bodies.
    Missing sources, unassigned tasks and original questions are never dropped.
    """
    view=_view(state)
    ws=view["worksheet"]
    if ws is None:
        raise ValueError("pending source review requires an exact imported snapshot population")
    intake=view["intake"]
    groups,accepted,used,remaining,missing=_partition_pending_review_groups(ws,intake)
    rows=[]
    for case in view["cases"]:
        cid=case["case_id"];prior=accepted.get(cid)
        pend=case.get("pending_source_obligations",{})
        row={k:deepcopy(v) for k,v in case.items() if k!="pending_source_obligations"}
        row.update(accepted_recheck_by=prior["recheck_by"] if prior else None,
            accepted_review_ids=[n["review_id"] for n in prior["source_review"]["reviewed"]] if prior else [],
            pending_review_obligation_count=pend.get("review_obligation_count",0),
            missing_obligation_count=pend.get("missing_obligation_count",0),
            unassigned_pending_tasks=deepcopy(pend.get("unassigned_pending_tasks",[])),
            provisional_findings=deepcopy(prior["findings"]) if prior else [],
            provisional_unresolved=deepcopy(prior["unresolved"]) if prior else [])
        rows.append(row)
    if (remaining!=sum(r["pending_review_obligation_count"] for r in rows)
            or missing!=sum(r["missing_obligation_count"] for r in rows)):
        raise ValueError("pending source worksheet does not partition exact original obligations")
    out=dict(protocol="goal5_pipeline_pending_review_worksheet_v1",stage=view["stage"],
        journal_fingerprint=view["journal_fingerprint"],worksheet_fingerprint=ws["worksheet_fingerprint"],
        intake_fingerprint=intake["intake_fingerprint"] if intake else None,
        groups=groups,cases=rows,pending_review_obligation_count=remaining,
        omitted_reviewed_obligation_count=len(used),missing_obligation_count=missing,
        unassigned_pending_task_count=sum(len(r["unassigned_pending_tasks"]) for r in rows),
        missing_group_count=view["missing_group_count"],case_count=view["case_count"],
        awaiting_selection_count=view["awaiting_selection_count"],intake_error_count=view["intake_error_count"],
        next_action=view["next_action"],source_reads=0,selection=None,source_context_authenticated=False,
        independent_review_authenticated=False,qualification_authenticated=False,best_proven=False,
        execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Only exact outstanding source-note slots are shown. Accepted provisional notes and any contrary/unknown findings remain in the original journal. Missing sources and unassigned/selection holds require separately scoped follow-up; no source access is authorized.")
    return dict(out,pending_review_fingerprint=_fingerprint(out))


def prepare_pipeline_pending_review(ledger_bytes,cases,journal,*,expected_ledger_sha256,expected_journal_fingerprint):
    return _pending_review_from_state(_replay(ledger_bytes,cases,journal,expected_ledger_sha256,expected_journal_fingerprint))


def dispatch_pipeline(ledger_bytes,case,journal,*,expected_ledger_sha256,as_of):
    """CLI manifest dispatcher; inputs and output still use the exact-byte gate."""
    if not isinstance(case,dict) or "operation" not in case:
        raise ValueError("explicit pipeline operation required")
    operation=case["operation"]
    if operation=="start":
        _exact_fields(case,("operation","cases","handoff","selections","expected_handoff_batch_fingerprint"))
        if journal is not None:raise ValueError("start must not consume a previous journal")
        return start_research_pipeline(ledger_bytes,case["cases"],case["handoff"],case["selections"],
            expected_ledger_sha256=expected_ledger_sha256,
            expected_handoff_batch_fingerprint=case["expected_handoff_batch_fingerprint"],as_of=as_of)
    if not isinstance(journal,dict) or journal.get("as_of")!=as_of:
        raise ValueError("resume requires previous journal at the identical assessment cutoff")
    common=("operation","cases","expected_journal_fingerprint")
    kw=dict(expected_ledger_sha256=expected_ledger_sha256,
            expected_journal_fingerprint=case.get("expected_journal_fingerprint"))
    if operation=="inspect":
        _exact_fields(case,common)
        return inspect_research_pipeline(ledger_bytes,case["cases"],journal,**kw)
    if operation=="pending_review":
        _exact_fields(case,common)
        state=_replay(ledger_bytes,case["cases"],journal,expected_ledger_sha256,kw["expected_journal_fingerprint"])
        return dict(_view(state),pending_review=_pending_review_from_state(state))
    if operation in ("recovery_grouped_search_manifest","recovery_grouped_search_intake"):
        from execution_pipeline_recovery import _prepare_grouped_search_manifest,_apply_grouped_search_snapshots
        fields=(*common,"prior","expected_prior_fingerprint","choices")
        if operation=="recovery_grouped_search_intake":fields+=("manifest","observations","expected_manifest_fingerprint","captured_at")
        common_capture=case.get("common_captured_at")
        if "common_captured_at" in case:
            from execution_intelligence import _time
            _time(common_capture)
            fields+=("common_captured_at",)
        _exact_fields(case,fields)
        state=_replay(ledger_bytes,case["cases"],journal,expected_ledger_sha256,kw["expected_journal_fingerprint"])
        if operation=="recovery_grouped_search_manifest":
            artifact=_prepare_grouped_search_manifest(state,case["prior"],case["choices"],expected_prior_fingerprint=case["expected_prior_fingerprint"],common_captured_at=common_capture)
        else:
            artifact=_apply_grouped_search_snapshots(state,case["prior"],case["choices"],case["manifest"],case["observations"],
                expected_prior_fingerprint=case["expected_prior_fingerprint"],expected_manifest_fingerprint=case["expected_manifest_fingerprint"],captured_at=case["captured_at"],common_captured_at=common_capture)
        return dict(_view(state),recovery_artifact=artifact)
    if operation in ("recovery_handoff","recovery_plan","recovery_import","recovery_review","recovery_checkpoint","recovery_replay","recovery_next","recovery_review_delta","recovery_review_delta_replay","recovery_pending_review","recovery_delta_next","recovery_retained_batch","recovery_retained_complete","recovery_retained_append","recovery_retained_replay","recovery_retained_next","recovery_fresh_batch","recovery_fresh_append","recovery_action_worksheet","recovery_grouped_fresh_batch","recovery_capture_windows","recovery_window_fresh_batch","recovery_catalog_batches","recovery_catalog_compact_review","recovery_catalog_reference_review","recovery_catalog_expand_review","recovery_catalog_append","recovery_catalog_window_append","recovery_catalog_window_replay"):
        from execution_pipeline_recovery import (_handoff,_recovery_population,_rebuild_recovery_plan,_import_recovery_snapshots,
            _rebuild_recovery_capture,_apply_recovery_reviews,_prepare_checkpoint,_replay_checkpoint,_prepare_recovery_next,_append_review_delta,_replay_review_deltas,_prepare_recovery_pending,_prepare_delta_next,_prepare_retained_batch,_complete_retained_batch,_append_retained_completion,_replay_retained_chain,_prepare_retained_next,_prepare_fresh_batch,_append_fresh_completion,_prepare_recovery_action_worksheet,_prepare_grouped_fresh_batch,_prepare_capture_windows,_prepare_window_fresh_batch,_prepare_catalog_batches,_append_catalog_completions,_prepare_compact_catalog_review,_expand_compact_catalog_review,_append_catalog_window_completions,_replay_catalog_window_completion)
        fields=(common if operation=="recovery_handoff" else
            (*common,"handoff","choices","expected_recovery_fingerprint","recovery_as_of") if operation=="recovery_plan" else
            (*common,"recovery_plan","expected_recovery_plan_fingerprint","snapshots","captured_at") if operation=="recovery_import" else
            (*common,"recovery_plan","expected_recovery_plan_fingerprint","recovery_capture","expected_recovery_capture_fingerprint","submissions") if operation=="recovery_review" else
            (*common,"recovery_plan","expected_recovery_plan_fingerprint","recovery_capture","expected_recovery_capture_fingerprint","recovery_review","expected_recovery_review_fingerprint") if operation=="recovery_checkpoint" else
            (*common,"recovery_checkpoint","expected_recovery_checkpoint_fingerprint") if operation=="recovery_replay" else
            (*common,"recovery_checkpoint","expected_recovery_checkpoint_fingerprint","choices") if operation=="recovery_next" else
            (*common,"prior","expected_prior_fingerprint","submissions","expected_current_review_fingerprint") if operation=="recovery_review_delta" else
            (*common,"review_delta_chain","expected_chain_fingerprint") if operation=="recovery_review_delta_replay" else
            (*common,"prior","expected_prior_fingerprint") if operation=="recovery_pending_review" else
            (*common,"review_delta_chain","expected_chain_fingerprint","choices") if operation=="recovery_delta_next" else
            (*common,"prior","expected_prior_fingerprint","selection") if operation=="recovery_retained_batch" else
            (*common,"prior","expected_prior_fingerprint","selection","notes","expected_retained_batch_fingerprint") if operation=="recovery_retained_complete" else
            (*common,"prior","expected_prior_fingerprint","selection","notes","expected_retained_batch_fingerprint","expected_retained_completion_fingerprint") if operation=="recovery_retained_append" else
            (*common,"retained_chain","expected_chain_fingerprint") if operation=="recovery_retained_replay" else
            (*common,"prior","expected_prior_fingerprint","selection","group_snapshots","expected_action_worksheet_fingerprint") if operation=="recovery_grouped_fresh_batch" else
            (*common,"prior","expected_prior_fingerprint","selection","window_snapshots","expected_capture_window_plan_fingerprint") if operation=="recovery_window_fresh_batch" else
            (*common,"prior","expected_prior_fingerprint","choices","selections","observations") if operation in ("recovery_catalog_batches","recovery_catalog_compact_review","recovery_catalog_reference_review") else
            (*common,"prior","expected_prior_fingerprint","compact_review","expected_compact_catalog_review_fingerprint") if operation=="recovery_catalog_expand_review" else
            (*common,"prior","expected_prior_fingerprint","catalog_plan","completions","expected_catalog_plan_fingerprint") if operation=="recovery_catalog_append" else
            (*common,"prior","expected_prior_fingerprint","compact_review","expected_compact_catalog_review_fingerprint","completions") if operation=="recovery_catalog_window_append" else
            (*common,"prior","expected_prior_fingerprint","compact_review","expected_compact_catalog_review_fingerprint","catalog_window_completion","expected_catalog_window_completion_fingerprint") if operation=="recovery_catalog_window_replay" else
            (*common,"prior","expected_prior_fingerprint","choices") if operation in ("recovery_action_worksheet","recovery_capture_windows") else
            (*common,"prior","expected_prior_fingerprint","selection","snapshots","captured_at") if operation=="recovery_fresh_batch" else
            (*common,"prior","expected_prior_fingerprint","selection","snapshots","captured_at","expected_fresh_batch_fingerprint","notes","recheck_by","separate_deadlines") if operation=="recovery_fresh_append" else
            (*common,"retained_chain","expected_chain_fingerprint","choices"))
        _exact_fields(case,fields)
        state=_replay(ledger_bytes,case["cases"],journal,expected_ledger_sha256,kw["expected_journal_fingerprint"])
        if operation=="recovery_handoff":artifact=_handoff(state)
        elif operation=="recovery_plan":
            artifact=_recovery_population(state,case["handoff"],case["choices"],case["expected_recovery_fingerprint"],case["recovery_as_of"])
        elif operation=="recovery_checkpoint":
            artifact=_prepare_checkpoint(state,case["recovery_plan"],case["recovery_capture"],case["recovery_review"],case["expected_recovery_plan_fingerprint"],case["expected_recovery_capture_fingerprint"],case["expected_recovery_review_fingerprint"])
        elif operation=="recovery_replay":
            artifact=_replay_checkpoint(state,case["recovery_checkpoint"],case["expected_recovery_checkpoint_fingerprint"])
        elif operation=="recovery_next":
            artifact=_prepare_recovery_next(state,case["recovery_checkpoint"],case["expected_recovery_checkpoint_fingerprint"],case["choices"])
        elif operation=="recovery_review_delta":
            artifact=_append_review_delta(state,case["prior"],case["expected_prior_fingerprint"],case["submissions"],case["expected_current_review_fingerprint"])
        elif operation=="recovery_review_delta_replay":
            artifact=_replay_review_deltas(state,case["review_delta_chain"],case["expected_chain_fingerprint"])
        elif operation=="recovery_pending_review":
            artifact=_prepare_recovery_pending(state,case["prior"],case["expected_prior_fingerprint"])
        elif operation=="recovery_delta_next":
            artifact=_prepare_delta_next(state,case["review_delta_chain"],case["expected_chain_fingerprint"],case["choices"])
        elif operation=="recovery_retained_batch":
            artifact=_prepare_retained_batch(state,case["prior"],case["expected_prior_fingerprint"],case["selection"])
        elif operation=="recovery_retained_complete":
            artifact=_complete_retained_batch(state,case["prior"],case["expected_prior_fingerprint"],case["selection"],case["notes"],case["expected_retained_batch_fingerprint"])
        elif operation=="recovery_retained_append":
            artifact=_append_retained_completion(state,case["prior"],case["expected_prior_fingerprint"],case["selection"],case["notes"],case["expected_retained_batch_fingerprint"],case["expected_retained_completion_fingerprint"])
        elif operation=="recovery_retained_replay":
            artifact=_replay_retained_chain(state,case["retained_chain"],case["expected_chain_fingerprint"])
        elif operation=="recovery_retained_next":
            artifact=_prepare_retained_next(state,case["retained_chain"],case["expected_chain_fingerprint"],case["choices"])
        elif operation=="recovery_grouped_fresh_batch":
            artifact=_prepare_grouped_fresh_batch(state,case["prior"],case["expected_prior_fingerprint"],case["selection"],case["group_snapshots"],case["expected_action_worksheet_fingerprint"])
        elif operation=="recovery_action_worksheet":
            artifact=_prepare_recovery_action_worksheet(state,case["prior"],case["expected_prior_fingerprint"],case["choices"])
        elif operation=="recovery_capture_windows":
            artifact=_prepare_capture_windows(state,case["prior"],case["expected_prior_fingerprint"],case["choices"])
        elif operation=="recovery_window_fresh_batch":
            artifact=_prepare_window_fresh_batch(state,case["prior"],case["expected_prior_fingerprint"],case["selection"],case["window_snapshots"],case["expected_capture_window_plan_fingerprint"])
        elif operation=="recovery_catalog_batches":
            artifact=_prepare_catalog_batches(state,case["prior"],case["expected_prior_fingerprint"],case["choices"],case["selections"],case["observations"])
        elif operation in ("recovery_catalog_compact_review","recovery_catalog_reference_review"):
            artifact=_prepare_compact_catalog_review(state,case["prior"],case["expected_prior_fingerprint"],case["choices"],case["selections"],case["observations"],reference_fresh_bodies=operation=="recovery_catalog_reference_review")
        elif operation=="recovery_catalog_expand_review":
            artifact=_expand_compact_catalog_review(state,case["prior"],case["expected_prior_fingerprint"],case["compact_review"],case["expected_compact_catalog_review_fingerprint"])
        elif operation=="recovery_catalog_append":
            artifact=_append_catalog_completions(state,case["prior"],case["expected_prior_fingerprint"],case["catalog_plan"],case["expected_catalog_plan_fingerprint"],case["completions"])
        elif operation=="recovery_catalog_window_append":
            artifact=_append_catalog_window_completions(state,case["prior"],case["expected_prior_fingerprint"],case["compact_review"],case["expected_compact_catalog_review_fingerprint"],case["completions"])
        elif operation=="recovery_catalog_window_replay":
            artifact=_replay_catalog_window_completion(state,case["prior"],case["expected_prior_fingerprint"],case["compact_review"],case["expected_compact_catalog_review_fingerprint"],case["catalog_window_completion"],case["expected_catalog_window_completion_fingerprint"])
        elif operation=="recovery_fresh_batch":
            artifact=_prepare_fresh_batch(state,case["prior"],case["expected_prior_fingerprint"],case["selection"],case["snapshots"],case["captured_at"])
        elif operation=="recovery_fresh_append":
            artifact=_append_fresh_completion(state,case["prior"],case["expected_prior_fingerprint"],case["selection"],case["snapshots"],case["captured_at"],
                case["expected_fresh_batch_fingerprint"],case["notes"],case["recheck_by"],case["separate_deadlines"])
        else:
            plan=_rebuild_recovery_plan(state,case["recovery_plan"],case["expected_recovery_plan_fingerprint"])
            if operation=="recovery_import":artifact=_import_recovery_snapshots(state,plan,case["snapshots"],case["captured_at"])
            else:
                capture=_rebuild_recovery_capture(state,plan,case["recovery_capture"],case["expected_recovery_capture_fingerprint"])
                artifact=_apply_recovery_reviews(state,plan,capture,case["submissions"])
        return dict(_view(state),recovery_artifact=artifact)
    if operation=="import_snapshots":
        _exact_fields(case,(*common,"snapshots","captured_at"))
        return append_pipeline_snapshots(ledger_bytes,case["cases"],journal,case["snapshots"],
                                        captured_at=case["captured_at"],**kw)
    if operation=="apply_reviews":
        _exact_fields(case,(*common,"submissions"))
        return append_pipeline_reviews(ledger_bytes,case["cases"],journal,case["submissions"],**kw)
    if operation=="resume_reviews":
        _exact_fields(case,(*common,"submissions","expected_intake_fingerprint"))
        return resume_pipeline_reviews(ledger_bytes,case["cases"],journal,case["submissions"],
                                       expected_intake_fingerprint=case["expected_intake_fingerprint"],**kw)
    raise ValueError("unknown explicit pipeline operation")
