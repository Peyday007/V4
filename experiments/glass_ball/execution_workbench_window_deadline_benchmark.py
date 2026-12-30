"""Four predeclared held-out fixture mechanisms, exact window deadline completion.
Competent manual baseline uses identical original progress/observations and
manually separates review notes and captured source snapshots by cutoff.
No live source, commercial or human-time claims.
"""
import json
from statistics import median
from time import process_time_ns
from unittest.mock import patch
import execution_workbench_sources as sources
from execution_workbench_deadline_groups_benchmark import FixtureClock
from execution_workbench_heldout_context_benchmark import ORACLE,req,url,ts,OPTS
from execution_workbench_heldout_query_reuse_benchmark import wave
from execution_workbench import build
from execution_workbench_cache import collect_reusing
from execution_workbench_round import start,complete_window_review_round
from execution_workbench_retention import merge_context
from test_execution_workbench_cache import later_wave
from test_execution_workbench_sources import Reader
from test_execution_workbench_window_archive import records_for
from test_execution_workbench_window_completion import progress,select
from test_execution_workbench_review_progress import BODY,OPTIONS

def replay(case,mode):
    q=req(case,case["w1"]);q["as_of"]=ts("09:00")
    ids={x["lever"]:x["task_id"] for x in build(q)["tasks"]}
    a,b=url(case,"window-deadline-A"),url(case,"window-deadline-B")
    root=wave(q,dict(task_id=ids["permissions"],alternative="A",urls=[a]),BODY,"09:00","11:00")
    q=dict(q,as_of=ts("10:00"));d1=dict(task_id=ids["buyer"],alternative=None,urls=[a])
    d2=dict(task_id=ids["permissions"],alternative="B",urls=[b])
    reader=Reader({b:BODY});t=process_time_ns()
    r=start(q,[root],[d1,d2],**OPTS,source_reader=reader)
    active=r["active_request"];rows=records_for(r);p=progress(r,rows);chosen=select(p,"SUPPORTS_CONTEXT")
    # Competent baseline explicitly selects exactly the same observations,
    # remaps each original association to the manually separated receipt.
    by_id={(i["task_id"],i["alternative"],i["url"],i["text_sha256"]):i["review_id"] for i in r["collection"]["review_items"]}
    selected={o["review_id"]:{k:o[k] for k in ("review_id","quote","classification","claim","decision_effect")}
              for o in p["observations"]}
    if mode=="manual":
        snapshot=Reader({b:BODY});stages=[]
        for d,cutoff in ((d1,ts("11:00")),(d2,ts("12:00"))):
            c=collect_reusing(active,[d],[root],reader=snapshot)
            notes=[dict(selected[by_id[(i["task_id"],i["alternative"],i["url"],i["text_sha256"])]],review_id=i["review_id"])
                   for i in c["review_items"]]
            stages.append(dict(request=active,directives=[d],collection=c,notes=notes,
                               expected_fingerprint=c["collection_fingerprint"],recheck_by=cutoff))
        assert snapshot.reads==[b] # just retained synthetic snapshot replay
        records=[root,*stages];receipt_progress=p
    else:
        out=complete_window_review_round(r,rows,chosen,expected_round_fingerprint=r["round_fingerprint"],
            expected_progress_fingerprint=p["progress_fingerprint"],**OPTIONS,max_next_windows=128,
            recheck_by=ts("12:00" if mode=="grouped" else "11:00"),separate_deadlines=mode=="grouped")
        records=out["waves"];receipt_progress=out["window_review_receipt"]["progress"]
        assert receipt_progress==p and not out["execution_authorized"]
    assert reader.reads==[b]
    later=dict(active,as_of=ts("11:30"));tail_reader=Reader({b:BODY});ds=[dict(d1,urls=[b])]
    tail=later_wave(later,ds,collect_reusing(later,ds,records,reader=tail_reader),ts("12:00"))
    final=merge_context(later,[*records,tail]);assert not final["execution_authorized"]
    counts=dict(first_source_callbacks=len(reader.reads),later_source_callbacks=len(tail_reader.reads),
        original_window_results=len(rows),original_window_observations=len(p["observations"]),
        associations=sum(len(w["collection"]["review_items"]) for w in [*records[1:],tail]),
        notes=sum(len(w["notes"]) for w in [*records[1:],tail]))
    return counts,[*records,tail],final,receipt_progress,(process_time_ns()-t)/1e6

def evaluate(repeats=3):
    rows=[]
    with patch.object(sources,"datetime",FixtureClock):
        for case in json.loads(ORACLE.read_text())["cases"]:
            times={m:[] for m in ("manual","grouped","mixed")}
            for i in range(repeats):
                results={}
                for m in (("manual","grouped","mixed") if i%2==0 else ("mixed","grouped","manual")):
                    *result,elapsed=replay(case,m);results[m]=result;times[m].append(elapsed)
                assert results["manual"]==results["grouped"]
                for m in results:
                    assert results[m][0]==dict(first_source_callbacks=1,later_source_callbacks=int(m=="mixed"),
                        original_window_results=6,original_window_observations=2,associations=3,notes=3)
            rows.append(dict(case=case["id"],manual=results["manual"][0],grouped=results["grouped"][0],previous_mixed=results["mixed"][0],
                exact_manual_waves_context_and_window_progress=True,local_median_cpu_ms={m:median(t) for m,t in times.items()}))
    return dict(protocol="goal5_heldout_window_deadline_fixture_v1",repeats=repeats,results=rows,actual_provider_calls=0,
                actual_human_minutes=None,actual_superiority_proven=False,execution_authorized=False)

if __name__=="__main__":print(json.dumps(evaluate(),indent=2))
