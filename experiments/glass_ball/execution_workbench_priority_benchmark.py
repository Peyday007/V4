"""Controlled multi-mechanism decision-round comparison, not market research.

Both arms receive identical exact terms, scope, thresholds and synthetic
search/page snapshots. Competent baseline independently checks fresh numeric
thresholds, keeps legal unknowns, deduplicates exact queries and caches pages.
Measured decision-only associations plus extra general-workbench queries; no
claim of actual human time, semantic quality, or real-world superiority.
"""
import json
from decimal import Decimal
from statistics import median
from time import perf_counter
from unittest.mock import patch

from execution_workbench import build
from execution_workbench_sources import collect
from execution_workbench_priority_round import start_priority
from execution_workbench_priority_value import prioritize
from execution_workbench_round import complete
from execution_workbench_retention import merge_context

BASE={"unit":"currency","currency":"USD","denominator":"per eligible unit","period":"per month"}
TIME={"unit":"minutes","currency":None,"denominator":"per eligible unit","period":"per month"}
QUESTIONS={"money":"Check cash term","time":"Check handling time","legal":"Check operator documentation"}
ALTS=("Route A","Route B")
RETRIEVE="RETRIEVE_DECISIVE_CONTEXT";LEGAL="RETRIEVE_UNSPECIFIED_CONTEXT"
VERIFY="VERIFY_CONDITIONAL_BLOCKER";PASS="REVIEW_CONDITIONAL_SATISFACTION"
DEFER="DEFER_PENDING_BLOCKER_REVIEW";CONFLICT="RESOLVE_DECISIVE_EVIDENCE"
CASE_SPECS=(
    # Predeclared initial expected route by criterion/alternative.
    ("Calibration service","Lab operators","Device validation","AT_MOST",("12","8"),False,False,
     (VERIFY,PASS,DEFER,RETRIEVE,LEGAL,LEGAL)),
    ("Digital licensing","Media teams","Usage rights","AT_LEAST",("8","12"),False,False,
     (VERIFY,PASS,DEFER,RETRIEVE,LEGAL,LEGAL)),
    ("Data processing","Operations teams","Recurring import","AT_MOST",("12","8"),True,False,
     (RETRIEVE,RETRIEVE,RETRIEVE,RETRIEVE,LEGAL,LEGAL)),
    ("Storage coordination","Logistics teams","Space booking","AT_MOST",("12","8"),False,True,
     (CONFLICT,PASS,RETRIEVE,RETRIEVE,LEGAL,LEGAL)),
)
C_KEYS=[(k,a) for k in QUESTIONS for a in ALTS]


class Search:
    def __init__(self,snapshots):self.snapshots=snapshots;self.calls=[]
    def search(self,item):
        phrase=item["phrase"];self.calls.append(phrase)
        return [{"kind":"web","url":self.snapshots[phrase]}] if phrase in self.snapshots else []

class Reader:
    def __init__(self,bodies):self.bodies=bodies;self.calls=[]
    def read(self,item,parse):
        url=item["url"];self.calls.append(url);return self.bodies[url]


def _fixture(spec):
    mechanism,buyer,offer,operator,values,stale,ambiguous,expected=spec
    req={"origin":"FIXTURE","scope":{"plan_id":"controlled:"+mechanism,"business":mechanism,
        "buyer":buyer,"offer":offer,"geography":"Synthetic only","channel":"Not tested",
        "fulfillment":"Not tested","payment":"Not tested","objective":"Apply supplied necessary limits"},
        "as_of":"2026-12-25T13:00:00Z","focus":{"permissions":{"question":"Compare exact operator terms",
        "alternatives":list(ALTS),"decision":"Review exact applicable route"}},"findings":[]}
    task=next(t for t in build(req)["next_tasks"] if t["lever"]=="permissions")
    roots={a:f"https://fixture.example/initial/{i}" for i,a in enumerate(ALTS)}
    quoted={a:[v] for a,v in zip(ALTS,values)}
    if ambiguous:quoted[ALTS[0]].append("8")
    original={roots[a]:" or ".join(v+" USD per eligible unit per month" for v in quoted[a]) for a in ALTS}
    ds=[dict(task_id=task["task_id"],alternative=a,urls=[roots[a]]) for a in ALTS]
    c=collect(req,ds,reader=Reader(original))
    notes=[dict(review_id=x["review_id"],quote=original[x["url"]],classification="SUPPORTS_CONTEXT",
                claim="Controlled fixture quotation",decision_effect="Independently verify") for x in c["review_items"]]
    wave=dict(request=req,directives=ds,collection=c,notes=notes,expected_fingerprint=c["collection_fingerprint"],
              recheck_by="2027-01-01T00:00:00Z")
    criteria=[dict(key=k,question=v,matched_basis="Exact supplied unit and period",
                   decision_consequence="Review applicable terms, no authority") for k,v in QUESTIONS.items()]
    mappings=[dict(criterion="money",alternative=x["alternative"],review_ids=[x["review_id"]],
                   scope_match="MATCHED_CONTEXT") for x in c["review_items"]]
    obs=[dict(criterion="money",alternative=x["alternative"],review_id=x["review_id"],value=values[ALTS.index(x["alternative"])],
              basis=BASE) for x in c["review_items"]]
    measures=[dict(criterion=k,basis=b,baseline=ALTS[0]) for k,b in (("money",BASE),("time",TIME))]
    policy=dict(objective=req["scope"]["objective"],constraints=[
        dict(criterion="money",basis=BASE,operator=operator,threshold="10"),
        dict(criterion="time",basis=TIME,operator="AT_MOST",threshold="5")])
    if stale:req=dict(req,as_of="2027-02-01T00:00:00Z")
    search_urls={f"{mechanism} {a} {question}":f"https://fixture.example/new/{i}"
                 for i,a in enumerate(ALTS) for question in QUESTIONS.values()}
    phrases={f"{mechanism} {a} {QUESTIONS[k]}":(k,a) for k,a in C_KEYS}
    bodies={f"https://fixture.example/new/{i}":values[i]+" USD per eligible unit per month. "
            "3 minutes per eligible unit per month. Fixture documentation excerpt; no real permission."
            for i in range(2)}
    args=(req,[wave],task["task_id"],criteria,mappings,measures,obs,policy)
    return args,quoted,search_urls,phrases,bodies,dict(zip(C_KEYS,expected))


