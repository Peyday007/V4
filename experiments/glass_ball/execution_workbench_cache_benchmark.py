"""Two-wave controlled replay vs competent persistent exact-page cache.

Reuses existing labeled varied-mechanism fixture set, not live research or a
new held-out semantic judgment test. Both routes receive the same source leads
and predeclared labels. Failed reads are retried across waves in both routes.
"""
import json
from collections import defaultdict
from statistics import median
from time import perf_counter

from execution_workbench_benchmark import (
    fixtures, _packet, FixtureReader, SUPPORT, CONTRARY, READY, HOLD, CONFLICT
)
from execution_workbench_sources import collect
from execution_workbench_retention import merge_context
from execution_workbench_cache import collect_reusing


def _manual(tasks, batches, bodies, labels):
    reader=FixtureReader(bodies); cache={}; links=set(); states=defaultdict(list)
    for batch in batches:
        attempted=set()
        for directive in batch:
            for url in directive["urls"]:
                if url not in cache and url not in attempted:
                    attempted.add(url)
                    try:cache[url]=reader.read({"url":url},None)
                    except ValueError:pass
                key=(directive["task_id"],directive["alternative"],url)
                if url not in cache:states[key[0]].append("MISSING")
                else:
                    links.add(key)
                    states[key[0]].append(labels[key])
    status={lever:CONFLICT if CONTRARY in states[tid] else READY if states[tid] and all(v==SUPPORT for v in states[tid]) else HOLD
            for lever,tid in tasks.items()}
    return len(reader.calls),links,status


def _tool(req,tasks,batches,bodies,labels):
    reader=FixtureReader(bodies); waves=[]; links=set(); reused=0
    for ds in batches:
        c=collect(req,ds,reader=reader) if not waves else collect_reusing(req,ds,waves,reader=reader)
        reused+=c["metrics"].get("retained_page_reuses",0)
        notes=[]
        for item in c["review_items"]:
            key=(item["task_id"],item["alternative"],item["url"])
            links.add(key)
            notes.append(dict(review_id=item["review_id"],quote=bodies[item["url"]],classification=labels[key],
                              claim="Predeclared fixture label",decision_effect="No actual decision"))
        waves.append(dict(request=req,directives=ds,collection=c,notes=notes,
                          expected_fingerprint=c["collection_fingerprint"],recheck_by="2027-01-01T00:00:00Z"))
    merged=merge_context(req,waves)
    reverse={tid:lever for lever,tid in tasks.items()}
    states={lever:HOLD for lever in tasks}
    for row in merged["findings"]:states[reverse[row["task_id"]]]=row["status"]
    return len(reader.calls),links,states,reused,merged["workbench"]["metrics"]["total_levers"]


def evaluate(repeats=9):
    if type(repeats) is not int or not 1<=repeats<=100:raise ValueError("bounded repeat count")
    results=[]
    for case in fixtures():
        req,tasks,ds,bodies,labels,expected_links,expected_states=_packet(case)
        batches=(ds[:2],ds[2:])
        uncached_reads=sum(len({url for row in batch for url in row["urls"]}) for batch in batches)
        btimes=[];wtimes=[]
        for _ in range(repeats):
            t=perf_counter();b=_manual(tasks,batches,bodies,labels);btimes.append(perf_counter()-t)
            t=perf_counter();w=_tool(req,tasks,batches,bodies,labels);wtimes.append(perf_counter()-t)
        def stats(x,times):
            return {"reader_calls":x[0],"association_errors":len(x[1]^expected_links),
                    "correct_decision_routes":sum(x[2].get(k)==v for k,v in expected_states.items()),
                    "median_local_cpu_ms":round(median(times)*1000,4)}
        results.append({"fixture":case[0],"independent_wave_reader_calls":uncached_reads,
                        "expected_associations":len(expected_links),"expected_decision_routes":len(expected_states),
                        "baseline":stats(b,btimes),"workbench":{**stats(w,wtimes),"reused_bodies":w[3],"retained_levers":w[4]}})
    aggregate={k:sum(c[k] for c in results) for k in ("independent_wave_reader_calls","expected_associations","expected_decision_routes")}
    for arm in ("baseline","workbench"):
        aggregate[arm]={k:sum(c[arm][k] for c in results) for k in ("reader_calls","association_errors","correct_decision_routes")}
    return {"protocol":"goal5_persistent_cache_fixture_benchmark_v1","origin":"FIXTURE","repeats":repeats,
            "cases":results,"aggregate":aggregate,"real_world_improvement_proven":False,
            "limitation":"Existing labeled fixtures split into two waves; same lead/evidence/labels for competent persistent-cache baseline. CPU time only, no live latency, human effort or semantic superiority. Identical reader counts do not establish advantage."}


if __name__=="__main__":
    print(json.dumps(evaluate(),indent=2,sort_keys=True))
