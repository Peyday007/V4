"""Independent prescribed empty-search/retry/dependency topology.

Synthetic mechanisms only. Indexed manual comparator never invokes workbench
functions. Explicit semantic dispositions, all transport simulated; CPU and
elapsed timings are computational overhead, NOT human/research time or cash.
"""
import json
from pathlib import Path
from statistics import median
from time import process_time_ns,perf_counter_ns
from execution_workbench import build
from execution_workbench_round import start,complete

CASES=(
    ("fixture_asset_subscription","Equipment users","Time-limited access","price","fulfillment",False),
    ("fixture_service_coordination","Service buyers","Appointment coordination","permissions","onboarding",True),
    ("fixture_usage_licensing","License buyers","Limited-use access","tooling","payment",False),
    ("fixture_recurring_replenishment","Stock buyers","Recurring delivery","buyer","retention",True),
)
A,B="Alternative A","Alternative B"
PRIMARY="Compare exact supplied fixture conditions"
RETRY="Exact source terms"
READY="INDEPENDENT_SCOPE_AND_EVIDENCE_REVIEW"
PENDING="RETRIEVE_PRIMARY_CONTEXT"
BLOCKED="DEFER_PREREQUISITES"
OPTS=dict(max_urls_per_association=4,max_unique_urls=8,max_fresh_reads=2,lead_policy="BOUNDED_PRIORITY_COVERAGE")
def ts(h):return f"2027-01-04T{h}:00:00Z"

class Transport:
    def __init__(self,case):
        self.case=case;self.phase=1;self.searches=[];self.reads=[]
        self.p="https://fixture.example/"+case[0]+"/retained"
        self.q="https://fixture.example/"+case[0]+"/novel"
    def search(self,item):
        phrase=item["phrase"];self.searches.append((self.phase,phrase))
        if self.phase==1:
            if A in phrase:return []
            assert B in phrase
            return [dict(kind="web",url=self.p)]
        assert self.phase==2 and A in phrase
        return [dict(kind="web",url=u) for u in (self.p,self.q)]
    def read(self,item,parse):
        u=item["url"];self.reads.append((self.phase,u))
        return self.body(u)
    def body(self,u):return "Synthetic explicitly scoped source body "+u

def classify(case,role,alt,u,t):
    return "PARTIAL" if case[-1] and role=="offer_gate" and alt==A and u==t.p else "SUPPORTS_CONTEXT"

def expected(case):
    partial=case[-1]
    return dict(search_calls=3,source_reads=2,association_reviews=3 if partial else 4,
        frontiers=[[PENDING,BLOCKED],[PENDING,BLOCKED]] if partial else
        [[PENDING,BLOCKED],[READY,PENDING],[READY,READY]],
        no_hit_unknown=True,dependent_reviewed=not partial)

def summarize(t,reviews,frontiers,no_hit):
    return dict(search_calls=len(t.searches),source_reads=len(t.reads),association_reviews=len(reviews),
        frontiers=frontiers,no_hit_unknown=no_hit,dependent_reviewed=any(r[1]=="dependent_gate" for r in reviews))

def manual(case):
    """Competent indexed checklist, same literal queries/reads/semantic work."""
    t=Transport(case);cache={};reviews=[];frontiers=[];ledger={}
    def collect(role,alt,hits):
        for hit in hits:
            u=hit["url"]
            if u not in cache:cache[u]=t.read({"url":u},None)
            key=(role,alt,u,cache[u])
            if key in ledger:continue
            label=classify(case,role,alt,u,t);ledger[key]=label
            reviews.append((t.phase,role,alt,u,label))
    def frontier():
        supported=all(any(k[0]=="offer_gate" and k[1]==alt for k in ledger)
            and all(v=="SUPPORTS_CONTEXT" for k,v in ledger.items() if k[:2]==("offer_gate",alt)) for alt in (A,B))
        dependent=any(k[0]=="dependent_gate" for k in ledger)
        return [READY if supported else PENDING,READY if dependent else PENDING if supported else BLOCKED]
    nohit=t.search({"phrase":f"{case[1]} {A} {PRIMARY}"});no_hit_unknown=not nohit
    collect("offer_gate",A,nohit)
    collect("offer_gate",B,t.search({"phrase":f"{case[1]} {B} {PRIMARY}"}));frontiers.append(frontier())
    t.phase=2
    collect("offer_gate",A,t.search({"phrase":f"{case[1]} {A} {RETRY}"}));frontiers.append(frontier())
    if frontiers[-1][0]==READY:
        t.phase=3;collect("dependent_gate",None,[{"url":t.p}]);frontiers.append(frontier())
    return summarize(t,reviews,frontiers,no_hit_unknown),dict(searches=t.searches,reads=t.reads,reviews=reviews)