def _baseline(args,quoted,search_urls,phrases,bodies):
    req,waves,_,_,_,_,_,policy=args
    # The baseline has the same prior matched quote, exact basis and cutoff;
    # it checks all alternative money terms before deciding further research.
    fresh=req["as_of"]<waves[0]["recheck_by"]
    operator=policy["constraints"][0]["operator"]
    threshold=Decimal(policy["constraints"][0]["threshold"])
    result={}
    for a in ALTS:
        values={Decimal(v) for v in quoted[a]}
        if not fresh:route=RETRIEVE
        elif len(values)!=1:route=CONFLICT
        elif (next(iter(values))>threshold if operator=="AT_MOST" else next(iter(values))<threshold):route=VERIFY
        else:route=PASS
        result["money",a]=route
        result["time",a]=DEFER if route==VERIFY else RETRIEVE
        result["legal",a]=LEGAL
    search=Search(search_urls);reader=Reader(bodies);cache={};links=set()
    for phrase,key in phrases.items():
        if result[key] not in (RETRIEVE,LEGAL):continue
        for hit in search.search({"phrase":phrase}):
            url=hit["url"]
            if url not in cache:cache[url]=reader.read({"url":url},None)
            links.add(key)
    return result,links,len(search.calls),len(reader.calls),0


def _tool(args,quoted,search_urls,phrases,bodies):
    search=Search(search_urls);reader=Reader(bodies)
    # Count exact receipt revalidations, not just external reads.
    import execution_workbench_retention as retention
    with patch.object(retention,"review",wraps=retention.review) as reviews:
        p=start_priority(*args,directives=[],options=dict(max_queries=36,max_urls_per_association=1,max_unique_urls=36,anchors=[]),
                         search_reader=search,source_reader=reader)
        r=p["round"]
        routes={(x["criterion"]["key"],x["alternative"]):x["route"] for x in p["priority"]["queue"]}
        reverse={x["task_id"]:k for k,x in p["criterion_links"].items()}
        links={(reverse[x["task_id"]],x["alternative"]) for x in r["collection"]["review_items"] if x["task_id"] in reverse}
        notes=[dict(review_id=x["review_id"],quote=bodies[x["url"]],classification="SUPPORTS_CONTEXT",
                    claim="Predeclared fixture label",decision_effect="Independently verify") for x in r["collection"]["review_items"]]
        done=complete(r,notes,recheck_by="2027-03-01T00:00:00Z")
        assert len(done["waves"])==2 and not done["execution_authorized"]
        assert len(p["priority"]["all_execution_tasks"])==19
        assert len(p["workbench"]["tasks"])>=19
        assert not p["execution_authorized"]
        count=reviews.call_count
    return routes,links,sum(s in phrases for s in search.calls),len(reader.calls),sum(s not in phrases for s in search.calls),count


def evaluate(repeats=5):
    if type(repeats) is not int or not 1<=repeats<=50:raise ValueError("bounded repetitions required")
    rows=[]
    for spec in CASE_SPECS:
        args,quoted,search_urls,phrases,bodies,expected=_fixture(spec)
        desired={k for k,v in expected.items() if v in (RETRIEVE,LEGAL)}
        samples=[]
        for arm in (_baseline,_tool):
            times=[]
            for _ in range(repeats):
                t=perf_counter();r=arm(args,quoted,search_urls,phrases,bodies);times.append(perf_counter()-t)
            routes,links,queries,reads,other=r[:5]
            samples.append(dict(route_errors=sum(routes.get(k)!=v for k,v in expected.items()),
                retained_cells=len(routes),expected_cells=len(expected),retrieval_errors=len(links^desired),
                wanted_associations=len(desired),obtained_associations=len(links),decision_searches=queries,reader_calls=reads,
                other_general_searches=other,wrong_deferrals=sum(v==DEFER and expected[k]!=DEFER for k,v in routes.items()),
                receipt_revalidations=r[5] if len(r)>5 else None,cpu_median_ms=round(median(times)*1000,4)))
        rows.append(dict(fixture=spec[0],baseline=samples[0],workbench=samples[1]))
    aggregate={arm:{k:sum(x[arm][k] for x in rows) for k in samples[0] if k not in ("receipt_revalidations","cpu_median_ms")}
               for arm in ("baseline","workbench")}
    return dict(protocol="goal5_controlled_priority_round_benchmark_v1",origin="FIXTURE",cases=rows,
                aggregate=aggregate,repeats=repeats,real_world_improvement_proven=False,execution_authorized=False,
                limitation="Constructed distinct scenarios with predeclared exact answer keys, not independent semantic or real-world held-out proof. Baseline covers targeted decision slice; other general searches shown separately. CPU timing includes tool receipt validation and baseline in-memory logic, not actual human research time.")

if __name__=="__main__":print(json.dumps(evaluate(),indent=2))
