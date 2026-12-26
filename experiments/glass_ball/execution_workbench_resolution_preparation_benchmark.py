"""Matched offline resolution assembly against a competent exact worksheet.

Baseline gets the same current worksheet and explicit decisions. It builds
the current event schema directly; the workbench accepts four choice fields.
No claim of saved real human time, actual authority, or successful execution.
"""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from execution_intelligence import _fingerprint
from execution_workbench_automation import prepare_fixture_resolution, rehearse, rehearse_persisted
from execution_workbench_automation_benchmark import CASES,_fixture
from execution_workbench_automation_recovery_benchmark import _scenario


def _manual(e,outcome,eid):
    return dict(event_id=eid,request_id=e["request_id"],operator_id=e["operator_id"],
        unit_id=e["unit_id"],alternative_id=e["alternative_id"],
        fixture_resolution=dict(ambiguous_event_id=e["event_id"],
            ambiguous_event_fingerprint=_fingerprint(e),outcome=outcome))


def _exercise(case,i,*,journal_compare=None):
    args,b,rows,_,_=_fixture(case)
    a=dict(rows[0][0],event_id="fixture_ambiguous_a",fixture_effect="AMBIGUOUS",
        gates=dict.fromkeys(b["required_gates"],"FIXTURE_PASS"))
    second=dict(a,event_id="fixture_ambiguous_second")
    other=dict(a,event_id="fixture_ambiguous_b",request_id="fixture_other",unit_id="fixture_other_unit")
    accepted=dict(a,event_id="fixture_retry",fixture_effect="ACKNOWLEDGED")
    # Each stage is fed exactly the same historical events and explicit choices.
    # Expected pending requests and attempt counts declared without reducer.
    if i==0:
        stages=[([a],[(a,"ACKNOWLEDGED","fixture_resolve_a")],[],1)]
    elif i==1:
        stages=[([a],[(a,"NO_EFFECT","fixture_resolve_a")],[],1)]
    elif i==2:
        stages=[([a],[(a,"NO_EFFECT","fixture_resolve_a")],[],1),
                ([second],[(second,"NO_EFFECT","fixture_resolve_second")],[],2)]
    else:
        stages=[([a,other],[(a,"ACKNOWLEDGED","fixture_resolve_a")],[other["request_id"]],2)]
    history=[];reports=[]
    with TemporaryDirectory() as root:
        path=Path(root)/"fixture.sqlite"
        for j,(incoming,choices,pending,attempts) in enumerate(stages):
            history.extend(incoming)
            before=rehearse_persisted(path,*args,_scenario(b,incoming),initialize=j==0)
            manual=[_manual(e,outcome,eid) for e,outcome,eid in choices]
            selections=[dict(request_id=e["request_id"],ambiguous_event_fingerprint=_fingerprint(e),
                             outcome=outcome,event_id=eid) for e,outcome,eid in choices]
            prepared=prepare_fixture_resolution(*args,_scenario(b,history),selections)
            extra={}
            if journal_compare is not None:
                prepared,extra=journal_compare(path,args,b,history,selections,prepared)
            exact=prepared["resolution_scenario"]==_scenario(b,manual)
            reread=rehearse_persisted(path,*args,_scenario(b,[]))
            unchanged=reread["history_fingerprint"]==before["history_fingerprint"]
            pure=rehearse(*args,_scenario(b,history+manual))
            durable=rehearse_persisted(path,*args,prepared["resolution_scenario"])
            history.extend(manual)
            same=pure["pending_ambiguous_request_ids"]==durable["pending_ambiguous_request_ids"]==pending
            exact &= pure["trace"][-len(manual):]==durable["trace"]
            assert not any(x["execution_authorized"] for x in (before,prepared,reread,pure,durable))
            reports.append(dict(stage=j+1,manual_resolution_fields=8*len(choices),caller_choice_fields=4*len(choices),
                choices=len(choices),exact_event_and_trace_match=exact,expected_pending_match=same,
                historical_attempt_count_match=durable["fixture_attempts"]==attempts,
                preparation_history_unchanged=unchanged,new_fixture_attempts=durable["new_fixture_attempts"],
                external_effects=durable["external_effects"],**extra))
        # Check actual retry rule following selected NO_EFFECT in case 2.
        retry_same=None
        if i==1:
            manual_after=rehearse(*args,_scenario(b,history+[accepted]))
            applied=rehearse_persisted(path,*args,_scenario(b,[accepted]))
            retry_same=applied["trace"]==manual_after["trace"][-1:] and applied["new_fixture_attempts"]==1
        if i==2:
            applied=rehearse_persisted(path,*args,_scenario(b,[accepted]))
            retry_same=applied["trace"][0]["status"]=="RETRY_LIMIT_HOLD" and applied["new_fixture_attempts"]==0
    return dict(mechanism=case[0],stages=reports,retry_rule_match=retry_same)


def evaluate():
    cases=[_exercise(case,i) for i,case in enumerate(CASES)]
    rows=[r for c in cases for r in c["stages"]]
    total=lambda k:sum(r[k] for r in rows)
    return dict(protocol="goal5_controlled_resolution_preparation_benchmark_v1",cases=cases,
        stages=len(rows),exact_event_trace_matches=total("exact_event_and_trace_match"),
        pending_matches=total("expected_pending_match"),attempt_count_matches=total("historical_attempt_count_match"),
        preparation_history_unchanged=total("preparation_history_unchanged"),explicit_choices=total("choices"),
        manual_resolution_fields=total("manual_resolution_fields"),caller_choice_fields=total("caller_choice_fields"),
        resolution_attempts=total("new_fixture_attempts"),external_effects=total("external_effects"),
        retry_rule_matches=sum(c["retry_rule_match"] is True for c in cases),
        actual_cash=None,actual_human_minutes=None,actual_superiority_proven=False,execution_authorized=False,
        comparison="Exact caller-field assembly counts, not time, money or proof of live reliability.")

if __name__=="__main__":print(json.dumps(evaluate(),sort_keys=True,indent=2))
