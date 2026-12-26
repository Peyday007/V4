"""Controlled matched review-work benchmark; no real sources or business claims.

Independently specified scenario matrix attached to four predeclared held-out
mechanisms. The indexed checklist baseline knows original capture times, body
versions, review association and cutoffs. It does not call workbench code.
Compare research work and decision coverage, not full-validation CPU parity.
"""
import hashlib,json
from collections import defaultdict
from statistics import median
from time import process_time_ns
from execution_intelligence import _fingerprint
from execution_workbench import build
from execution_workbench_sources import collect
from execution_workbench_retention import merge_context
from execution_workbench_cache import plan_retained_reviews,collect_retained_version
from execution_workbench_round import start,complete,start_retained_review_round
from execution_workbench_heldout_context_benchmark import ORACLE,req,ts,OPTS

# Each event is (minute, expiry-minute, task key, body label or None, reviewed).
# Ground truth is specified before workbench replay and not derived from output.
SCENARIOS=(
    dict(mode="competing_shared_originals",events=[(1,60,"buyer","old",True),(2,60,"permissions","b",True),
         (3,60,"permissions","c",True),(4,60,"permissions","b",True)],now=10,target=("buyer",),
         expected=dict(pending=[["buyer","b"],["buyer","c"]],fresh=[],batches=2,reviews=2,reads=0)),
    dict(mode="same_body_distinct_questions",events=[(1,60,"buyer","shared",False),(2,60,"permissions","shared",False)],
         now=10,target=("buyer","permissions"),
         expected=dict(pending=[["buyer","shared"],["permissions","shared"]],fresh=[],batches=1,reviews=2,reads=0)),
    dict(mode="expired_competing_original",events=[(1,60,"buyer","old",True),(2,5,"permissions","changed",True)],
         now=10,target=("buyer",),fresh_body="old",
         expected=dict(pending=[],fresh=["buyer"],batches=0,reviews=1,reads=1)),
    dict(mode="multiple_post_failure_originals",events=[(1,60,"buyer",None,False),(2,60,"permissions","b",True),
         (3,60,"permissions","c",True)],now=10,target=("buyer",),
         expected=dict(pending=[["buyer","b"],["buyer","c"]],fresh=[],batches=2,reviews=2,reads=0)),
)

def clock(m):
    return ts("10:00") if m==60 else ts(f"09:{m:02d}")

def checklist(scenario):
    """Indexed human-equivalent baseline with exact version semantics."""
    now=scenario["now"]
    active=[e for e in scenario["events"] if e[1]>now]
    originals=[e for e in active if e[3] is not None]
    latest=max((e[0] for e in originals),default=-1)
    latest_hashes={e[3] for e in originals if e[0]==latest}
    expired_conflict=any(e[1]<=now and e[0]>=latest and e[3] is not None and e[3] not in latest_hashes
                         for e in scenario["events"])
    pending=set();fresh=[]
    for target in scenario["target"]:
        links=[e for e in active if e[2]==target]
        reviewed={e[3] for e in links if e[4] and e[3] is not None}
        failed=max((e[0] for e in links if e[3] is None),default=-1)
        eligible=[e for e in originals if e[0]>failed]
        if expired_conflict or not eligible:
            fresh.append(target);continue
        first=min(e[0] for e in links)
        needed={e[3] for e in eligible if e[0]>=first}-reviewed
        # Unreviewed exact associations are not subsumed by other task reviews.
        needed|={e[3] for e in links if not e[4] and e[3] is not None and e[0]>failed}
        pending.update((target,h) for h in needed)
    return dict(pending=[list(x) for x in sorted(pending)],fresh=sorted(fresh),
                batches=len({h for _,h in pending}),reviews=len(pending)+len(fresh),reads=len(fresh))

class Reader:
    def __init__(self,text):self.text=text;self.calls=0
    def read(self,item,parse):
        self.calls+=1
        if self.text is None:raise ValueError("Controlled unavailable original")
        return self.text

