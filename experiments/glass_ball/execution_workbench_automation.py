"""Opportunity-agnostic scoped automation rehearsal; never real integration.

The exact decision challenge binds competing implementations and evidence.
Mandatory gates and additional caller requirements are hypothetical, never
authenticated by a fixture label. Reuse the existing effect reducer rather
than another idempotency mechanism. All identities/effects are synthetic.
"""
import re
from copy import deepcopy
from execution_intelligence import NOT_AUTHORIZED,_fingerprint,_text,_ids
from execution_workbench import _fields
from execution_workbench_decisions import challenge
from execution_dry_run import _reduce_fixture, _fixture_id

MANDATORY=("plan","owner_action","operator_access","scope","current_terms","data_permission",
           "not_suppressed","integration_ready","safe_retry","no_prior_effect")
PROTOCOL="goal5_generic_automation_fixture_v1"
STATE_PROTOCOL="goal5_generic_fixture_state_v1"
RESULT_PROTOCOL="goal5_generic_persisted_fixture_trace_v1"

def prepare(request,waves,task_id,criteria,mappings,action):
    _fields(action,("name","eligible_unit","effect_identity","additional_gates"))
    declared={k:_text(action[k]) for k in ("name","eligible_unit","effect_identity")}
    extra=_ids(action["additional_gates"])
    if (len(extra)>32 or len(set(extra))!=len(extra) or set(extra)&set(MANDATORY)
        or any(not re.fullmatch("[a-z][a-z0-9_]{0,79}",x) for x in extra)):
        raise ValueError("unique bounded additional fixture gates required")
    declared["additional_gates"]=extra
    decision=challenge(request,waves,task_id,criteria,mappings)
    alternatives=[dict(id=_fingerprint({"scope":decision["scope_fingerprint"],"task":task_id,
                                        "action":declared,"alternative":a}),name=a,
                       context_cells=[c["cell_id"] for c in decision["cells"] if c["alternative"]==a])
                  for a in decision["alternatives"]]
    gates=[*MANDATORY,*extra]
    blueprint=dict(protocol="goal5_generic_automation_rehearsal_v1",decision_challenge=decision,
                   action=declared,alternatives=alternatives,required_gates=gates,
                   actual_gate_proof={g:"NOT_ESTABLISHED" for g in gates},
                   actual_status="HOLD_MISSING_ACTUAL_AUTHORITY_AND_EFFECT_PROOF",
                   comparison_requirements=["Matched complete preassigned eligible cohorts",
                     "All cleared cash, incurred costs, commitments, refunds, nondeliveries and no-sales",
                     "Human minutes, reliability, duplicate effects, compliance, customer outcomes and recovery",
                     "Independent G2/G3 actual permission, attribution and evidence review"],
                   source_context_authenticated=False,actual_comparison=None,best_proven=False,
                   execution_authorized=False,authority=NOT_AUTHORIZED)
    return dict(blueprint,blueprint_fingerprint=_fingerprint(blueprint))


def _replay_generic(b,scenario,*,max_events=512):
    return _reduce_fixture(b,scenario,gates_required=b["required_gates"],scenario_protocol=PROTOCOL,
        trace_protocol="goal5_generic_automation_fixture_trace_v1",cross_hold="CROSS_ALTERNATIVE_UNIT_REVIEW",
        max_events=max_events,allow_fixture_resolution=True)


def rehearse(request,waves,task_id,criteria,mappings,action,scenario):
    b=prepare(request,waves,task_id,criteria,mappings,action)
    return _replay_generic(b,scenario)


def prepare_fixture_resolution(request,waves,task_id,criteria,mappings,action,history,selections):
    """Rebuild exact synthetic pending work and prepare explicitly chosen events.

    The caller supplies the complete bounded scenario and an actual explicit
    fixture choice for each selected pending original. No choices are inferred.
    Returns a scenario append, not a retry, receipt, journal write, or action.
    The existing reducer remains the final stale-state/effect gate at use.
    """
    b=prepare(request,waves,task_id,criteria,mappings,action)
    return _prepare_fixture_resolution(b,history,selections)


