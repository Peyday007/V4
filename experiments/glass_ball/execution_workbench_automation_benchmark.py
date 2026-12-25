"""Offline matched synthetic decision-path benchmark.

The reference is an independently coded competent indexed checklist, not a
timed human. It preserves prior decisions across batches in memory. The tested
workbench reopens its actual SQLite journal, revalidates its blueprint and
replays the exact history. Accordingly report extra local work, not fictitious
human-time, cash or superiority. No real source reads, contacts or provider.
"""
import json
from copy import deepcopy
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from unittest.mock import patch

import execution_workbench_automation as automation
from execution_workbench import build
from execution_intelligence import NOT_AUTHORIZED

# Each event: id, request, unit, alternative index, effect, exception gate.
# Statuses are predetermined independently of either implementation.
CASES=(
    ("Fixture equipment access","Maintenance teams","Time-bounded use","Reserve assigned asset","asset_condition",
     ((1,1,1,0,"ACKNOWLEDGED","UNKNOWN"),(2,1,1,0,"ACKNOWLEDGED",None),
      (3,2,1,0,"ACKNOWLEDGED",None),(2,1,1,0,"ACKNOWLEDGED",None),(4,3,2,1,"ACKNOWLEDGED",None)),
     ("GATE_HOLD","FIXTURE_ACKNOWLEDGED","DUPLICATE_UNIT_HOLD","EXACT_EVENT_REPLAY","FIXTURE_ACKNOWLEDGED")),
    ("Fixture document processing","Office teams","Validated extraction","Process assigned document","input_integrity",
     ((1,1,1,0,"NO_EFFECT",None),(2,1,1,0,"NO_EFFECT",None),(3,1,1,0,"ACKNOWLEDGED",None),
      (4,2,2,1,"AMBIGUOUS",None),(5,2,2,1,"ACKNOWLEDGED",None)),
     ("FIXTURE_NO_EFFECT","FIXTURE_NO_EFFECT","RETRY_LIMIT_HOLD","FIXTURE_AMBIGUOUS","RECONCILIATION_HOLD")),
    ("Fixture media licensing","Studio teams","Permitted entitlement","Record granted entitlement","rights_match",
     ((1,1,1,0,"ACKNOWLEDGED",None),(2,1,1,1,"ACKNOWLEDGED",None),(3,2,1,1,"ACKNOWLEDGED",None),
      (4,3,2,1,"ACKNOWLEDGED","FIXTURE_DENIED"),(4,3,2,1,"ACKNOWLEDGED","FIXTURE_DENIED")),
     ("FIXTURE_ACKNOWLEDGED","REQUEST_ID_CONFLICT","CROSS_ALTERNATIVE_UNIT_REVIEW","GATE_HOLD","EXACT_EVENT_REPLAY")),
    ("Fixture account setup","Operations teams","Assigned configuration","Complete assigned configuration","setup_quality",
     ((1,1,1,0,"ACKNOWLEDGED","UNKNOWN"),(2,1,1,0,"NO_EFFECT",None),(3,1,1,0,"ACKNOWLEDGED",None),
      (4,1,1,0,"ACKNOWLEDGED",None),(5,2,2,1,"ACKNOWLEDGED",None),(6,3,3,0,"ACKNOWLEDGED","UNKNOWN")),
     ("GATE_HOLD","FIXTURE_NO_EFFECT","FIXTURE_ACKNOWLEDGED","ALREADY_ACKNOWLEDGED","FIXTURE_ACKNOWLEDGED","GATE_HOLD")),
)
REVIEW={"REQUEST_ID_CONFLICT","CROSS_ALTERNATIVE_UNIT_REVIEW","DUPLICATE_UNIT_HOLD","GATE_HOLD",
        "RECONCILIATION_HOLD","FIXTURE_AMBIGUOUS","RETRY_LIMIT_HOLD"}


