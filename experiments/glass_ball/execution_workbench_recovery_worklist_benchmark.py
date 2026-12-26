"""Held-out offline comparison of exact exception worksheet assembly.

The reference uses an independent indexed checklist over supplied fixture
observations. It retains current pointers, avoiding a deliberately slow scan.
Count caller-side worksheet assembly operations, not human minutes or costs.
"""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from execution_intelligence import _fingerprint
from execution_workbench_automation import rehearse, rehearse_persisted
from execution_workbench_automation_benchmark import CASES, _fixture
from execution_workbench_automation_recovery_benchmark import _scenario, _resolution

# Snapshot vectors are declared before either implementation is evaluated.
# Each tuple is (new fixture commands, accepted ambiguous event IDs and attempts).
def _cases():
    for i,case in enumerate(CASES):
        args,b,batches,_,_=_fixture(case)
        e=dict(batches[0][0],event_id="fixture_a",
               gates=dict.fromkeys(b["required_gates"],"FIXTURE_PASS"),fixture_effect="AMBIGUOUS")
        other=dict(e,event_id="fixture_b",request_id="fixture_other",unit_id="fixture_other_unit")
        retry=dict(e,event_id="fixture_a2")
        denied=dict(other,event_id="fixture_denied",gates=dict(e["gates"],owner_action="FIXTURE_DENIED"))
        no=_resolution(e,"fixture_no","NO_EFFECT")
        yes=_resolution(e,"fixture_yes","ACKNOWLEDGED")
        if i==0:
            snapshots=[([e],[("fixture_a",1)]),([yes],[])]
        elif i==1:
            snapshots=[([e,other],[("fixture_a",1),("fixture_b",1)]),([yes],[("fixture_b",1)])]
        elif i==2:
            snapshots=[([e],[("fixture_a",1)]),([no,retry],[("fixture_a2",2)]),
                       ([_resolution(retry,"fixture_final","NO_EFFECT")],[])]
        else:
            snapshots=[([denied,e],[("fixture_a",1)]),
                       ([e,dict(e,event_id="fixture_held",request_id="fixture_duplicate")],[("fixture_a",1)])]
        yield args,b,case[0],snapshots


def _manual_row(event,attempts):
    # Original event indexed by ID, not a retrospective search through history.
    # These are the eight values a caller must assemble/derive to make an exact
    # address from retained observations without a generated worksheet.
    return dict(request_id=event["request_id"],operator_id=event["operator_id"],
        unit_id=event["unit_id"],alternative_id=event["alternative_id"],
        ambiguous_event_id=event["event_id"],ambiguous_event_fingerprint=_fingerprint(event),
        attempts=attempts,retry_possible_if_no_effect=attempts<2,
        allowed_simulated_outcomes=["ACKNOWLEDGED","NO_EFFECT"],selected_outcome=None,
        requires_all_gates_rechecked=True,status="FIXTURE_RECONCILIATION_REQUIRED",
        execution_authorized=False)


def evaluate():
    cases=[]
    for args,b,name,snapshots in _cases():
        index={};history=[];rows=[]
        with TemporaryDirectory() as d:
            p=Path(d)/"fixture.sqlite"
            for i,(incoming,expected) in enumerate(snapshots):
                for event in incoming:
                    index.setdefault(event["event_id"],deepcopy(event))
                history.extend(incoming)
                manual=[_manual_row(index[eid],n) for eid,n in expected]
                written=rehearse_persisted(p,*args,_scenario(b,incoming),initialize=i==0)
                resumed=rehearse_persisted(p,*args,_scenario(b,[]))
                pure=rehearse(*args,_scenario(b,history))
                generated=resumed["pending_ambiguous_reviews"]
                for r in (written,resumed,pure):
                    assert r["external_effects"]==0 and not r["execution_authorized"]
                rows.append(dict(snapshot=i+1,pending_rows=len(expected),
                    manual_original_event_lookups=len(expected),
                    manual_address_values_assembled=8*len(expected),
                    generated_caller_original_event_lookups=0,
                    generated_caller_address_values_assembled=0,
                    generated_row_reads=len(generated),
                    exact_match=generated==manual,
                    restart_match=written["pending_ambiguous_reviews"]==generated==pure["pending_ambiguous_reviews"],
                    empty_restart_attempts=resumed["new_fixture_attempts"],
                    selected_outcomes=sum(r["selected_outcome"] is not None for r in generated)))
        cases.append(dict(mechanism=name,snapshots=rows))
    rows=[r for c in cases for r in c["snapshots"]]
    total=lambda k:sum(r[k] for r in rows)
    return dict(protocol="goal5_controlled_recovery_worklist_benchmark_v1",cases=cases,
        matched_snapshots=total("exact_match"),restart_matches=total("restart_match"),snapshots=len(rows),
        pending_rows=total("pending_rows"),manual_original_event_lookups=total("manual_original_event_lookups"),
        manual_address_values_assembled=total("manual_address_values_assembled"),
        generated_caller_original_event_lookups=total("generated_caller_original_event_lookups"),
        generated_caller_address_values_assembled=total("generated_caller_address_values_assembled"),
        generated_row_reads=total("generated_row_reads"),empty_restart_attempts=total("empty_restart_attempts"),
        selected_outcomes=total("selected_outcomes"),actual_human_minutes=None,actual_cash=None,
        actual_superiority_proven=False,execution_authorized=False,
        comparison="Counts of caller-side worksheet assembly against indexed predeclared fixture checklist; no real human timing, correctness of real effects, or commercial gain.")

if __name__=="__main__":print(json.dumps(evaluate(),sort_keys=True,indent=2))