def _prepare_fixture_resolution(b,history,selections):
    previous=_replay_generic(b,history)
    pending={row["request_id"]:row for row in previous["pending_ambiguous_reviews"]}
    if not isinstance(selections,list) or not selections or len(selections)>len(pending):
        raise ValueError("explicit bounded pending fixture selections required")
    seen_events={row["event_id"] for row in history["events"]}
    seen_requests=set();events=[]
    for choice in selections:
        _fields(choice,("request_id","ambiguous_event_fingerprint","outcome","event_id"))
        rid=_fixture_id(choice["request_id"]);event_id=_fixture_id(choice["event_id"])
        row=pending.get(rid)
        if (row is None or rid in seen_requests or event_id in seen_events
                or choice["ambiguous_event_fingerprint"]!=row["ambiguous_event_fingerprint"]
                or choice["outcome"] not in row["allowed_simulated_outcomes"]):
            raise ValueError("unique new fixture event and exact current original selection required")
        seen_requests.add(rid);seen_events.add(event_id)
        events.append(dict(event_id=event_id,request_id=rid,operator_id=row["operator_id"],
            unit_id=row["unit_id"],alternative_id=row["alternative_id"],
            fixture_resolution=dict(ambiguous_event_id=row["ambiguous_event_id"],
                ambiguous_event_fingerprint=row["ambiguous_event_fingerprint"],outcome=choice["outcome"])))
    # Validate the exact append with the owner reducer; no effect simulation
    # beyond the explicit resolution events. A full journal stays full.
    after=_replay_generic(b,{**history,"events":history["events"]+events})
    if after["fixture_attempts"]!=previous["fixture_attempts"]:
        raise ValueError("resolution preparation must not attempt any fixture effect")
    scenario=dict(protocol=PROTOCOL,blueprint_fingerprint=b["blueprint_fingerprint"],events=events)
    result=dict(protocol="goal5_fixture_resolution_preparation_v1",
        blueprint_fingerprint=b["blueprint_fingerprint"],history_scenario_fingerprint=_fingerprint(history),
        resolution_scenario=scenario,remaining_pending_request_ids=after["pending_ambiguous_request_ids"],
        remaining_fixture_recovery_worklist=after["current_fixture_recovery_worklist"],
        remaining_unadjudicated_fixture_conflict_worklist=after["unadjudicated_fixture_conflict_worklist"],
        requires_fresh_gates_for_any_retry=True,fixture_attempts=0,external_effects=0,
        actual_receipts_authenticated=False,execution_authorized=False,authority=NOT_AUTHORIZED)
    return dict(result,preparation_fingerprint=_fingerprint(result))


def prepare_persisted_fixture_resolution(path,request,waves,task_id,criteria,mappings,action,selections):
    """Prepare the same append using a read-only exact local journal snapshot.

    The snapshot is not a reservation. A later competing resolution is still
    refused by the original transactional append; no receipt or action grant.
    """
    from execution_dry_state import _read_fixture_scenario
    b=prepare(request,waves,task_id,criteria,mappings,action)
    history=_read_fixture_scenario(path,b,state_protocol=STATE_PROTOCOL,scenario_protocol=PROTOCOL)
    return _prepare_fixture_resolution(b,history,selections)


def prepare_fixture_conflict_review(request,waves,task_id,criteria,mappings,action,history,selections):
    """Prepare explicit current keep-rejected dispositions, never retry intents."""
    b=prepare(request,waves,task_id,criteria,mappings,action)
    return _prepare_fixture_conflict_review(b,history,selections)