def workbench(case):
    name,buyer,offer,gate_lever,dep_lever,_=case
    q=dict(origin="FIXTURE",scope=dict(plan_id=name,business=name,buyer=buyer,offer=offer,
        geography="Fixture",channel="Fixture",fulfillment="Fixture",payment="Fixture",
        objective="Exact offer condition and prerequisite"),as_of=ts("09"),findings=[],focus={},supplemental=[
        dict(key="offer_gate",lever=gate_lever,priority="BLOCKING",depends_on=[],question=PRIMARY,
            alternatives=[A,B],decision="Compare only grounded scopes",evidence_needed=RETRY),
        dict(key="dependent_gate",lever=dep_lever,priority="BLOCKING",depends_on=["offer_gate"],
            question="Verify dependent requirement",alternatives=[],decision="Keep dependent unresolved until verified",evidence_needed=RETRY)])
    t=Transport(case);reviews=[];frontiers=[];history=[];initial=build(q)
    roles={x["task_id"]:x["key"] for x in initial["tasks"] if x.get("key") in ("offer_gate","dependent_gate")}
    initial_count=len(initial["tasks"])
    def opts(q,targets,intent):
        w=build(q)
        chosen=[(x,a) for x in w["next_tasks"] for a in x["alternatives"] or [None] if (x.get("key"),a) in targets]
        anchors=[dict(task_id=x["task_id"],alternative=a,scope_anchor=buyer,alternative_anchor=a,intent=intent) for x,a in chosen]
        skip=[dict(task_id=x["task_id"],alternative=a) for x in w["next_tasks"] for a in x["alternatives"] or [None] if (x.get("key"),a) not in targets]
        return dict(OPTS,max_queries=len(chosen),anchors=anchors,defer_associations=skip)
    def finish(r,q,h,next_hour):
        c=r["collection"];notes=[]
        for i in c["review_items"]:
            role=roles[i["task_id"]];a=i["alternative"];u=i["url"]
            label=classify(case,role,a,u,t)
            reviews.append((t.phase,role,a,u,label))
            text=next(p["text"] for p in c["pages"] if p["url"]==u)
            assert text==t.body(u)
            notes.append(dict(review_id=i["review_id"],quote=text,classification=label,
                claim="Predeclared controlled context",decision_effect="Independent verification required"))
        out=complete(r,notes,recheck_by=ts("12"))
        assert out["waves"][:len(h)]==h and not out["execution_authorized"] and not out["independent_review_authenticated"]
        next_q=dict(out["next_request"],as_of=ts(next_hour))
        w=build(next_q);by={x.get("key"):x for x in w["tasks"] if x.get("key") in ("offer_gate","dependent_gate")}
        assert len(w["tasks"])==initial_count and not w["execution_authorized"]
        frontiers.append([by["offer_gate"]["route"],by["dependent_gate"]["route"]])
        return next_q,out["waves"]
    r=start(q,history,[],**opts(q,{("offer_gate",A),("offer_gate",B)},PRIMARY),search_reader=t,source_reader=t)
    no_hit=any(x.get("alternative")==A and x.get("reason")=="NO_RETURNED_LEADS" for x in r["unresolved"])
    q,history=finish(r,q,history,"10")
    t.phase=2
    r=start(q,history,[],**opts(q,{("offer_gate",A)},RETRY),search_reader=t,source_reader=t)
    q,history=finish(r,q,history,"11")
    if frontiers[-1][0]==READY:
        t.phase=3
        next_opts=opts(q,{("dependent_gate",None)},RETRY);next_opts.update(max_queries=0,anchors=[])
        dep=next(x for x in build(q)["next_tasks"] if x.get("key")=="dependent_gate")
        r=start(q,history,[dict(task_id=dep["task_id"],alternative=None,urls=[t.p])],**next_opts,search_reader=t,source_reader=t)
        q,history=finish(r,q,history,"11")
    return summarize(t,reviews,frontiers,no_hit),dict(searches=t.searches,reads=t.reads,reviews=reviews)

def evaluate(repeats=5):
    results=[]
    for case in CASES:
        timings={arm:[] for arm in ("manual","workbench")};last={}
        expected_result=expected(case)
        for i in range(repeats):
            for arm in ("manual","workbench") if i%2==0 else ("workbench","manual"):
                start_cpu=process_time_ns();start_wall=perf_counter_ns()
                last[arm]=(manual if arm=="manual" else workbench)(case)
                timings[arm].append(((process_time_ns()-start_cpu)/1e6,(perf_counter_ns()-start_wall)/1e6))
            base,observed=last["manual"],last["workbench"]
            assert base[0]==expected_result==observed[0],(case,i,base[0],observed[0])
            assert base[1]==observed[1],(case,i,base[1],observed[1])
        results.append(dict(fixture=case[0],partial_hold=case[-1],expected=expected_result,manual=base[0],
            workbench=observed[0],exact_trace_match=True,exact_frontier_match=True,exact_timing_pairs=repeats,
            timing_ms={a:dict(cpu=median(x[0] for x in xs),elapsed=median(x[1] for x in xs)) for a,xs in timings.items()}))
    return dict(protocol="goal5_empty_search_dependency_manual_benchmark_v1",
        origin="INDEPENDENTLY_PRESPECIFIED_SYNTHETIC_TOPOLOGY_NO_COMMERCIAL_FINDINGS",cases=results,
        matched_cases=len(results),external_calls=0,execution_authorized=False,actual_superiority_proven=False,
        limitation="Explicit labels and injected transports; indexed manual baseline omits workbench provenance validation. "
        "Timing measures controlled CPU/elapsed overhead, not human time, semantic correctness, real research or commercial outcomes.")

if __name__=="__main__":
    result=evaluate()
    Path("goal5_empty_search_dependency_benchmark_receipt_20261227.json").write_text(json.dumps(result,indent=2,sort_keys=True)+"\n")
    print(json.dumps(result,indent=2,sort_keys=True))
