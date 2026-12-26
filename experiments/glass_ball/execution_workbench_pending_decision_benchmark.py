"""Synthetic decision replay against the exact prior routing modules.

Run this same script with --parent-dir holding the three original files
from the pinned parent commit. Inputs, quotes and timestamps are controlled,
not claims of actual market performance; no source or model calls.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
from unittest.mock import patch
from datetime import datetime, timezone

PINS = {
    "execution_workbench_decisions.py":"10088dbfb37e43ecc30dcd4224ec3b4936189ab0",
    "execution_workbench_priority_value.py":"c33d55a43a21aa5a59df722333689eaa0382e5a8",
    "execution_workbench_numeric.py":"9b966621b7e348c1249b13674d70605546a7423b",
}
PARENT="793f3e5b63b0f2f479ec3ceedc4ab7ba91ad6cd1"

def blob(p):
    b=p.read_bytes()
    return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()

def run():
    from test_execution_workbench_pending_decisions import baseline, mutation, SCOPES
    from execution_workbench_priority_value import prioritize
    from test_execution_workbench_priority_value import rows
    import execution_workbench_sources as sources
    from execution_intelligence import _fingerprint

    class Clock(datetime):
        @classmethod
        def now(cls,tz=None):
            return cls(2026,12,25,13,tzinfo=tz or timezone.utc)

    results=[]
    with patch.object(sources,"datetime",Clock):
        for i,scope in enumerate(SCOPES):
            for mode in ("clean","failed_parent","unreviewed_parent","failed_child","unreviewed_child","unmapped_child"):
                args,policy=baseline(scope) if mode=="clean" else mutation(scope,mode)
                result=prioritize(*args,policy)
                decision=result["numeric_comparison"]["decision_challenge"]
                queue=rows(result);charge=queue["charge","Owned"]
                cell=next(x for x in decision["cells"] if x["criterion"]["key"]=="charge" and x["alternative"]=="Owned")
                results.append(dict(fixture=i,mode=mode,input_digest=_fingerprint([args,policy]),
                    output_digest=_fingerprint(result),charge_constraint=charge["constraint_tests"][0]["status"],
                    charge_route=charge["route"],charge_context=cell["status"],
                    exact_pending=cell.get("pending_source_context",[]),
                    review_ready=cell in decision["independent_review_queue"],
                    time_route=queue["time","Owned"]["route"],
                    competing_charge_route=queue["charge","Authorized brokerage"]["route"],
                    all_task_ids=[t["task_id"] for t in result["all_execution_tasks"]],
                    arithmetic_available=bool(result["numeric_comparison"]["comparisons"][0]["differences"]),
                    execution_authorized=result["execution_authorized"]))
    return dict(protocol="goal5_controlled_pending_decision_replay_v1",pinned_parent=PARENT,results=results,
                actual_market_evidence=False,actual_superiority_proven=False,execution_authorized=False)

def compare(before,after):
    assert before["protocol"]==after["protocol"]=="goal5_controlled_pending_decision_replay_v1"
    assert before["pinned_parent"]==after["pinned_parent"]==PARENT
    assert len(before["results"])==len(after["results"])==18
    pairs=list(zip(before["results"],after["results"]))
    assert all(a["fixture"]==b["fixture"] and a["mode"]==b["mode"] and
               a["input_digest"]==b["input_digest"] and a["all_task_ids"]==b["all_task_ids"] and
               a["competing_charge_route"]==b["competing_charge_route"] and not a["execution_authorized"]
               and not b["execution_authorized"] for a,b in pairs)
    clean=[(a,b) for a,b in pairs if a["mode"]=="clean"]
    pending=[(a,b) for a,b in pairs if "parent" in a["mode"] or a["mode"] in ("failed_child","unreviewed_child")]
    unmapped=[(a,b) for a,b in pairs if a["mode"]=="unmapped_child"]
    assert len(clean)==3 and len(pending)==12 and len(unmapped)==3
    assert all(a==b for a,b in clean)
    assert all(a["charge_constraint"]=="CONDITIONAL_BREACH" and a["time_route"]=="DEFER_PENDING_BLOCKER_REVIEW"
               and b["charge_constraint"]=="UNKNOWN" and b["time_route"]!="DEFER_PENDING_BLOCKER_REVIEW"
               and b["exact_pending"] for a,b in pending)
    assert all(a["review_ready"] and not b["review_ready"] and
               b["charge_route"]=="MAP_RETAINED_CRITERION_CONTEXT" for a,b in unmapped)
    summary=dict(cases=len(pairs),matched_inputs=len(pairs),exact_clean_outputs=len(clean),affected_pending_cases=len(pending),
                false_conditional_breaches_before=len(pending),false_conditional_breaches_after=0,
                premature_deferrals_before=len(pending),premature_deferrals_after=0,
                unmapped_child_ready_before=len(unmapped),unmapped_child_ready_after=0,
                other_alternative_routes_unchanged=len(pairs),all_task_ids_unchanged=len(pairs),
                actual_market_evidence=False,actual_superiority_proven=False)
    return dict(protocol="goal5_matched_pending_decision_comparison_v1",summary=summary,before=before,after=after)

def main():
    p=argparse.ArgumentParser()
    opt=p.add_mutually_exclusive_group()
    opt.add_argument("--parent-dir",type=Path)
    opt.add_argument("--compare",nargs=2,type=Path,metavar=("BEFORE","AFTER"))
    args=p.parse_args()
    if args.compare:
        print(json.dumps(compare(*(json.loads(p.read_text()) for p in args.compare)),sort_keys=True,indent=2))
        return
    if args.parent_dir:
        assert all(blob(args.parent_dir/n)==sha for n,sha in PINS.items()),"parent module integrity mismatch"
        sys.path.insert(0,str(args.parent_dir.resolve()))
    print(json.dumps(run(),sort_keys=True,separators=(",",":")))

if __name__=="__main__":main()