def _fixture(case):
    business,buyer,offer,action_name,special,events,expected=case
    req=dict(origin="FIXTURE",scope=dict(plan_id="automation-benchmark:"+business,business=business,buyer=buyer,
        offer=offer,geography="Synthetic only",channel="No transport",fulfillment="Fixture",payment="Not measured",
        objective="Compare exact safe local decision paths"),as_of="2026-12-25T13:00:00Z",
        findings=[],focus={"tooling":dict(question="Compare supplied paths",alternatives=["Path A","Path B"],
        decision="Review exact cohort results")})
    tid=next(t["task_id"] for t in build(req)["tasks"] if t["lever"]=="tooling")
    criteria=[dict(key="effect_reliability",question="Is the scoped effect performed exactly once?",
        matched_basis="Same assigned eligible unit and action",decision_consequence="Hold if unestablished")]
    action=dict(name=action_name,eligible_unit="One preassigned eligible unit",effect_identity="One exact scoped effect",
        additional_gates=[special])
    args=(req,[],tid,criteria,[],action)
    b=automation.prepare(*args)
    alts=[x["id"] for x in b["alternatives"]]
    rows=[]
    for n,r,u,a,e,g in events:
        gates=dict.fromkeys(b["required_gates"],"FIXTURE_PASS")
        if g is not None:gates[special]=g
        rows.append(dict(event_id=f"fixture_e{n}",request_id=f"fixture_r{r}",unit_id=f"fixture_u{u}",
                         operator_id="fixture_o",alternative_id=alts[a],gates=gates,fixture_effect=e))
    # Same exact inputs/restart boundaries for both reference and tool.
    batches=[rows[:2],rows[2:3],rows[3:]]
    # Assigned eligible population is independent of outcomes, including holds.
    assigned={"fixture_u1","fixture_u2"} | ({"fixture_u3"} if special=="setup_quality" else set())
    return args,b,batches,assigned,expected


class IndexedChecklist:
    """Independent competent manual-procedure reference, entirely local.

    It has exact event/request/unit indexes, gate checks, a two-attempt ceiling
    and persistent memory across batches; no deliberately naive rescan.
    """
    def __init__(self,blueprint):
        self.gates=set(blueprint["required_gates"])
        self.alts={a["id"] for a in blueprint["alternatives"]}
        self.events={};self.requests={};self.units={}
        self.visits=0;self.gate_values=0

    def batch(self,rows):
        trace=[]
        for row in rows:
            self.visits+=1
            event,request,unit=(row[k] for k in ("event_id","request_id","unit_id"))
            alternative=row["alternative_id"]
            intent=(unit,alternative,row["operator_id"])
            if alternative not in self.alts or set(row["gates"])!=self.gates:
                raise ValueError("wrong scope")
            self.gate_values+=len(row["gates"])
            passed=all(v=="FIXTURE_PASS" for v in row["gates"].values())
            attempted=False
            if event in self.events:
                original,review=self.events[event]
                if row!=original:raise ValueError("event changed")
                status="EXACT_EVENT_REPLAY"
            else:
                rec=self.requests.get(request)
                other=self.units.get(unit)
                if rec is not None and rec["intent"]!=intent:
                    status="REQUEST_ID_CONFLICT"
                elif other is not None and other!=request:
                    status=("DUPLICATE_UNIT_HOLD" if self.requests[other]["intent"][1]==alternative
                            else "CROSS_ALTERNATIVE_UNIT_REVIEW")
                else:
                    if rec is None:
                        rec=dict(intent=intent,attempts=0,last=None)
                        self.requests[request]=rec;self.units[unit]=request
                    if rec["last"]=="ACKNOWLEDGED":status="ALREADY_ACKNOWLEDGED"
                    elif rec["last"]=="AMBIGUOUS":status="RECONCILIATION_HOLD"
                    elif not passed:status="GATE_HOLD"
                    elif rec["attempts"]==2:status="RETRY_LIMIT_HOLD"
                    else:
                        rec["attempts"]+=1
                        rec["last"]=row["fixture_effect"]
                        status="FIXTURE_"+rec["last"];attempted=True
                review=status in REVIEW
                self.events[event]=(deepcopy(row),review)
            trace.append(dict(status=status,unit_id=unit,fixture_attempted=attempted,human_review_required=review))
        return trace


def _summarize(trace,expected,assigned,visits,gate_values,latency):
    # Check exact observed population and the full expected event sequence.
    observed={r["unit_id"] for r in trace}
    errors=sum(a!=b for a,b in zip((r["status"] for r in trace),expected))+abs(len(trace)-len(expected))
    errors+=len(assigned^observed)
    return dict(decision_errors=errors,units_observed=len(observed),attempts=sum(r["fixture_attempted"] for r in trace),
      human_review_flags=sum(r["human_review_required"] for r in trace),event_visits=visits,
      gate_values_present_in_visited_events=gate_values,local_median_batch_ms=round(median(latency)/1e6,6))


