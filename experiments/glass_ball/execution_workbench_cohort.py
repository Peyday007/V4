"""Matched preassigned eligible-unit dry-run measurement, not outcome proof.

Extends existing execution_intelligence experiment and comparison arithmetic;
no provider, money movement, assignment randomization or receipt admission.
Receipt strings and pre-outcome timestamps are supplied, not authenticated.
"""
from collections import defaultdict
from decimal import Decimal, localcontext
import re

from execution_intelligence import (_amount, _fingerprint, _ids, _text, _time,
                                    experiment_packet, compare as base_compare, NOT_AUTHORIZED)
from execution_workbench import _fields

DESIGN_KEYS = ("currency", "eligible_unit", "eligibility_rule", "locked_at", "assignment_receipt_id",
               "assignments", "minimum_units_per_arm", "minimum_effect")
# All values use the complete preassigned eligible denominator, not buyers who
# convert or successful deliveries only. No default tolerance or best tactic.
GUARDRAIL_METRICS = {
    "paid_conversion": ("paid_count", "HIGHER", None),
    "accepted_delivery": ("accepted_delivery_count", "HIGHER", "delivery_pending_count"),
    "nondelivery": ("nondelivery_count", "LOWER", None),
    "customer_met": ("customer_met_count", "HIGHER", "customer_unknown_count"),
    "customer_not_met": ("customer_not_met_count", "LOWER", "customer_unknown_count"),
    "reliability_failed": ("reliability_failed_count", "LOWER", "reliability_unknown_count"),
    "complaints": ("complaints", "LOWER", "complaints_unknown_count"),
    "human_minutes": ("human_minutes", "LOWER", None),
}
ROW_KEYS = ("unit_id", "arm", "complete", "sale_status", "fulfillment_status", "customer_outcome",
            "compliance", "reliability", "complaints", "settled_receipts", "paid_refunds", "paid_costs",
            "unpaid_cost_commitments", "outstanding_refund_obligations", "human_minutes", "receipt_ids")


def design(packet, experiment, *, currency, eligible_unit, eligibility_rule, locked_at, assignment_receipt_id,
           assignments, minimum_units_per_arm, minimum_effect, guardrails=None, conversion_basis=None):
    keys = ("lever", "control", "variant", "assigned", "starts_at", "closes_at")
    if experiment != experiment_packet(packet, **{k:experiment[k] for k in keys}):
        raise ValueError("exact existing experiment required")
    if not isinstance(currency,str) or not re.fullmatch("[A-Z]{3}",currency):
        raise ValueError("explicit currency code required")
    _text(eligible_unit); _text(eligibility_rule)
    lock = _time(locked_at)
    if lock >= _time(experiment["starts_at"]):
        raise ValueError("assignment locked before observation starts")
    if type(minimum_units_per_arm) is not int or minimum_units_per_arm < 1:
        raise ValueError("positive predeclared minimum sample required")
    if not isinstance(minimum_effect,str) or _amount(minimum_effect) <= 0:
        raise ValueError("positive practical effect in currency per eligible unit required")
    expected = {u:a for a,units in experiment["assigned"].items() for u in units}
    if not isinstance(assignments,list) or len(assignments) != len(expected) or len(assignments) > 10000:
        raise ValueError("complete preassigned eligible population required")
    used = set(_ids([assignment_receipt_id]))
    seen=set(); pairs=defaultdict(list)
    for row in assignments:
        _fields(row, ("unit_id","arm","match_id","eligible","eligibility_checked_at","eligibility_receipt_ids","matched_basis"))
        unit = _ids([row["unit_id"]])[0]; group = _ids([row["match_id"]])[0]
        if (unit in seen or expected.get(unit) != row["arm"] or row["eligible"] is not True
                or _time(row["eligibility_checked_at"]) > lock):
            raise ValueError("eligibility and arm fixed before outcomes for every assigned unit")
        seen.add(unit)
        ids=_ids(row["eligibility_receipt_ids"])
        if not ids or len(set(ids)) != len(ids) or used.intersection(ids):
            raise ValueError("distinct eligibility and assignment receipt references required")
        used.update(ids)
        pairs[group].append((row["arm"],_text(row["matched_basis"])))
    if any(len(entries)!=2 or {a for a,_ in entries}!={"control","variant"} or
           len({b for _,b in entries})!=1 for entries in pairs.values()):
        raise ValueError("exact declared one-to-one matched pairs required")
    if guardrails is not None:
        if not isinstance(guardrails,list) or not 1<=len(guardrails)<=len(GUARDRAIL_METRICS):
            raise ValueError("bounded explicit predeclared tolerances required")
        seen_metrics=set()
        for g in guardrails:
            _fields(g,("metric","maximum_regression_per_eligible"))
            key=g["metric"];value=g["maximum_regression_per_eligible"]
            if key not in GUARDRAIL_METRICS or key in seen_metrics or not isinstance(value,str):
                raise ValueError("unique explicit metric and decimal tolerance required")
            tolerance=_amount(value)
            if key not in ("complaints","human_minutes") and tolerance>1:
                raise ValueError("rate regression tolerance must be within zero to one")
            seen_metrics.add(key)
    result={"protocol":"goal5_matched_cohort_design_v1","experiment_fingerprint":experiment["experiment_fingerprint"],
            "currency":currency,"eligible_unit":eligible_unit,"eligibility_rule":eligibility_rule,
            "locked_at":locked_at,"assignment_receipt_id":assignment_receipt_id,"assignments":assignments,
            "minimum_units_per_arm":minimum_units_per_arm,"minimum_effect":minimum_effect,
            "assignment_authenticated":False,"execution_authorized":False,"authority":NOT_AUTHORIZED}
    if guardrails is not None:
        result.update(protocol="goal5_matched_cohort_design_v2",guardrails=guardrails)
    if conversion_basis is not None:
        if conversion_basis!="GROSS_CUSTOMER_PAYMENT":
            raise ValueError("explicit gross customer payment conversion basis required")
        result.update(protocol="goal5_matched_cohort_design_v3",conversion_basis=conversion_basis)
    return dict(result,design_fingerprint=_fingerprint(result))


