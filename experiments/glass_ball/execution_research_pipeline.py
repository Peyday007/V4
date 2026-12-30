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
    ws=sp.prepare_source_population_review(cases,plan,pop,
        expected_population_fingerprint=pop["population_fingerprint"])
    state.update(population=pop,worksheet=ws)
    _append(state,STAGES[1],dict(snapshots=deepcopy(snapshots),captured_at=captured_at),
            dict(population_fingerprint=pop["population_fingerprint"],
                 worksheet_fingerprint=ws["worksheet_fingerprint"]))


def _review(state,submissions):
    if len(state["journal"]["events"])!=2:
        raise ValueError("review requires one exact prior snapshot import with no prior intake")
    bridge,pop,ws=state["bridge"],state["population"],state["worksheet"]
    intake=sp.apply_source_population_review(bridge["source_cases"],bridge["source_plan"],pop,ws,submissions,
        expected_population_fingerprint=pop["population_fingerprint"],
        expected_worksheet_fingerprint=ws["worksheet_fingerprint"])
    state["intake"]=intake
    _append(state,STAGES[2],dict(submissions=deepcopy(submissions)),
            dict(intake_fingerprint=intake["intake_fingerprint"]))


def _replay(ledger,cases,journal,ledger_sha,journal_pin):
    _exact_fields(journal,JOURNAL_FIELDS)
    if (journal["protocol"]!=PROTOCOL or journal["ledger_sha256"]!=ledger_sha
            or journal["cases_fingerprint"]!=_fingerprint(cases)
            or journal["journal_fingerprint"]!=journal_pin
            or _fingerprint({k:v for k,v in journal.items() if k!="journal_fingerprint"})!=journal_pin):
        raise ValueError("changed or out-of-scope pipeline journal or original inputs")
    events=journal["events"]
    if not isinstance(events,list) or not 1<=len(events)<=len(STAGES):
        raise ValueError("bounded pipeline stage sequence required")
    for idx,event in enumerate(events):
        _exact_fields(event,EVENT_FIELDS)
        if event["stage"]!=STAGES[idx]:
            raise ValueError("unexpected pipeline stage")
        if idx==0:
            _exact_fields(event["receipts"],("handoff_batch_fingerprint","bridge_fingerprint"))
            _exact_fields(event["payload"],())
        elif idx==1:
            _exact_fields(event["payload"],("snapshots","captured_at"))
        else:
            _exact_fields(event["payload"],("submissions",))
    state=_initial(ledger,cases,journal["selections"],ledger_sha,journal["as_of"],
                   events[0]["receipts"]["handoff_batch_fingerprint"])
    if len(events)>1:_snapshot(state,**events[1]["payload"])
    if len(events)>2:_review(state,**events[2]["payload"])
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
    next_action=(
        "REVIEW_SELECTION_ERRORS_OR_AWAIT_EXPLICIT_SELECTION" if not bridge["context_count"] and bridge["intake_error_count"]
        else "AWAIT_EXPLICIT_SELECTION" if not bridge["context_count"]
        else "IMPORT_EXACT_SOURCE_SNAPSHOTS" if stage==STAGES[0]
        else "APPLY_EXPLICIT_SCOPE_REVIEWS" if stage==STAGES[1]
        else "CONTINUE_UNRESOLVED_RESEARCH")
    return dict(state,protocol=PROTOCOL,stage=stage,journal_fingerprint=j["journal_fingerprint"],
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
    if operation=="import_snapshots":
        _exact_fields(case,(*common,"snapshots","captured_at"))
        return append_pipeline_snapshots(ledger_bytes,case["cases"],journal,case["snapshots"],
                                        captured_at=case["captured_at"],**kw)
    if operation=="apply_reviews":
        _exact_fields(case,(*common,"submissions"))
        return append_pipeline_reviews(ledger_bytes,case["cases"],journal,case["submissions"],**kw)
    raise ValueError("unknown explicit pipeline operation")
