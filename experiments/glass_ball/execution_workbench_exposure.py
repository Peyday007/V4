"""Offline review of supplied treatment-exposure context on exact matched units.

No transport, actual treatment assignment, receipt authentication, statistical
inference or authority. Actual comparator always retains all preassigned units.
"""
from copy import deepcopy
from execution_intelligence import _fingerprint, _ids, _time, NOT_AUTHORIZED
from execution_workbench import _fields
from execution_workbench_cohort import validate_design

_STATUS=("EXPOSURE_CONFIRMED","ATTEMPT_ONLY","NOT_EXPOSED","UNKNOWN")
_ARMS=("control","variant")
_MAX_EVENTS=100000
_COUNTERS=("eligible_count","missing_history_units","incomplete_history_units",
           "complete_declared_history_units","unresolved_event_units","known_assigned_only_units",
           "known_other_only_units","known_both_arms_units","known_crossover_units",
           "conditional_no_exposure_units","unknown_confirmed_arm_units","outside_window_units")


def _references(values,used):
    values=_ids(values)
    if not values or len(set(values))!=len(values) or used.intersection(values):
        raise ValueError("distinct explicit exposure history and event receipt references required")
    used.update(values)


def review(packet,experiment,cohort,records,*,observed_through):
    """Review every eligible unit, including missing records, on exact cutoff.

    Caller-declared completeness is never independently verified. Confirmed
    events mean only the supplied label; attempts do not prove exposure or
    absence. Outside-window and contrary evidence are retained, not reassigned.
    """
    validate_design(packet,experiment,cohort)
    start,end=_time(experiment["starts_at"]),_time(experiment["closes_at"])
    if _time(observed_through)!=end:raise ValueError("exact common observation cutoff required")
    expected={a["unit_id"]:a for a in cohort["assignments"]}
    if not isinstance(records,list) or len(records)>len(expected):
        raise ValueError("bounded explicit unit exposure histories required")
    used={cohort["assignment_receipt_id"],*(r for a in cohort["assignments"] for r in a["eligibility_receipt_ids"])}
    event_ids=set();indexed={};count=0
    for row in records:
        _fields(row,("unit_id","complete","events","receipt_ids"))
        unit=_ids([row["unit_id"]])[0]
        if unit not in expected or unit in indexed or type(row["complete"]) is not bool:
            raise ValueError("unique preassigned eligible unit and explicit completeness required")
        _references(row["receipt_ids"],used)
        if not isinstance(row["events"],list):raise ValueError("explicit exposure event list required")
        count+=len(row["events"])
        if count>_MAX_EVENTS:raise ValueError("bounded exposure events required")
        events=[]
        for ev in row["events"]:
            _fields(ev,("event_id","arm","status","occurred_at","receipt_ids"))
            eid=_ids([ev["event_id"]])[0]
            if eid in event_ids or ev["status"] not in _STATUS or ev["arm"] not in (*_ARMS,None):
                raise ValueError("unique event identity, explicit exposure status and declared arm or unknown required")
            event_ids.add(eid);_references(ev["receipt_ids"],used)
            when=_time(ev["occurred_at"])
            window="BEFORE_WINDOW" if when<start else "AFTER_WINDOW" if when>end else "IN_WINDOW"
            events.append(dict(event=deepcopy(ev),event_fingerprint=_fingerprint(ev),window_status=window))
        indexed[unit]=(row,events)

    counters={a:{k:0 for k in _COUNTERS} for a in _ARMS};units=[];tasks=[]
    for assignment in cohort["assignments"]:
        uid,arm=assignment["unit_id"],assignment["arm"];t=counters[arm];t["eligible_count"]+=1
        row,events=indexed.get(uid,(None,[]))
        inside=[e["event"] for e in events if e["window_status"]=="IN_WINDOW"]
        outside=len(events)-len(inside)
        confirmed=[ev for ev in inside if ev["status"]=="EXPOSURE_CONFIRMED"]
        known={ev["arm"] for ev in confirmed if ev["arm"] is not None}
        unknown_arm=sum(ev["arm"] is None for ev in confirmed)
        unresolved=sum(ev["status"] in ("ATTEMPT_ONLY","UNKNOWN") for ev in inside)
        other=any(a!=arm for a in known)
        relation=("BOTH_ARMS_OBSERVED" if len(known)==2 else "OTHER_ONLY_OBSERVED" if other
                  else "ASSIGNED_ONLY_OBSERVED" if arm in known else "CONFIRMED_ARM_UNKNOWN" if unknown_arm else "NONE_OBSERVED")
        if row is None:coverage="MISSING_HISTORY";t["missing_history_units"]+=1
        elif not row["complete"]:coverage="INCOMPLETE_HISTORY";t["incomplete_history_units"]+=1
        else:
            coverage="COMPLETE_DECLARED_UNRESOLVED_EVENTS" if unresolved or unknown_arm else "COMPLETE_DECLARED_CONTEXT"
            t["complete_declared_history_units"]+=1
        conditional_none=bool(row is not None and row["complete"] and not confirmed and not unresolved)
        reasons=[]
        if row is None:reasons.append("MISSING_HISTORY")
        elif not row["complete"]:reasons.append("INCOMPLETE_HISTORY")
        if unresolved:reasons.append("ATTEMPT_OR_UNKNOWN_EVENT_REQUIRES_ORIGINAL_CONTEXT")
        if unknown_arm:reasons.append("CONFIRMED_EVENT_ARM_UNKNOWN")
        if other:reasons.append("KNOWN_OTHER_ARM_EXPOSURE_CONTEXT")
        if outside:reasons.append("OUTSIDE_WINDOW_EVENT_CONTEXT")
        if conditional_none:reasons.append("NO_EXPOSURE_ASSERTED_REVIEW_ACTUAL_HISTORY")
        for key,val in (("unresolved_event_units",bool(unresolved or unknown_arm)),
                        ("known_assigned_only_units",relation=="ASSIGNED_ONLY_OBSERVED"),
                        ("known_other_only_units",relation=="OTHER_ONLY_OBSERVED"),
                        ("known_both_arms_units",relation=="BOTH_ARMS_OBSERVED"),
                        ("known_crossover_units",other),("conditional_no_exposure_units",conditional_none),
                        ("unknown_confirmed_arm_units",bool(unknown_arm)),("outside_window_units",bool(outside))):
            t[key]+=int(val)
        item=dict(unit_id=uid,assigned_arm=arm,match_id=assignment["match_id"],coverage_status=coverage,
            record_fingerprint=None if row is None else _fingerprint(row),
            history_receipt_ids=[] if row is None else list(row["receipt_ids"]),events=events,
            known_relation=relation,confirmed_in_window_count=len(confirmed),
            unresolved_in_window_event_count=unresolved,unknown_arm_confirmed_count=unknown_arm,
            outside_window_event_count=outside,conditional_no_exposure_asserted=conditional_none,
            actual_exposure_authenticated=False,review_reasons=reasons)
        units.append(item)
        for reason in reasons:
            spec=dict(unit_id=uid,assigned_arm=arm,match_id=assignment["match_id"],reason=reason,
                      record_fingerprint=item["record_fingerprint"])
            tasks.append(dict(spec,task_id=_fingerprint({"design":cohort["design_fingerprint"],"task":spec})))
    out=dict(protocol="goal5_untrusted_matched_exposure_review_v1",design_fingerprint=cohort["design_fingerprint"],
        records_fingerprint=_fingerprint(records),observed_through=experiment["closes_at"],
        units=units,arms=counters,review_tasks=tasks,
        review_route="RECONCILE_EXPOSURE_CONTEXT" if tasks else "INDEPENDENT_EXPOSURE_REVIEW_REQUIRED",
        assignment_authenticated=False,actual_exposure_authenticated=False,actual_receipts_authenticated=False,
        causal_superiority_proven=False,best_proven=False,execution_authorized=False,authority=NOT_AUTHORIZED,
        limitations="Caller-supplied labels, timestamps and completeness only. Known exposure relations describe observed "
                    "in-window labels, including partial histories; unknown events/arm, missing histories and out-of-window "
                    "events stay visible. Do not infer exposure from attempts or absence from missing observations. "
                    "Never change actual assignment or omit any eligible unit from the existing outcome comparison. "
                    "Independent evidence must establish real assignment, exposure, completeness and attribution.")
    return dict(out,exposure_review_fingerprint=_fingerprint(out))
