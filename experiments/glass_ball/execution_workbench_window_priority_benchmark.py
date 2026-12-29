"""Offline directed window-work fixtures; no real sources or commercial claims.

Compare legacy page order, priority scheduling, and a competent independent
indexed checklist on identical bounded captured pages and declared dispositions.
"""
from collections import defaultdict
import json
from execution_workbench import build
from execution_workbench_sources import collect,plan_review_windows,reconcile_review_windows

OPTS=dict(max_chars=64,overlap_chars=0)
POLICY="PRIORITY_SHORTEST_SCOPE"
CASES=(
    dict(id="equipment-check",purpose="Long low-urgency page versus short shared blocking scope",
         tasks=[("long","LATER",[]),("urgent","BLOCKING",[]),("shared","MATERIAL",[])],
         directives=[("long",None,["a"]),("urgent",None,["b"]),("shared",None,["b"])],
         lengths={"a":320,"b":32},budget=1,expected=["b"],recorded=[]),
    dict(id="batch-reconciliation",purpose="One multi-source blocker versus another shorter blocker",
         tasks=[("multi","BLOCKING",["X","Y"]),("short","BLOCKING",[])],
         directives=[("multi","X",["a","b"]),("multi","Y",["a","b"]),("short",None,["c"])],
         lengths={"a":192,"b":64,"c":128},budget=2,expected=["c","c"],recorded=[]),
    dict(id="licensed-access",purpose="Inherited blocker outranks faster unrelated material task",
         tasks=[("must","BLOCKING",[])],
         directives=[("buyer",None,["a"]),("permissions",None,["b"])],
         lengths={"a":32,"b":192},budget=1,expected=["b"],recorded=[],inherited=True),
    dict(id="returnable-container",purpose="Resume without duplicate reviews; shared alternatives win tie",
         tasks=[("short","BLOCKING",[]),("many","BLOCKING",["X","Y"])],
         directives=[("short",None,["a"]),("many","X",["b","c"]),("many","Y",["b","c"])],
         lengths={"a":64,"b":64,"c":128},budget=1,expected=["b"],recorded=["c"]),
)

class Reader:
    def __init__(self,pages):self.pages=pages;self.calls=[]
    def read(self,item,parse):
        self.calls.append(item["url"])
        return self.pages[item["url"]]

