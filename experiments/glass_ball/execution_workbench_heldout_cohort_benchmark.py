"""Predeclared independent synthetic cohort oracle versus a competent ledger checklist.
No real data, provider, business action, or evidence of causal superiority.
"""
import json
from copy import deepcopy
from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from statistics import median
from time import process_time_ns
from execution_intelligence import research_packet, experiment_packet
from execution_workbench_cohort import design, compare

ORACLE=Path(__file__).with_name("goal5_heldout_cohort_oracle_20261225.json")
# Independent definitions, no comparator internals reused by the checklist.
RULES={
    "paid_conversion":("gross_paid",True,None),
    "accepted_delivery":("accepted",True,"pending"),
    "nondelivery":("nondelivery",False,None),
    "customer_met":("met",True,"customer_unknown"),
    "customer_not_met":("not_met",False,"customer_unknown"),
    "reliability_failed":("failed",False,"reliability_unknown"),
    "complaints":("complaints",False,"complaint_unknown"),
    "human_minutes":("minutes",False,None),
}
def money(n):return str(Decimal(str(n)))
def pack(case):
    p=research_packet(case["scope"])
    e=experiment_packet(p,**case["experiment_options"])
    return p,e,deepcopy(case["design_options"])
def baseline_preassignment(case,assigned,options):
    ts=lambda x:datetime.fromisoformat(x.replace("Z","+00:00"))
    lock=ts(options["locked_at"]);start=ts(case["experiment_options"]["starts_at"])
    if lock>=start:raise ValueError("late lock")
    expected={u:a for a,us in assigned.items() for u in us}
    if len(expected)!=sum(map(len,assigned.values())):raise ValueError("duplicate unit")
    if len(options["assignments"])!=len(expected):raise ValueError("incomplete assignment")
    seen=set();ids={options["assignment_receipt_id"]};pairs=defaultdict(list)
    for r in options["assignments"]:
        u=r["unit_id"];a=r["arm"];refs=r["eligibility_receipt_ids"]
        if u in seen or a!=expected.get(u) or r["eligible"] is not True or ts(r["eligibility_checked_at"])>lock:
            raise ValueError("late/ineligible assignment")
        if not refs or len(refs)!=len(set(refs)) or ids.intersection(refs):raise ValueError("duplicate eligibility refs")
        seen.add(u);ids.update(refs);pairs[r["match_id"]].append((a,r["matched_basis"]))
    if any(len(group)!=2 or {a for a,_ in group}!={"control","variant"} or len({b for _,b in group})!=1 for group in pairs.values()):
        raise ValueError("unmatched assignment")
    return ids

