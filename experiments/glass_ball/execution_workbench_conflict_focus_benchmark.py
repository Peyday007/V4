"""Controlled matched query work and coverage; no live provider or cash outcome."""
import json
from pathlib import Path
from test_execution_workbench_conflict_focus import CASES,ALTS,CUT,BUDGET,setup
from test_execution_workbench_query_progress import Transport,notes
from execution_workbench_round import start,complete
from execution_workbench_query_progress import prepare_query_progress,start_query_progress

def arm(case,kind):
    q,h,r,opts,tid=setup(case,kind=="focused")
    prior=[r]; traces=[]; covered=set(ALTS[:2])
    for i in range(2):
        if kind=="manual":
            # Independent competent baseline: explicit reviewed support,
            # disputed proposition retained. Never uses the new policy.
            options=dict(opts,**BUDGET)
            options.update(query_policy="BOUNDED_PRIORITY_TASK_COVERAGE",
                anchors=[a for a in opts["anchors"] if a["alternative"] not in covered],
                defer_associations=opts["defer_associations"]+
                    [dict(task_id=tid,alternative=a) for a in ALTS if a in covered])
            t=Transport(); rr=start(q,h,[],**options,source_reader=t,search_reader=t)
        else:
            p=prepare_query_progress(q,h,prior,**BUDGET)
            assert p["next_action"]=="IMPORT_EXACT_SEARCH_RESULT"
            t=Transport()
            rr=start_query_progress(q,h,prior,**BUDGET,expected_fingerprint=p["progress_fingerprint"],source_reader=t,search_reader=t)
        review=rr["collection"]["review_items"]
        alts=[x["alternative"] for x in review]
        new=[a for a in alts if a not in covered and a!=ALTS[2]]
        old=[a for a in alts if a in covered]
        covered.update(new)
        out=complete(rr,notes(rr),recheck_by=CUT)
        task=next(x for x in out["workbench"]["next_tasks"] if x["task_id"]==tid)
        assert task["route"]=="RESOLVE_CONFLICT" and task["alternatives"]==ALTS
        assert task["independent_review_required"] and not out["execution_authorized"]
        traces.append(dict(queries=t.searches,reads=t.reads,reviewed=alts,
            new_alternatives=new,repeated_supported=old,conflict_route=task["route"],
            task_count=len(out["workbench"]["tasks"]),retained_waves=len(out["waves"])))
        prior.append(rr);h=out["waves"]
        q=dict(out["next_request"],as_of=f"2027-01-04T{11+i}:00:00Z")
    return dict(waves=traces,untouched_remaining=[a for a in ALTS[3:] if a not in covered],
        live_or_independent_superiority_proven=False)

def evaluate():
    result=[]
    for case in CASES:
        legacy=arm(case,"legacy");focused=arm(case,"focused");manual=arm(case,"manual")
        assert focused==manual
        assert len(legacy["untouched_remaining"])==2 and not focused["untouched_remaining"]
        result.append(dict(fixture=case[0],lever=case[3][0],legacy=legacy,focused=focused,competent_manual_reference=manual))
    totals={}
    for key in ("legacy","focused","competent_manual_reference"):
        waves=[w for c in result for w in c[key]["waves"]]
        totals[key]=dict(queries=sum(len(w["queries"]) for w in waves),
            reads=sum(len(w["reads"]) for w in waves),reviewed=sum(len(w["reviewed"]) for w in waves),
            newly_covered=sum(len(w["new_alternatives"]) for w in waves),
            repeated_supported=sum(len(w["repeated_supported"]) for w in waves),
            disputed_reviews=sum(ALTS[2] in w["reviewed"] for w in waves),
            remaining_unknown=sum(len(c[key]["untouched_remaining"]) for c in result))
    return dict(origin="SYNTHETIC_CONTROLLED_FIXTURES_ONLY",cases=result,totals=totals,
        limitations="Same deliberate conflict topology across four distinct mechanisms. Context-only classifications supplied by fixture. No actual research-time, source authenticity, market outcome or commercial superiority proven.")

if __name__=="__main__":
    out=evaluate()
    Path("goal5_conflict_focus_receipt_20261227.json").write_text(json.dumps(out,indent=2)+"\n")
    print(json.dumps(out["totals"],indent=2))