def _prepare_fixture_conflict_review(b,history,selections):
    previous=_replay_generic(b,history)
    pending={w["conflict_id"]:w for w in previous["unadjudicated_fixture_conflict_worklist"]}
    if not isinstance(selections,list) or not selections or len(selections)>len(pending):
        raise ValueError("explicit bounded current fixture conflict selections required")
    seen={e["event_id"] for e in history["events"]};selected=set();events=[]
    for choice in selections:
        _fields(choice,("conflict_id","work_fingerprint","event_id","reviewer_id","disposition","reason"))
        cid=choice["conflict_id"]
        if not isinstance(cid,str):raise ValueError("exact original fixture conflict required")
        row=pending.get(cid);eid=_fixture_id(choice["event_id"])
        if (row is None or cid in selected or eid in seen
                or row["work_fingerprint"]!=choice["work_fingerprint"]):
            raise ValueError("unique exact current fixture conflict selection required")
        selected.add(cid);seen.add(eid);intent=row["rejected_intent"]
        events.append(dict(event_id=eid,**{k:intent[k] for k in ("request_id","operator_id","unit_id","alternative_id")},
            fixture_conflict_review={k:choice[k] for k in ("conflict_id","work_fingerprint","reviewer_id","disposition","reason")}))
    after=_replay_generic(b,{**history,"events":history["events"]+events})
    if (after["fixture_attempts"]!=previous["fixture_attempts"]
            or after["current_fixture_recovery_worklist"]!=previous["current_fixture_recovery_worklist"]):
        raise ValueError("conflict review cannot alter accepted fixture effects or recovery")
    result=dict(protocol="goal5_fixture_conflict_review_preparation_v1",blueprint_fingerprint=b["blueprint_fingerprint"],
        history_scenario_fingerprint=_fingerprint(history),
        review_scenario=dict(protocol=PROTOCOL,blueprint_fingerprint=b["blueprint_fingerprint"],events=events),
        remaining_unadjudicated_fixture_conflict_worklist=after["unadjudicated_fixture_conflict_worklist"],
        reviewed_conflicts=after["fixture_conflict_review_history"][-len(events):],
        fixture_attempts=0,external_effects=0,actual_receipts_authenticated=False,
        execution_authorized=False,authority=NOT_AUTHORIZED)
    return dict(result,preparation_fingerprint=_fingerprint(result))


def prepare_persisted_fixture_conflict_review(path,request,waves,task_id,criteria,mappings,action,selections):
    """Read the exact journal; append separately under its existing lock."""
    from execution_dry_state import _read_fixture_scenario
    b=prepare(request,waves,task_id,criteria,mappings,action)
    history=_read_fixture_scenario(path,b,state_protocol=STATE_PROTOCOL,scenario_protocol=PROTOCOL)
    return _prepare_fixture_conflict_review(b,history,selections)


ATTEMPT_PREPARATION_FIELDS=("protocol","blueprint_fingerprint","before_event_count","before_history_fingerprint",
    "history_scenario_fingerprint","selections","attempt_scenario","preview_trace","fixture_attempts",
    "external_effects","actual_receipts_authenticated","execution_authorized","authority","preparation_fingerprint")


def prepare_fixture_attempts(request,waves,task_id,criteria,mappings,action,history,selections):
    """Prepare explicit first/retry fixture attempts against exact current work.

    No gate or effect is inferred. The pure preview does not write a journal,
    authenticate receipts, or perform effects. Use the pinned append below
    rather than turning a stale intended first attempt into a retry.
    """
    b=prepare(request,waves,task_id,criteria,mappings,action)
    return _prepare_fixture_attempts(b,history,selections)


