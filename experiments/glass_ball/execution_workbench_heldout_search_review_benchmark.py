"""Controlled integrated search → exact retained review → replan benchmark.

Predeclared independent indexed checklist: one query, keep exact provider
allocation, read each novel or expired URL, review each distinct eligible
unreviewed version for its exact association, preserve contrary decisions.
No actual opportunity, external source, semantic correctness or cash result.
"""
import json
from execution_workbench import build
from execution_workbench_round import preview,start,complete,start_retained_review_round
from execution_workbench_queries import search
from execution_workbench_continuation import plan_continuation
from execution_workbench_retention import merge_context
from execution_workbench_heldout_context_benchmark import ORACLE,req,url,ts,OPTS
from execution_workbench_heldout_query_reuse_benchmark import wave

SCENARIOS=(
    dict(mode="active_original_plus_novel",old="original",versions=["changed"],expired=False,novel=True,contrary=False),
    dict(mode="expired_original_plus_novel",old="original",versions=["changed"],expired=True,novel=True,contrary=False),
    dict(mode="two_versions_with_contradiction",old="original",versions=["contrary","changed"],expired=False,novel=True,contrary=True),
    dict(mode="post_failure_multiple_originals",old=None,versions=["changed","other"],expired=False,novel=False,contrary=False),
)

class Search:
    def __init__(self,urls):self.urls=urls;self.calls=0
    def search(self,item):self.calls+=1;return [dict(kind="web",url=u) for u in self.urls]

class Reader:
    def __init__(self,pages):self.pages=pages;self.calls=[]
    def read(self,item,parse):
        u=item["url"];self.calls.append(u);return self.pages[u]

def checklist(s):
    fresh=["original"] if s["expired"] else []
    if s["novel"]:fresh.append("novel")
    retained=[] if s["expired"] else s["versions"]
    return dict(search_calls=1,provider_links=["original"]+(["novel"] if s["novel"] else []),
                fresh_reads=sorted(fresh),reviewed=sorted(retained+["fresh-"+u for u in fresh]),
                pending=0,decision="CONFLICT" if s["contrary"] else "CONTEXT_READY")

def replay(case,s):
    request=req(case,case["w1"]);request["as_of"]=ts("09:00")
    # The explicit buyer association isolates the fixture while all other
    # material levers remain unresolved or separately deferred.
    ids={t["lever"]:t["task_id"] for t in build(request)["tasks"]}
    a,b=url(case,"original"),url(case,"novel")
    target=dict(task_id=ids["buyer"],alternative=None)
    d=dict(target,urls=[a]);other=dict(task_id=ids["permissions"],alternative="A",urls=[a])
    history=[wave(request,d,s["old"],"09:00","12:00")]
    for i,v in enumerate(s["versions"]):
        q=dict(request,as_of=ts("09:0"+str(i+1)))
        history.append(wave(q,other,v,"09:0"+str(i+1),"09:10" if s["expired"] else "12:00"))
    q=dict(request,as_of=ts("10:00"))
    original=list(history);selected=[a]+([b] if s["novel"] else [])
    current=merge_context(q,history)["workbench"]
    deferrals=[dict(task_id=t["task_id"],alternative=alt) for t in current["next_tasks"]
               for alt in t["alternatives"] or [None] if (t["task_id"],alt)!=(target["task_id"],None)]
    opts=dict(OPTS,max_queries=1,anchors=[dict(target,scope_anchor=q["scope"]["business"],
              alternative_anchor=None,intent="actual procurement/transaction evidence")],defer_associations=deferrals)
    before=preview(q,history,[],**opts);provider=Search(selected)
    receipt=search(before["active_request"],before["query_plan"],reader=provider)
    reader=Reader({a:"fresh-original",b:"fresh-novel"})
    r=start(q,history,[],**opts,search_result=receipt,source_reader=reader)
    assert r["search_result"]==receipt
    allocation=r["lead_routing"]["directives"]
    assert allocation==[dict(target,urls=selected)]
    reviewed=[]
    def classify(round_):
        c=round_["collection"];notes=[]
        for i in c["review_items"]:
            assert (i["task_id"],i["alternative"])==(target["task_id"],None)
            body=next(p["text"] for p in c["pages"] if p["url"]==i["url"])
            reviewed.append(body)
            notes.append(dict(review_id=i["review_id"],quote=body,
                classification="CONTRADICTS" if body=="contrary" else "SUPPORTS_CONTEXT",
                claim="Independent controlled fixture label",decision_effect="Retain exact observation"))
        return notes
    if r["collection"] is not None:
        out=complete(r,classify(r),recheck_by=ts("12:00"))
        q,history=out["next_request"],out["waves"]
    for _ in range(8):
        con=plan_continuation(q,history,r,max_urls_per_association=4,max_unique_urls=8,retry_failed=True)
        batches=con.get("retained_review_plan",{}).get("batches",[])
        if not batches:break
        assert not con["directives"],con["directives"]
        plan=con["retained_review_plan"];batch=batches[0]
        exact=start_retained_review_round(q,history,plan,batch["batch_fingerprint"])
        assert exact["collection"]["metrics"]["reader_calls"]==0
        out=complete(exact,classify(exact),recheck_by=None)
        q,history=out["next_request"],out["waves"]
    else:raise AssertionError("bounded retained review did not converge")
    projected=merge_context(q,history)
    pending=sum(len(row["pending"]) for row in projected["unresolved"] if row["task_id"]==target["task_id"])
    task=next(t for t in projected["workbench"]["tasks"] if t["task_id"]==target["task_id"])
    states={f["status"] for f in task["source_context"] if f["valid_until"]>q["as_of"]}
    status="CONFLICT" if "CONFLICT" in states else "UNRESOLVED" if "UNRESOLVED" in states else "CONTEXT_READY" if "CONTEXT_READY" in states else None
    assert history[:len(original)]==original and projected["execution_authorized"] is False
    assert con["search_calls"]==0 and not con["directives"]
    return dict(search_calls=provider.calls,provider_links=["original" if u==a else "novel" for u in selected],
                fresh_reads=sorted("original" if u==a else "novel" for u in reader.calls),
                reviewed=sorted(reviewed),pending=pending,decision=status)

def evaluate():
    rows=[]
    for case,s in zip(json.loads(ORACLE.read_text())["cases"],SCENARIOS,strict=True):
        expected=checklist(s);actual=replay(case,s)
        rows.append(dict(case=case["id"],mode=s["mode"],checklist=expected,workbench=actual,exact=actual==expected))
    return dict(protocol="goal5_controlled_integrated_search_review_v1",cases=rows,
        exact_cases=sum(r["exact"] for r in rows),
        checklist_reads=sum(len(r["checklist"]["fresh_reads"]) for r in rows),
        workbench_reads=sum(len(r["workbench"]["fresh_reads"]) for r in rows),
        checklist_reviews=sum(len(r["checklist"]["reviewed"]) for r in rows),
        workbench_reviews=sum(len(r["workbench"]["reviewed"]) for r in rows),
        actual_superiority_proven=False,execution_authorized=False)

if __name__=="__main__":print(json.dumps(evaluate(),sort_keys=True,indent=2))
