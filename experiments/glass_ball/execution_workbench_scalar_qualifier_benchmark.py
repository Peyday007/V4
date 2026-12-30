"""Synthetic held-out scalar boundary/priority replay versus exact parent.

Usage: python execution_workbench_scalar_qualifier_benchmark.py /path/to/parent_numeric.py
The baseline path must be the original pinned V4 Git blob; no network or
provider transport. Fixtures exercise the public round-preparation callable.
"""
import hashlib
import importlib.util
import json
from pathlib import Path
from random import Random
from statistics import median
from time import perf_counter,process_time
from unittest.mock import patch
import sys

import execution_workbench_numeric as numeric
from execution_workbench_priority_round import prepare_literal_priority
from execution_workbench_sources import collect
from test_execution_workbench import request,run
from test_execution_workbench_sources import Reader,A,B
from test_execution_workbench_bound_constraints import BASIS,BASIS_TIME,BASIS_DAYS,terms

PARENT_BLOB="68bece894ac74b715b0ce55369aa44d6e16ccb04"
FAMILIES=(
    ("Equipment rental","Contractors","Short-term rental",BASIS,BASIS_TIME),
    ("Subscription bookkeeping","Small firms","Monthly reconciliation",BASIS_TIME,BASIS_DAYS),
    ("Digital asset licenses","Studios","Nonexclusive stock assets",BASIS_DAYS,BASIS),
)
# Frozen literal grammar categories deliberately include valid exact quotes
# and review crops. No random rewriting or model claims about real terms.
FORMS=(
    ("negation",lambda t:"Not necessarily "+t,False),
    ("wrapped_negation",lambda t:"Quoted condition: never\r\n"+t,False),
    ("wrapped_estimate",lambda t:"Indicative price\n\n"+t,False),
    ("wrapped_bound",lambda t:"Ceiling: no more than\r\n"+t,False),
    ("conditional_header",lambda t:"Terms: unless approved,\r\n"+t,False),
    ("wrapped_suffix",lambda t:t+"\r\n or lower",False),
    ("wrapped_compound",lambda t:t+"\n and another 2 units",False),
    ("indented_condition",lambda t:"if authorized:\n  "+t,False),
    ("actual_label",lambda t:"Confirmed fixture value: "+t,True),
    ("ordinary_heading",lambda t:"Separate terms:\n"+t+"\nEnd of fixture",True),
    ("unrelated_estimate",lambda t:"Other region has estimated terms.\n"+t,True),
    ("standalone",lambda t:t,True),
)

