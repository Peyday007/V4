"""Offline matched lineage workflow benchmark, not a commercial outcome test."""
import gzip
import json
from pathlib import Path
from statistics import median
from time import process_time_ns
from unittest.mock import patch
import execution_workbench_retention as retention
import execution_workbench_queries as queries
import execution_workbench_sources as sources
from execution_workbench_archive import pack
from execution_workbench_gb1_resolution import start_resolution_checks,complete_resolution_checks,index_resolution_completions
from execution_workbench_gb1_resolution_benchmark import raw,Frozen,Transport,URL,AS_OF,FIXTURES

CURRENT="goal5_g2_v15_v12_resolution_fixture_20261225.json.gz"

def load():
    historical={}
    for name in FIXTURES:
        historical.update(json.loads(gzip.decompress(Path(__file__).with_name(name).read_bytes()))["cases"])
    current=json.loads(gzip.decompress(Path(__file__).with_name(CURRENT).read_bytes()))["cases"]
    return (
        ("joint_batch_refund",historical["joint_batch_refund"],historical["joint_batch_refund"],"local:price","local:cost_per_sale"),
        ("recurring_service_period",historical["recurring_service_period"],historical["recurring_service_period"],"local:price","local:offer"),
        ("complete_declarations_unresolved",historical["complete_declarations_unresolved"],historical["complete_declarations_unresolved"],"local:price","local:fee_rate"),
        ("current_startup_suballocation_to_shared_counter",current["startup_suballocation"],current["shared_counter"],"local:price","local:fee_rate"),
    )

def args(case):
    return (raw(case["protected_request"]),case["protected_request_sha256"],raw(case["resolution"]),case["resolution_sha256"])

def complete(case,rnd,notes):
    return complete_resolution_checks(*args(case),rnd,notes,expected_resolution_round_fingerprint=rnd["resolution_round_fingerprint"],recheck_by="2027-01-01T00:00:00Z")

def setup(prior,current,first,second):
    tr=Transport();waves=[];rounds=[];links=[]
    opts=dict(max_queries=0,max_urls_per_association=1,max_unique_urls=1,anchors=[],max_fresh_reads=1,lead_policy="BOUNDED_PRIORITY_COVERAGE")
    for case,cid in ((prior,first),(current,second)):
        rnd=start_resolution_checks(*args(case),origin="FIXTURE",as_of=AS_OF,focus={},check_ids=[cid],waves=waves,
            directives=[dict(check_id=cid,urls=[URL])],options=opts,source_reader=tr)
        collection=rnd["round"]["collection"]
        notes=[dict(review_id=x["review_id"],quote=next(p["text"] for p in collection["pages"] if p["url"]==x["url"]),
                classification="SUPPORTS_CONTEXT",claim="Controlled fixture context",decision_effect="Independent verification still required") for x in collection["review_items"]]
        c=complete(case,rnd,notes)
        assert c["context_note_check_ids"]==[cid] and not c["execution_authorized"]
        waves=c["completed_context"]["waves"]
        rounds.append((case,rnd,notes))
        links.append(dict(protected_request_json=raw(case["protected_request"]).decode(),resolution_json=raw(case["resolution"]).decode(),
                          completion=c,expected_completion_fingerprint=c["completion_fingerprint"]))
    assert tr.reads==[URL] and not tr.searches
    assert rounds[1][1]["round"]["collection"]["metrics"]["reader_calls"]==0
    return pack(waves),rounds,links

def checklist(archive,completions,current):
    """Competent one-pass metadata checklist applied to retained completions.
    It does not independently replay/validate them."""
    by={c["wave_fingerprint"]:c for c in completions}
    result=[]
    for key in archive["order"]:
        c=by[key]
        status=("CURRENT_RESOLUTION_CONTEXT_ONLY" if c["resolution_sha256"]==current["resolution_sha256"]
                else "PRIOR_RESOLUTION_CONTEXT_ONLY")
        result.append((key,status,c["context_note_check_ids"],c["check_review_queue"]))
    return result

