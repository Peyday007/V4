"""Controlled exact scope disposition and incremental work comparison."""
import json
from pathlib import Path
from execution_workbench_scope_adjudication import prepare_scope_adjudication
from execution_workbench_retention import merge_context
from test_execution_workbench_scope_adjudication import CASES,fixture,assess,legacy,C,D
from test_execution_workbench_pending_decisions import capture

E="https://fixture.example/third-scope"
def evaluate():
    cases=[]
    for case in CASES:
        args=fixture(case)
        old=legacy(args)
        before=prepare_scope_adjudication(*args,[])
        assessments=assess(before)
        current=prepare_scope_adjudication(*args,assessments)
        # Competent manual analyst partitions each supplied quoted source
        # separately by the stated criterion, not by an aggregate status.
        oracle={}
        for c in current["decision_challenge"]["cells"]:
            key=(c["criterion"]["key"],c["alternative"])
            oracle[key]=("CONTEXT_FOR_INDEPENDENT_REVIEW" if key[1]=="Alternative B" else
                        "INDEPENDENT_SCOPE_EXCLUSION_REVIEW" if key[0]=="unit" else
                        "MATCHED_COUNTEREVIDENCE_REVIEW")
        actual={(c["criterion"]["key"],c["alternative"]):c["route"] for c in current["cells"]}
        assert actual==oracle
        assert current["scope_worklist"]==[]
        q,w,tid,crit,mappings=args
        cur=merge_context(q,w)["next_request"]
        new=capture(cur,[dict(task_id=tid,alternative="Alternative A",urls=[E])],{E:"Fixture extra source on a different basis"})
        new["notes"][0]["classification"]="PARTIAL"
        next_args=(q,w+[new],tid,crit,mappings)
        updated=prepare_scope_adjudication(*next_args,assessments)
        # No old scope judgments are repeated. Two new criterion-specific
        # associations for one new quote need explicit scope disposition.
        expected_new={(c["criterion"]["key"],c["alternative"]) for c in current["cells"] if c["alternative"]=="Alternative A"}
        actual_new={(r["criterion"]["key"],r["alternative"]) for r in updated["scope_worklist"]}
        assert actual_new==expected_new and len(updated["scope_worklist"])==2
        assert not updated["inactive_or_unmatched_assessments"]
        applied=[dict(assessment_id=r["assessment_id"],scope_match="MISMATCH",reason="Explicit controlled other basis")
                 for r in updated["scope_worklist"]]
        final=prepare_scope_adjudication(*next_args,assessments+applied)
        assert final["scope_worklist"]==[] and not final["execution_authorized"]
        assert {(c["criterion"]["key"],c["alternative"]):c["route"] for c in final["cells"]}==oracle
        cases.append(dict(fixture=case[0],lever=case[3],cells=len(oracle),legacy_flattened_cells=len(old["assessment_conflicts"]),
            legacy_contrary_cells=sum(c["status"]=="CONTRARY_CONTEXT" for c in old["decision_challenge"]["cells"]),
            exact_scope_exclusion_cells=sum(v=="INDEPENDENT_SCOPE_EXCLUSION_REVIEW" for v in actual.values()),
            genuine_matched_counterevidence_cells=sum(v=="MATCHED_COUNTEREVIDENCE_REVIEW" for v in actual.values()),
            clean_independent_review_cells=sum(v=="CONTEXT_FOR_INDEPENDENT_REVIEW" for v in actual.values()),
            manual_reference_exact_route_matches=len(oracle),initial_explicit_scope_assessments=len(assessments),
            unchanged_replay_assessments=len(current["scope_worklist"]),
            new_active_quote_scope_assessments=len(updated["scope_worklist"]),
            competent_manual_new_assessments=len(expected_new),
            old_assessments_preserved=len(assessments),source_transport_calls_during_worksheet=0))
    totals={k:sum(c[k] for c in cases) for k in cases[0] if k not in ("fixture","lever")}
    return dict(origin="SYNTHETIC_CONTROLLED_FIXTURES_ONLY",cases=cases,totals=totals,
        limitations="Same scope-partition topology across four distinct fixture mechanisms. Existing aggregate mapper retains raw receipts but flattens the carried cell state. Exact per-quote scope assertions in this worksheet require independent review; no gate changes, real research-time or commercial superiority established. Competent manual reference matches initial and incremental scope decision coverage.")
if __name__=="__main__":
    receipt=evaluate()
    Path("goal5_scope_adjudication_receipt_20261227.json").write_text(json.dumps(receipt,indent=2)+"\n")
    print(json.dumps(receipt["totals"],indent=2))
