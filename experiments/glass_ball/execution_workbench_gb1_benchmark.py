"""Controlled G2 selected-check research versus an explicit competent checklist.

No actual plan, market evidence, source authenticity or execution. Exact G2
synthetic request bytes are input; only synthetic search/read transports.
"""
from collections import Counter
from hashlib import sha256
import gzip
import json
from pathlib import Path
from statistics import median
from time import process_time_ns

from execution_workbench_gb1 import prepare, prepare_checks, start_gb1_checks
from execution_workbench_round import complete

SOURCE_SHA="8d8fd613ffc53d722b7847d2c0c18065c2ad404c"
FIXTURE="goal5_g2_v12_v7_fixture_20261225.json.gz"
CURRENT_SOURCE_SHA="e67eb022fe22bce2a63a9f3983ee9a7ad32f376f"
CURRENT_FIXTURE="goal5_g2_v13_v8_fixture_20261225.json.gz"
PUBLIC=("local:price","local:cost_per_sale","local:offer")
# Independent explicit selection for these controlled inputs: not derived
# from the workbench allocator or treated as a universal mapping of checks.
RECEIPT={
    "joint_batch_refund":("translation:costs",),
    "recurring_service_period":("translation:costs",),
    "scalar_opening_funding":("proof:opening_funding",),
    "standing_and_fee":("translation:costs","translation:cash"),
    "source_startup_expense_and_unknown_capital":("translation:costs",),
}
STARTUP={"source_startup_expense_and_unknown_capital":("startup:0","startup:1")}
INDEPENDENT={"scalar_opening_funding":("proof:adversarial_review",)}
SHARED="https://fixture.example/selected-context"
WRONG="https://fixture.example/unselected-context"
AS_OF="2026-12-25T13:00:00Z"
CUTOFF="2027-01-01T00:00:00Z"

