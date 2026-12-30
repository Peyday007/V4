"""Controlled held-out deadline partition comparison across four mechanisms.

Competent baseline manually separates the known exact original root cutoff
and newly captured source cutoff, using the same canonical review. Previous
mixed-wave route is a work-count comparison, not a weaker chosen baseline.
No sources, commercial research, human time, or actual outcomes.
"""
from datetime import datetime,timezone
import json
from statistics import median
from time import process_time_ns
from unittest.mock import patch
from execution_workbench import build
from execution_workbench_cache import collect_reusing,collect_reuse_deadline_groups,complete_reuse_deadline_groups
from execution_workbench_retention import merge_context
from execution_workbench_heldout_context_benchmark import ORACLE,req,url,ts
from execution_workbench_heldout_query_reuse_benchmark import wave
from test_execution_workbench_sources import Reader
from test_execution_workbench_cache import later_wave
import execution_workbench_sources as sources

class FixtureClock(datetime):
    @classmethod
    def now(cls,tz=None):
        return datetime(2027,1,4,10,0,tzinfo=timezone.utc)

def replay(case,mode):
    q=req(case,case["w1"]);q["as_of"]=ts("09:00")
    ids={x["lever"]:x["task_id"] for x in build(q)["tasks"]}
    a,b=url(case,"deadline-A"),url(case,"deadline-B")
    first=dict(task_id=ids["permissions"],alternative="A",urls=[a])
    root=wave(q,first,"Original exact fixture A","09:00","11:00")
    q=dict(q,as_of=ts("10:00"));old=dict(task_id=ids["buyer"],alternative=None,urls=[a])
    fresh=dict(task_id=ids["permissions"],alternative="B",urls=[b]);ds=[old,fresh]
    reader=Reader({b:"New exact fixture B"})
    start=process_time_ns()
    if mode=="grouped":
        batch=collect_reuse_deadline_groups(q,ds,[root],reader=reader,recheck_by=ts("12:00"))
        notes=[dict(group_fingerprint=g["group_fingerprint"],notes=later_wave(q,g["directives"],g["collection"])["notes"]) for g in batch["groups"]]
        done=complete_reuse_deadline_groups(q,ds,[root],batch,notes,recheck_by=ts("12:00"))
        stage=done["waves"][1:]
    elif mode=="manual":
        stage=[later_wave(q,[old],collect_reusing(q,[old],[root],reader=reader),ts("11:00")),
               later_wave(q,[fresh],collect_reusing(q,[fresh],[root],reader=reader),ts("12:00"))]
        done=merge_context(q,[root,*stage])
    else:
        stage=[later_wave(q,ds,collect_reusing(q,ds,[root],reader=reader),ts("11:00"))]
        done=merge_context(q,[root,*stage])
    first_reads=list(reader.reads)
    assert first_reads==[b] and not done["execution_authorized"]
    later=dict(q,as_of=ts("11:30"));later_ds=[dict(old,urls=[b])]
    reader=Reader({b:"New exact fixture B"})
    capture=collect_reusing(later,later_ds,[root,*stage],reader=reader)
    tail=later_wave(later,later_ds,capture,ts("12:00"))
    final=merge_context(later,[root,*stage,tail]);elapsed=process_time_ns()-start
    assert not final["execution_authorized"]
    counts=dict(fresh_reads=len(first_reads)+len(reader.reads),first_stage_fresh_reads=len(first_reads),
                later_fresh_reads=len(reader.reads),new_review_items=sum(len(w["notes"]) for w in [*stage,tail]),
                original_associations=sum(len(w["collection"]["review_items"])+len(w["collection"]["missing_reads"]) for w in [*stage,tail]),
                missing_reads=sum(len(w["collection"]["missing_reads"]) for w in [*stage,tail]))
    return counts,[root,*stage,tail],final,elapsed

def evaluate(repeats=3):
    cases=json.loads(ORACLE.read_text())["cases"];rows=[]
    with patch.object(sources,"datetime",FixtureClock):
        for case in cases:
            durations={m:[] for m in ("manual","grouped","mixed")}
            for i in range(repeats):
                results={}
                for mode in (("manual","grouped","mixed") if i%2==0 else ("mixed","grouped","manual")):
                    counts,waves,final,elapsed=replay(case,mode)
                    results[mode]=(counts,waves,final);durations[mode].append(elapsed/1e6)
                assert results["grouped"]==results["manual"]
                for mode in ("manual","grouped","mixed"):
                    expected=dict(fresh_reads=2 if mode=="mixed" else 1,first_stage_fresh_reads=1,
                        later_fresh_reads=1 if mode=="mixed" else 0,new_review_items=3,original_associations=3,missing_reads=0)
                    assert results[mode][0]==expected
            rows.append(dict(case=case["id"],manual=results["manual"][0],grouped=results["grouped"][0],previous_mixed=results["mixed"][0],
                exact_manual_waves_and_canonical_review=True,local_median_cpu_ms={m:median(v) for m,v in durations.items()}))
    return dict(protocol="goal5_heldout_deadline_group_work_fixture_v1",repeats=repeats,results=rows,
        exact_manual_cases=len(rows),actual_human_minutes=None,actual_superiority_proven=False,actual_provider_calls=0,execution_authorized=False)

if __name__=="__main__":print(json.dumps(evaluate(),indent=2))