def _prepare_fixture_attempts(b,history,selections):
    previous=_replay_generic(b,history)
    pending={row["request_id"]:row for row in previous["current_fixture_recovery_worklist"]
             if row["fixture_attempt_possible_after_fresh_gates"]}
    if not isinstance(selections,list) or not selections or len(selections)>len(pending):
        raise ValueError("explicit bounded first/retry fixture selections required")
    seen_events={e["event_id"] for e in history["events"]};seen_requests=set();events=[]
    for choice in selections:
        _fields(choice,("request_id","work_fingerprint","event_id","gates","fixture_effect"))
        rid=_fixture_id(choice["request_id"]);eid=_fixture_id(choice["event_id"]);row=pending.get(rid)
        if (row is None or rid in seen_requests or eid in seen_events
                or choice["work_fingerprint"]!=row["work_fingerprint"]):
            raise ValueError("unique exact current first/retry fixture work required")
        seen_requests.add(rid);seen_events.add(eid)
        events.append(dict(event_id=eid,request_id=rid,operator_id=row["operator_id"],unit_id=row["unit_id"],
            alternative_id=row["alternative_id"],gates=deepcopy(choice["gates"]),fixture_effect=choice["fixture_effect"]))
    # The shared native reducer validates all explicit gates/effects and the
    # bounded preview; no newly invented attempt, idempotency or effect rules.
    after=_replay_generic(b,{**history,"events":history["events"]+events})
    trace=after["trace"][-len(events):]
    for item in trace:
        if item["status"]!="GATE_HOLD" and (not item["fixture_attempted"] or
                item["fixture_attempt_number"]!=pending[item["request_id"]]["attempts"]+1):
            raise ValueError("fixture preview did not preserve exact intended attempt")
    scenario=dict(protocol=PROTOCOL,blueprint_fingerprint=b["blueprint_fingerprint"],events=events)
    out=dict(protocol="goal5_fixture_attempt_preparation_v1",blueprint_fingerprint=b["blueprint_fingerprint"],
        before_event_count=len(history["events"]),before_history_fingerprint=_fingerprint(history["events"]),
        history_scenario_fingerprint=_fingerprint(history),selections=deepcopy(selections),attempt_scenario=scenario,
        preview_trace=trace,fixture_attempts=0,external_effects=0,actual_receipts_authenticated=False,
        execution_authorized=False,authority=NOT_AUTHORIZED)
    return dict(out,preparation_fingerprint=_fingerprint(out))


def prepare_persisted_fixture_attempts(path,request,waves,task_id,criteria,mappings,action,selections):
    """Read one exact local journal snapshot without creating a reservation."""
    from execution_dry_state import _read_fixture_scenario
    b=prepare(request,waves,task_id,criteria,mappings,action)
    history=_read_fixture_scenario(path,b,state_protocol=STATE_PROTOCOL,scenario_protocol=PROTOCOL)
    return _prepare_fixture_attempts(b,history,selections)


def append_prepared_fixture_attempts(path,request,waves,task_id,criteria,mappings,action,preparation,*,expected_preparation_fingerprint):
    """Rebuild the exact prepared work and CAS-append under the journal lock.

    The before-history digest catches even a concurrent insertion after the
    read-only preparation is rebuilt. After lost output use retained
    transition verification; never reinterpret the same choice against a
    changed worklist. The unpinned raw synthetic append remains unchanged.
    """
    from execution_dry_state import _read_fixture_scenario
    _fields(preparation,ATTEMPT_PREPARATION_FIELDS)
    if (not isinstance(expected_preparation_fingerprint,str)
            or expected_preparation_fingerprint!=preparation["preparation_fingerprint"]
            or expected_preparation_fingerprint!=_fingerprint({k:v for k,v in preparation.items() if k!="preparation_fingerprint"})):
        raise ValueError("exact fixture attempt preparation fingerprint required")
    b=prepare(request,waves,task_id,criteria,mappings,action)
    history=_read_fixture_scenario(path,b,state_protocol=STATE_PROTOCOL,scenario_protocol=PROTOCOL)
    if (_fingerprint(history["events"])!=preparation["before_history_fingerprint"]
            or len(history["events"])!=preparation["before_event_count"]):
        raise ValueError("stale fixture history; inspect and explicitly reprepare current work")
    rebuilt=_prepare_fixture_attempts(b,history,preparation["selections"])
    if _fingerprint(rebuilt)!=_fingerprint(preparation):
        raise ValueError("changed or inexact fixture attempt preparation")
    return _persist_generic(path,b,rebuilt["attempt_scenario"],expected_history_fingerprint=rebuilt["before_history_fingerprint"])


def _persist_generic(path,b,scenario,*,initialize=False,expected_history_fingerprint=None):
    from execution_dry_state import _persist_fixture
    return _persist_fixture(path,b,scenario,initialize=initialize,state_protocol=STATE_PROTOCOL,
        scenario_protocol=PROTOCOL,result_protocol=RESULT_PROTOCOL,reducer=_replay_generic,expected_history_fingerprint=expected_history_fingerprint)