def context(case,scenario):
    q=req(case,case["w1"]);q["as_of"]=clock(0)
    tasks={t["lever"]:t for t in build(q)["tasks"]}
    def d(name,url):
        return dict(task_id=tasks[name]["task_id"],alternative="A" if name=="permissions" else None,urls=[url])
    url="https://fixture.example/version-benchmark/"+case["id"]
    text=lambda label: "Controlled original "+case["id"]+" "+label
    hashes={hashlib.sha256(text(e[3]).encode()).hexdigest():e[3] for e in scenario["events"] if e[3] is not None}
    history=[]
    for minute,expiry,key,label,reviewed in scenario["events"]:
        directive=d(key,url)
        c=collect(q,[directive],reader=Reader(None if label is None else text(label)))
        c["captured_at"]=clock(minute)
        c["collection_fingerprint"]=_fingerprint({k:v for k,v in c.items() if k!="collection_fingerprint"})
        history.append(record(q,[directive],c,clock(expiry),reviewed))
    return dict(q,as_of=clock(scenario["now"])),history,d,url,text,hashes,tasks

def record(q,ds,c,cutoff,reviewed=True):
    note=[dict(review_id=i["review_id"],quote=next(p["text"] for p in c["pages"] if p["url"]==i["url"]),
        classification="SUPPORTS_CONTEXT",claim="Synthetic exact context only",decision_effect="Independent review required")
        for i in c["review_items"]] if reviewed else []
    return dict(request=q,directives=ds,collection=c,notes=note,expected_fingerprint=c["collection_fingerprint"],recheck_by=cutoff)

def replay(case,scenario):
    q,h,d,url,text,hashes,tasks=context(case,scenario)
    original=list(h);by_tid={t["task_id"]:name for name,t in tasks.items()}
    targets=set(scenario["target"])
    plan=plan_retained_reviews(q,h)
    pending=sorted([by_tid[directive["task_id"]],hashes[b["selections"][0]["text_sha256"]]]
           for b in plan["batches"]+plan["deferred_batches"] for directive in b["directives"]
           if by_tid[directive["task_id"]] in targets)
    fresh=sorted({by_tid[r["task_id"]] for r in plan["fresh_rechecks"] if by_tid[r["task_id"]] in targets})
    batches=sum(any(by_tid[x["task_id"]] in targets for x in b["directives"]) for b in plan["batches"]+plan["deferred_batches"])
    reviews=reads=0
    # Replan after every exact archive append; do not accept an old worksheet
    # as proof of current eligibility. Every note must be independently scoped.
    while True:
        plan=plan_retained_reviews(q,h,max_batches=1)
        if not plan["batches"]:break
        b=plan["batches"][0]
        if len(h)>len(original)+8:raise AssertionError("worksheet did not converge")
        c=collect_retained_version(plan["active_request"],b["directives"],h,b["selections"])
        reads+=c["metrics"]["reader_calls"];reviews+=len(c["review_items"])
        h.append(record(plan["active_request"],b["directives"],c,b["recheck_by"]))
    if fresh:
        # Controlled fresh read when no eligible retained original exists.
        q=plan["active_request"]
        reader=Reader(text(scenario["fresh_body"]))
        r=start(q,h,[d(name,url) for name in fresh],**OPTS,source_reader=reader)
        rec=record(r["active_request"],r["directives"],r["collection"],clock(60))
        out=complete(r,rec["notes"],recheck_by=clock(60))
        reviews+=len(rec["notes"]);reads+=reader.calls;h=out["waves"]
        q=out["next_request"]
    projected=merge_context(q,h)
    remaining=[row for row in projected["unresolved"] if by_tid[row["task_id"]] in targets and row["pending"]]
    return dict(pending=pending,fresh=fresh,batches=batches,reviews=reviews,reads=reads),{
        "original_history_preserved":h[:len(original)]==original,"remaining_target_pending":len(remaining),
        "execution_authorized":projected["execution_authorized"]}