def _parent(path):
    data=Path(path).read_bytes()
    digest=hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()
    if digest!=PARENT_BLOB:raise ValueError("exact parent numeric blob required")
    spec=importlib.util.spec_from_file_location("goal5_scalar_benchmark_exact_parent",path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module

def _case(family,body,term,other,basis,secondary,operator,threshold,crop):
    req=request(*family);req["focus"]["permissions"]=dict(question="Compare explicit fixture routes",
        alternatives=["Path A","Path B"],decision="Check exact supplied necessary terms")
    t=next(x for x in run(req)["next_tasks"] if x["lever"]=="permissions")
    ds=[dict(task_id=t["task_id"],alternative=a,urls=[u]) for a,u in zip(t["alternatives"],(A,B))]
    c=collect(req,ds,reader=Reader({A:body,B:other}))
    ns=[dict(review_id=x["review_id"],quote=(term if crop else body) if x["url"]==A else other,
        classification="SUPPORTS_CONTEXT",claim="Synthetic stated fixture term",decision_effect="Independent review")
        for x in c["review_items"]]
    waves=[dict(request=req,directives=ds,collection=c,notes=ns,expected_fingerprint=c["collection_fingerprint"],
                recheck_by="2027-01-01T00:00:00Z")]
    criteria=[dict(key=k,question=q,matched_basis="Same declared exact measurement basis",
        decision_consequence="Check declared necessary limit") for k,q in (("term","Exact term"),("other","Unresolved other prerequisite"))]
    mappings=[dict(criterion="term",alternative=x["alternative"],review_ids=[x["review_id"]],scope_match="MATCHED_CONTEXT") for x in c["review_items"]]
    measures=[dict(criterion=k,basis=b,baseline="Path A") for k,b in (("term",basis),("other",secondary))]
    policy=dict(objective=req["scope"]["objective"],constraints=[
        dict(criterion="term",basis=basis,operator=operator,threshold=str(threshold)),
        dict(criterion="other",basis=secondary,operator="AT_MOST",threshold="10")])
    return req,waves,t["task_id"],criteria,mappings,measures,policy

def _summary(out):
    prep=out["preparation"]
    cells={(r["criterion"]["key"],r["alternative"]):r for r in prep["priority"]["queue"]}
    link=prep["criterion_links"]["other"]["task_id"]
    assert set(cells)=={(k,a) for k in ("term","other") for a in ("Path A","Path B")}
    assert not out["execution_authorized"] and not prep["priority"]["best_proven"]
    return dict(term_route=cells["term","Path A"]["route"],other_route=cells["other","Path A"]["route"],
        other_query_deferred=dict(task_id=link,alternative="Path A") in prep["query_deferrals"],
        path_b_term_route=cells["term","Path B"]["route"],path_b_other_route=cells["other","Path B"]["route"])

def _boundary_cost(parent):
    term="12.50 USD per eligible unit per month"
    cases={
        "100k_unrelated_previous_heading":"Unrelated "+" "*100000+"Heading\n",
        "100k_internal_same_line":"Unrelated "+" "*100000+"Fee: ",
        "100k_prose_same_line":"ordinary retained text "*5000+"Fee: ",
    }
    results=[]
    for label,prefix in cases.items():
        body=prefix+term;times={False:[],True:[]}
        for i in range(5):
            for fixed in ((False,True) if i%2==0 else (True,False)):
                fn=numeric._boundary_reason if fixed else parent._boundary_reason
                t=perf_counter()
                for _ in range(20):assert fn(body,len(prefix),len(body),currency=True) is None
                times[fixed].append((perf_counter()-t)*1000/20)
        results.append(dict(case=label,body_chars=len(body),calls_per_repeat=20,repeats=5,
            baseline_wall_ms=round(median(times[False]),3),revised_wall_ms=round(median(times[True]),3),
            both_clean=True))
    return results

def run_benchmark(parent):
    rng=Random(73429);rows=[]
    for family in FAMILIES:
        for label,render,exact in FORMS:
            operator=rng.choice(("AT_MOST","AT_LEAST"));threshold=rng.randint(11,70)
            # Force actual potential conditional breach; an ambiguous term
            # may not be used to defer the independent unknown criterion.
            amount=threshold+(rng.randint(1,6) if operator=="AT_MOST" else -rng.randint(1,6))
            b=family[3];term=str(amount)+" "+terms(b);body=render(term)
            other=str(threshold)+" "+terms(b);crop=rng.choice((True,False))
            args=_case(family[:3],body,term,other,b,family[4],operator,threshold,crop)
            outputs={};wall={False:[],True:[]};cpu={False:[],True:[]}
            for i in range(5):
                for fixed in ((False,True) if i%2==0 else (True,False)):
                    with patch.object(numeric,"_boundary_reason",numeric._boundary_reason if fixed else parent._boundary_reason):
                        t,c=perf_counter(),process_time()
                        result=prepare_literal_priority(*args)
                        wall[fixed].append((perf_counter()-t)*1000);cpu[fixed].append((process_time()-c)*1000)
                    assert fixed not in outputs or outputs[fixed]==result
                    outputs[fixed]=result
            summaries={k:_summary(v) for k,v in outputs.items()}
            expected=dict(term_route="VERIFY_CONDITIONAL_BLOCKER" if exact else "RESOLVE_DECISIVE_EVIDENCE",
                other_route="DEFER_PENDING_BLOCKER_REVIEW" if exact else "RETRIEVE_DECISIVE_CONTEXT",
                other_query_deferred=exact,path_b_term_route="REVIEW_CONDITIONAL_SATISFACTION",
                path_b_other_route="RETRIEVE_DECISIVE_CONTEXT")
            assert summaries[True]==expected,(label,family,summaries[True],expected)
            rows.append(dict(synthetic_scope=family[0],basis=b,form=label,quote_cropped=crop,operator=operator,
                value=amount,threshold=threshold,exact_expected=exact,expected=expected,baseline=summaries[False],
                revised=summaries[True],baseline_exact=expected==summaries[False],revised_exact=True,
                baseline_wall_ms=round(median(wall[False]),3),revised_wall_ms=round(median(wall[True]),3),
                baseline_cpu_ms=round(median(cpu[False]),3),revised_cpu_ms=round(median(cpu[True]),3)))
    return dict(protocol="goal5_scalar_qualifier_repair_offline_benchmark_v1",parent_blob=PARENT_BLOB,
        seed=73429,repeats=5,fixtures=len(rows),baseline_exact=sum(r["baseline_exact"] for r in rows),revised_exact=len(rows),
        baseline_false_deferrals=sum(not r["exact_expected"] and r["baseline"]["other_query_deferred"] for r in rows),
        revised_false_deferrals=0,baseline_clean_correct=sum(r["baseline_exact"] and r["exact_expected"] for r in rows),
        revised_clean_correct=sum(r["exact_expected"] for r in rows),
        **{k:round(median(r[k] for r in rows),3) for k in ("baseline_wall_ms","revised_wall_ms","baseline_cpu_ms","revised_cpu_ms")},
        long_body_controls=_boundary_cost(parent),actual_provider_calls=0,cases=rows,
        limitation="Synthetic source bodies and caller mappings, exact parent lexical guard versus revised public prepared worklist. Restored decisive research is not a demonstrated result or lower external research time. No source authenticity, actual cost, actual suitability or commercial gain established.")
if __name__=="__main__":
    print(json.dumps(run_benchmark(_parent(sys.argv[1])),sort_keys=True,indent=2))
