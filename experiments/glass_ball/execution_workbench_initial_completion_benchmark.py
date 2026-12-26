"""Matched initial research/search session completion with exact fixture parity."""
import argparse
from contextlib import ExitStack
from datetime import datetime, timezone
import json
import platform
import statistics
import time
from unittest.mock import patch

import execution_workbench_round as rounds
import execution_workbench_retention as retention
from execution_workbench_queries import search
from execution_workbench_preview_benchmark import CASES,OPTIONS,SearchReader,FixtureReader,_setup
from execution_workbench_archive_restart_benchmark import restart

ARMS=("standalone_completion","session_completion")
CUTOFF="2027-01-01T00:00:00Z"


class FixtureClock(datetime):
    @classmethod
    def now(cls,tz=None):
        return cls(2026,12,25,14,0,tzinfo=timezone.utc)


def flow(req,waves,bodies,hits,*,bound):
    query=SearchReader(hits);source=FixtureReader(bodies)
    session=rounds.ResearchRoundSession(req,waves,[],**OPTIONS)
    pre=session.preview()
    receipt=search(pre["active_request"],pre["query_plan"],reader=query)
    session.attach_search_result(receipt)
    after=session.preview()
    actual=session.collect(source_reader=source,expected_preview_fingerprint=after["preview_fingerprint"])
    collection=actual["collection"]
    review=[dict(review_id=item["review_id"],quote=next(p["text"] for p in collection["pages"] if p["url"]==item["url"]),
                 classification="SUPPORTS_CONTEXT",claim="Predeclared fixture context",decision_effect="Independent review required")
            for item in collection["review_items"]]
    done=(session.complete(review,expected_round_fingerprint=actual["round_fingerprint"],recheck_by=CUTOFF)
          if bound else rounds.complete(actual,review,recheck_by=CUTOFF))
    return dict(before=pre,search_receipt=receipt,after=after,round=actual,notes=review,completion=done,
                search_vector=query.calls,read_vector=source.calls)


def compare(case,*,instrument,reverse=False):
    req,waves,bodies=_setup(case);hits,fresh,links=case[3:]
    counts={};timings={};results={}
    for name in ARMS[::-1] if reverse else ARMS:
        q,w,b,h=restart([req,waves,bodies,hits])
        if instrument:
            with ExitStack() as stack:
                check=stack.enter_context(patch.object(retention,"_validate_history",wraps=retention._validate_history))
                stack.enter_context(patch.object(rounds,"_validate_history",check))
                reviewed=stack.enter_context(patch.object(retention,"review",wraps=retention.review))
                results[name]=flow(q,w,b,h,bound=name=="session_completion")
                counts[name+"_history_validations"]=check.call_count
                counts[name+"_wave_reviews"]=reviewed.call_count
        else:
            wall=time.perf_counter_ns();cpu=time.process_time_ns()
            results[name]=flow(q,w,b,h,bound=name=="session_completion")
            timings[name+"_cpu_ns"]=time.process_time_ns()-cpu
            timings[name+"_wall_ns"]=time.perf_counter_ns()-wall
    assert results[ARMS[0]]==results[ARMS[1]]
    out=results[ARMS[0]]
    assert len(out["read_vector"])==fresh and len(out["notes"])==links
    assert out["completion"]["waves"][:-1]==waves and out["completion"]["execution_authorized"] is False
    return dict(mechanism=case[0],exact_completion=True,exact_search_and_read_vectors=True,
                search_calls=len(out["search_vector"]),fresh_reads=fresh,semantic_notes=links,
                **(counts if instrument else timings))


def evaluate(*,timing=False,repetitions=7):
    counts=("history_validations","wave_reviews")
    keys=tuple(f"{arm}_{k}" for arm in ARMS for k in (("cpu_ns","wall_ns") if timing else counts))
    with patch("execution_workbench_sources.datetime",FixtureClock),patch("execution_workbench_queries.datetime",FixtureClock):
        if timing:
            samples=[]
            for n in range(repetitions):
                rows=[compare(c,instrument=False,reverse=(n+i)%2==1) for i,c in enumerate(CASES)]
                samples.append(dict(repetition=n+1,**{k:sum(r[k] for r in rows) for k in keys}))
            return dict(protocol="goal5_local_initial_completion_timing_v1",python=platform.python_version(),
                system=platform.system(),machine=platform.machine(),samples=samples,repetitions=repetitions,
                exact_paired_cases_per_repetition=len(CASES),medians_ns={k:int(statistics.median(s[k] for s in samples)) for k in keys},
                actual_superiority_proven=False,execution_authorized=False,
                limitation="Local fixture timing includes each arm's initial preview, synthetic search, receipt attachment, pinned collection, explicit note construction and completion. Excludes setup, external retrieval, human and cash.")
        rows=[compare(c,instrument=True) for c in CASES]
    return dict(protocol="goal5_controlled_initial_session_completion_v1",cases=rows,
        exact_completions=sum(r["exact_completion"] for r in rows),
        exact_search_and_read_vectors=sum(r["exact_search_and_read_vectors"] for r in rows),
        **{k:sum(r[k] for r in rows) for k in (*keys,"search_calls","fresh_reads","semantic_notes")},
        actual_superiority_proven=False,execution_authorized=False,actual_cash=None,actual_human_minutes=None,
        limitation="Competent existing exact session with standalone completion, versus same-session completion. Both use the same optional current preview pin, explicit synthetic evidence and identical semantic notes. Counts deterministic work, not independent research or real-world superiority.")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--timing",action="store_true")
    print(json.dumps(evaluate(timing=p.parse_args().timing),sort_keys=True,indent=2))