def evaluate(repeats=3):
    cases=json.loads(ORACLE.read_text())["cases"];out=[]
    for case,scenario in zip(cases,SCENARIOS,strict=True):
        t0=[];t1=[]
        for _ in range(repeats):
            start_ns=process_time_ns();base=checklist(scenario);t0.append((process_time_ns()-start_ns)/1e6)
            start_ns=process_time_ns();actual,gates=replay(case,scenario);t1.append((process_time_ns()-start_ns)/1e6)
        out.append(dict(case=case["id"],mode=scenario["mode"],expected=scenario["expected"],baseline=base,
            workbench=actual,exact=base==actual==scenario["expected"],gates=gates,
            baseline_index_cpu_ms=median(t0),workbench_full_fixture_replay_cpu_ms=median(t1)))
    return dict(protocol="goal5_controlled_version_worksheet_benchmark_v1",cases=out,
        exact_cases=sum(r["exact"] for r in out),
        baseline_reads=sum(r["baseline"]["reads"] for r in out),workbench_reads=sum(r["workbench"]["reads"] for r in out),
        baseline_reviews=sum(r["baseline"]["reviews"] for r in out),workbench_reviews=sum(r["workbench"]["reviews"] for r in out),
        actual_superiority_proven=False,execution_authorized=False,
        limitation="Baseline timed index only; workbench timed full fixture capture, validation, planning, review and replay. CPU times not like-for-like; compare work/accuracy only. No live/commercial improvement proven.")

def packing_context(case,index):
    q=req(case,case["w1"]);q["as_of"]=clock(0)
    tasks={t["lever"]:t for t in build(q)["tasks"]}
    specs=[("buyer",None,"buyer",60),("permissions","A","permission",60 if index%2==0 else 50)]
    h=[]
    for key,alt,label,expiry in specs:
        url="https://fixture.example/packing/"+case["id"]+"/"+label
        ds=[dict(task_id=tasks[key]["task_id"],alternative=alt,urls=[url])]
        c=collect(q,ds,reader=Reader("Controlled "+label))
        c["captured_at"]=clock(1)
        c["collection_fingerprint"]=_fingerprint({k:v for k,v in c.items() if k!="collection_fingerprint"})
        h.append(record(q,ds,c,clock(expiry),False))
    return dict(q,as_of=clock(10)),h,specs


def evaluate_packing():
    """Matched two-URL workloads: indexed baseline packs only equal cutoffs."""
    cases=json.loads(ORACLE.read_text())["cases"];rows=[]
    for index,case in enumerate(cases):
        q,h,specs=packing_context(case,index)
        expected=dict(waves=1 if index%2==0 else 2,reviews=2,reads=0)
        baseline=dict(waves=len({s[3] for s in specs}),reviews=len(specs),reads=0)
        original=list(h);q=dict(q,as_of=clock(10));actual=dict(waves=0,reviews=0,reads=0)
        for _ in range(3):
            plan=plan_retained_reviews(q,h,max_batches=1)
            if not plan["batches"]:break
            b=plan["batches"][0]
            c=collect_retained_version(plan["active_request"],b["directives"],h,b["selections"])
            actual["waves"]+=1;actual["reviews"]+=len(c["review_items"]);actual["reads"]+=c["metrics"]["reader_calls"]
            h.append(record(plan["active_request"],b["directives"],c,b["recheck_by"]))
        projected=merge_context(q,h)
        gates=dict(original_history_preserved=h[:len(original)]==original,
            remaining_pending=sum(len(x["pending"]) for x in projected["unresolved"]),
            execution_authorized=projected["execution_authorized"])
        rows.append(dict(case=case["id"],expected=expected,baseline=baseline,workbench=actual,
                         exact=expected==baseline==actual,gates=gates))
    return dict(protocol="goal5_controlled_packing_benchmark_v1",cases=rows,
        exact_cases=sum(r["exact"] for r in rows),
        actual_superiority_proven=False,execution_authorized=False,
        limitation="Synthetic matched work only; no measured live performance or commercial advantage.")

