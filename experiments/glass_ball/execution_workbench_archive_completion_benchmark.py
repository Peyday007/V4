"""Controlled multi-round completion/restart parity, not real-market proof."""
import json
from unittest.mock import patch
from execution_workbench_archive import pack,append,complete_and_archive,recover_rounds
from execution_workbench_archive_restart_benchmark import setup,raw,restart
from execution_workbench_continuation import (prepare_multi_continuation_round,
    start_multi_continuation_round,start_multi_continuation_retained_review_round)
from execution_workbench_round import complete
from execution_workbench_heldout_context_benchmark import ORACLE
from execution_workbench_heldout_search_review_benchmark import Reader
from execution_workbench_bound_continuation_benchmark import FixtureClock
from execution_workbench_mixed_continuation_benchmark import MODES,BUDGET,CUTOFF,_notes_with


def case_result(case,mode,*,compare_completion=None):
    q,waves,origins,schedule,bodies=setup(case,mode)
    ids=[o["round_fingerprint"] for o in origins]
    archived_ids=list(ids);expected_origins=list(origins)
    manual=bound=pack(waves,rounds=origins)
    readers=[Reader(bodies),Reader(bodies)]
    stages=reviews=manual_bytes=bound_bytes=omissions=stale_refused=0
    for kind,classification in schedule:
        def prepare(archive):
            selector={"archive_fingerprint":archive["archive_fingerprint"],"round_fingerprints":ids}
            args=restart({"waves":archive,"prior_rounds":selector})
            return args,prepare_multi_continuation_round(q,**args,**BUDGET)
        old_args,m=prepare(manual);new_args,n=prepare(bound)
        assert m==n
        extra=dict(expected_fingerprint=m["manifest_fingerprint"])
        if kind=="retained":
            assert m["next_action"]=="START_EXACT_RETAINED_REVIEW_ROUND"
            extra["batch_fingerprint"]=m["continuation"]["retained_review_plan"]["batches"][0]["batch_fingerprint"]
            a=start_multi_continuation_retained_review_round(q,**restart(old_args),**BUDGET,**extra)
            b=start_multi_continuation_retained_review_round(q,**restart(new_args),**BUDGET,**extra)
            cutoff=None
        else:
            a=start_multi_continuation_round(q,**restart(old_args),**BUDGET,**extra,source_reader=readers[0])
            b=start_multi_continuation_round(q,**restart(new_args),**BUDGET,**extra,source_reader=readers[1])
            cutoff=CUTOFF
        assert a==b and a["search_result"] is None
        notes=_notes_with(a,classification);reviews+=len(notes)
        # Both arms use the existing bound continuation; only completion and
        # archive publication differ. The manual baseline explicitly retains
        # the new original, not an artificially broken caller.
        old_complete=dict(round_=a,notes=notes,recheck_by=cutoff)
        ac=complete(**restart(old_complete))
        old_append=dict(archive=manual,new_waves=ac["waves"][len(waves):],
                        rounds=[a],expected_fingerprint=manual["archive_fingerprint"])
        new_complete=dict(archive=bound,round_=b,notes=notes,recheck_by=cutoff,
                          expected_fingerprint=bound["archive_fingerprint"])
        manual_bytes+=len(raw(old_complete))+len(raw(old_append))
        bound_bytes+=len(raw(new_complete))
        manual=restart(append(**restart(old_append)))
        result=complete_and_archive(**restart(new_complete))
        if compare_completion is not None:
            compare_completion(new_complete,result)
        bound=restart(result["archive"])
        assert result["completion"]==ac and bound==manual
        fid=a["round_fingerprint"];archived_ids.append(fid);expected_origins.append(a)
        assert recover_rounds(bound,archived_ids,expected_fingerprint=bound["archive_fingerprint"])==expected_origins
        # A separate fault injection models the manual save forgetting to
        # include the new original. It is not the competent comparison arm.
        omitted=append(**restart({k:v for k,v in old_append.items() if k!="rounds"}))
        try:
            recover_rounds(omitted,[fid],expected_fingerprint=omitted["archive_fingerprint"])
        except ValueError:
            omissions+=1
        else:
            raise AssertionError("omission control unexpectedly retained original")
        try:
            complete_and_archive(bound,b,notes,expected_fingerprint=bound["archive_fingerprint"],recheck_by=cutoff)
        except ValueError:
            stale_refused+=1
        else:
            raise AssertionError("repeated completed round accepted")
        q,waves=ac["next_request"],ac["waves"];stages+=1
    assert readers[0].calls==readers[1].calls
    return dict(case=case["id"],mode=mode,exact_stages=stages,exact_reader_vector=True,
        manual_fresh_reads=len(readers[0].calls),bound_fresh_reads=len(readers[1].calls),
        manual_semantic_reviews=reviews,bound_semantic_reviews=reviews,new_searches=0,
        manual_completion_calls=stages*2,bound_completion_calls=stages,
        manual_completion_payload_bytes=manual_bytes,bound_completion_payload_bytes=bound_bytes,
        net_completion_argument_bytes_saved=manual_bytes-bound_bytes,
        newly_retained_rounds=stages,final_exact_originals=len(archived_ids),
        omission_controls_reproduced=omissions,stale_recompletion_refused=stale_refused,
        final_archive_bytes=len(raw(bound)))


def evaluate():
    with patch("execution_workbench_sources.datetime",FixtureClock):
        rows=[case_result(c,m) for c,m in zip(json.loads(ORACLE.read_text())["cases"],MODES,strict=True)]
    counts=("exact_stages","manual_fresh_reads","bound_fresh_reads","manual_semantic_reviews",
            "bound_semantic_reviews","new_searches","manual_completion_calls","bound_completion_calls",
            "manual_completion_payload_bytes","bound_completion_payload_bytes","net_completion_argument_bytes_saved",
            "newly_retained_rounds","final_exact_originals","omission_controls_reproduced",
            "stale_recompletion_refused","final_archive_bytes")
    return dict(protocol="goal5_controlled_archive_completion_benchmark_v1",cases=rows,
        **{k:sum(r[k] for r in rows) for k in counts},exact_reader_vectors=sum(r["exact_reader_vector"] for r in rows),
        actual_superiority_proven=False,execution_authorized=False,actual_cash=None,actual_human_minutes=None,
        comparison="Matched complete-plus-append versus complete-and-archive. Canonical bytes of the exact completion/append call arguments (including archive, original, notes and cutoff); identical preceding research calls excluded. Both persist identical snapshots. Counts measure caller forwarding, not time or total I/O.")


if __name__=="__main__":print(json.dumps(evaluate(),sort_keys=True,indent=2))
