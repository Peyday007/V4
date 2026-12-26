"""Predeclared controlled generic recovery across four distinct mechanisms.

A competent exact-event checklist is represented by predetermined statuses,
attempt counts and unresolved outcomes. No real receipt, effect, provider,
customer, monetary or human-time result. Batch boundaries are identical
for both fixture execution modes and invalid recovery is a separate control.
"""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from execution_intelligence import _fingerprint
from execution_workbench_automation import rehearse,rehearse_persisted,PROTOCOL
from execution_workbench_automation_benchmark import CASES,_fixture

# Exact statuses specified before any reducer call.
MATRIX=(
    dict(mode="confirmed_effect",expected=["FIXTURE_AMBIGUOUS","FIXTURE_RECONCILED_ACKNOWLEDGED",
        "ALREADY_ACKNOWLEDGED","EXACT_EVENT_REPLAY"],attempts=1,pending=0),
    dict(mode="confirmed_no_effect_gates_and_retry",expected=["FIXTURE_AMBIGUOUS","FIXTURE_RECONCILED_NO_EFFECT",
        "GATE_HOLD","FIXTURE_ACKNOWLEDGED","ALREADY_ACKNOWLEDGED"],attempts=2,pending=0),
    dict(mode="second_ambiguous_at_retry_limit",expected=["FIXTURE_AMBIGUOUS","FIXTURE_RECONCILED_NO_EFFECT",
        "FIXTURE_AMBIGUOUS","FIXTURE_RECONCILED_NO_EFFECT","RETRY_LIMIT_HOLD"],attempts=2,pending=0),
    dict(mode="unresolved_cannot_repeat",expected=["FIXTURE_AMBIGUOUS","RECONCILIATION_HOLD",
        "DUPLICATE_UNIT_HOLD","EXACT_EVENT_REPLAY"],attempts=1,pending=1),
)

def _scenario(b,events):
    return dict(protocol=PROTOCOL,blueprint_fingerprint=b["blueprint_fingerprint"],events=events)

def _resolution(e,eid,outcome):
    return {**{k:e[k] for k in ("request_id","operator_id","unit_id","alternative_id")},
            "event_id":eid,"fixture_resolution":dict(ambiguous_event_id=e["event_id"],
            ambiguous_event_fingerprint=_fingerprint(e),outcome=outcome)}

def _events(case,s):
    args,b,batches,_,_=_fixture(case)
    e=dict(batches[0][0],event_id="fixture_start",gates=dict.fromkeys(b["required_gates"],"FIXTURE_PASS"),fixture_effect="AMBIGUOUS")
    ack=dict(e,event_id="fixture_next",fixture_effect="ACKNOWLEDGED")
    no=_resolution(e,"fixture_resolve","NO_EFFECT")
    if s["mode"]=="confirmed_effect":
        yes=_resolution(e,"fixture_resolve","ACKNOWLEDGED")
        events=[e,yes,ack,yes]
    elif s["mode"]=="confirmed_no_effect_gates_and_retry":
        denied=dict(ack,event_id="fixture_denied",gates=dict(ack["gates"],owner_action="FIXTURE_DENIED"))
        events=[e,no,denied,ack,dict(ack,event_id="fixture_repeat")]
    elif s["mode"]=="second_ambiguous_at_retry_limit":
        again=dict(e,event_id="fixture_second")
        events=[e,no,again,_resolution(again,"fixture_second_resolve","NO_EFFECT"),ack]
    else:
        events=[e,ack,dict(ack,event_id="fixture_different",request_id="fixture_other_request"),e]
    return args,b,events

def evaluate():
    rows=[]
    for case,s in zip(CASES,MATRIX,strict=True):
        args,b,events=_events(case,s)
        with TemporaryDirectory() as d:
            p=Path(d)/"fixture.sqlite"
            first=rehearse_persisted(p,*args,_scenario(b,events[:1]),initialize=True)
            invalid=_resolution(events[0],"fixture_forged","NO_EFFECT")
            invalid["fixture_resolution"]["ambiguous_event_fingerprint"]="0"*64
            try:
                rehearse_persisted(p,*args,_scenario(b,[invalid]))
            except ValueError:
                rejected=True
            else:
                rejected=False
            unchanged=rehearse_persisted(p,*args,_scenario(b,[]))["history_fingerprint"]==first["history_fingerprint"]
            second=rehearse_persisted(p,*args,_scenario(b,events[1:3]))
            third=rehearse_persisted(p,*args,_scenario(b,events[3:]))
        exact=rehearse(*args,_scenario(b,events))
        trace=first["trace"]+second["trace"]+third["trace"]
        expected=dict(statuses=s["expected"],attempts=s["attempts"],pending=s["pending"])
        actual=dict(statuses=[x["status"] for x in trace],attempts=third["fixture_attempts"],
                    pending=len(third["pending_ambiguous_request_ids"]))
        assert all(not r["execution_authorized"] and r["external_effects"]==0 for r in (first,second,third,exact))
        rows.append(dict(mechanism=case[0],mode=s["mode"],checklist=expected,workbench=actual,
            matched=actual==expected,durable_pure_trace_match=trace==exact["trace"],
            forged_resolution_rejected=rejected,invalid_history_unchanged=unchanged,
            distinct_assigned_fixture_units=1,external_effects=0))
    return dict(protocol="goal5_controlled_automation_recovery_benchmark_v1",cases=rows,
        matched_cases=sum(r["matched"] for r in rows),
        durable_pure_matches=sum(r["durable_pure_trace_match"] for r in rows),
        immutability_controls=sum(r["forged_resolution_rejected"] and r["invalid_history_unchanged"] for r in rows),
        checklist_attempts=sum(r["checklist"]["attempts"] for r in rows),
        workbench_attempts=sum(r["workbench"]["attempts"] for r in rows),
        actual_cash=None,actual_human_minutes=None,actual_superiority_proven=False,execution_authorized=False)

if __name__=="__main__":print(json.dumps(evaluate(),sort_keys=True,indent=2))