def canonical(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()

class Transport:
    def __init__(self):
        self.searches=[];self.reads=[]
    def search(self,item):
        self.searches.append(item["phrase"])
        # Deterministic controlled hits, no real search.
        return [{"kind":"web","url":SHARED}]
    def read(self,item,parse):
        self.reads.append(item["url"])
        if item["url"]!=SHARED:raise AssertionError("out-of-scope transport")
        return "Synthetic shared source context. No receipt or commercial claim."

def receipt_gate_ids(name):
    return (*RECEIPT[name],*INDEPENDENT.get(name,()),*STARTUP.get(name,()))

def reference(name,r):
    """Competent manual check list, exact shared URL cache and per-check review."""
    tr=Transport()
    checks=r["review_response_schema"]["checks"]
    all_status={cid:"PENDING" for cid in checks}
    selected=(*PUBLIC,*receipt_gate_ids(name))
    assert set(selected)<=set(checks)
    urls={cid:tr.search({"phrase":r["proposed_local_inputs"]["mechanism"]+" Verify "+cid.split(":")[1].replace("_"," ")})[0]["url"] for cid in PUBLIC[:2]}
    # The third check is explicitly supplied with the same URL in wave two.
    urls[PUBLIC[2]]=SHARED
    cache={};contexts={}
    for cid,url in urls.items():
        if url not in cache:cache[url]=sha256(tr.read({"url":url},None).encode()).hexdigest()
        contexts[cid]=cache[url] # separate association, never a verified receipt
    assert len(set(contexts.values()))==1
    # Explicitly retain all other checks, preserve independent and receipt
    # constraints, and decline an unrelated lead without a read.
    return dict(search_calls=len(tr.searches),fresh_reads=len(tr.reads),
                selected_context_checks=len(contexts),additional_retained_reads=0,
                retained_context_checks=len(contexts),all_checks=len(all_status),
                unresolved_checks=len(all_status),receipt_line_gates=len(RECEIPT[name]),
                independent_gates=len(INDEPENDENT.get(name,())),out_of_scope_calls=0,
                context_digest=next(iter(contexts.values())),
                **({"startup_gates":len(STARTUP[name])} if name in STARTUP else {}))

def workbench(name,r,raw,digest,*,check_keyed=False):
    tr=Transport(); checks=r["review_response_schema"]["checks"]
    p=prepare(raw,digest,origin="FIXTURE",as_of=AS_OF,focus={})
    req=p["workbench_request"]; first_ids=[*PUBLIC[:2],*receipt_gate_ids(name)]
    exact_contract=r["review_response_schema"]["cash_allocation_contract"]
    if check_keyed:
        anchors=[dict(check_id=cid,scope_anchor=req["scope"]["business"],
                 intent="Verify "+cid.split(":")[1].replace("_"," ")) for cid in PUBLIC[:2]]
        bad=[dict(check_id="local:buyer",urls=[WRONG])]
    else:
        p1=prepare_checks(raw,digest,req,[],first_ids)
        anchors=[dict(task_id=p1["checks"][cid]["task_id"],alternative=None,
                 scope_anchor=req["scope"]["business"],alternative_anchor=None,
                 intent="Verify "+cid.split(":")[1].replace("_"," ")) for cid in PUBLIC[:2]]
        unrelated=next(t for t in p1["workbench"]["next_tasks"] if t["lever"]=="permissions" and not t.get("key","").startswith("g5gb1_"))
        bad=[dict(task_id=unrelated["task_id"],alternative=None,urls=[WRONG])]
    opts=dict(max_queries=2,max_urls_per_association=1,max_unique_urls=1,anchors=anchors,
              query_policy="PRIORITY_TASK_COVERAGE",lead_policy="BOUNDED_PRIORITY_COVERAGE",max_fresh_reads=1)
    if check_keyed:opts["association_key"]="GB1_CHECK_ID"
    try:start_gb1_checks(raw,digest,req,[],first_ids,directives=bad,options=opts,search_reader=tr,source_reader=tr)
    except ValueError:pass
    else:raise AssertionError("unselected lead accepted")
    assert not tr.searches and not tr.reads
    def route(req,waves,ids,directives,options):
        row=start_gb1_checks(raw,digest,req,waves,ids,directives=directives,options=options,search_reader=tr,source_reader=tr)
        assert row["cash_allocation_contract"]==exact_contract
        assert {cid:x["original_check"] for cid,x in row["checks"].items()}==checks
        assert all(x["external_receipt_required"] and not x["resolved"] for x in row["checks"].values())
        assert not row["execution_authorized"] and not row["plan_approved"] and not row["source_context_authenticated"]
        for cid in RECEIPT[name]:
            assert row["checks"][cid]["route"]=="ACTUAL_RECEIPT_LINE_AND_SCOPE_REVIEW_REQUIRED"
            assert row["checks"][cid]["task_id"] is None
        for cid in INDEPENDENT.get(name,()):
            assert row["checks"][cid]["route"]=="INDEPENDENT_AUTHORITY_REQUIRED"
        for cid in STARTUP.get(name,()):
            assert row["checks"][cid]["route"]=="ACTUAL_STARTUP_EXPENSE_AND_CAPITAL_REVIEW_REQUIRED"
            assert row["checks"][cid]["task_id"] is None
            assert row["checks"][cid]["original_check"]==checks[cid]
        return row
    def finish(row):
        rnd=row["round"]; c=rnd["collection"]
        notes=[dict(review_id=x["review_id"],quote=next(p["text"] for p in c["pages"] if p["url"]==x["url"]),
                    classification="SUPPORTS_CONTEXT",claim="Synthetic context only",
                    decision_effect="Independently verify exact commercial applicability") for x in c["review_items"]]
        return complete(rnd,notes,recheck_by=CUTOFF)
    first=route(req,[],first_ids,[],opts)
    c=first["round"]["collection"]
    assert len(c["pages"])==1 and len(c["review_items"])==2
    assert {x["task_id"] for x in c["review_items"]}=={first["checks"][cid]["task_id"] for cid in PUBLIC[:2]}
    assert len(tr.searches)==2 and tr.reads==[SHARED]
    done=finish(first)
    second_ids=[PUBLIC[2],*receipt_gate_ids(name)]
    if check_keyed:
        direct=[dict(check_id=PUBLIC[2],urls=[SHARED])]
    else:
        p2=prepare_checks(raw,digest,done["next_request"],done["waves"],second_ids)
        direct=[dict(task_id=p2["checks"][PUBLIC[2]]["task_id"],alternative=None,urls=[SHARED])]
    second=route(done["next_request"],done["waves"],second_ids,direct,dict(opts,anchors=[],max_fresh_reads=0))
    c2=second["round"]["collection"]
    assert c2["metrics"]["retained_page_reuses"]==1 and c2["metrics"]["reader_calls"]==0
    assert len(c2["review_items"])==1 and c2["review_items"][0]["task_id"]==second["checks"][PUBLIC[2]]["task_id"]
    assert c["pages"][0]["text_sha256"]==c2["pages"][0]["text_sha256"]
    done2=finish(second)
    # Reselect every reviewed check with no leads. Same-scope active context
    # may be reused, never treated as an externally resolved G2 check.
    both=route(done2["next_request"],done2["waves"],[*PUBLIC,*receipt_gate_ids(name)],[],dict(opts,anchors=[],max_fresh_reads=0))
    assert len(both["retained_wave_history"])==2
    assert all(both["checks"][cid]["route"]=="UNTRUSTED_CONTEXT_FOR_REVIEW" for cid in PUBLIC)
    assert all(both["checks"][cid]["active_context"] for cid in PUBLIC)
    assert len(tr.searches)==2 and tr.reads==[SHARED]
    return dict(search_calls=len(tr.searches),fresh_reads=len(tr.reads),
                selected_context_checks=len(c["review_items"])+len(c2["review_items"]),additional_retained_reads=0,
                retained_context_checks=sum(bool(both["checks"][cid]["active_context"]) for cid in PUBLIC),all_checks=len(checks),
                unresolved_checks=sum(not x["resolved"] for x in both["checks"].values()),receipt_line_gates=len(RECEIPT[name]),
                independent_gates=len(INDEPENDENT.get(name,())),out_of_scope_calls=sum(u!=SHARED for u in tr.reads),
                context_digest=c["pages"][0]["text_sha256"],
                **({"startup_gates":len(STARTUP[name])} if name in STARTUP else {}))

def evaluate(repeats=7):
    if type(repeats) is not int or not 1<=repeats<=30:raise ValueError("bounded repeat count required")
    fixture=json.loads(gzip.decompress(Path(__file__).with_name(FIXTURE).read_bytes()))
    assert fixture["source_sha"]==SOURCE_SHA
    assert set(fixture["cases"])==set(RECEIPT)-set(STARTUP)
    cases=[]
    for name,case in fixture["cases"].items():
        r=case["request"];raw=canonical(r);digest=sha256(raw).hexdigest()
        assert digest==case["exact_bytes_sha256"]
        timings={"reference":[],"workbench":[]}; arms={}
        for i in range(repeats):
            order=("reference","workbench") if i%2==0 else ("workbench","reference")
            for arm in order:
                start=process_time_ns()
                result=reference(name,r) if arm=="reference" else workbench(name,r,raw,digest)
                timings[arm].append(process_time_ns()-start)
                if arm in arms:assert arms[arm]==result
                arms[arm]=result
            assert arms["reference"]==arms["workbench"]
        for arm in arms:arms[arm]["median_cpu_ns"]=int(median(timings[arm]))
        cases.append(dict(fixture=name,request_sha256=digest,arms=arms))
    fields=[k for k,v in cases[0]["arms"]["reference"].items() if type(v) is int and k!="median_cpu_ns"]
    return dict(protocol="goal5_controlled_scoped_gb1_benchmark_v1",origin="FIXTURE",g2_source_sha=SOURCE_SHA,
                repeats=repeats,cases=cases,aggregate={arm:{k:sum(c["arms"][arm][k] for c in cases) for k in fields}
                  for arm in ("reference","workbench")},external_provider_calls=0,execution_authorized=False,
                real_world_improvement_proven=False,
                limitation="Matched explicit selected-check transport, exact body cache and unresolved check retention. Manual reference uses a minimal in-memory checklist, no validation/archive/CLI integrity equivalence; CPU times show local overhead, not measured human or live research time. All reviewed context remains unauthenticated; no actual comparative commercial evidence.")


def compare_entry_paths(repeats=7):
    """Match exactly the same scoped workflow, varying only API entry path."""
    import execution_workbench_gb1 as gb1
    from unittest.mock import patch
    if type(repeats) is not int or not 1<=repeats<=30:raise ValueError("bounded repeat count required")
    fixture=json.loads(gzip.decompress(Path(__file__).with_name(FIXTURE).read_bytes()))
    assert fixture["source_sha"]==SOURCE_SHA
    cases=[]
    for name,case in fixture["cases"].items():
        r=case["request"];raw=canonical(r);digest=sha256(raw).hexdigest()
        assert digest==case["exact_bytes_sha256"]
        timings={"task_id":[],"check_id":[]};counts={}
        for i in range(repeats):
            order=("task_id","check_id") if i%2==0 else ("check_id","task_id")
            outputs={}
            for arm in order:
                with patch.object(gb1,"prepare_checks",wraps=prepare_checks) as calls, patch(__name__+".prepare_checks",wraps=prepare_checks) as explicit_calls:
                    start=process_time_ns()
                    outputs[arm]=workbench(name,r,raw,digest,check_keyed=arm=="check_id")
                    timings[arm].append(process_time_ns()-start)
                    count=calls.call_count+explicit_calls.call_count
                    if arm in counts:assert counts[arm]==count
                    counts[arm]=count
            assert outputs["task_id"]==outputs["check_id"]==reference(name,r)
        assert counts=={"task_id":6,"check_id":4}
        cases.append(dict(fixture=name,request_sha256=digest,
            same_transport_and_gate_results=True,prepare_calls=counts,
            median_cpu_ns={arm:int(median(ns)) for arm,ns in timings.items()},
            transport=outputs["task_id"]))
    return dict(protocol="goal5_controlled_gb1_entry_path_benchmark_v1",origin="FIXTURE",g2_source_sha=SOURCE_SHA,
                repeats=repeats,cases=cases,prepare_calls_per_aggregate_pass={arm:sum(c["prepare_calls"][arm] for c in cases)
                    for arm in ("task_id","check_id")},external_provider_calls=0,execution_authorized=False,
                real_world_improvement_proven=False,
                limitation="Identical scoped workflow, exact synthetic inputs and matched context/gates. Counts and CPU show local preparation workload only. No human, actual research or commercial superiority demonstrated.")

def evaluate_current(repeats=7):
    """Compare current controlled paths, including individual startup gates."""
    import execution_workbench_gb1 as gb1
    from unittest.mock import patch
    if type(repeats) is not int or not 1<=repeats<=30:raise ValueError("bounded repeat count required")
    fixture=json.loads(gzip.decompress(Path(__file__).with_name(CURRENT_FIXTURE).read_bytes()))
    assert fixture["source_sha"]==CURRENT_SOURCE_SHA and set(fixture["cases"])==set(RECEIPT)
    arm_names=("reference","task_id","check_id");cases=[]
    for name,case in fixture["cases"].items():
        r=case["request"];raw=canonical(r);digest=sha256(raw).hexdigest()
        assert digest==case["exact_bytes_sha256"]
        timings={arm:[] for arm in arm_names};counts={}
        for i in range(repeats):
            order=arm_names[i%3:]+arm_names[:i%3]
            outputs={}
            for arm in order:
                with patch.object(gb1,"prepare_checks",wraps=prepare_checks) as calls, patch(__name__+".prepare_checks",wraps=prepare_checks) as explicit_calls:
                    t=process_time_ns()
                    outputs[arm]=(reference(name,r) if arm=="reference" else workbench(name,r,raw,digest,check_keyed=arm=="check_id"))
                    timings[arm].append(process_time_ns()-t)
                    count=calls.call_count+explicit_calls.call_count
                    if arm in counts:assert counts[arm]==count
                    counts[arm]=count
            assert outputs["reference"]==outputs["task_id"]==outputs["check_id"]
        assert counts=={"reference":0,"task_id":6,"check_id":4}
        cases.append(dict(fixture=name,request_sha256=digest,prepare_calls=counts,
                          transport=outputs["check_id"],median_cpu_ns={arm:int(median(v)) for arm,v in timings.items()}))
    numeric={k for c in cases for k,v in c["transport"].items() if type(v) is int}
    return dict(protocol="goal5_controlled_current_scoped_gb1_benchmark_v1",origin="FIXTURE",g2_source_sha=CURRENT_SOURCE_SHA,repeats=repeats,cases=cases,
                matched_transport={k:sum(c["transport"].get(k,0) for c in cases) for k in sorted(numeric)},
                prepare_calls_per_aggregate_pass={arm:sum(c["prepare_calls"][arm] for c in cases) for arm in arm_names},
                external_provider_calls=0,execution_authorized=False,real_world_improvement_proven=False,
                limitation="Exact controlled current request and scoped transport match; manual reference lacks integrity/archive workload. No semantic/receipt proof, human time or total actual research/sales gains are demonstrated.")

if __name__=="__main__":print(json.dumps(evaluate(),sort_keys=True,indent=2))
