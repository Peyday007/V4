"""Offline held-out next-round workflow comparison against competent explicit routing.

Synthetic source bodies, predeclared associations and exact route expectations.
The reference uses existing lower-level public operations with search receipt and
body cache, so it is not forced to waste a search or reread known content.
"""
import argparse
import json
from statistics import median
from time import perf_counter_ns,process_time_ns

from execution_workbench import build
from execution_workbench_queries import plan,search,route
from execution_workbench_cache import plan_reuse,collect_reusing
from execution_workbench_round import start,complete,preview,ResearchRoundSession
from execution_workbench_benchmark import FixtureReader

A,B,C,D=("https://fixture.example/"+s for s in "abcd")
OPTIONS=dict(max_queries=3,max_urls_per_association=1,max_unique_urls=3,anchors=[])
CASES=(
    ("Fixture specialty equipment access","Facility operators","Access reservation",[[B],[C],[D]],3,3),
    ("Fixture inspection coordination","Property managers","Inspection arrangement",[[A],[A],[B]],1,3),
    ("Fixture compatibility reporting","Operations coordinators","Compatibility reports",[[],["https://private.local/a"],[A]],0,1),
)


class SearchReader:
    def __init__(self,hits):self.hits=hits;self.calls=[]
    def search(self,item):
        result=self.hits[len(self.calls)];self.calls.append(item["phrase"])
        return [dict(kind="web",url=u,title="Synthetic lead",snippet="") for u in result]


def _setup(case):
    business,buyer,offer,*_=case
    req=dict(origin="FIXTURE",scope=dict(plan_id=business,business=business,buyer=buyer,offer=offer,
        geography="Synthetic geography",channel="Explicit fixture channel",fulfillment="Fixture flow",
        payment="Fixture only",objective="Evaluate generic research workflow, not market demand"),
        as_of="2026-12-25T13:00:00Z",focus={"permissions":dict(question="Compare exact access rule",alternatives=["Route A","Route B"],decision="Review scope")},findings=[])
    buyer_task=next(t for t in build(req)["next_tasks"] if t["lever"]=="buyer")
    bodies={u:"Synthetic source "+u+" for "+business for u in (A,B,C,D)}
    first=start(req,[],[dict(task_id=buyer_task["task_id"],alternative=None,urls=[A])],**OPTIONS,source_reader=FixtureReader(bodies))
    notes=[dict(review_id=r["review_id"],quote=bodies[r["url"]],classification="SUPPORTS_CONTEXT",
        claim="Predeclared synthetic source context",decision_effect="Independent review required") for r in first["collection"]["review_items"]]
    done=complete(first,notes,recheck_by="2027-01-01T00:00:00Z")
    return done["next_request"],done["waves"],bodies


def _links(collection):
    return set() if collection is None else {(r["task_id"],r["alternative"],r["url"]) for r in collection["review_items"]}


def _reference(req,waves,bodies,hits):
    s=SearchReader(hits);r=FixtureReader(bodies)
    qp=plan(req,max_queries=OPTIONS["max_queries"],anchors=[])
    result=search(req,qp,reader=s)
    routed=route(req,qp,result,max_urls_per_association=1,max_unique_urls=3)
    ds=routed["directives"]
    keys=plan_reuse(req,ds,waves)["fresh_urls"] if ds else []
    c=collect_reusing(req,ds,waves,reader=r) if ds else None
    return dict(search_calls=len(s.calls),fresh_reads=len(r.calls),fresh_keys=keys,links=_links(c),
                routes={t["task_id"]:t["route"] for t in qp["workbench"]["tasks"]},
                unresolved=routed["unresolved_associations"])


def _workbench(req,waves,bodies,hits):
    s=SearchReader(hits);r=FixtureReader(bodies)
    before=preview(req,waves,[],**OPTIONS)
    result=search(before["active_request"],before["query_plan"],reader=s)
    after=preview(req,waves,[],**OPTIONS,search_result=result)
    n=len(s.calls)
    actual=start(req,waves,[],**OPTIONS,search_result=result,search_reader=s,source_reader=r)
    return dict(search_calls=len(s.calls),additional_resume_search_calls=len(s.calls)-n,fresh_reads=len(r.calls),
                fresh_keys=after["fresh_source_urls"],links=_links(actual["collection"]),
                routes={t["task_id"]:t["route"] for t in after["task_worksheet"]},unresolved=after["unresolved"])