def rehearse_persisted(path,request,waves,task_id,criteria,mappings,action,scenario,*,initialize=False):
    """Exact generic blueprint and separate local synthetic journal per scope."""
    b=prepare(request,waves,task_id,criteria,mappings,action)
    return _persist_generic(path,b,scenario,initialize=initialize)


def inspect_persisted(path,request,waves,task_id,criteria,mappings,action):
    """Read the original journal after an interrupted caller, without a write.

    Reconstruct the exact blueprint and its pending fixture recovery work.
    No attempt is made, no state is initialized and no authority is implied.
    """
    b=prepare(request,waves,task_id,criteria,mappings,action)
    return _persist_generic(path,b,dict(protocol=PROTOCOL,blueprint_fingerprint=b["blueprint_fingerprint"],events=[]))


def verify_persisted_transition(path,request,waves,task_id,criteria,mappings,action,scenario,*,
                                before_event_count,before_history_fingerprint):
    """Reconstruct an original local synthetic receipt from retained history.

    This is a consistency check against a caller-pinned pre-transition
    checkpoint. It neither proves the command ran in a particular session
    nor authenticates a real effect, native assignment or commercial result.
    Later history remains intact. Never retry, reset or write the journal.
    """
    from execution_dry_state import LIMIT,_read_fixture_scenario,_validate_fixture_scenario,_derive_fixture_transition
    b=prepare(request,waves,task_id,criteria,mappings,action)
    _validate_fixture_scenario(b,scenario,PROTOCOL)
    if not scenario["events"]:
        raise ValueError("nonempty original fixture batch required for transition verification")
    if (type(before_event_count) is not int or not 0<=before_event_count<=LIMIT
            or not isinstance(before_history_fingerprint,str)
            or not re.fullmatch("[0-9a-f]{64}",before_history_fingerprint)):
        raise ValueError("exact original fixture checkpoint count and digest required")
    current=_read_fixture_scenario(path,b,state_protocol=STATE_PROTOCOL,scenario_protocol=PROTOCOL)
    events=current["events"]
    if before_event_count>len(events):
        raise ValueError("original fixture checkpoint is not a retained prefix")
    before=events[:before_event_count]
    if _fingerprint(before)!=before_history_fingerprint:
        raise ValueError("original fixture checkpoint digest mismatch")
    # Ensure the complete observed history is semantically valid as well as
    # its persisted row/metadata hashes; nothing after the matched prefix is
    # discarded or silently accepted if it is inconsistent.
    _replay_generic(b,current)
    expected,reconstructed=_derive_fixture_transition(b,before,scenario,
        result_protocol=RESULT_PROTOCOL,reducer=_replay_generic)
    # Compare exact canonical payloads, not Python's loose equality of
    # bool/int/numeric values. The exact prefix must include the whole batch.
    matched=len(events)>=len(expected) and _fingerprint(events[:len(expected)])==_fingerprint(expected)
    if not matched:
        status="HOLD_ORIGINAL_TRANSITION_NOT_MATCHED"
    elif reconstructed["new_recorded_events"]==0:
        status="MATCHED_EXISTING_FIXTURE_EVENTS_ONLY"
    else:
        status="MATCHED_RETAINED_FIXTURE_TRANSITION"
    out=dict(protocol="goal5_local_fixture_transition_verification_v1",status=status,
        blueprint_fingerprint=b["blueprint_fingerprint"],scenario_fingerprint=_fingerprint(scenario),
        before_event_count=before_event_count,before_history_fingerprint=before_history_fingerprint,
        current_recorded_event_count=len(events),current_history_fingerprint=_fingerprint(events),
        later_recorded_events=len(events)-len(expected) if matched else None,
        reconstructed_receipt=reconstructed if matched else None,
        reconstructed_receipt_fingerprint=_fingerprint(reconstructed) if matched else None,
        verification_fixture_attempts=0,external_effects=0,native_assignment_authenticated=False,
        command_occurrence_authenticated=False,actual_receipts_authenticated=False,
        execution_authorized=False,authority=NOT_AUTHORIZED)
    return dict(out,verification_fingerprint=_fingerprint(out))
