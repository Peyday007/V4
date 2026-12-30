"""Controlled fixture review-repeat comparison, no commercial/authority claims."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from execution_workbench_automation import (rehearse_persisted,inspect_persisted,
    prepare_persisted_fixture_conflict_review)
from test_execution_workbench_fixture_conflict_recovery import fixture,CASES,STATES,KEY
from test_execution_workbench_fixture_conflict_review import selection


def evaluate(reopens=3):
    if type(reopens) is not int or not 1<=reopens<=10:raise ValueError("bounded reopen count")
    results=[]
    for case,state in zip(CASES,STATES,strict=True):
        args,b,scenario,rows=fixture(case,state)
        with TemporaryDirectory() as d:
            old=Path(d)/"old.sqlite";new=Path(d)/"new.sqlite"
            first=rehearse_persisted(old,*args,scenario(rows),initialize=True)
            record=rehearse_persisted(new,*args,scenario(rows),initialize=True)
            assert first==record
            # Competent operator retains explicitly reviewed exact work IDs,
            # not a weaker bookmark on a potentially changed request ID.
            manual_reviewed={w["work_fingerprint"] for w in first[KEY]}
            picks=[selection(w,"fixture_review_"+str(i)) for i,w in enumerate(record[KEY])]
            prep=prepare_persisted_fixture_conflict_review(new,*args,picks)
            final=rehearse_persisted(new,*args,prep["review_scenario"])
            assert final[KEY]==[]
            assert {w["reviewed_work"]["work_fingerprint"] for w in final["fixture_conflict_review_history"]}==manual_reviewed
            old_pending=new_pending=manual_pending=0
            for _ in range(reopens):
                a=inspect_persisted(old,*args);c=inspect_persisted(new,*args)
                manual=[w for w in a[KEY] if w["work_fingerprint"] not in manual_reviewed]
                assert manual==c[KEY]
                assert a["current_fixture_recovery_worklist"]==c["current_fixture_recovery_worklist"]
                assert a["fixture_attempts"]==c["fixture_attempts"] and c["new_fixture_attempts"]==0
                old_pending+=len(a[KEY]);manual_pending+=len(manual);new_pending+=len(c[KEY])
            # Change an accepted owner's context if the fixture permits it.
            # Keep exact old rejection history; the manual and tool queues
            # must both reopen, not automatically dismiss the changed facts.
            change=None
            if state=="NO_EFFECT":change=dict(rows[0],event_id="fixture_changed_owner",fixture_effect="ACKNOWLEDGED")
            if state=="GATE_HOLD":change=dict(rows[0],event_id="fixture_changed_owner",gates=dict.fromkeys(b["required_gates"],"FIXTURE_PASS"),fixture_effect="ACKNOWLEDGED")
            if state=="AMBIGUOUS":
                change={k:v for k,v in rows[0].items() if k not in ("gates","fixture_effect")}
                from execution_intelligence import _fingerprint
                change.update(event_id="fixture_changed_owner",fixture_resolution=dict(ambiguous_event_id=rows[0]["event_id"],
                    ambiguous_event_fingerprint=_fingerprint(rows[0]),outcome="NO_EFFECT"))
            reopened_count=0
            if change:
                a=rehearse_persisted(old,*args,scenario([change]));c=rehearse_persisted(new,*args,scenario([change]))
                manual=[w for w in a[KEY] if w["work_fingerprint"] not in manual_reviewed]
                assert c[KEY]==manual and len(manual)==3
                assert a["fixture_attempts"]==c["fixture_attempts"]
                assert a["current_fixture_recovery_worklist"]==c["current_fixture_recovery_worklist"]
                assert not any(w["matches_current_conflict"] for w in c["fixture_conflict_review_history"])
                reopened_count=len(manual)
            results.append(dict(mechanism=case[0],initial_conflicts=len(first[KEY]),review_records=len(picks),
                unchanged_reopen_pending_presentations=dict(previous=old_pending,manual=manual_pending,tool=new_pending),
                changed_owner_conflicts_reopened=reopened_count,exact_manual_pending_and_accepted_recovery=True,
                new_fixture_attempts_from_conflict_review=final["new_fixture_attempts"]))
    return dict(protocol="goal5_fixture_conflict_review_repetition_v1",reopens=reopens,results=results,
        external_effects=0,actual_human_minutes=None,actual_superiority_proven=False,execution_authorized=False,
        limitation="Prior queue presentations are repeated outstanding review work; no human or provider time measured. Competent manual exact-ID ledger matches tool.")


if __name__=="__main__": print(json.dumps(evaluate(),indent=2))