def run_arm(arm,archive,rounds,links,current):
    with patch.object(retention,"_validate_history",wraps=retention._validate_history) as calls,patch.object(retention,"review",wraps=retention.review) as reviews:
        t=process_time_ns()
        if arm=="full_recompletion":
            result=checklist(archive,[complete(*r) for r in rounds],current)
        elif arm=="metadata_checklist":
            result=checklist(archive,[l["completion"] for l in links],current)
        else:
            indexed=index_resolution_completions(*args(current),origin="FIXTURE",as_of=AS_OF,focus={},archive=archive,
                    expected_archive_fingerprint=archive["archive_fingerprint"],sidecars=links)
            assert not indexed["execution_authorized"] and not indexed["independent_review_authenticated"]
            assert indexed["current_claims"]==current["resolution"]["checks"] and not indexed["missing_lineage_wave_fingerprints"]
            result=[(r["wave_fingerprint"],r["lineage_status"],r["context_note_check_ids"],r["check_review_queue"]) for r in indexed["waves"]]
        elapsed=process_time_ns()-t
        # Empty preparations are actual calls, but do not replay the archive.
        # Record all calls and distinguish expensive nonempty validation.
        lengths=[len(w.get("order",[])) if isinstance(w,dict) else len(w)
                 for (w,),_ in calls.call_args_list]
        return result,{"history_validation_calls":calls.call_count,
            "nonempty_history_validation_calls":sum(bool(n) for n in lengths),
            "history_wave_inputs":sum(lengths),
            "archived_review_replays":reviews.call_count,"cpu_ns":elapsed}

def evaluate(repeats=3):
    if type(repeats) is not int or not 1<=repeats<=20:raise ValueError("bounded repeat count required")
    arms=("metadata_checklist","full_recompletion","index")
    rows=[]
    with patch.object(queries,"datetime",Frozen),patch.object(sources,"datetime",Frozen):
        for name,prior,current,first,second in load():
            archive,rounds,links=setup(prior,current,first,second)
            timings={a:[] for a in arms};counts={}
            expected_status=("CURRENT_RESOLUTION_CONTEXT_ONLY" if prior["resolution_sha256"]==current["resolution_sha256"] else "PRIOR_RESOLUTION_CONTEXT_ONLY")
            for i in range(repeats):
                results={}
                for a in (arms if i%2==0 else tuple(reversed(arms))):
                    results[a],m=run_arm(a,archive,rounds,links,current)
                    timings[a].append(m.pop("cpu_ns"))
                    if a in counts:assert counts[a]==m
                    counts[a]=m
                assert results[arms[0]]==results[arms[1]]==results[arms[2]]
                assert [x[0] for x in results["index"]]==archive["order"]
                assert [x[1] for x in results["index"]]==[expected_status,"CURRENT_RESOLUTION_CONTEXT_ONLY"]
                assert [x[2] for x in results["index"]]==[[first],[second]]
                assert all(not q["resolved"] for x in results["index"] for q in x[3].values())
            assert counts["index"]=={"history_validation_calls":4,"nonempty_history_validation_calls":1,
                                     "history_wave_inputs":2,"archived_review_replays":2}
            assert counts["full_recompletion"]=={"history_validation_calls":4,"nonempty_history_validation_calls":3,
                                                "history_wave_inputs":4,"archived_review_replays":4}
            assert counts["metadata_checklist"]=={"history_validation_calls":0,"nonempty_history_validation_calls":0,
                                                "history_wave_inputs":0,"archived_review_replays":0}
            rows.append(dict(case=name,origin="FIXTURE",linked_waves=2,matched_reviewed_check_associations=2,
                initial_fixture_reads=1,repeat_fixture_reads=0,exact_lineage_projection_equal=True,
                counts=counts,median_cpu_ns={a:int(median(timings[a])) for a in arms}))
    return dict(protocol="goal5_controlled_gb1_lineage_benchmark_v2",repeats=repeats,cases=rows,
        totals={a:{k:sum(r["counts"][a][k] for r in rows) for k in ("history_validation_calls","nonempty_history_validation_calls","history_wave_inputs","archived_review_replays")} for a in arms},
        sum_case_median_cpu_ns={a:sum(r["median_cpu_ns"][a] for r in rows) for a in arms},
        external_provider_calls=0,execution_authorized=False,real_world_improvement_proven=False,
        limitation="Four previously used, synthetic upstream fixture structures, not independent held-out businesses. All arms use retained exact inputs and project identical selected notes/lineage. Metadata checklist trusts stored links; index verifies archive and selected claim associations, not the exact original round fingerprint's content. Full recompletion additionally verifies original round scope and contents, so different assurance. Counts are per pass; total calls include empty validations, nonempty calls and wave inputs distinguish archived work. CPU is local overhead, not research time.")
if __name__=="__main__":print(json.dumps(evaluate(),indent=2,sort_keys=True))
