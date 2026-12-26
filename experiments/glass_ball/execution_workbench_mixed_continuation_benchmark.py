"""Compare decision-aware continuation to a competent manual retained-first route.

The predeclared synthetic labels and manual action schedules are independent of
the new priority allocator. Optional exact-parent replay measures *initial
requested reads*, not completed economic outcomes or real-world superiority.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
from unittest.mock import patch

from execution_workbench import build
from execution_workbench_cache import plan_retained_reviews
from execution_workbench_continuation import (
    prepare_multi_continuation_round, start_multi_continuation_round,
    start_multi_continuation_retained_review_round,
)
from execution_workbench_round import start, complete, start_retained_review_round
from execution_workbench_heldout_context_benchmark import ORACLE, req, url, ts, OPTS
from execution_workbench_heldout_search_review_benchmark import Reader
from execution_workbench_bound_continuation_benchmark import FixtureClock, _notes

PARENT_BLOB="10eaab357e4e7f000b5b7c730892970189a24c79"
MODES=("same_association_support","same_association_partial","independent_alternative",
       "blocking_retained_then_lower_and_dependent")
BUDGET=dict(max_urls_per_association=1,max_unique_urls=2,max_fresh_reads=2)
DIRECT=dict(OPTS,**BUDGET)
CUTOFF=ts("12:00")

def _parent(path):
    if path is None:return None
    data=Path(path).read_bytes()
    sha=hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()
    if sha!=PARENT_BLOB:raise ValueError("exact prior continuation source required")
    spec=importlib.util.spec_from_file_location("_goal5_exact_prior_continuation",path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module

def _notes_with(r,classification):
    return [dict(n,classification=classification) for n in _notes(r)]

def _case(case,mode,parent,*,bound_retained=False):
    q=req(case,case["w1"]);q["as_of"]=ts("09:00")
    a,b,c,d=(url(case,k) for k in ("mixed-a","mixed-b","mixed-c","mixed-d"))
    if mode==MODES[3]:
        q["supplemental"]=[
            dict(key="gate",lever="permissions",priority="BLOCKING",depends_on=[],question="Fixture gate?",
                 alternatives=[],decision="Resolve gate",evidence_needed="Primary fixture context"),
            dict(key="later",lever="buyer",priority="LATER",depends_on=[],question="Fixture later?",
                 alternatives=[],decision="Resolve later",evidence_needed="Primary fixture context"),
            dict(key="dependent",lever="buyer",priority="MATERIAL",depends_on=["gate"],question="Fixture dependent?",
                 alternatives=[],decision="Resolve after gate",evidence_needed="Primary fixture context")]
    tasks={t.get("key",t["lever"]):t["task_id"] for t in build(q)["tasks"]}
    def directed(k,alt,*urls):return dict(task_id=tasks[k],alternative=alt,urls=list(urls))
    first_d=directed("buyer",None,a,b)
    if mode==MODES[2]:
        first_d=directed("permissions","A",a,b)
    elif mode==MODES[3]:
        first_d=directed("gate",None,a)
    first_reader=Reader({a:"Fixture retained source"})
    first=start(q,[],[first_d],**DIRECT,source_reader=first_reader)
    done=complete(first,[],recheck_by=CUTOFF)
    current,waves=done["next_request"],done["waves"]
    origins=[first]
    # Independent already-returned leads, no searches / no initial retrieval.
    if mode==MODES[2]:
        second_d=[directed("permissions","B",c)]
    elif mode==MODES[3]:
        second_d=[directed("later",None,c),directed("dependent",None,d)]
    else:second_d=[]
    if second_d:
        origins.append(start(current,waves,second_d,**dict(DIRECT,max_fresh_reads=0)))
    # Competent manual schedule: decide ordering from the known fixture
    # association and explicit priority, not from new continuation output.
    if mode==MODES[0]:
        schedule=[("retained",None,"SUPPORTS_CONTEXT")]
    elif mode==MODES[1]:
        schedule=[("retained",None,"PARTIAL"),("direct",[directed("buyer",None,b)],"SUPPORTS_CONTEXT")]
    elif mode==MODES[2]:
        schedule=[("direct",second_d,"SUPPORTS_CONTEXT"),("retained",None,"SUPPORTS_CONTEXT")]
    else:
        # Once the blocking gate is reviewed, the material dependent
        # question takes precedence over the independent LATER question.
        schedule=[("retained",None,"SUPPORTS_CONTEXT"),("direct",[second_d[1],second_d[0]],"SUPPORTS_CONTEXT")]
    bodies={b:"Fixture novel source",c:"Fixture independent source",d:"Fixture dependent source"}
    baseline_reader=Reader(bodies);actual_reader=Reader(bodies)
    mq,mw=current,waves;aq,aw=current,waves
    parent_initial=None
    if parent is not None:
        old=parent.prepare_multi_continuation_round(current,waves,origins,**BUDGET)
        parent_initial=list(old["round_preview"]["fresh_source_urls"])
    initial=prepare_multi_continuation_round(current,waves,origins,**BUDGET)
    initial_urls=initial["round_preview"]["fresh_source_urls"]
    exact_steps=0;reviews_old=reviews_new=0;catalog_match=True
    forwarded_worksheet_bytes=retained_dispatches=exact_bound_origins=0
    original_links={(x["task_id"],x["alternative"],u) for x in [first_d,*second_d] for u in x["urls"]}
    for kind,directives,classification in schedule:
        p=prepare_multi_continuation_round(aq,aw,origins,**BUDGET)
        catalog_match &= original_links=={(r["task_id"],r["alternative"],r["url"]) for r in p["continuation"]["leads"]}
        if kind=="retained":
            # Existing exact worksheet, manually selected according to
            # the known fixture route; no automatic semantic judgement.
            sheet=plan_retained_reviews(mq,mw)
            assert len(sheet["batches"])==1
            manual=start_retained_review_round(mq,mw,sheet,sheet["batches"][0]["batch_fingerprint"])
            actual_sheet=p["continuation"]["retained_review_plan"]
            assert p["next_action"]=="START_EXACT_RETAINED_REVIEW_ROUND"
            if bound_retained:
                forwarded_worksheet_bytes+=len(json.dumps(sheet,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode("utf-8"))
                retained_dispatches+=1
                actual=start_multi_continuation_retained_review_round(aq,aw,origins,**BUDGET,
                    expected_fingerprint=p["manifest_fingerprint"],
                    batch_fingerprint=actual_sheet["batches"][0]["batch_fingerprint"])
                exact_bound_origins+=int(actual["continuation_manifest_fingerprint"]==p["manifest_fingerprint"]
                    and actual["continuation_origin_round_fingerprints"]==[o["round_fingerprint"] for o in origins])
            else:
                actual=start_retained_review_round(aq,aw,actual_sheet,actual_sheet["batches"][0]["batch_fingerprint"])
            cutoff=None
        else:
            manual=start(mq,mw,directives,**DIRECT,source_reader=baseline_reader)
            assert p["continuation"]["directives"]==directives,(p["continuation"]["directives"],directives)
            actual=start_multi_continuation_round(aq,aw,origins,**BUDGET,
                expected_fingerprint=p["manifest_fingerprint"],source_reader=actual_reader)
            cutoff=CUTOFF
        mnotes,anotes=_notes_with(manual,classification),_notes_with(actual,classification)
        reviews_old+=len(mnotes);reviews_new+=len(anotes)
        m=complete(manual,mnotes,recheck_by=cutoff);n=complete(actual,anotes,recheck_by=cutoff)
        exact_steps+=int(manual["collection"]==actual["collection"] and m["waves"]==n["waves"]
            and m["next_request"]==n["next_request"] and m["workbench"]==n["workbench"] and m["unresolved"]==n["unresolved"])
        assert m["waves"][:len(waves)]==waves==n["waves"][:len(waves)]
        assert all(not r["execution_authorized"] for r in (manual,actual,m,n,p))
        assert manual["search_result"] is None and actual["search_result"] is None
        mq,mw=m["next_request"],m["waves"];aq,aw=n["next_request"],n["waves"]
    final=prepare_multi_continuation_round(aq,aw,origins,**BUDGET)
    catalog_match &= original_links=={(r["task_id"],r["alternative"],r["url"]) for r in final["continuation"]["leads"]}
    assert not final["continuation"]["directives"] and not final["continuation"].get("retained_review_plan",{}).get("batches")
    row=dict(case=case["id"],mode=mode,manual_steps=len(schedule),exact_steps=exact_steps,
        exact_origin_catalog_match=catalog_match,exact_reader_vector_match=baseline_reader.calls==actual_reader.calls,
        manual_fresh_reads=len(baseline_reader.calls),automatic_fresh_reads=len(actual_reader.calls),
        manual_semantic_reviews=reviews_old,automatic_semantic_reviews=reviews_new,
        initial_automatic_fresh_requests=len(initial_urls),final_lead_rows=len(final["continuation"]["leads"]),
        new_searches=0,actual_cash=None)
    if bound_retained:
        row.update(manual_forwarded_worksheet_payload_bytes=forwarded_worksheet_bytes,
                   automatic_forwarded_worksheet_payload_bytes=0,
                   manual_forwarded_worksheets=retained_dispatches,automatic_forwarded_worksheets=0,
                   added_manifest_selectors=retained_dispatches,exact_bound_origin_matches=exact_bound_origins)
    if parent_initial is not None:
        row.update(parent_initial_fresh_requests=len(parent_initial),
                   deferred_initial_parent_requests=len(set(parent_initial)-set(initial_urls)),
                   parent_initial_requests_not_needed_in_fixture_route=len(set(parent_initial)-set(actual_reader.calls)))
    return row

def evaluate(parent_path=None):
    prior=_parent(parent_path)
    with patch("execution_workbench_sources.datetime",FixtureClock):
        rows=[_case(c,m,prior) for c,m in zip(json.loads(ORACLE.read_text())["cases"],MODES,strict=True)]
    total=lambda k:sum(r[k] for r in rows)
    r=dict(protocol="goal5_controlled_mixed_continuation_v1",cases=rows,
           exact_steps=total("exact_steps"),manual_steps=total("manual_steps"),
           exact_origin_catalog_matches=total("exact_origin_catalog_match"),
           exact_reader_vector_matches=total("exact_reader_vector_match"),
           manual_fresh_reads=total("manual_fresh_reads"),automatic_fresh_reads=total("automatic_fresh_reads"),
           manual_semantic_reviews=total("manual_semantic_reviews"),automatic_semantic_reviews=total("automatic_semantic_reviews"),
           initial_automatic_fresh_requests=total("initial_automatic_fresh_requests"),new_searches=0,
           execution_authorized=False,actual_superiority_proven=False,actual_cash=None,actual_human_minutes=None)
    if prior is not None:
        r.update(exact_parent_source_blob=PARENT_BLOB,parent_initial_fresh_requests=total("parent_initial_fresh_requests"),
                 deferred_initial_parent_requests=total("deferred_initial_parent_requests"),
                 parent_initial_requests_not_needed_in_fixture_route=total("parent_initial_requests_not_needed_in_fixture_route"))
    return r

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--parent-source")
    print(json.dumps(evaluate(p.parse_args().parent_source),indent=2,sort_keys=True))
