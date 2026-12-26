"""Controlled invocation-local continuation benchmark with exact parity."""
import argparse
from contextlib import ExitStack
import json
import platform
import statistics
import time
from unittest.mock import patch
import execution_workbench_continuation as api
import execution_workbench_retention as retention
from execution_workbench_archive import pack,complete_and_archive,recover_rounds
from execution_workbench_archive_restart_benchmark import setup,restart
from execution_workbench_heldout_context_benchmark import ORACLE
from execution_workbench_heldout_search_review_benchmark import Reader
from execution_workbench_bound_continuation_benchmark import FixtureClock
from execution_workbench_mixed_continuation_benchmark import MODES,BUDGET,CUTOFF,_notes_with


def standalone(q,archive,selector,kind,reader):
    p=api.prepare_multi_continuation_round(q,archive,selector,**BUDGET)
    extra=dict(expected_fingerprint=p["manifest_fingerprint"])
    if kind=="retained":
        assert p["next_action"]=="START_EXACT_RETAINED_REVIEW_ROUND"
        extra["batch_fingerprint"]=p["continuation"]["retained_review_plan"]["batches"][0]["batch_fingerprint"]
        r=api.start_multi_continuation_retained_review_round(q,archive,selector,**BUDGET,**extra)
    else:
        r=api.start_multi_continuation_round(q,archive,selector,**BUDGET,**extra,source_reader=reader)
    return p,r


def session(q,archive,selector,kind,reader):
    s=api.ContinuationRoundSession(q,archive,selector,multi=True,**BUDGET)
    p=s.preview();extra=dict(expected_fingerprint=p["manifest_fingerprint"])
    if kind=="retained":
        assert p["next_action"]=="START_EXACT_RETAINED_REVIEW_ROUND"
        extra["batch_fingerprint"]=p["continuation"]["retained_review_plan"]["batches"][0]["batch_fingerprint"]
        r=s.collect_retained(**extra)
    else:
        r=s.collect(**extra,source_reader=reader)
    return p,r


def run_case(case,mode,*,instrument=True,reverse=False):
    q,waves,origins,schedule,bodies=setup(case,mode)
    orig=list(origins);ids=[o["round_fingerprint"] for o in origins]
    a=pack(waves,rounds=origins);readers=[Reader(bodies),Reader(bodies)]
    counts={f"{arm}_{k}":0 for arm in ("standalone","session") for k in
            ("history_validations","wave_review_replays","preparations")}
    timings={f"{arm}_{k}_ns":0 for arm in ("standalone","session") for k in ("cpu","wall")}
    exact=reviews=0
    for kind,classification in schedule:
        selector={"archive_fingerprint":a["archive_fingerprint"],"round_fingerprints":ids}
        results={}
        order=[("standalone",standalone,readers[0]),("session",session,readers[1])]
        if reverse:order.reverse()
        for name,fn,reader in order:
            # Both arms receive equivalent detached exact snapshots. Timing
            # includes their own isolation/validation/collection, not setup,
            # mock instrumentation, subsequent semantic review or archiving.
            q1,a1,s1=restart([q,a,selector])
            if instrument:
                with ExitStack() as stack:
                    h=stack.enter_context(patch.object(api,"_validate_history",wraps=api._validate_history))
                    w=stack.enter_context(patch.object(retention,"review",wraps=retention.review))
                    p=stack.enter_context(patch.object(api,"_prepare_continuation",wraps=api._prepare_continuation))
                    results[name]=fn(q1,a1,s1,kind,reader)
                    counts[f"{name}_history_validations"]+=h.call_count
                    counts[f"{name}_wave_review_replays"]+=w.call_count
                    counts[f"{name}_preparations"]+=p.call_count
            else:
                wall=time.perf_counter_ns();cpu=time.process_time_ns()
                results[name]=fn(q1,a1,s1,kind,reader)
                timings[f"{name}_cpu_ns"]+=time.process_time_ns()-cpu
                timings[f"{name}_wall_ns"]+=time.perf_counter_ns()-wall
        assert results["standalone"]==results["session"]
        r=results["standalone"][1]
        cutoff=None if kind=="retained" else CUTOFF
        notes=_notes_with(r,classification);reviews+=len(notes)
        old=complete_and_archive(a,r,notes,expected_fingerprint=a["archive_fingerprint"],recheck_by=cutoff)
        new=complete_and_archive(a,results["session"][1],notes,expected_fingerprint=a["archive_fingerprint"],recheck_by=cutoff)
        assert old==new and old["execution_authorized"] is False
        orig.append(r);a=restart(old["archive"])
        assert recover_rounds(a,[o["round_fingerprint"] for o in orig],expected_fingerprint=a["archive_fingerprint"])==orig
        q=old["completion"]["next_request"];exact+=1
    assert readers[0].calls==readers[1].calls
    return dict(case=case["id"],mode=mode,exact_stages=exact,exact_reader_vector=True,
        final_exact_originals=len(orig),standalone_fresh_reads=len(readers[0].calls),
        session_fresh_reads=len(readers[1].calls),standalone_semantic_reviews=reviews,
        session_semantic_reviews=reviews,new_searches=0,**(counts if instrument else timings))


def evaluate():
    with patch("execution_workbench_sources.datetime",FixtureClock):
        rows=[run_case(c,m) for c,m in zip(json.loads(ORACLE.read_text())["cases"],MODES,strict=True)]
    keys=("exact_stages","final_exact_originals","standalone_fresh_reads","session_fresh_reads",
          "standalone_semantic_reviews","session_semantic_reviews","new_searches") + tuple(
          f"{arm}_{key}" for arm in ("standalone","session") for key in
          ("history_validations","wave_review_replays","preparations"))
    return dict(protocol="goal5_controlled_continuation_session_benchmark_v1",cases=rows,
        **{k:sum(r[k] for r in rows) for k in keys},exact_reader_vectors=sum(r["exact_reader_vector"] for r in rows),
        actual_superiority_proven=False,execution_authorized=False,actual_cash=None,actual_human_minutes=None,
        comparison="Count actual deterministic historical quote-review replay, history validation and preparation calls during exact preview plus dispatch; not independent semantic decisions. Same read vectors, review classifications and persisted originals. No real-world performance claim.")


def timing(repetitions=7):
    """Uninstrumented paired offline timing; order alternates per repetition."""
    cases=json.loads(ORACLE.read_text())["cases"];samples=[]
    keys=tuple(f"{arm}_{kind}_ns" for arm in ("standalone","session") for kind in ("cpu","wall"))
    with patch("execution_workbench_sources.datetime",FixtureClock):
        for n in range(repetitions):
            rows=[run_case(c,m,instrument=False,reverse=(n+i)%2==1)
                  for i,(c,m) in enumerate(zip(cases,MODES,strict=True))]
            samples.append(dict(repetition=n+1,**{k:sum(r[k] for r in rows) for k in keys}))
    return dict(protocol="goal5_local_continuation_session_timing_v1",python=platform.python_version(),
        system=platform.system(),machine=platform.machine(),repetitions=repetitions,
        exact_paired_stages_per_repetition=7,samples=samples,medians_ns={k:int(statistics.median(s[k] for s in samples)) for k in keys},
        actual_superiority_proven=False,execution_authorized=False,
        limitation="Measured local uninstrumented fixture-only preview plus dispatch, includes own isolation, validation, planning and synthetic source collection; excludes setup, completion and archive persistence, external retrieval, human minutes and cash. No production or 120B speed claim.")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--timing",action="store_true")
    args=p.parse_args();print(json.dumps(timing() if args.timing else evaluate(),sort_keys=True,indent=2))
