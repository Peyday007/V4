"""Paired controlled whole-wave work/time comparison.

Competent independent indexed reference selects pending literal anchors from
the exact original review notes and missing rows, then uses the same workbench
transport and completion. This measures CPU automation overhead and fixture
call counts, not human time, live source latency, evidence truth, or cash.
"""
import argparse
import json
from statistics import median
from time import process_time_ns,perf_counter_ns
from execution_workbench_query_progress import prepare_query_progress,start_query_progress
from execution_workbench_round import start,complete
from test_execution_workbench_query_progress import first as clean_first,Transport,notes
from test_execution_workbench_query_progress_failure import first as failed_first,Two
from execution_workbench_bounded_query_benchmark import CASES

def indexed_reference(q,h,r,opts,transport):
    original=h[0]["notes"]
    reviewed={n["review_id"] for n in original if n["classification"]=="SUPPORTS_CONTEXT"}
    covered={(i["task_id"],i["alternative"]) for i in r["collection"]["review_items"] if i["review_id"] in reviewed}
    failed={(i["task_id"],i["alternative"]) for i in r["collection"]["missing_reads"]}
    anchors=[a for a in opts["anchors"] if (a["task_id"],a["alternative"]) not in covered|failed]
    held=opts["defer_associations"]+[dict(task_id=t,alternative=a) for t,a in sorted(failed)]
    return start(q,h,[],**dict(opts,anchors=anchors,defer_associations=held),search_reader=transport,source_reader=transport)

def bound(q,h,r,opts,transport):
    budget={k:opts[k] for k in ("max_queries","max_urls_per_association","max_unique_urls","max_fresh_reads")}
    p=prepare_query_progress(q,h,[r],**budget)
    return start_query_progress(q,h,[r],expected_fingerprint=p["progress_fingerprint"],
        search_reader=transport,source_reader=transport,**budget)

def finish(r,transport,h):
    out=complete(r,notes(r),recheck_by="2027-01-04T12:00:00Z")
    assert out["waves"][:len(h)]==h and not out["execution_authorized"]
    return dict(queries=r["query_plan"]["queries"],directives=r["directives"],review_items=r["collection"]["review_items"],
        searches=list(transport.searches),reads=list(transport.reads),
        statuses=sorted((f["task_id"],f["status"]) for f in out["findings"]),
        total_tasks=out["workbench"]["metrics"]["total_tasks"],
        history_waves=len(out["waves"]),authorization=False)

def evaluate(repeats=5):
    if type(repeats) is not int or not 1<=repeats<=20:raise ValueError("bounded paired repetitions required")
    rows=[]
    for scenario in ("retained_clear","isolated_failed_source"):
        for case in CASES:
            q,h,r,opts,_=(clean_first if scenario=="retained_clear" else failed_first)(case)
            transports=Transport if scenario=="retained_clear" else Two
            methods={"indexed_manual":indexed_reference,"bound_workbench":bound}
            def replay(name):
                t=transports();cpu=process_time_ns();wall=perf_counter_ns()
                evidence=finish(methods[name](q,h,r,opts,t),t,h)
                return evidence,process_time_ns()-cpu,perf_counter_ns()-wall
            warm={a:replay(a)[0] for a in methods}
            assert warm["indexed_manual"]==warm["bound_workbench"]
            times={a:[] for a in methods}
            for i in range(repeats):
                for a in tuple(methods) if i%2==0 else tuple(methods)[::-1]:
                    data,cpu,wall=replay(a);assert data==warm[a]
                    times[a].append(dict(cpu_ns=cpu,elapsed_ns=wall))
            data=warm["bound_workbench"]
            rows.append(dict(fixture=case[0],scenario=scenario,exact_parity=True,queries=len(data["searches"]),
                reads=len(data["reads"]),reviews=len(data["review_items"]),tasks=data["total_tasks"],
                medians={a:{k:int(median(s[k] for s in times[a])) for k in ("cpu_ns","elapsed_ns")} for a in methods},
                samples=times))
    totals={arm:{k:int(median(sum(row["samples"][arm][i][k] for row in rows) for i in range(repeats)))
                    for k in ("cpu_ns","elapsed_ns")} for arm in ("indexed_manual","bound_workbench")}
    return dict(protocol="goal5_query_progress_paired_timing_fixture_v1",cases=rows,repeats=repeats,
        total_median_ns=totals,exact_cases=len(rows),external_calls=0,actual_superiority_proven=False,
        limitation="Fixture CPU and elapsed time including exact review/current preview; no real network/model/human time. Reference already competent, not the old repeated-anchor path.")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--repeats",type=int,default=5);a=p.parse_args()
    print(json.dumps(evaluate(a.repeats),indent=2,sort_keys=True))