def baseline(rows,case,assigned,observed_through,options=None):
    """One-pass validation/ledger aggregation, equal matched denominators.
    A competent conditional spreadsheet equivalent; not an authentication tool.
    """
    expected={u:a for a,us in assigned.items() for u in us}
    if observed_through!=case['observed_through'] or len(rows)!=len(expected):raise ValueError("cutoff/coverage")
    seen=set();receipts=baseline_preassignment(case,assigned,options or case["design_options"]);arms={}
    for a in assigned:
        arms[a]=dict(n=len(assigned[a]),settled=Decimal(0),refunds=Decimal(0),cost=Decimal(0),
            commitment=Decimal(0),refund_due=Decimal(0),gross=Decimal(0),gross_paid=0,cleared_paid=0,accepted=0,delivered=0,no_sale=0,unpaid=0,
            pending=0,nondelivery=0,met=0,not_met=0,customer_unknown=0,failed=0,
            reliability_unknown=0,complaints=0,complaint_unknown=0,breach=0,compliance_unknown=0,minutes=0)
    for r in rows:
        u=r["unit_id"];a=r["arm"]; ids=r["receipt_ids"]
        if u in seen or expected.get(u)!=a or r["complete"] is not True or not ids or len(set(ids))!=len(ids) or receipts.intersection(ids):raise ValueError("identity/coverage")
        seen.add(u);receipts.update(ids)
        gross,settled,refunds,cost,commitment,due=map(Decimal,(r["customer_payments"],r["settled_receipts"],
            r["paid_refunds"],r["paid_costs"],r["unpaid_cost_commitments"],r["outstanding_refund_obligations"]))
        if any(not x.is_finite() or x<0 for x in (gross,settled,refunds,cost,commitment,due)) or settled>gross:raise ValueError("amount")
        no=r["sale_status"]=="NO_SALE"; delivery=r["fulfillment_status"];customer=r["customer_outcome"]
        if ((r["sale_status"]=="PAID")!=(gross>0) or no!=(delivery=="NOT_APPLICABLE") or no!=(customer=="NOT_APPLICABLE") or
              (no and (refunds or due)) or (delivery=="NOT_DELIVERED" and customer=="MET")):raise ValueError("row inconsistency")
        t=arms[a]
        for k,x in (("gross",gross),("settled",settled),("refunds",refunds),("cost",cost),("commitment",commitment),("refund_due",due)):
            t[k]+=x
        for k,x in (("gross_paid",gross>0),("cleared_paid",settled>0),("accepted",delivery=="DELIVERED_ACCEPTED"),
            ("pending",delivery=="DELIVERED_PENDING"),("nondelivery",delivery=="NOT_DELIVERED"),("delivered",delivery.startswith("DELIVERED_")),("no_sale",no),("unpaid",r["sale_status"]=="UNPAID"),("met",customer=="MET"),
            ("not_met",customer=="NOT_MET"),("customer_unknown",customer=="UNKNOWN"),("failed",r["reliability"]=="FAILED"),
            ("reliability_unknown",r["reliability"]=="UNKNOWN"),("complaint_unknown",r["complaints"] is None),
            ("breach",r["compliance"]=="BREACH"),("compliance_unknown",r["compliance"]=="UNKNOWN")):
            t[k]+=int(x)
        t["complaints"]+=r["complaints"] or 0;t["minutes"]+=r["human_minutes"]
    for t in arms.values():
        t["cleared_net"]=t["settled"]-t["refunds"]-t["cost"]
        t["adjusted"]=t["cleared_net"]-t["commitment"]-t["refund_due"]
        if t["complaint_unknown"]:t["complaints"]=None
    c,v=arms["control"],arms["variant"];n=c["n"]
    delta=v["adjusted"]-c["adjusted"];guardrails={}
    for k,(field,higher,unknown) in RULES.items():
        if unknown and c[unknown]+v[unknown]:g="UNKNOWN_OUTCOMES"
        else:
            regression=(c[field]-v[field]) if higher else (v[field]-c[field])
            g="CONDITIONAL_REGRESSION" if Decimal(regression)>Decimal(str(next(x["maximum_regression_per_eligible"] for x in case["design_options"]["guardrails"] if x["metric"]==k)))*n else "CONDITIONAL_WITHIN_TOLERANCE"
        guardrails[k]=g
    cash=delta>=Decimal(str(case["design_options"]["minimum_effect"]))*n
    sample=n>=case["design_options"]["minimum_units_per_arm"]
    compliance=not any(t["breach"] or t["compliance_unknown"] for t in arms.values())
    compliant=all(g=="CONDITIONAL_WITHIN_TOLERANCE" for g in guardrails.values())
    aliases={"n":"eligible_count","settled":"settled_receipts","refunds":"paid_refunds","cost":"paid_costs",
        "commitment":"unpaid_cost_commitments","refund_due":"outstanding_refund_obligations","gross_paid":"paid_count",
        "cleared_paid":"cleared_payment_count","accepted":"accepted_delivery_count","pending":"delivery_pending_count",
        "nondelivery":"nondelivery_count","met":"customer_met_count","not_met":"customer_not_met_count",
        "customer_unknown":"customer_unknown_count","failed":"reliability_failed_count","reliability_unknown":"reliability_unknown_count",
        "complaints":"complaints","complaint_unknown":"complaints_unknown_count","breach":"compliance_breach_count",
        "compliance_unknown":"compliance_unknown_count","minutes":"human_minutes","cleared_net":"cleared_net_cash",
        "adjusted":"obligation_adjusted_net_cash","delivered":"delivered_count","no_sale":"no_sale_count",
        "unpaid":"unpaid_sale_count","gross":"customer_payments"}
    def summary(t):
        result={field:money(t[k]) if isinstance(t[k],Decimal) else t[k] for k,field in aliases.items()}
        result["adjusted_net_per_eligible_unit"]={"numerator":money(t["adjusted"]),"denominator":t["n"]}
        result["paid_conversion"]={"numerator":str(t["gross_paid"]),"denominator":t["n"]}
        return result
    return dict(arms={a:summary(t) for a,t in arms.items()},
        difference_variant_minus_control={"numerator":money(delta),"denominator":n},guardrail_expected_status=guardrails,
        conditional_cash_effect_met=cash,declared_minimum_sample_met=sample,conditional_compliance_met=compliance,
        conditional_practical_effect_met=cash and sample and compliance and compliant,
        guardrail_status="CONDITIONAL_WITHIN_TOLERANCE" if compliant else "CONDITIONAL_HOLD",
        conversion_basis="GROSS_CUSTOMER_PAYMENT",execution_authorized=False,best_proven=False,
        actual_receipts_authenticated=False,assignment_authenticated=False,commercial_failure_attributed=False)