def _session(req,waves,bodies,hits):
    s=SearchReader(hits);r=FixtureReader(bodies)
    session=ResearchRoundSession(req,waves,[],**OPTIONS)
    before=session.preview()
    result=search(before["active_request"],before["query_plan"],reader=s)
    session.attach_search_result(result)
    after=session.preview()
    n=len(s.calls)
    actual=session.collect(source_reader=r)
    return dict(search_calls=len(s.calls),additional_resume_search_calls=len(s.calls)-n,fresh_reads=len(r.calls),
                fresh_keys=after["fresh_source_urls"],links=_links(actual["collection"]),
                routes={t["task_id"]:t["route"] for t in after["task_worksheet"]},unresolved=after["unresolved"])


def evaluate(repeats=7):
    if type(repeats) is not int or not 1<=repeats<=50:raise ValueError("bounded positive repeats required")
    rows=[]
    for case in CASES:
        req,waves,bodies=_setup(case);hits,expected_fresh,expected_links=case[3:]
        bt=[];wt=[];st=[];bc=[];wc=[];sc=[]
        for i in range(repeats):
            arms=[(_reference,bt,bc),(_workbench,wt,wc),(_session,st,sc)]
            for fn,wall,cpu in arms[i%3:]+arms[:i%3]:
                t=perf_counter_ns();c=process_time_ns()
                result=fn(req,waves,bodies,hits)
                wall.append(perf_counter_ns()-t);cpu.append(process_time_ns()-c)
                if fn is _reference:b=result
                elif fn is _workbench:w=result
                else:x=result
        if b["fresh_reads"]!=expected_fresh or len(b["links"])!=expected_links or w["fresh_reads"]!=expected_fresh or len(w["links"])!=expected_links:
            raise AssertionError("predeclared synthetic read/association count mismatch")
        if set(b["fresh_keys"])!=set(w["fresh_keys"]) or b["routes"]!=w["routes"] or b["unresolved"]!=w["unresolved"]:
            raise AssertionError("preview changed exact source keys, task routes or unknowns")
        if (x["links"]!=b["links"] or x["routes"]!=b["routes"] or x["unresolved"]!=b["unresolved"]
                or set(x["fresh_keys"])!=set(b["fresh_keys"]) or x["search_calls"]!=b["search_calls"] or x["fresh_reads"]!=expected_fresh):
            raise AssertionError("in-memory session changed coverage or read counts")
        rows.append(dict(fixture=case[0],expected_fresh_reads=expected_fresh,expected_associations=expected_links,
            baseline_search_calls=b["search_calls"],workbench_search_calls=w["search_calls"],
            baseline_fresh_reads=b["fresh_reads"],workbench_fresh_reads=w["fresh_reads"],
            additional_resume_search_calls=w["additional_resume_search_calls"],task_routes_retained=len(w["routes"]),
            association_errors=len(b["links"]^w["links"]),unresolved_associations=len(w["unresolved"]),
            baseline_median_wall_ns=int(median(bt)),workbench_median_wall_ns=int(median(wt)),
            baseline_median_cpu_ns=int(median(bc)),workbench_median_cpu_ns=int(median(wc)),
            session_search_calls=x["search_calls"],session_fresh_reads=x["fresh_reads"],
            session_additional_resume_search_calls=x["additional_resume_search_calls"],session_association_errors=len(b["links"]^x["links"]),
            session_median_wall_ns=int(median(st)),session_median_cpu_ns=int(median(sc))))
    keys=("baseline_search_calls","workbench_search_calls","baseline_fresh_reads","workbench_fresh_reads",
          "additional_resume_search_calls","task_routes_retained","association_errors","session_search_calls","session_fresh_reads","session_additional_resume_search_calls","session_association_errors")
    return dict(protocol="goal5_preview_cache_aware_workflow_fixture_comparison_v2",origin="FIXTURE",repeats=repeats,cases=rows,
        aggregate={k:sum(r[k] for r in rows) for k in keys},real_world_improvement_proven=False,execution_authorized=False,
        limitations="Reference already reuses search receipts and exact source bodies. No baseline read-count improvement expected. Local CPU/wall medians include workflow/replay overhead and no human research, network, payment, independent judgment or commercial actions.")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--repeats",type=int,default=7)
    print(json.dumps(evaluate(parser.parse_args().repeats),indent=2,sort_keys=True))
