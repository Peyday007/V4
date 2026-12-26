"""Independent predeclared synthetic oracle, matched competent indexed checklist.
No actual source, opportunity, model, contact or commercial decision.
"""
import json
from collections import defaultdict
from pathlib import Path
from statistics import median
from time import process_time_ns
from execution_workbench import build
from execution_workbench_round import start,complete

ORACLE=Path(__file__).with_name("goal5_heldout_context_oracle_20261225.json")
OPTS=dict(max_queries=0,max_urls_per_association=4,max_unique_urls=8,anchors=[],
          lead_policy="BOUNDED_PRIORITY_COVERAGE",max_fresh_reads=8)
CLASS={"S":"SUPPORTS_CONTEXT","P":"PARTIAL","X":"CONTRADICTS","K":"UNKNOWN"}
STATUS={"CONTEXT_READY":"R","UNRESOLVED":"U","CONFLICT":"C"}
def ts(t):return "2027-01-04T"+t+":00Z"
def url(c,a):return "https://fixture.example/heldout/"+c["id"]+"/"+a
def body(c,w,a):return "Synthetic fixture body "+c["id"]+" "+a+" version "+str(w.get("body_version",{}).get(a,1))
class Reader:
    def __init__(self,c,w):self.c=c;self.w=w;self.calls=[]
    def read(self,item,parse):
        a=item["url"].rsplit("/",1)[-1];self.calls.append(a)
        if a in self.w.get("reader_failure",[]):raise ValueError("controlled unavailable fixture")
        return body(self.c,self.w,a)

def req(c,w):
    return dict(origin="FIXTURE",scope=dict(plan_id="heldout:"+c["id"],business="Synthetic "+c["id"],
        buyer=c["buyer"],offer=c["offer"],geography="Fixture only",channel="No transport",fulfillment="Fixture",
        payment="Not measured",objective="Test exact context routing only"),as_of=ts(w["as_of"]),findings=[],
        focus={"permissions":dict(question="Compare exact supplied fixture access conditions",
                                   alternatives=["A","B"],decision="Keep access unresolved until exact context")})

def expected(w):
    return dict(reads=sorted(w["read_aliases"]),associations=w.get("associations",w.get("new_associations")),
            reviewed=w["ok"],missing=w.get("missing",0),duplicates=w.get("duplicate_suppressed",0),status=w["status"])

class Checklist:
    """Competent indexed baseline: successful exact bodies cached until cutoff,
    reviewed associations distinct, failures per wave only, never infer scope."""
    def __init__(self):self.cache={};self.history=[]
    def apply(self,c,w):
        now,cutoff=ts(w["as_of"]),ts(w["recheck_by"]);reads=[];local={};new=[];duplicates=0
        active=[r for r in self.history if r["expiry"]>now]
        for lever,alt,a,mark in w["rows"]:
            key=(lever,alt,a);same=[r for r in active if r["key"]==key]
            if same and all(r["mark"]=="S" for r in same):
                duplicates+=1;continue
            if a not in local:
                saved=self.cache.get(a)
                if saved and saved[1]>now:local[a]=saved
                else:
                    reads.append(a)
                    local[a]=(None,cutoff) if a in w.get("reader_failure",[]) else (body(c,w,a),cutoff)
                    if local[a][0] is not None:self.cache[a]=local[a]
            text,valid=local[a]
            new.append(dict(key=key,mark="missing" if text is None else mark,expiry=min(valid,cutoff)))
        self.history.extend(new)
        active=[r for r in self.history if r["expiry"]>now]
        states={}
        for lever in w["status"]:
            rows=[r for r in active if r["key"][0]==lever]
            labels={r["mark"] for r in rows}
            covered={r["key"][1] for r in rows if r["mark"]=="S"}
            links={r["key"] for r in rows if r["mark"]!="missing"}
            pending=any(r["mark"]=="missing" and r["key"] not in links for r in rows)
            states[lever]="C" if "X" in labels else "R" if covered==({"A","B"} if lever=="permissions" else {None}) and not pending and not labels.intersection({"P","K"}) else "U"
        return dict(reads=sorted(reads),associations=len(new),reviewed=sum(r["mark"]!="missing" for r in new),
                    missing=sum(r["mark"]=="missing" for r in new),duplicates=duplicates,status=states)

