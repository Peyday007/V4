"""Matched offline restart/dispatch comparison, not a live performance claim.

Both arms retain the same complete original rounds and reviewed waves. The
competent baseline uses the existing wave archive plus separate exact originals
and existing bound continuation. The new arm uses an archive with explicit
round selectors. Count canonical archive+origin argument bytes in both calls,
including the new archive overhead; all decisions/read vectors must match.
"""
import json
from unittest.mock import patch
from execution_workbench import build
from execution_workbench_archive import pack,append
from execution_workbench_continuation import (prepare_multi_continuation_round,
    start_multi_continuation_round,start_multi_continuation_retained_review_round)
from execution_workbench_round import start,complete
from execution_workbench_heldout_context_benchmark import ORACLE,req,url,ts
from execution_workbench_heldout_search_review_benchmark import Reader
from execution_workbench_bound_continuation_benchmark import FixtureClock
from execution_workbench_mixed_continuation_benchmark import MODES,BUDGET,DIRECT,CUTOFF,_notes_with


def raw(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()


def restart(value):
    return json.loads(raw(value))


def setup(case,mode):
    q=req(case,case["w1"]);q["as_of"]=ts("09:00")
    a,b,c,d=(url(case,k) for k in ("mixed-a","mixed-b","mixed-c","mixed-d"))
    if mode==MODES[3]:
        q["supplemental"]=[
            dict(key="gate",lever="permissions",priority="BLOCKING",depends_on=[],question="Fixture access?",
                 alternatives=[],decision="Resolve exact gate",evidence_needed="Primary fixture context"),
            dict(key="later",lever="buyer",priority="LATER",depends_on=[],question="Fixture later?",
                 alternatives=[],decision="Resolve later",evidence_needed="Primary fixture context"),
            dict(key="dependent",lever="buyer",priority="MATERIAL",depends_on=["gate"],question="Fixture dependent?",
                 alternatives=[],decision="Resolve after gate",evidence_needed="Primary fixture context")]
    tasks={t.get("key",t["lever"]):t["task_id"] for t in build(q)["tasks"]}
    def directed(k,alt,*urls):return dict(task_id=tasks[k],alternative=alt,urls=list(urls))
    first_d=directed("buyer",None,a,b)
    if mode==MODES[2]:first_d=directed("permissions","A",a,b)
    elif mode==MODES[3]:first_d=directed("gate",None,a)
    first=start(q,[],[first_d],**DIRECT,source_reader=Reader({a:"Fixture retained source"}))
    done=complete(first,[],recheck_by=CUTOFF);q,waves=done["next_request"],done["waves"]
    origins=[first]
    if mode==MODES[2]:
        second=[directed("permissions","B",c)]
    elif mode==MODES[3]:
        second=[directed("later",None,c),directed("dependent",None,d)]
    else:second=[]
    if second:origins.append(start(q,waves,second,**dict(DIRECT,max_fresh_reads=0)))
    schedule=([("retained","SUPPORTS_CONTEXT")] if mode==MODES[0] else
        [("retained","PARTIAL"),("direct","SUPPORTS_CONTEXT")] if mode==MODES[1] else
        [("direct","SUPPORTS_CONTEXT"),("retained","SUPPORTS_CONTEXT")] if mode==MODES[2] else
        [("retained","SUPPORTS_CONTEXT"),("direct","SUPPORTS_CONTEXT")])
    bodies={b:"Fixture novel source",c:"Fixture independent source",d:"Fixture dependent source"}
    return q,waves,origins,schedule,bodies


def case_result(case,mode):
    q,waves,origins,schedule,bodies=setup(case,mode)
    ids=[o["round_fingerprint"] for o in origins]
    legacy=pack(waves);direct=pack(waves,rounds=origins)
    old_reader,new_reader=Reader(bodies),Reader(bodies)
    exact=reviews=old_bytes=new_bytes=old_original_bytes=selector_bytes=original_count=0
    for kind,classification in schedule:
        # Both arms start from a serialized persisted snapshot. Independent
        # scopes, options and semantic classification are held constant.
        old_args={"waves":legacy,"prior_rounds":origins}
        selector={"archive_fingerprint":direct["archive_fingerprint"],"round_fingerprints":ids}
        new_args={"waves":direct,"prior_rounds":selector}
        # Preparation and dispatch each receive the same complete argument
        # pair. All other arguments are identical and omitted from both.
        old_bytes+=2*len(raw(old_args));new_bytes+=2*len(raw(new_args))
        old_original_bytes+=2*len(raw(origins));selector_bytes+=2*len(raw(selector))
        original_count+=2*len(origins)
        m=prepare_multi_continuation_round(q,**restart(old_args),**BUDGET)
        n=prepare_multi_continuation_round(q,**restart(new_args),**BUDGET)
        assert m==n
        if kind=="retained":
            assert m["next_action"]=="START_EXACT_RETAINED_REVIEW_ROUND"
            batch=m["continuation"]["retained_review_plan"]["batches"][0]["batch_fingerprint"]
            extra=dict(expected_fingerprint=m["manifest_fingerprint"],batch_fingerprint=batch)
            a=start_multi_continuation_retained_review_round(q,**restart(old_args),**BUDGET,**extra)
            b=start_multi_continuation_retained_review_round(q,**restart(new_args),**BUDGET,**extra)
            cutoff=None
        else:
            assert m["round_preview"]["directives"]
            extra=dict(expected_fingerprint=m["manifest_fingerprint"])
            a=start_multi_continuation_round(q,**restart(old_args),**BUDGET,**extra,source_reader=old_reader)
            b=start_multi_continuation_round(q,**restart(new_args),**BUDGET,**extra,source_reader=new_reader)
            cutoff=CUTOFF
        assert a==b and a["search_result"] is None
        assert a["continuation_origin_round_fingerprints"]==ids
        notes=_notes_with(a,classification);reviews+=len(notes)
        ac=complete(a,notes,recheck_by=cutoff);bc=complete(b,notes,recheck_by=cutoff)
        assert ac==bc and ac["execution_authorized"] is False
        assert ac["waves"][:len(waves)]==waves
        new_wave=ac["waves"][len(waves):]
        legacy=append(legacy,new_wave,expected_fingerprint=legacy["archive_fingerprint"])
        direct=append(direct,new_wave,expected_fingerprint=direct["archive_fingerprint"])
        q,waves=ac["next_request"],ac["waves"];exact+=1
    assert old_reader.calls==new_reader.calls
    return dict(case=case["id"],mode=mode,exact_stages=exact,exact_reader_vector=True,
        manual_fresh_reads=len(old_reader.calls),archive_fresh_reads=len(new_reader.calls),
        manual_semantic_reviews=reviews,archive_semantic_reviews=reviews,new_searches=0,
        baseline_separate_originals=original_count,archive_separate_originals=0,
        baseline_separate_original_bytes=old_original_bytes,archive_separate_original_bytes=0,
        archive_selector_bytes=selector_bytes,baseline_arg_bytes=old_bytes,archive_arg_bytes=new_bytes,
        net_arg_bytes_saved=old_bytes-new_bytes,final_round_records=len(direct["round_records"]),
        baseline_final_persisted_bytes=len(raw({"waves":legacy,"prior_rounds":origins})),
        archive_final_persisted_bytes=len(raw(direct)))


def evaluate():
    with patch("execution_workbench_sources.datetime",FixtureClock):
        rows=[case_result(c,m) for c,m in zip(json.loads(ORACLE.read_text())["cases"],MODES,strict=True)]
    total=lambda k:sum(r[k] for r in rows)
    keys=("exact_stages","manual_fresh_reads","archive_fresh_reads","manual_semantic_reviews",
          "archive_semantic_reviews","new_searches","baseline_separate_originals","archive_separate_originals",
          "baseline_separate_original_bytes","archive_separate_original_bytes","archive_selector_bytes",
          "baseline_arg_bytes","archive_arg_bytes","net_arg_bytes_saved","baseline_final_persisted_bytes",
          "archive_final_persisted_bytes")
    return dict(protocol="goal5_controlled_archive_restart_benchmark_v1",cases=rows,
                **{k:total(k) for k in keys},exact_reader_vectors=total("exact_reader_vector"),
                actual_superiority_proven=False,execution_authorized=False,actual_cash=None,
                actual_human_minutes=None,comparison="Canonical JSON argument pair bytes include whole archive and selector in both preparation and dispatch; other identical fields omitted. Controlled fixture parity only, not live wall time or CPU.")


if __name__=="__main__":print(json.dumps(evaluate(),sort_keys=True,indent=2))
