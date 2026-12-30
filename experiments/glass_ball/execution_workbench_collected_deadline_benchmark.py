"""Offline exact preflight vs competent manual retained cutoff inspection.

Reuses four prior predeclared synthetic mechanisms. No external sources,
human duration, commercial results, or superiority assertions.
"""
from statistics import median
from time import process_time_ns
from unittest.mock import patch
import json
import execution_workbench_sources as sources
from execution_intelligence import _time
from execution_workbench_deadline_groups_benchmark import FixtureClock
from execution_workbench_heldout_context_benchmark import ORACLE,req,url,ts,OPTS
from execution_workbench_heldout_query_reuse_benchmark import wave
from execution_workbench import build
from execution_workbench_round import start,complete
from execution_workbench_round_deadlines import preview_round_deadlines
from test_execution_workbench_cache import later_wave
from test_execution_workbench_sources import Reader


def evaluate(repeats=3):
    rows=[]
    with patch.object(sources,"datetime",FixtureClock):
        for case in json.loads(ORACLE.read_text())["cases"]:
            q=req(case,case["w1"]);q["as_of"]=ts("09:00")
            ids={x["lever"]:x["task_id"] for x in build(q)["tasks"]}
            a,b=url(case,"round-deadline-A"),url(case,"round-deadline-B")
            root=wave(q,dict(task_id=ids["permissions"],alternative="A",urls=[a]),"Original fixture A","09:00","11:00")
            q=dict(q,as_of=ts("10:00"));d1=dict(task_id=ids["buyer"],alternative=None,urls=[a])
            d2=dict(task_id=ids["permissions"],alternative="B",urls=[b])
            reader=Reader({b:"New fixture B"})
            r=start(q,[root],[d1,d2],**OPTS,source_reader=reader)
            before=len(reader.reads);cutoff=ts("12:00")
            times=[]
            for _ in range(repeats):
                t=process_time_ns()
                p=preview_round_deadlines(r,expected_round_fingerprint=r["round_fingerprint"],recheck_by=cutoff)
                times.append((process_time_ns()-t)/1e6)
            # Competent operator checks exact root cutoff of each original URL
            # from the retained wave and its original collection identity.
            original=r["collection"];manual={}
            for item in original["review_items"]:
                roots=[x for x in original.get("reused_pages",[]) if x["url"]==item["url"]]
                if roots:
                    assert roots[0]["original_collection_fingerprint"]==root["collection"]["collection_fingerprint"]
                    assert roots[0]["original_recheck_by"]==root["recheck_by"]
                manual[item["review_id"]]=min(cutoff,root["recheck_by"],key=_time) if roots else cutoff
            by_group={g["collection_fingerprint"]:g["recheck_by"] for g in p["groups"]}
            predicted={x["original_review_id"]:by_group[x["group_collection_fingerprint"]] for x in p["review_mappings"]}
            assert predicted==manual and not p["legacy_deadline_compatible"]
            ns=later_wave(r["active_request"],r["directives"],original)["notes"]
            done=complete(r,ns,**p["completion_arguments"])
            assert p["review_mappings"]==done["deadline_partition"]["review_mappings"]
            assert list(by_group)==done["deadline_partition"]["group_collection_fingerprints"]
            assert len(reader.reads)==before
            rows.append(dict(case=case["id"],manual_associations=len(manual),preview_associations=len(predicted),
                             exact_manual_cutoffs=True,exact_later_completion=True,
                             detected_legacy_conflict_before_notes=True,
                             manual_extra_source_callbacks=0,preview_extra_source_callbacks=0,
                             preview_median_cpu_ms=median(times)))
    return dict(protocol="goal5_heldout_collected_deadline_preflight_v1",repeats=repeats,results=rows,
                actual_provider_calls=0,actual_human_minutes=None,actual_superiority_proven=False,
                note="Manual cutoff inspection is not equivalent to full canonical history/group validation; no comparison of CPU cost.",
                execution_authorized=False)


if __name__=="__main__":print(json.dumps(evaluate(),indent=2))
