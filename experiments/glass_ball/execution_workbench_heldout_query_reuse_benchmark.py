"""Controlled matched query-routing benchmark; no actual external research.

Independent predeclared per-mechanism action matrix; compare an indexed
retained-first checklist and previous all-uncovered-association search plan.
The latter is measured to identify avoided calls, not a gold standard.
"""
import json
from execution_intelligence import _fingerprint
from execution_workbench import build
from execution_workbench_sources import collect
from execution_workbench_round import preview,start,_covered_associations
from execution_workbench_queries import plan,search
from execution_workbench_cache import _retained_body_index
from execution_workbench_retention import _validate_history,_project_history
from execution_workbench_heldout_context_benchmark import ORACLE,req,url,ts,OPTS

SCENARIOS=(
    dict(mode="ACTIVE_COMPETING_ORIGINAL",query_target=False,retained_target=True),
    dict(mode="EXPIRED_NEWER_ORIGINAL",query_target=True,retained_target=False),
    dict(mode="EXPLICIT_ANCHORED_QUERY",query_target=True,retained_target=True),
    dict(mode="POST_FAILURE_ORIGINAL",query_target=False,retained_target=True),
)

class Source:
    def __init__(self,body):self.body=body
    def read(self,item,parse):
        if self.body is None:raise ValueError("controlled missing")
        return self.body

class Search:
    def __init__(self):self.calls=[]
    def search(self,item):self.calls.append(item["phrase"]);return []

def wave(q,d,body,stamp,cutoff):
    c=collect(q,[d],reader=Source(body));c["captured_at"]=ts(stamp)
    c["collection_fingerprint"]=_fingerprint({k:v for k,v in c.items() if k!="collection_fingerprint"})
    notes=[dict(review_id=x["review_id"],quote=body,classification="SUPPORTS_CONTEXT",
                claim="Controlled exact note",decision_effect="Review independently") for x in c["review_items"]]
    return dict(request=q,directives=[d],collection=c,notes=notes,expected_fingerprint=c["collection_fingerprint"],recheck_by=ts(cutoff))

def evaluate():
    rows=[]
    for case,scenario in zip(json.loads(ORACLE.read_text())["cases"],SCENARIOS,strict=True):
        mode=scenario["mode"];q=req(case,case["w1"]);q["as_of"]=ts("09:00");q["focus"]["permissions"]["alternatives"]=["Route A","Route B"]
        ids={x["lever"]:x["task_id"] for x in build(q)["tasks"]}
        u=url(case,"query-reuse");target=dict(task_id=ids["permissions"],alternative="Route A")
        d=dict(target,urls=[u]);other=dict(task_id=ids["buyer"],alternative=None,urls=[u])
        w1=wave(q,d,None if mode=="POST_FAILURE_ORIGINAL" else "Synthetic original", "09:00","12:00")
        second=dict(q,as_of=ts("10:00"))
        w2=wave(second,other,"Synthetic competing original","10:00","11:00" if mode=="EXPIRED_NEWER_ORIGINAL" else "12:00")
        current=dict(q,as_of=ts("11:00"));history=[w1,w2]
        anchors=[dict(target,scope_anchor=q["scope"]["business"],alternative_anchor="Route A",intent="fixture access conditions")] if mode=="EXPLICIT_ANCHORED_QUERY" else []
        opts=dict(OPTS,max_queries=36,anchors=anchors)
        p=preview(current,history,[],**opts);r=Search();ran=start(current,history,[],**opts,search_reader=r)
        actual=p["query_plan"]
        # Reconstruct the exact former query plan from its existing covered
        # association check, not a weaker exhaustive web crawler.
        v=_validate_history(history);m=_project_history(current,v)
        baseline=plan(m["next_request"],max_queries=36,anchors=anchors,
                      skip_associations=_covered_associations(m,m["workbench"],changed_urls=_retained_body_index(v,m)[1]))
        b=Search();search(m["next_request"],baseline,reader=b)
        assoc=lambda packet:{(x["task_id"],x["alternative"]) for query in packet["queries"] for x in query["associations"]}
        key=(target["task_id"],target["alternative"]);other_same=assoc(actual)-{key}==assoc(baseline)-{key}
        retained=p.get("retained_review_plan",{}).get("batches",[])
        observed=dict(query_target=key in assoc(actual),retained_target=any(
            (d["task_id"],d["alternative"])==key for batch in retained for d in batch["directives"]))
        expected={k:scenario[k] for k in ("query_target","retained_target")}
        assert r.calls==[query["phrase"] for query in actual["queries"]]
        assert ran["prior_waves"]==history and not ran["execution_authorized"]
        assert other_same and observed==expected
        rows.append(dict(case=case["id"],mode=mode,predeclared_indexed_checklist=expected,workbench=observed,
                         prior_search_calls=len(b.calls),workbench_search_calls=len(r.calls),
                         other_query_associations_unchanged=other_same,original_waves_preserved=True,matched=True))
    return dict(protocol="goal5_heldout_query_reuse_fixture_v1",cases=rows,matched_cases=len(rows),
        prior_search_calls=sum(r["prior_search_calls"] for r in rows),
        workbench_search_calls=sum(r["workbench_search_calls"] for r in rows),
        actual_superiority_proven=False,actual_research_time_measured=False,execution_authorized=False)

if __name__=="__main__":print(json.dumps(evaluate(),sort_keys=True,indent=2))