def _case(case):
    req=dict(origin="FIXTURE",scope=dict(plan_id="window-priority:"+case["id"],business="Synthetic "+case["id"],
        buyer="Fixture buyer",offer="Fixture scope",geography="Fixture",channel="Fixture",fulfillment="Fixture",
        payment="Fixture",objective="Bounded review scheduling only"),as_of="2026-12-29T00:00:00Z",
        findings=[],focus={},supplemental=[])
    tiers={"buyer":1,"permissions":1}
    for key,priority,alternatives in case["tasks"]:
        req["supplemental"].append(dict(key=key,lever="buyer",priority=priority,
            depends_on=["permissions"] if case.get("inherited") else [],question="Fixture "+key,
            evidence_needed="Exact fixture body",alternatives=alternatives,decision="Fixture scope"))
        tiers[key]=("BLOCKING","MATERIAL","LATER").index(priority)
    if case.get("inherited"):
        req["priority_policy"]="INHERIT_BLOCKING_PREREQUISITES";tiers["permissions"]=0
    task_by_key={t.get("key",t["lever"]):t["task_id"] for t in build(req)["tasks"]}
    keys_by_task={v:k for k,v in task_by_key.items()}
    def url(x):return "https://fixture.example/"+case["id"]+"/"+x
    ds=[dict(task_id=task_by_key[k],alternative=a,urls=[url(u) for u in us]) for k,a,us in case["directives"]]
    reader=Reader({url(u):u*n for u,n in case["lengths"].items()})
    c=collect(req,ds,reader=reader)
    params=dict(expected_fingerprint=c["collection_fingerprint"],**OPTS)
    windows=plan_review_windows(req,ds,c,**params,start_window=0,max_windows=128)["windows"]
    by_review={r["review_id"]:keys_by_task[r["task_id"]] for r in c["review_items"]}
    recorded={(w["index"],rid) for w in windows if w["url"].rsplit("/",1)[-1] in case["recorded"] for rid in w["review_ids"]}
    records=[dict(window_index=w["index"],window_id=w["window_id"],review_id=rid,
        disposition="NO_RELEVANT_CONTEXT",reason="Predeclared synthetic disposition",observations=[])
        for w in windows for rid in w["review_ids"] if (w["index"],rid) in recorded]
    # Independent static indexed checklist: derive per-task unseen distinct
    # window counts from exact IDs; manually declared urgency oracle.
    cells=defaultdict(set);todo={}
    for w in windows:
        ids=[r for r in w["review_ids"] if (w["index"],r) not in recorded]
        if ids:todo[w["index"]]=ids
        for rid in ids:cells[by_review[rid]].add(w["index"])
    def key(i):
        ids=todo[i];taskset={by_review[r] for r in ids}
        def rank(t):return tiers[t],len(cells[t])
        best=min(map(rank,taskset))
        return (*best,-len([t for t in taskset if rank(t)==best]),
                -len([r for r in ids if rank(by_review[r])==best]),i)
    baseline=sorted(todo,key=key)[:case["budget"]]
    def result(policy):
        return reconcile_review_windows(req,ds,c,**params,results=records,
                max_next_windows=case["budget"],next_policy=policy)
    old=result("ORDERED");new=result(POLICY)
    def score(indexes):
        chosen=set(indexes);complete={t for t,indices in cells.items() if indices<=chosen}
        return dict(indexes=indexes,labels=[windows[i]["url"].rsplit("/",1)[-1] for i in indexes],
                    covered_blocking_windows=sum(len(cells[t]&chosen) for t in cells if tiers[t]==0),
                    finished_blocking_window_scopes=sum(tiers[t]==0 for t in complete),
                    finished_all_window_scopes=len(complete),
                    unseen_associations_after=sum(len(ids) for i,ids in todo.items() if i not in chosen))
    o=score([w["index"] for w in old["next_windows"]]);n=score([w["index"] for w in new["next_windows"]]);b=score(baseline)
    assert n==b and n["labels"]==case["expected"]
    assert old["metrics"]==new["metrics"] and old["unreviewed"]==new["unreviewed"]
    assert old["missing_reads"]==new["missing_reads"] and old["unassigned_pending_tasks"]==new["unassigned_pending_tasks"]
    assert all(w["pending_review_ids"]==todo[w["index"]] for w in new["next_windows"])
    assert not new["execution_authorized"] and not new["independent_review_authenticated"]
    # Nothing is claimed complete by the scheduling output itself. Scores
    # count what would be covered IF the selected windows were reviewed.
    return dict(case=case["id"],purpose=case["purpose"],budget=case["budget"],
                ordered=o,priority=n,competent_checklist=b,exact_checklist_parity=n==b,
                controlled_source_calls=len(reader.calls),recorded_association_cells=len(recorded))

def evaluate():
    results=[_case(c) for c in CASES]
    metrics=("covered_blocking_windows","finished_blocking_window_scopes","finished_all_window_scopes")
    return dict(protocol="goal5_directed_synthetic_window_priority_evaluation_v1",results=results,
        exact_checklist_parity=sum(r["exact_checklist_parity"] for r in results),
        totals={arm:{k:sum(r[arm][k] for r in results) for k in metrics}
                for arm in ("ordered","priority","competent_checklist")},
        limitations="Coverage of scheduled window cells if caller reviews them, not actual reviewed evidence, completed decisions, human time, research speed or real commercial superiority.",
        actual_superiority_proven=False,execution_authorized=False)

if __name__=="__main__":print(json.dumps(evaluate(),indent=2))