def project(out,expected):
    result={k:out[k] for k in expected if k not in ("arms","guardrail_expected_status")}
    result["arms"]={a:{k:out["arms"][a][k] for k in fields} for a,fields in expected["arms"].items()}
    result["guardrail_expected_status"]={g["metric"]:g["status"] for g in out["guardrail_comparisons"]}
    return result

def refuses(fn):
    try:fn()
    except ValueError:return True
    return False

def controls(cases):
    def fixture(k):
        c=cases[k];p,e,opts=pack(c);d=design(p,e,**opts)
        return c,p,e,opts,d,deepcopy(c["records"])
    def check(k,mutation,*,cutoff=None):
        c,p,e,o,d,r=fixture(k);mutation(r)
        return refuses(lambda:compare(p,e,d,r,observed_through=cutoff or c["observed_through"]))
    results={}
    results["missing_unit"]=check("vibration_return",lambda r:r.pop())
    results["incomplete_unit"]=check("tactile_marker",lambda r:r[0].update(complete=False))
    results["duplicate_unit"]=check("braided_texture",lambda r:r.__setitem__(1,r[0]))
    results["wrong_arm"]=check("spatial_sequence",lambda r:r[0].update(arm="variant"))
    results["early_cutoff"]=check("tactile_marker",lambda r:None,cutoff=cases["tactile_marker"]["experiment_options"]["starts_at"])
    results["over_settled"]=check("tactile_marker",lambda r:r[0].update(customer_payments="59"))
    results["duplicate_receipt"]=check("braided_texture",lambda r:r[1].update(receipt_ids=r[0]["receipt_ids"]))
    c,p,e,o,d,r=fixture("vibration_return")
    results["preassignment_receipt_reuse"]=check("vibration_return",lambda r:r[0].update(receipt_ids=o["assignments"][0]["eligibility_receipt_ids"]))
    c,p,e,o,d,r=fixture("tactile_marker");late=deepcopy(o)
    late["assignments"][0]["eligibility_checked_at"]=e["starts_at"]
    results["late_assignment"]=refuses(lambda:design(p,e,**late))
    unpaired=deepcopy(o);unpaired["assignments"].pop()
    results["missing_pair"]=refuses(lambda:design(p,e,**unpaired))
    changed=deepcopy(d);changed["guardrails"][0]["maximum_regression_per_eligible"]="99"
    results["changed_design"]=refuses(lambda:compare(p,e,changed,r,observed_through=c["observed_through"]))
    without=deepcopy(o);without.pop("guardrails")
    out=compare(p,e,design(p,e,**without),r,observed_through=c["observed_through"])
    results["missing_predeclaration_hold"]=(out["guardrail_status"]=="NOT_PREDECLARED" and not out["conditional_practical_effect_met"]
        and all(out[k]==c["expected"][k] for k in ("conditional_cash_effect_met","declared_minimum_sample_met","conditional_compliance_met",
          "execution_authorized","best_proven","actual_receipts_authenticated","assignment_authenticated","commercial_failure_attributed")))
    # Extra defensive control, separately labeled from the fixed 12.
    results["additional_unknown_cost"]=check("tactile_marker",lambda r:r[0].update(paid_costs=None))
    return results

def evaluate(repeats=3):
    oracle=json.loads(ORACLE.read_text());cases={c["id"]:c for c in oracle["cases"]};results=[]
    for c in cases.values():
        p,e,o=pack(c); rows=c["records"];expected=c["expected"];bt=[];wt=[]
        for i in range(repeats):
            for arm in (("baseline","workbench") if i%2==0 else ("workbench","baseline")):
                now=process_time_ns()
                if arm=="baseline":
                    b=baseline(rows,c,e["assigned"],c["observed_through"]);bt.append(process_time_ns()-now)
                else:
                    w=project(compare(p,e,design(p,e,**o),rows,observed_through=c["observed_through"]),expected)
                    wt.append(process_time_ns()-now)
        results.append(dict(case=c["id"],expected=expected,baseline=b,workbench=w,baseline_exact=b==expected,
            workbench_exact=w==expected,units=len(rows),baseline_median_cpu_ms=median(bt)/1e6,workbench_median_cpu_ms=median(wt)/1e6))
    checks=controls(cases)
    return dict(protocol="goal5_independent_heldout_cohort_benchmark_v1",repeats=repeats,results=results,
        baseline_exact=sum(x["baseline_exact"] for x in results),workbench_exact=sum(x["workbench_exact"] for x in results),
        assigned_units=sum(x["units"] for x in results),negative_controls=checks,
        actual_superiority_proven=False,actual_cash=None,actual_human_minutes=None,execution_authorized=False)

if __name__=="__main__":print(json.dumps(evaluate(),indent=2))