def _ratio(numerator, denominator):
    return {"numerator":format(numerator,"f"),"denominator":denominator}


def validate_design(packet, experiment, cohort):
    """Rebuild exact supplied design; no authentication is implied."""
    options={k:cohort[k] for k in DESIGN_KEYS}
    if "guardrails" in cohort:options["guardrails"]=cohort["guardrails"]
    if "conversion_basis" in cohort:options["conversion_basis"]=cohort["conversion_basis"]
    if cohort != design(packet,experiment,**options):
        raise ValueError("changed cohort design")
    return cohort


def _validate_record(row, gross_conversion, initial_refs):
    """Shared complete-row validation; assignment and coverage checked by callers."""
    money=("settled_receipts","paid_refunds","paid_costs","unpaid_cost_commitments","outstanding_refund_obligations")
    _fields(row,ROW_KEYS+(("customer_payments",) if gross_conversion else ()))
    if row["complete"] is not True:
        raise ValueError("incomplete observation is not a zero cash row")
    arm=row["arm"]
    if arm not in ("control","variant"):
        raise ValueError("unknown arm")
    sale=row["sale_status"]; delivery=row["fulfillment_status"]; customer=row["customer_outcome"]
    compliance=row["compliance"]; reliability=row["reliability"]
    if (sale not in ("NO_SALE","UNPAID","PAID") or
        delivery not in ("NOT_APPLICABLE","NOT_DELIVERED","DELIVERED_ACCEPTED","DELIVERED_REJECTED","DELIVERED_PENDING") or
        customer not in ("NOT_APPLICABLE","MET","NOT_MET","UNKNOWN") or
        compliance not in ("MET","BREACH","UNKNOWN") or reliability not in ("MET","FAILED","UNKNOWN")):
        raise ValueError("explicit outcome classification required")
    m={k:_amount(row[k]) for k in money}
    paid=_amount(row["customer_payments"]) if gross_conversion else m["settled_receipts"]
    if m["settled_receipts"]>paid:
        raise ValueError("cleared receipts cannot exceed gross unit customer payments")
    if ((sale=="PAID") != (paid>0) or
        (sale=="NO_SALE") != (delivery=="NOT_APPLICABLE") or
        (sale=="NO_SALE") != (customer=="NOT_APPLICABLE") or
        (sale=="NO_SALE" and (m["paid_refunds"] or m["outstanding_refund_obligations"])) or
        (delivery=="NOT_DELIVERED" and customer=="MET")):
        raise ValueError("inconsistent sale, settled funds or customer outcome")
    complaints=row["complaints"]
    if complaints is not None and (type(complaints) is not int or complaints<0):
        raise ValueError("explicit complaint count or unknown required")
    ids=_ids(row["receipt_ids"])
    if initial_refs.intersection(ids):
        raise ValueError("outcome receipt cannot reuse preassignment receipt")
    if type(row["human_minutes"]) is not int or row["human_minutes"]<0:
        raise ValueError("nonnegative human minutes required")
    if not ids or len(set(ids))!=len(ids):
        raise ValueError("unique outcome receipt IDs required")
    return m,paid,ids