def _direct_arm(q,h,direct):
    """Both arms use exact retained originals, review equal scoped notes, and
    validate appended waves. Baseline caller assembles the wave from worksheet
    fields; direct caller selects batch and supplies only semantic notes."""
    original=list(h);reviews=[];cutoffs=[];reads=waves=0
    for _ in range(9):
        plan=plan_retained_reviews(q,h,max_batches=1)
        if not plan["batches"]:break
        b=plan["batches"][0];current=plan["active_request"]
        if direct:
            r=start_retained_review_round(q,h,plan,b["batch_fingerprint"])
            c=r["collection"];rec=record(current,r["directives"],c,b["recheck_by"])
            out=complete(r,rec["notes"],recheck_by=None)
            h=out["waves"]
        else:
            c=collect_retained_version(current,b["directives"],h,b["selections"])
            h=[*h,record(current,b["directives"],c,b["recheck_by"])]
            out=merge_context(current,h)
        q=out["next_request"];waves+=1;reads+=c["metrics"]["reader_calls"];cutoffs.append(h[-1]["recheck_by"])
        reviews.extend([i["task_id"],i["alternative"],i["url"],i["text_sha256"]] for i in c["review_items"])
    else:raise AssertionError("direct review cycle did not converge")
    projected=merge_context(q,h)
    pending=sorted([[x["task_id"],p["alternative"],p["url"],p.get("text_sha256"),p.get("expired_text_sha256")]
        for x in projected["unresolved"] for p in x["pending"]],key=lambda x:json.dumps(x,sort_keys=True))
    return dict(waves=waves,reviews=sorted(reviews,key=lambda x:json.dumps(x,sort_keys=True)),reads=reads,cutoffs=cutoffs,
        pending=pending,original_history_preserved=h[:len(original)]==original,
        execution_authorized=projected["execution_authorized"])


def evaluate_direct_rounds(repeats=3):
    cases=json.loads(ORACLE.read_text())["cases"];rows=[]
    for index,(case,scenario) in enumerate(zip(cases,SCENARIOS,strict=True)):
        for mode in ("versions","packing"):
            q,h,*_=context(case,scenario) if mode=="versions" else packing_context(case,index)
            baseline_ms=[];direct_ms=[]
            for _ in range(repeats):
                t=process_time_ns();baseline=_direct_arm(q,h,False);baseline_ms.append((process_time_ns()-t)/1e6)
                t=process_time_ns();direct=_direct_arm(q,h,True);direct_ms.append((process_time_ns()-t)/1e6)
            rows.append(dict(case=case["id"],mode=mode,baseline=baseline,direct=direct,
                   exact=baseline==direct,baseline_cpu_ms=median(baseline_ms),direct_cpu_ms=median(direct_ms),
                   baseline_copied_batch_fields=3*baseline["waves"],direct_copied_batch_fields=direct["waves"]))
    return dict(protocol="goal5_direct_retained_round_baseline_v1",cases=rows,exact_cases=sum(x["exact"] for x in rows),
        waves=sum(x["direct"]["waves"] for x in rows),reviews=sum(len(x["direct"]["reviews"]) for x in rows),
        reads=sum(x["direct"]["reads"] for x in rows),
        baseline_copied_batch_fields=sum(x["baseline_copied_batch_fields"] for x in rows),
        direct_copied_batch_fields=sum(x["direct_copied_batch_fields"] for x in rows),
        actual_superiority_proven=False,execution_authorized=False,
        limitation="Synthetic full validated replay. Count is explicit selection fields (directives, selectors, cutoff vs batch fingerprint), not observed human minutes; both require semantic review notes. No live speed or commercial superiority.")

if __name__=="__main__":print(json.dumps(evaluate(),sort_keys=True,indent=2))
