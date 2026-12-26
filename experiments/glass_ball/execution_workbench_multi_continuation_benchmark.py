"""Matched multi-origin union versus competent exact manual common-budget queue.

All original rounds and explicit labels are synthetic. Baseline coalesces
duplicates, preserves attribution/deferrals and obeys the same budget. Count
caller-side union assembly, not commercial gains or measured time.
"""
import json
from unittest.mock import patch
from execution_workbench import build
from execution_workbench_continuation import prepare_multi_continuation_round,start_multi_continuation_round
from execution_workbench_round import start,complete
from execution_workbench_heldout_context_benchmark import ORACLE,req,url,ts,OPTS
from execution_workbench_heldout_search_review_benchmark import Reader
from execution_workbench_bound_continuation_benchmark import FixtureClock,_notes

MODES=("distinct_unread","duplicate_exact_association","shared_body_two_alternatives","two_origin_deferral")

def _case(case,mode):
    q=req(case,case["w1"]);q["as_of"]=ts("09:00")
    t=next(t["task_id"] for t in build(q)["tasks"] if t["lever"]=="permissions")
    a,b=url(case,"multi-a"),url(case,"multi-b")
    da=dict(task_id=t,alternative="A",urls=[a])
    db=dict(task_id=t,alternative="B",urls=[b if mode==MODES[0] else a])
    hold=mode==MODES[3]
    if mode==MODES[1]:db=dict(da)
    if hold:db=dict(da,urls=[b])
    deferrals=[dict(task_id=t,alternative="A")] if hold else []
    zero=dict(OPTS,max_fresh_reads=0,defer_associations=deferrals)
    first=start(q,[],[da],**zero)
    q2=dict(q,as_of=ts("09:01"))
    second=start(q2,[],[db],**zero)
    current=dict(q,as_of=ts("10:00"));origins=[first,second]
    budget=2 if mode in (MODES[0],MODES[3]) else 1
    per=2 if hold else 1
    opts=dict(max_urls_per_association=per,max_unique_urls=budget,max_fresh_reads=budget)
    # Predeclared competent baseline exact union and provenance, not calls to allocator.
    manual=[da] if mode==MODES[1] else [dict(da,urls=[a,b])] if hold else [da,db]
    expected_sources={(t,d["alternative"],u):[r["round_fingerprint"] for r,d0 in zip(origins,[da,db])
                     if d0["alternative"]==d["alternative"] and u in d0["urls"]]
                     for d in manual for u in d["urls"]}
    partial_held=None
    if hold:
        choices=[dict(task_id=t,alternative="A",origin_round_fingerprint=r["round_fingerprint"]) for r in origins]
        partial=prepare_multi_continuation_round(current,[],origins,**opts,resume_origins=choices[:1])
        partial_held=not partial["continuation"]["directives"] and [x["resumed"] for x in partial["continuation"]["origin_deferrals"]]==[True,False]
        opts["resume_origins"]=choices
    p=prepare_multi_continuation_round(current,[],origins,**opts)
    plan=p["continuation"]
    actual_sources={(r["task_id"],r["alternative"],r["url"]):[s["origin_round_fingerprint"] for s in r["sources"]]
                    for r in plan["leads"]}
    rdr1=Reader({a:"Fixture body A",b:"Fixture body B"});rdr2=Reader({a:"Fixture body A",b:"Fixture body B"})
    baseline=start(current,[],manual,**dict(OPTS,max_urls_per_association=per,max_unique_urls=budget,max_fresh_reads=budget),source_reader=rdr1)
    actual=start_multi_continuation_round(current,[],origins,**opts,expected_fingerprint=p["manifest_fingerprint"],source_reader=rdr2)
    assert plan["directives"]==manual
    m=complete(baseline,_notes(baseline),recheck_by=ts("12:00"))
    n=complete(actual,_notes(actual),recheck_by=ts("12:00"))
    assert not n["execution_authorized"] and not m["execution_authorized"]
    assert plan["search_calls"]==0 and actual["search_result"] is None
    return dict(case=case["id"],mode=mode,exact_origin_catalog_match=actual_sources==expected_sources,
        original_attributions=len(da["urls"])+len(db["urls"]),unique_lead_rows=len(actual_sources),
        exact_history_and_decision_match=m["waves"]==n["waves"] and m["workbench"]==n["workbench"] and m["unresolved"]==n["unresolved"],
        exact_reader_vector_match=rdr1.calls==rdr2.calls,baseline_reads=len(rdr1.calls),direct_reads=len(rdr2.calls),
        baseline_reviews=len(_notes(baseline)),direct_reviews=len(_notes(actual)),
        baseline_union_directives=len(manual),direct_union_directives=0,manifest_selectors=1,
        partial_origin_hold_preserved=partial_held,search_calls=plan["search_calls"])

def evaluate():
    with patch("execution_workbench_sources.datetime",FixtureClock):
        rows=[_case(c,mode) for c,mode in zip(json.loads(ORACLE.read_text())["cases"],MODES,strict=True)]
    total=lambda k:sum(r[k] for r in rows)
    return dict(protocol="goal5_controlled_multi_origin_continuation_v1",cases=rows,
        exact_origin_catalog_matches=total("exact_origin_catalog_match"),
        exact_history_decision_matches=total("exact_history_and_decision_match"),
        exact_reader_vector_matches=total("exact_reader_vector_match"),
        original_attributions=total("original_attributions"),unique_lead_rows=total("unique_lead_rows"),
        baseline_reads=total("baseline_reads"),direct_reads=total("direct_reads"),
        baseline_reviews=total("baseline_reviews"),direct_reviews=total("direct_reviews"),
        baseline_union_directives=total("baseline_union_directives"),direct_union_directives=0,
        manifest_selectors=total("manifest_selectors"),search_calls=total("search_calls"),
        partial_origin_holds_preserved=sum(r["partial_origin_hold_preserved"] is True for r in rows),
        actual_superiority_proven=False,execution_authorized=False,actual_cash=None,actual_human_minutes=None,
        comparison="Competent manual exact union and shared budget, caller-side assembly only; no time/cash or live gains claimed.")
if __name__=="__main__":print(json.dumps(evaluate(),sort_keys=True,indent=2))