def compare(packet, experiment, cohort, records, *, observed_through):
    validate_design(packet,experiment,cohort)
    if not isinstance(records,list):
        raise ValueError("explicit complete outcome records required")
    gross_conversion=cohort.get("conversion_basis")=="GROSS_CUSTOMER_PAYMENT"
    initial_refs={cohort["assignment_receipt_id"],*(i for a in cohort["assignments"] for i in a["eligibility_receipt_ids"])}
    projected=[]
    extras={a:{"paid_costs":Decimal(0),"unpaid_cost_commitments":Decimal(0),"outstanding_refund_obligations":Decimal(0),
               "no_sale_count":0,"unpaid_sale_count":0,"nondelivery_count":0,"accepted_delivery_count":0,"delivery_pending_count":0,
               "customer_met_count":0,"customer_not_met_count":0,"customer_unknown_count":0,
               "compliance_breach_count":0,"compliance_unknown_count":0,"reliability_failed_count":0,
               "reliability_unknown_count":0,"complaints":0,"complaints_unknown_count":0}
            for a in ("control","variant")}
    if gross_conversion:
        for t in extras.values():t.update(customer_payments=Decimal(0),paid_customer_count=0)
    with localcontext() as ctx:
        ctx.prec=40
        for row in records:
            m,paid,ids=_validate_record(row,gross_conversion,initial_refs)
            arm=row["arm"];sale=row["sale_status"];delivery=row["fulfillment_status"]
            customer=row["customer_outcome"];compliance=row["compliance"];reliability=row["reliability"]
            complaints=row["complaints"]
            # Existing comparator owns all assigned unit, arm, amount, unique
            # outcome/allocated cost reference and common cutoff validation.
            projected.append({"unit_id":row["unit_id"],"arm":arm,"eligible":True,
                              "delivered":delivery.startswith("DELIVERED_"),"settled_receipts":row["settled_receipts"],
                              "refunds":row["paid_refunds"],
                              "incurred_costs":str(m["paid_costs"]+m["unpaid_cost_commitments"]),
                              "human_minutes":row["human_minutes"],"receipt_ids":ids})
            t=extras[arm]
            if gross_conversion:
                t["customer_payments"]+=paid
                t["paid_customer_count"]+=int(paid>0)
            for k in ("paid_costs","unpaid_cost_commitments","outstanding_refund_obligations"):t[k]+=m[k]
            for k,match in (("no_sale_count",sale=="NO_SALE"),("unpaid_sale_count",sale=="UNPAID"),
                            ("nondelivery_count",delivery=="NOT_DELIVERED"),("accepted_delivery_count",delivery=="DELIVERED_ACCEPTED"),
                            ("delivery_pending_count",delivery=="DELIVERED_PENDING"),
                            ("customer_met_count",customer=="MET"),("customer_not_met_count",customer=="NOT_MET"),
                            ("customer_unknown_count",customer=="UNKNOWN"),("compliance_breach_count",compliance=="BREACH"),
                            ("compliance_unknown_count",compliance=="UNKNOWN"),("reliability_failed_count",reliability=="FAILED"),
                            ("reliability_unknown_count",reliability=="UNKNOWN"),("complaints_unknown_count",complaints is None)):
                t[k]+=int(match)
            t["complaints"]+=complaints or 0
        base=base_compare(packet,experiment,projected,observed_through=observed_through)
        arms={}; net={}
        for arm,t in extras.items():
            b=base["arms"][arm]
            receipts=Decimal(b["settled_receipts"]); refunds=Decimal(b["refunds"])
            cash=receipts-refunds-t["paid_costs"]
            adjusted=cash-t["unpaid_cost_commitments"]-t["outstanding_refund_obligations"]
            net[arm]=adjusted
            n=b["assigned_count"]
            result={k:format(x,"f") if isinstance(x,Decimal) else x for k,x in t.items()}
            if t["complaints_unknown_count"]:result["complaints"]=None
            paid_count=t["paid_customer_count"] if gross_conversion else b["paid_count"]
            arms[arm]={**result,"eligible_count":n,"paid_count":paid_count,"cleared_payment_count":b["paid_count"],"delivered_count":b["delivered_count"],
                       "settled_receipts":format(receipts,"f"),"paid_refunds":format(refunds,"f"),
                       "cleared_net_cash":format(cash,"f"),"obligation_adjusted_net_cash":format(adjusted,"f"),
                       "adjusted_net_per_eligible_unit":_ratio(adjusted,n),"human_minutes":b["human_minutes"],
                       "paid_conversion":_ratio(Decimal(paid_count),n)}
        n=arms["control"]["eligible_count"] # design guarantees equal matched population.
        difference=net["variant"]-net["control"]
        effect=Decimal(cohort["minimum_effect"])*n
        rules={r["metric"]:r for r in cohort.get("guardrails",[])}
        guardrail_comparisons=[]
        for metric,(field,direction,unknown_field) in GUARDRAIL_METRICS.items():
            control,variant=arms["control"],arms["variant"]
            unknown=(control[unknown_field]+variant[unknown_field]) if unknown_field else 0
            delta=None if unknown else Decimal(variant[field])-Decimal(control[field])
            bound=rules.get(metric)
            if unknown:status="UNKNOWN_OUTCOMES"
            elif bound is None:status="NOT_PREDECLARED"
            else:
                regression=-delta if direction=="HIGHER" else delta
                status=("CONDITIONAL_REGRESSION" if regression>_amount(bound["maximum_regression_per_eligible"])*n
                        else "CONDITIONAL_WITHIN_TOLERANCE")
            guardrail_comparisons.append(dict(metric=metric,direction=direction,control=control[field],variant=variant[field],
                eligible_units_per_arm=n,unknown_count=unknown,predeclared_tolerance=bound,
                difference_variant_minus_control=None if delta is None else _ratio(delta,n),status=status))
        compliance_met=all(not a["compliance_breach_count"] and not a["compliance_unknown_count"] for a in arms.values())
        full_guards=len(rules)==len(GUARDRAIL_METRICS)
        guards_met=full_guards and all(g["status"]=="CONDITIONAL_WITHIN_TOLERANCE" for g in guardrail_comparisons)
        cash_met=difference>=effect
        sample_met=n>=cohort["minimum_units_per_arm"]
        return {"protocol":"goal5_matched_cohort_comparison_v3" if gross_conversion else "goal5_matched_cohort_comparison_v2",
                "conversion_basis":"GROSS_CUSTOMER_PAYMENT" if gross_conversion else "SETTLED_RECEIPT_PROXY",
                "design_fingerprint":cohort["design_fingerprint"],
                "records_fingerprint":_fingerprint(records),"currency":cohort["currency"],"arms":arms,
                "observed_through":observed_through,"difference_variant_minus_control":_ratio(difference,n),
                "declared_minimum_sample_met":sample_met,
                "conditional_cash_effect_met":cash_met,
                "guardrail_comparisons":guardrail_comparisons,
                "guardrail_status":("NOT_PREDECLARED" if not rules else "INCOMPLETE_PREDECLARATION" if not full_guards
                                    else "CONDITIONAL_WITHIN_TOLERANCE" if guards_met else "CONDITIONAL_HOLD"),
                "conditional_compliance_met":compliance_met,
                "conditional_practical_effect_met":cash_met and sample_met and compliance_met and guards_met,
                "actual_receipts_authenticated":False,"assignment_authenticated":False,
                "best_proven":False,"commercial_failure_attributed":False,"execution_authorized":False,"authority":NOT_AUTHORIZED,
                "limitations":"Supplied allocation, eligibility, dates, arithmetic, full costs, refund obligations and outcomes are not independently authenticated; no causal or statistical superiority. Practical-effect arithmetic requires cash, sample, both-arm compliance and all predeclared guardrails. Only v3 predeclares separate gross-paid conversion; older designs use settled receipts as a conversion proxy, not real paid conversion. Shared costs must be allocated once with disjoint receipt references. G3 must verify real events and observation completeness."}
