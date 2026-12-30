"""Frozen offline route comparison using the exact prior branch query owner."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
from statistics import median
from time import perf_counter

from test_execution_workbench_incomplete_conflict import original,prepare,OPTS

PARENT="3450c369ea301162c9f95e4d8d27440ac4371a3b"
BLOB="8c476de765d7b215dea441a825cff2fc25c09295"

def benchmark(path):
    body=Path(path).read_bytes()
    actual=hashlib.sha1(b"blob "+str(len(body)).encode()+b"\0"+body).hexdigest()
    if actual!=BLOB:raise ValueError("baseline blob mismatch")
    spec=importlib.util.spec_from_file_location("frozen_query_progress",path)
    old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
    rows=[]
    for family,lever in (("Synthetic material rental","buyer"),("Synthetic recurring operations","competitors"),("Synthetic licensed content","permissions")):
        for mode in ("clean","invalid","overflow","error"):
            q,h,r,pair,tr=original(family,mode,lever=lever)
            legacy=old.prepare_query_progress(q,h,[r],**OPTS)
            current=prepare(q,h,[r])
            old_retry=old.prepare_query_progress(q,h,[r],retry_failed_searches=True,**OPTS)
            current_retry=prepare(q,h,[r],retry_failed_searches=True)
            want_retry=mode!="clean"
            base_ready=old_retry["next_action"]=="IMPORT_EXACT_SEARCH_RESULT"
            new_ready=current_retry["next_action"]=="IMPORT_EXACT_SEARCH_RESULT"
            assert new_ready==want_retry
            assert not current["round_preview"]["search_phrases"] and not legacy["round_preview"]["search_phrases"]
            assert not current_retry["execution_authorized"]
            assert (current==legacy and current_retry==old_retry) if not want_retry else (
              current["next_action"]=="RETRY_EXACT_FAILED_SEARCH_OR_NEW_QUERY"
              and current_retry["explicit_search_refresh_query_ids"]==[current_retry["round_preview"]["query_plan"]["queries"][0]["query_id"]]
              and current_retry["round_preview"]["search_phrases"]==[r["query_plan"]["queries"][0]["phrase"]])
            assert current["continuation"]==legacy["continuation"]
            times={"parent":[],"candidate":[]}
            for i in range(5):
                functions=[("parent",lambda:old.prepare_query_progress(q,h,[r],retry_failed_searches=True,**OPTS)),
                           ("candidate",lambda:prepare(q,h,[r],retry_failed_searches=True))]
                for label,fn in (functions if i%2==0 else reversed(functions)):
                    t=perf_counter();fn();times[label].append((perf_counter()-t)*1000)
            assert len(tr.searches)==len(tr.reads)==1
            rows.append(dict(fixture=family,root_lever=lever,mode=mode,expected_explicit_retry=want_retry,
                baseline_retry_ready=base_ready,revised_retry_ready=new_ready,
                baseline_default_action=legacy["next_action"],revised_default_action=current["next_action"],
                original_continuation_exact=True,clean_receipt_exact=(current==legacy and current_retry==old_retry) if not want_retry else None,
                default_planned_searches=0,actual_additional_searches=0,actual_additional_reads=0,
                baseline_retry_plan_ms=round(median(times["parent"]),3),revised_retry_plan_ms=round(median(times["candidate"]),3)))
    return dict(protocol="goal5_offline_incomplete_conflict_retry_benchmark_v1",
       baseline_commit=PARENT,baseline_blob=BLOB,cases=len(rows),
       exact_expected_retry_cases=sum(x["expected_explicit_retry"] for x in rows),
       baseline_correct=sum(x["baseline_retry_ready"]==x["expected_explicit_retry"] for x in rows),
       revised_correct=sum(x["revised_retry_ready"]==x["expected_explicit_retry"] for x in rows),
       baseline_partial_retries_ready=sum(x["baseline_retry_ready"] and x["expected_explicit_retry"] for x in rows),
       revised_partial_retries_ready=sum(x["revised_retry_ready"] and x["expected_explicit_retry"] for x in rows),
       clean_receipt_parity=sum(x["clean_receipt_exact"] is True for x in rows),
       exact_original_continuation=sum(x["original_continuation_exact"] for x in rows),
       median_baseline_retry_plan_ms=round(median(x["baseline_retry_plan_ms"] for x in rows),3),
       median_revised_retry_plan_ms=round(median(x["revised_retry_plan_ms"] for x in rows),3),
       limitation="Synthetic original source and search capture; no real provider, corrected response, independent commercial gain, source accuracy or actual external research-time improvement measured. Timing local planner only.",
       rows=rows)

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("parent_query_progress");args=p.parse_args()
    print(json.dumps(benchmark(args.parent_query_progress),indent=2))
