"""Frozen synthetic exclusion recovery cases against exact parent owner."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
from statistics import median
from time import perf_counter

from test_execution_workbench_incomplete_conflict import original,prepare,OPTS
from test_execution_workbench_incomplete_excluded import excluded

PARENT="5d62f8c6bbed07685da0595d5c6bfe9dec23c754"
BLOB="96bb8e4a08619d8d12507757671fead184c4fc89"

def benchmark(path):
    body=Path(path).read_bytes()
    if hashlib.sha1(b"blob "+str(len(body)).encode()+b"\0"+body).hexdigest()!=BLOB:
        raise ValueError("baseline blob mismatch")
    spec=importlib.util.spec_from_file_location("frozen_excluded_query_progress",path)
    old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
    rows=[];conflict_parity=0
    for family,lever in (("Synthetic equipment rental","buyer"),("Synthetic recurring operations","competitors"),("Synthetic licensed access","permissions")):
        for mode in ("clean","invalid","overflow","error"):
            q,h,r,pair,tr=excluded(family,mode,lever=lever)
            legacy=old.prepare_query_progress(q,h,[r],**OPTS)
            current=prepare(q,h,[r])
            old_retry=old.prepare_query_progress(q,h,[r],retry_failed_searches=True,**OPTS)
            current_retry=prepare(q,h,[r],retry_failed_searches=True)
            partial=mode!="clean"
            baseline_automatic=len(legacy["round_preview"]["search_phrases"])
            revised_automatic=len(current["round_preview"]["search_phrases"])
            baseline_bound=bool(old_retry.get("explicit_search_refresh_query_ids"))
            revised_bound=bool(current_retry.get("explicit_search_refresh_query_ids"))
            assert not revised_automatic and revised_bound==partial
            assert not current_retry["execution_authorized"]
            assert (current==legacy and current_retry==old_retry) if not partial else (
                current["next_action"]=="RETRY_EXACT_FAILED_SEARCH_OR_NEW_QUERY"
                and current_retry["next_action"]=="IMPORT_EXACT_SEARCH_RESULT"
                and current_retry["round_preview"]["search_phrases"]==[r["query_plan"]["queries"][0]["phrase"]]
                and current_retry["explicit_search_refresh_query_ids"]==[current_retry["round_preview"]["query_plan"]["queries"][0]["query_id"]])
            assert current["continuation"]==legacy["continuation"]
            # Same shared index must keep the previous conflict-owner outputs exact.
            cq,ch,cr,_,ctr=original(family+" conflict",mode,lever=lever)
            for flag in (False,True):
                assert prepare(cq,ch,[cr],retry_failed_searches=flag)==old.prepare_query_progress(cq,ch,[cr],retry_failed_searches=flag,**OPTS)
                conflict_parity+=1
            assert len(ctr.searches)==len(ctr.reads)==1
            times={"parent":[],"candidate":[]}
            for i in range(5):
                functions=[("parent",lambda:old.prepare_query_progress(q,h,[r],**OPTS)),("candidate",lambda:prepare(q,h,[r]))]
                for label,fn in (functions if i%2==0 else reversed(functions)):
                    t=perf_counter();fn();times[label].append((perf_counter()-t)*1000)
            assert len(tr.searches)==len(tr.reads)==1
            rows.append(dict(fixture=family,root_lever=lever,mode=mode,expected_explicit_refresh=partial,
                baseline_default_planned_searches=baseline_automatic,revised_default_planned_searches=revised_automatic,
                baseline_exact_refresh_bound=baseline_bound,revised_exact_refresh_bound=revised_bound,
                baseline_default_action=legacy["next_action"],revised_default_action=current["next_action"],
                original_continuation_exact=True,clean_manifest_exact=(current==legacy and current_retry==old_retry) if not partial else None,
                actual_additional_searches=0,actual_additional_reads=0,
                baseline_default_plan_ms=round(median(times["parent"]),3),revised_default_plan_ms=round(median(times["candidate"]),3)))
    return dict(protocol="goal5_offline_incomplete_excluded_retry_benchmark_v1",baseline_commit=PARENT,baseline_blob=BLOB,cases=len(rows),
        baseline_default_duplicate_planned_searches=sum(x["baseline_default_planned_searches"] for x in rows),
        revised_default_duplicate_planned_searches=sum(x["revised_default_planned_searches"] for x in rows),
        expected_explicit_refresh_cases=sum(x["expected_explicit_refresh"] for x in rows),
        baseline_exact_refresh_bound=sum(x["baseline_exact_refresh_bound"] for x in rows),
        revised_exact_refresh_bound=sum(x["revised_exact_refresh_bound"] for x in rows),
        baseline_correct=sum(x["baseline_default_planned_searches"]==0 and x["baseline_exact_refresh_bound"]==x["expected_explicit_refresh"] for x in rows),
        revised_correct=sum(x["revised_default_planned_searches"]==0 and x["revised_exact_refresh_bound"]==x["expected_explicit_refresh"] for x in rows),
        clean_manifest_parity=sum(x["clean_manifest_exact"] is True for x in rows),conflict_manifest_parity=conflict_parity,
        original_continuation_exact=sum(x["original_continuation_exact"] for x in rows),
        median_baseline_default_plan_ms=round(median(x["baseline_default_plan_ms"] for x in rows),3),
        median_revised_default_plan_ms=round(median(x["revised_default_plan_ms"] for x in rows),3),
        limitation="Synthetic captures and offline scheduling only; no actual avoided provider calls, real source correctness, demand, commercial result, external research time or superiority measured.",rows=rows)

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("parent_query_progress");args=p.parse_args()
    print(json.dumps(benchmark(args.parent_query_progress),indent=2))
