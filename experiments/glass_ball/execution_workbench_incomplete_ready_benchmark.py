"""Exact-parent offline READY recheck recovery benchmark, synthetic only."""
import hashlib
import importlib.util
import json
from pathlib import Path
from statistics import median
from time import perf_counter
from test_execution_workbench_incomplete_ready import CASES,OPTIONS,origin
from execution_workbench_query_progress import prepare_query_progress
PARENT="17e71327611e932680f1ba77ddf7db92d2bc4861"
BLOB="1b1a3bea016baf6556df81dc7afc63121c19e4e5"

def benchmark(path):
    data=Path(path).read_bytes()
    if hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()!=BLOB:
        raise ValueError("parent blob mismatch")
    spec=importlib.util.spec_from_file_location("frozen_ready_progress",path)
    old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
    rows=[]
    for family,lever in CASES:
        for mode in ("clean","invalid","overflow","error"):
            req,waves,pair,q,r,tr=origin(family,lever,mode)
            count=len(tr.calls);partial=mode!="clean"
            baseline=old.prepare_query_progress(req,waves,[r],**OPTIONS)
            revised=prepare_query_progress(req,waves,[r],**OPTIONS)
            before=old.prepare_query_progress(req,waves,[r],retry_failed_searches=True,**OPTIONS)
            after=prepare_query_progress(req,waves,[r],retry_failed_searches=True,**OPTIONS)
            assert not revised["execution_authorized"] and not after["execution_authorized"]
            assert revised["continuation"]==baseline["continuation"]
            assert bool(after.get("explicit_search_refresh_query_ids"))==partial
            assert not revised["round_preview"]["search_phrases"]
            if partial:
                assert revised["next_action"]=="RETRY_EXACT_FAILED_SEARCH_OR_NEW_QUERY"
                assert after["round_preview"]["search_phrases"]==[q["phrase"]]
                assert after["explicit_search_refresh_query_ids"]==[q["query_id"]]
            else:assert baseline==revised and before==after
            times={"parent":[],"candidate":[]}
            for i in range(5):
                functions=[("parent",old.prepare_query_progress),("candidate",prepare_query_progress)]
                for label,fn in (functions if i%2==0 else reversed(functions)):
                    t=perf_counter();fn(req,waves,[r],**OPTIONS);times[label].append((perf_counter()-t)*1000)
            assert len(tr.calls)==count
            rows.append(dict(fixture=family,lever=lever,mode=mode,expected_exact_refresh=partial,
                baseline_exact_refresh_bound=bool(before.get("explicit_search_refresh_query_ids")),
                revised_exact_refresh_bound=bool(after.get("explicit_search_refresh_query_ids")),
                baseline_action=baseline["next_action"],revised_action=revised["next_action"],
                baseline_default_planned_searches=len(baseline["round_preview"]["search_phrases"]),
                revised_default_planned_searches=len(revised["round_preview"]["search_phrases"]),
                clean_manifest_exact=baseline==revised and before==after if not partial else None,
                continuation_exact=True,actual_additional_searches=0,
                baseline_plan_ms=round(median(times["parent"]),3),revised_plan_ms=round(median(times["candidate"]),3)))
    return dict(protocol="goal5_offline_incomplete_ready_retry_benchmark_v1",baseline_commit=PARENT,baseline_blob=BLOB,
        cases=len(rows),expected_retry_cases=sum(x["expected_exact_refresh"] for x in rows),
        baseline_exact_refresh_bound=sum(x["baseline_exact_refresh_bound"] for x in rows),
        revised_exact_refresh_bound=sum(x["revised_exact_refresh_bound"] for x in rows),
        baseline_correct=sum(x["baseline_exact_refresh_bound"]==x["expected_exact_refresh"] and not x["baseline_default_planned_searches"] for x in rows),
        revised_correct=sum(x["revised_exact_refresh_bound"]==x["expected_exact_refresh"] and not x["revised_default_planned_searches"] for x in rows),
        baseline_default_planned_searches=sum(x["baseline_default_planned_searches"] for x in rows),
        revised_default_planned_searches=sum(x["revised_default_planned_searches"] for x in rows),
        clean_manifest_parity=sum(x["clean_manifest_exact"] is True for x in rows),original_continuation_exact=sum(x["continuation_exact"] for x in rows),
        median_baseline_plan_ms=round(median(x["baseline_plan_ms"] for x in rows),3),
        median_revised_plan_ms=round(median(x["revised_plan_ms"] for x in rows),3),
        limitation="Synthetic transport and offline planning only. No real provider time, source accuracy, business outcome or commercial superiority measured.",rows=rows)

if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser();p.add_argument("parent_query_progress");a=p.parse_args()
    print(json.dumps(benchmark(a.parent_query_progress),indent=2))
