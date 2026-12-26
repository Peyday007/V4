"""Controlled local archive file pointer vs full in-memory archive dispatch.

Disk bytes remain necessary and are counted separately; no total I/O, runtime,
human time, actual cash or operational superiority claim.
"""
from contextlib import chdir
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import hashlib
import json
import execution_workbench_archive as archive
from execution_workbench_archive_restart_benchmark import setup,raw,restart
from execution_workbench_mixed_continuation_benchmark import MODES,BUDGET,CUTOFF,_notes_with
from execution_workbench_heldout_context_benchmark import ORACLE
from execution_workbench_heldout_search_review_benchmark import Reader
from execution_workbench_bound_continuation_benchmark import FixtureClock
from execution_workbench_continuation import (prepare_multi_continuation_round,
    start_multi_continuation_round,start_multi_continuation_retained_review_round)
from execution_workbench_round import complete


def case_result(case,mode):
    q,waves,origins,schedule,bodies=setup(case,mode)
    a=archive.pack(waves,rounds=origins);ids=[o["round_fingerprint"] for o in origins]
    mreader,lreader=Reader(bodies),Reader(bodies)
    exact=reviews=memory_bytes=local_bytes=read_bytes=reads=0
    # Relative caller path length is exact and portable within isolated
    # temporary directory. No path or fixture business evidence leaves it.
    with TemporaryDirectory() as temp,chdir(temp):
        path=Path("archive.json")
        for kind,classification in schedule:
            body=raw(a);path.write_bytes(body)
            selector={"archive_fingerprint":a["archive_fingerprint"],"round_fingerprints":ids}
            inmemory={"waves":a,"prior_rounds":selector}
            local={"waves":{"archive_path":str(path),"archive_sha256":hashlib.sha256(body).hexdigest()},"prior_rounds":selector}
            memory_bytes+=2*len(raw(inmemory));local_bytes+=2*len(raw(local))
            m=prepare_multi_continuation_round(q,**restart(inmemory),**BUDGET)
            # Observe real file opens through the existing local read-only
            # loader, not a guessed rate. File contents still must be read.
            with patch.object(archive,"load_archive_file",wraps=archive.load_archive_file) as checked:
                n=prepare_multi_continuation_round(q,**restart(local),**BUDGET)
                assert m==n
                extra=dict(expected_fingerprint=m["manifest_fingerprint"])
                if kind=="retained":
                    extra["batch_fingerprint"]=m["continuation"]["retained_review_plan"]["batches"][0]["batch_fingerprint"]
                    x=start_multi_continuation_retained_review_round(q,**restart(inmemory),**BUDGET,**extra)
                    y=start_multi_continuation_retained_review_round(q,**restart(local),**BUDGET,**extra)
                    cutoff=None
                else:
                    x=start_multi_continuation_round(q,**restart(inmemory),**BUDGET,**extra,source_reader=mreader)
                    y=start_multi_continuation_round(q,**restart(local),**BUDGET,**extra,source_reader=lreader)
                    cutoff=CUTOFF
                assert checked.call_count==2
                assert all(call.args==(str(path),) and call.kwargs=={"expected_sha256":local["waves"]["archive_sha256"]}
                           for call in checked.call_args_list)
                reads+=checked.call_count;read_bytes+=checked.call_count*len(body)
            assert x==y and x["search_result"] is None and path.read_bytes()==body
            notes=_notes_with(x,classification);reviews+=len(notes)
            c=complete(x,notes,recheck_by=cutoff);d=complete(y,notes,recheck_by=cutoff)
            assert c==d and not c["execution_authorized"]
            a=archive.append(a,c["waves"][len(waves):],expected_fingerprint=a["archive_fingerprint"])
            q,waves=c["next_request"],c["waves"];exact+=1
    assert mreader.calls==lreader.calls
    return dict(case=case["id"],mode=mode,exact_stages=exact,exact_reader_vector=True,
        memory_fresh_reads=len(mreader.calls),file_fresh_reads=len(lreader.calls),
        memory_semantic_reviews=reviews,file_semantic_reviews=reviews,new_searches=0,
        memory_arg_bytes=memory_bytes,file_arg_bytes=local_bytes,
        caller_arg_bytes_saved=memory_bytes-local_bytes,local_archive_reads=reads,
        local_archive_file_bytes_read=read_bytes)


def evaluate():
    cases=json.loads(ORACLE.read_text())["cases"]
    with patch("execution_workbench_sources.datetime",FixtureClock):
        rows=[case_result(c,m) for c,m in zip(cases,MODES,strict=True)]
    total=lambda k:sum(r[k] for r in rows)
    keys=("exact_stages","memory_fresh_reads","file_fresh_reads","memory_semantic_reviews",
          "file_semantic_reviews","new_searches","memory_arg_bytes","file_arg_bytes",
          "caller_arg_bytes_saved","local_archive_reads","local_archive_file_bytes_read")
    return dict(protocol="goal5_controlled_local_archive_file_benchmark_v1",cases=rows,
                **{k:total(k) for k in keys},exact_reader_vectors=total("exact_reader_vector"),
                actual_superiority_proven=False,execution_authorized=False,actual_cash=None,actual_human_minutes=None,
                comparison="Exact canonical argument pair bytes for local caller only; full file reading separately counted by verified loader calls and exact pinned bytes. No total I/O, CPU, wall time or real-world gain established.")


if __name__=="__main__":print(json.dumps(evaluate(),sort_keys=True,indent=2))
