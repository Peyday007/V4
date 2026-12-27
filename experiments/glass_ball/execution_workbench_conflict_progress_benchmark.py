"""One-query budgets, matched controlled fixtures and explicit manual baseline."""
import json
from pathlib import Path
from test_execution_workbench_conflict_progress import CASES,ALTS,CUT,ONE,inputs,advance
from test_execution_workbench_conflict_focus import setup
from test_execution_workbench_query_progress import Transport,notes
from execution_workbench_round import start,complete
from execution_workbench_query_progress import prepare_query_progress

def arm(case,kind):
    if kind=="automatic":q,h,r,o,tid=inputs(case)
    else:q,h,r,o,tid=setup(case,True)
    prior=[r];traces=[];covered=set(ALTS[:2])
    for i in range(2):
        if kind=="manual":
            # The manual analyst recognizes a previously reviewed contrary
            # primary body is not a new source. Preserve the dispute and use
            # the budget on the remaining alternative without automatic help.
            hold=covered|{ALTS[2]};opts=dict(o,**ONE)
            opts.update(query_policy="BOUNDED_PRIORITY_TASK_COVERAGE",
                anchors=[a for a in o["anchors"] if a["alternative"] not in hold],
                defer_associations=o["defer_associations"]+[dict(task_id=tid,alternative=a) for a in ALTS if a in hold])
            t=Transport();rr=start(q,h,[],**opts,source_reader=t,search_reader=t)
            out=complete(rr,notes(rr),recheck_by=CUT)
        else:_,rr,out,t=advance(q,h,prior)
        alts=[x["alternative"] for x in rr["collection"]["review_items"]]
        newly=[a for a in alts if a not in covered and a!=ALTS[2]];covered.update(newly)
        task=next(x for x in out["workbench"]["next_tasks"] if x["task_id"]==tid)
        assert task["route"]=="RESOLVE_CONFLICT" and task["alternatives"]==ALTS
        assert task["independent_review_required"] and not out["execution_authorized"]
        traces.append(dict(queries=t.searches,reads=t.reads,reviewed=alts,new_alternatives=newly,retained_waves=len(out["waves"])))
        prior.append(rr);h=out["waves"];q=dict(out["next_request"],as_of=("2027-01-04T11:00:00Z" if i==0 else "2027-01-04T11:30:00Z"))
    final=prepare_query_progress(q,h,prior,**ONE) if kind!="manual" else None
    return dict(waves=traces,untouched_remaining=[a for a in ALTS[3:] if a not in covered],
        next_action=final["next_action"] if final else "MANUAL_SUPPLY_DISTINCT_CONFLICT_EVIDENCE",
        remaining_dispute=ALTS[2],next_query_count=len(final["round_preview"]["search_phrases"]) if final else 0)

def evaluate():
    cases=[]
    for case in CASES:
        prior=arm(case,"previous_policy");auto=arm(case,"automatic");manual=arm(case,"manual")
        assert auto["waves"]==manual["waves"] and auto["untouched_remaining"]==manual["untouched_remaining"]==[]
        assert len(prior["untouched_remaining"])==2 and auto["next_query_count"]==0
        assert auto["next_action"]=="SUPPLY_NEW_EXACT_CONFLICT_QUERY_OR_SOURCE"
        cases.append(dict(fixture=case[0],previous_policy=prior,automatic=auto,competent_manual_reference=manual))
    totals={}
    for key in ("previous_policy","automatic","competent_manual_reference"):
        waves=[w for c in cases for w in c[key]["waves"]]
        totals[key]=dict(queries=sum(len(w["queries"]) for w in waves),reads=sum(len(w["reads"]) for w in waves),
            newly_covered=sum(len(w["new_alternatives"]) for w in waves),
            repeated_disputed=sum(ALTS[2] in w["reviewed"] for w in waves),
            remaining_untouched=sum(len(c[key]["untouched_remaining"]) for c in cases),
            additional_automatic_queries=sum(c[key]["next_query_count"] for c in cases))
    return dict(origin="SYNTHETIC_CONTROLLED_FIXTURES_ONLY",cases=cases,totals=totals,
        limitations="Same conflict topology across four distinct fixture mechanisms; no commercial outcome, live time advantage, or authenticated independent evidence shown. Explicit changed query/source needed for remaining disputes; no source exhaustiveness claim.")

if __name__=="__main__":
    out=evaluate()
    Path("goal5_conflict_progress_receipt_20261227.json").write_text(json.dumps(out,indent=2)+"\n")
    print(json.dumps(out["totals"],indent=2))