def evaluate(*,repeats=3):
    if type(repeats) is not int or not 1<=repeats<=10:raise ValueError("bounded repeats")
    cases=[]
    for case in CASES:
        args,b,batches,assigned,expected=_fixture(case)
        base_times=[];tool_times=[];combined_times=[];separate_totals=[]
        for _ in range(repeats):
            checklist=IndexedChecklist(b);base=[]
            work=[];visits=[];zero=True
            t_begin=len(tool_times)
            original=automation._reduce_fixture
            def observed(blueprint,scenario,**kwargs):
                # Count actual reducer inputs, not predicted quadratic cost.
                visits.extend(len(e["gates"]) for e in scenario["events"])
                return original(blueprint,scenario,**kwargs)
            with TemporaryDirectory() as d,patch.object(automation,"_reduce_fixture",side_effect=observed):
                path=Path(d)/"fixture.sqlite"
                for i,batch in enumerate(batches):
                    start=perf_counter_ns();base.extend(checklist.batch(batch));base_times.append(perf_counter_ns()-start)
                    sc=dict(protocol=automation.PROTOCOL,blueprint_fingerprint=b["blueprint_fingerprint"],events=batch)
                    start=perf_counter_ns()
                    r=automation.rehearse_persisted(path,*args,sc,initialize=i==0)
                    tool_times.append(perf_counter_ns()-start);work.extend(r["trace"])
                    zero &= r["external_effects"]==0 and r["execution_authorized"] is False
                separate_totals.append(sum(tool_times[t_begin:]))
                separate_visits=list(visits)
                prior_digest=r["history_fingerprint"]
                prior_count=r["recorded_event_count"]
                visits.clear()
                combined_events=[e for batch in batches for e in batch]
                # Existing transaction supports a batch; no additional journal
                # mechanism. Use ONLY when all inputs already exist and may
                # share one atomic failure boundary. No waiting/new approval.
                combined_scenario=dict(protocol=automation.PROTOCOL,blueprint_fingerprint=b["blueprint_fingerprint"],events=combined_events)
                start=perf_counter_ns()
                together=automation.rehearse_persisted(Path(d)/"joint.sqlite",*args,combined_scenario,initialize=True)
                combined_times.append(perf_counter_ns()-start)
                joint_visits=list(visits)
                zero &= together["external_effects"]==0 and together["execution_authorized"] is False
                exact_history=(together["history_fingerprint"]==prior_digest and together["recorded_event_count"]==prior_count
                    and together["pending_ambiguous_request_ids"]==r["pending_ambiguous_request_ids"]
                    and together["historical_review_event_ids"]==r["historical_review_event_ids"])
            assert zero
        result=dict(mechanism=case[0],eligible_units=len(assigned),incoming_events=sum(map(len,batches)),
            baseline=_summarize(base,expected,assigned,checklist.visits,checklist.gate_values,base_times),
            workbench=_summarize(work,expected,assigned,len(separate_visits),sum(separate_visits),tool_times),
            workbench_coalesced=_summarize(together["trace"],expected,assigned,len(joint_visits),sum(joint_visits),combined_times),
            coalesced_final_history_agreement=exact_history,external_effects=0)
        result["workbench"]["local_median_total_ms"]=round(median(separate_totals)/1e6,6)
        result["workbench_coalesced"]["local_median_total_ms"]=round(median(combined_times)/1e6,6)
        # Compare every receipt, including exact repeated IDs; no fabricated
        # terminal decisions or missing intermediate holds.
        result["coalesced_trace_agreement"]=together["trace"]==work
        result["exact_trace_agreement"]=all(all(x[k]==y[k] for k in ("status","unit_id","fixture_attempted","human_review_required"))
            for x,y in zip(base,work)) and len(base)==len(work)
        cases.append(result)
    return dict(protocol="goal5_matched_automation_fixture_benchmark_v1",cases=cases,repeats=repeats,
        comparison="In-memory indexed reference versus durable SQLite/replay; not real human effort or equal persistence latency",
        coalescing_limit="Already available same authorized fixture scope and one acceptable atomic failure boundary only; independent arrivals must revalidate and cannot wait for coalescing",
        actual_cash=None,actual_human_minutes=None,actual_superiority_proven=False,execution_authorized=False,
        authority=NOT_AUTHORIZED)

if __name__=="__main__":print(json.dumps(evaluate(),indent=2))
