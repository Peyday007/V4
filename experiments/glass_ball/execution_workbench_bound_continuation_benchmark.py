"""Matched prior-lead research workflow over four distinct synthetic scopes.

Competent baseline uses the existing exact continuation, preview and start
callables with the same history, options, snapshots and explicit review labels.
No actual research or new source search. Count caller forwarding, not elapsed
time or claimed saved human minutes.
"""
import json
from datetime import datetime,timezone
from unittest.mock import patch
from execution_workbench import build
from execution_workbench_continuation import plan_continuation,prepare_continuation_round,start_continuation_round
from execution_workbench_round import start,preview,complete,start_retained_review_round
from execution_workbench_heldout_context_benchmark import ORACLE,req,url,ts,OPTS
from execution_workbench_heldout_search_review_benchmark import Reader

class FixtureClock(datetime):
    @classmethod
    def now(cls,tz=None):
        return cls(2027,1,4,9,0,tzinfo=timezone.utc)

MODES=("budget_deferred_novel","explicit_failed_retry","shared_original_deferred_alternative","retained_only")

def _notes(r):
    return [dict(review_id=i["review_id"],quote=next(p["text"] for p in r["collection"]["pages"] if p["url"]==i["url"]),
        classification="SUPPORTS_CONTEXT",claim="Controlled exact fixture label",decision_effect="Independent review required")
        for i in r["collection"]["review_items"]]

def _case(case,mode):
    q=req(case,case["w1"]);q["as_of"]=ts("09:00")
    t=next(t["task_id"] for t in build(q)["tasks"] if t["lever"]=="permissions")
    a,b=url(case,"bound-a"),url(case,"bound-b")
    da=dict(task_id=t,alternative="A",urls=[a])
    db=dict(task_id=t,alternative="B",urls=[a if mode==MODES[2] else b])
    opts=dict(max_urls_per_association=1,max_unique_urls=1,max_fresh_reads=1)
    if mode==MODES[0]:
        original=[da,db];start_opts=dict(OPTS,max_unique_urls=1,max_fresh_reads=1)
        pages={a:"Fixture original A"};expected_reads=[b]
    elif mode==MODES[1]:
        original=[da];start_opts=OPTS;pages={a:None};opts["retry_failed"]=True;expected_reads=[a]
    elif mode==MODES[2]:
        original=[da,db];defer=dict(task_id=t,alternative="B")
        start_opts=dict(OPTS,defer_associations=[defer]);pages={a:"Fixture original shared"}
        opts["resume_associations"]=[defer];expected_reads=[]
    else:
        original=[da];start_opts=OPTS;pages={a:"Fixture captured pending"};expected_reads=[]
    # Deterministic capture timestamps are fixture-only, never claimed live.
    first=start(q,[],original,**start_opts,source_reader=Reader(pages))
    initial_notes=[] if mode==MODES[3] else _notes(first)
    done=complete(first,initial_notes,recheck_by=ts("12:00"))
    q,w=done["next_request"],done["waves"]
    manual=plan_continuation(q,w,first,**opts)
    bound=prepare_continuation_round(q,w,first,**opts)
    assert manual==bound["continuation"]
    baseline_reader=Reader({a:"Fixture recovered A",b:"Fixture novel B"})
    direct_reader=Reader({a:"Fixture recovered A",b:"Fixture novel B"})
    retained=mode==MODES[3]
    if retained:
        worksheet=manual["retained_review_plan"];batch=worksheet["batches"][0]["batch_fingerprint"]
        m=start_retained_review_round(q,w,worksheet,batch)
        bplan=bound["continuation"]["retained_review_plan"]
        n=start_retained_review_round(q,w,bplan,bplan["batches"][0]["batch_fingerprint"])
        assert bound["next_action"]=="START_EXACT_RETAINED_REVIEW_ROUND"
        cutoff=None
    else:
        expected_preview=preview(q,w,manual["directives"],**manual["next_round_options"])
        assert expected_preview==bound["round_preview"]
        m=start(q,w,manual["directives"],**manual["next_round_options"],source_reader=baseline_reader)
        n=start_continuation_round(q,w,first,**opts,expected_fingerprint=bound["manifest_fingerprint"],
                                   source_reader=direct_reader)
        assert n["continuation_manifest_fingerprint"]==bound["manifest_fingerprint"]
        cutoff=ts("12:00")
    assert m["collection"]==n["collection"]
    assert m["unresolved"]==n["unresolved"] and m["prior_waves"]==n["prior_waves"]
    assert m["search_result"] is None and n["search_result"] is None
    mreview,nreview=_notes(m),_notes(n)
    mcomplete,ncomplete=complete(m,mreview,recheck_by=cutoff),complete(n,nreview,recheck_by=cutoff)
    exact=mcomplete["waves"]==ncomplete["waves"] and mcomplete["next_request"]==ncomplete["next_request"]
    exact &= mcomplete["workbench"]==ncomplete["workbench"] and mcomplete["unresolved"]==ncomplete["unresolved"]
    assert mcomplete["waves"][:len(w)]==w==ncomplete["waves"][:len(w)]
    assert not any(r["execution_authorized"] for r in (m,n,bound,mcomplete,ncomplete))
    return dict(case=case["id"],mode=mode,exact_decision_and_history_match=exact,
        exact_reader_calls_match=baseline_reader.calls==direct_reader.calls==expected_reads,
        baseline_fresh_reads=len(baseline_reader.calls),direct_fresh_reads=len(direct_reader.calls),
        semantic_reviews=len(nreview),baseline_semantic_reviews=len(mreview),new_search_calls=0,
        baseline_forwarded_directives=len(manual["directives"]) if not retained else 0,
        baseline_forwarded_round_options=len(manual["next_round_options"]) if not retained else 0,
        direct_forwarded_directives=0,direct_forwarded_round_options=0,
        direct_manifest_selectors=0 if retained else 1,retained_only_route=retained)

def evaluate():
    with patch("execution_workbench_sources.datetime",FixtureClock):
        rows=[_case(c,m) for c,m in zip(json.loads(ORACLE.read_text())["cases"],MODES,strict=True)]
    total=lambda k:sum(r[k] for r in rows)
    return dict(protocol="goal5_controlled_bound_continuation_benchmark_v1",cases=rows,
        exact_decision_history_matches=total("exact_decision_and_history_match"),
        exact_reader_call_matches=total("exact_reader_calls_match"),
        baseline_fresh_reads=total("baseline_fresh_reads"),direct_fresh_reads=total("direct_fresh_reads"),
        baseline_semantic_reviews=total("baseline_semantic_reviews"),direct_semantic_reviews=total("semantic_reviews"),
        baseline_forwarded_directives=total("baseline_forwarded_directives"),
        baseline_forwarded_round_options=total("baseline_forwarded_round_options"),
        direct_forwarded_directives=0,direct_forwarded_round_options=0,
        direct_manifest_selectors=total("direct_manifest_selectors"),new_search_calls=0,
        retained_only_routes=total("retained_only_route"),
        actual_superiority_proven=False,execution_authorized=False,actual_cash=None,actual_human_minutes=None,
        comparison="Generated argument forwarding only; original options and history are still supplied, and exact plan is recomputed.")
if __name__=="__main__":print(json.dumps(evaluate(),sort_keys=True,indent=2))
