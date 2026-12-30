"""Controlled held-out round completion versus manual exact source partition.
No actual sources, commercial decision, human-time or superiority claims.
"""
from statistics import median
from time import process_time_ns
from unittest.mock import patch
import json
import execution_workbench_sources as sources
from execution_workbench_deadline_groups_benchmark import FixtureClock
from execution_workbench_heldout_context_benchmark import ORACLE,req,url,ts,OPTS
from execution_workbench_heldout_query_reuse_benchmark import wave
from execution_workbench import build
from execution_workbench_cache import collect_reusing
from execution_workbench_round import start,complete
from execution_workbench_retention import merge_context
from test_execution_workbench_cache import later_wave
from test_execution_workbench_sources import Reader

def replay(case,mode):
    q=req(case,case["w1"]);q["as_of"]=ts("09:00")
    ids={x["lever"]:x["task_id"] for x in build(q)["tasks"]}
    a,b=url(case,"round-deadline-A"),url(case,"round-deadline-B")
    root=wave(q,dict(task_id=ids["permissions"],alternative="A",urls=[a]),"Original fixture A","09:00","11:00")
    q=dict(q,as_of=ts("10:00"));d1=dict(task_id=ids["buyer"],alternative=None,urls=[a])
    d2=dict(task_id=ids["permissions"],alternative="B",urls=[b])
    reader=Reader({b:"New fixture B"})
    t=process_time_ns()
    r=start(q,[root],[d1,d2],**OPTS,source_reader=reader)
    active=r["active_request"];ds=r["directives"]
    notes=later_wave(active,ds,r["collection"])["notes"]
    # Both routes start with the exact same collected original. The manual
    # baseline manually partitions its review and retained source snapshots;
    # it needs no extra actual callback, only explicit cutoff bookkeeping.
    if mode=="manual":
        manual_reader=Reader({b:"New fixture B"})
        stage=[later_wave(active,[d1],collect_reusing(active,[d1],[root],reader=manual_reader),ts("11:00")),
               later_wave(active,[d2],collect_reusing(active,[d2],[root],reader=manual_reader),ts("12:00"))]
        assert manual_reader.reads==[b]
        # The manual reader above is replay of the same captured synthetic
        # snapshot, not an additional external source read.
        records=[root,*stage]
        final=merge_context(active,records)
    else:
        result=complete(r,notes,recheck_by=ts("12:00" if mode=="grouped" else "11:00"),separate_deadlines=mode=="grouped")
        records=result["waves"];final=merge_context(active,records)
    assert reader.reads==[b]
    later=dict(active,as_of=ts("11:30"));tail_reader=Reader({b:"New fixture B"})
    tail_ds=[dict(d1,urls=[b])]
    tail=later_wave(later,tail_ds,collect_reusing(later,tail_ds,records,reader=tail_reader),ts("12:00"))
    final=merge_context(later,[*records,tail]);assert not final["execution_authorized"]
    counts=dict(first_source_callbacks=len(reader.reads),later_source_callbacks=len(tail_reader.reads),
                associations=sum(len(w["collection"]["review_items"]) for w in [*records[1:],tail]),
                notes=sum(len(w["notes"]) for w in [*records[1:],tail]))
    return counts,[*records,tail],final,(process_time_ns()-t)/1e6

def evaluate(repeats=3):
    rows=[]
    with patch.object(sources,"datetime",FixtureClock):
        for case in json.loads(ORACLE.read_text())["cases"]:
            times={m:[] for m in ("manual","grouped","mixed")}
            for i in range(repeats):
                results={}
                for mode in (("manual","grouped","mixed") if i%2==0 else ("mixed","grouped","manual")):
                    *result,elapsed=replay(case,mode);results[mode]=result;times[mode].append(elapsed)
                assert results["manual"]==results["grouped"]
                for m in results:
                    assert results[m][0]==dict(first_source_callbacks=1,later_source_callbacks=int(m=="mixed"),associations=3,notes=3)
            rows.append(dict(case=case["id"],manual=results["manual"][0],grouped=results["grouped"][0],previous_mixed=results["mixed"][0],
                        exact_manual_waves_and_canonical_review=True,local_median_cpu_ms={m:median(t) for m,t in times.items()}))
    return dict(protocol="goal5_heldout_round_deadline_fixture_v1",repeats=repeats,results=rows,actual_provider_calls=0,
                actual_human_minutes=None,actual_superiority_proven=False,execution_authorized=False)

if __name__=="__main__":print(json.dumps(evaluate(),indent=2))