def workbench(c):
    waves=[];request=req(c,c["w1"]);reports=[]
    for w in (c["w1"],c["w2"]):
        request={**request,"as_of":ts(w["as_of"])}
        tasks={t["lever"]:t["task_id"] for t in build(request)["tasks"]};group=defaultdict(list)
        labels={}
        for lever,alt,a,mark in w["rows"]:
            group[(tasks[lever],alt)].append(url(c,a));labels[tasks[lever],alt,url(c,a)]=mark
        ds=[dict(task_id=t,alternative=a,urls=urls) for (t,a),urls in group.items()]
        reader=Reader(c,w);r=start(request,waves,ds,**OPTS,source_reader=reader)
        collection=r["collection"]
        if collection is None:raise AssertionError("explicit held-out work not collected")
        review=[]
        for item in collection["review_items"]:
            k=item["task_id"],item["alternative"],item["url"]
            x=labels[k]
            if x not in CLASS:raise AssertionError("duplicate or missing row incorrectly routed to review")
            text=next(p["text"] for p in collection["pages"] if p["url"]==item["url"])
            review.append(dict(review_id=item["review_id"],quote=text,classification=CLASS[x],
                              claim="Predeclared synthetic label",decision_effect="Independent review required"))
        # The existing archive uses one cutoff per wave; cap it explicitly at
        # every reused original root. Never extend a retained body's lifetime.
        cutoff=min([ts(w["recheck_by"]),*(x["original_recheck_by"] for x in collection.get("reused_pages",[]))])
        out=complete(r,review,recheck_by=cutoff)
        assert out["waves"][:len(waves)]==waves and len(out["waves"])==len(waves)+1
        states={};latest={f["task_id"]:f["status"] for f in out["findings"]}
        for lever in w["status"]:
            task=next(t for t in out["workbench"]["tasks"] if t["lever"]==lever)
            fresh=latest.get(task["task_id"])
            active=[f["status"] for f in task["source_context"] if f["valid_until"]>request["as_of"]]
            states[lever]=STATUS[fresh] if fresh else "C" if "CONFLICT" in active else "U" if "UNRESOLVED" in active else "R" if "CONTEXT_READY" in active else "U"
        skipped=sum(len(x.get("urls",[])) for x in r["unresolved"] if x.get("reason")=="EXACT_ACTIVE_ASSOCIATION_ALREADY_REVIEWED")
        observed=dict(reads=sorted(reader.calls),associations=len(collection["review_items"])+len(collection["missing_reads"]),
                      reviewed=len(review),missing=len(collection["missing_reads"]),duplicates=skipped,status=states)
        if c["id"]=="optical-pattern-cutouts" and w is c["w2"]:
            assert next(t for t in out["workbench"]["tasks"] if t["lever"]=="offer")["route"]=="DEFER_PREREQUISITES"
        assert out["workbench"]["metrics"]["total_levers"]==19 and out["execution_authorized"] is False and out["independent_review_authenticated"] is False
        reports.append({**observed,"effective_cutoff":cutoff,"requested_cutoff":ts(w["recheck_by"]),
                        "wave_count":len(out["waves"]),"all_default_levers":19})
        waves=out["waves"];request=out["next_request"]
    return reports

def evaluate(repeats=3):
    cases=json.loads(ORACLE.read_text())["cases"];results=[]
    for c in cases:
        truth=[expected(w) for w in (c["w1"],c["w2"])]
        bt=[];wt=[]
        for i in range(repeats):
            checklist=Checklist()
            def base():return [checklist.apply(c,w) for w in (c["w1"],c["w2"])]
            for arm in (("baseline","workbench") if i%2==0 else ("workbench","baseline")):
                now=process_time_ns()
                if arm=="baseline":b=base();bt.append(process_time_ns()-now)
                else:t=workbench(c);wt.append(process_time_ns()-now)
        compact=[{k:r[k] for k in truth[j]} for j,r in enumerate(t)]
        results.append(dict(case=c["id"],expected=truth,baseline=b,workbench=t,
                            baseline_exact=b==truth,workbench_exact=compact==truth,
                            baseline_median_cpu_ms=median(bt)/1e6,workbench_median_cpu_ms=median(wt)/1e6))
    return dict(protocol="goal5_independent_predeclared_heldout_context_fixture_v1",repeats=repeats,results=results,
                baseline_exact=sum(r["baseline_exact"] for r in results),workbench_exact=sum(r["workbench_exact"] for r in results),
                baseline_fresh_reads=sum(len(w["reads"]) for r in results for w in r["baseline"]),
                workbench_fresh_reads=sum(len(w["reads"]) for r in results for w in r["workbench"]),
                baseline_associations=sum(w["associations"] for r in results for w in r["baseline"]),
                workbench_associations=sum(w["associations"] for r in results for w in r["workbench"]),
                actual_superiority_proven=False,actual_cash=None,actual_human_minutes=None,execution_authorized=False)
if __name__=="__main__":print(json.dumps(evaluate(),indent=2))
