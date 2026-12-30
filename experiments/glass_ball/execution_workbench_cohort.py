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

# Shared vocabulary for complete records and untrusted partial assertions.
MONEY_FIELDS = ("settled_receipts","paid_refunds","paid_costs","unpaid_cost_commitments","outstanding_refund_obligations")
OUTCOME_ENUMS = {
    "sale_status": ("NO_SALE","UNPAID","PAID"),
    "fulfillment_status": ("NOT_APPLICABLE","NOT_DELIVERED","DELIVERED_ACCEPTED","DELIVERED_REJECTED","DELIVERED_PENDING"),
    "customer_outcome": ("NOT_APPLICABLE","MET","NOT_MET","UNKNOWN"),
    "compliance": ("MET","BREACH","UNKNOWN"),
    "reliability": ("MET","FAILED","UNKNOWN"),
}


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
    money=MONEY_FIELDS
    _fields(row,ROW_KEYS+(("customer_payments",) if gross_conversion else ()))
    if row["complete"] is not True:
        raise ValueError("incomplete observation is not a zero cash row")
    arm=row["arm"]
    if arm not in ("control","variant"):
        raise ValueError("unknown arm")
    sale=row["sale_status"]; delivery=row["fulfillment_status"]; customer=row["customer_outcome"]
    compliance=row["compliance"]; reliability=row["reliability"]
    if any(row[field] not in values for field,values in OUTCOME_ENUMS.items()):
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


def _paired_cash_diagnostics(cohort,comparison,units):
    """Descriptive sensitivity of exact declared matched pairs, never inference.

    Called only after the existing complete eligible-population comparator has
    accepted every unit, unique receipt scope, and common cutoff. The omission
    calculation does not drop any record from the actual cohort comparison.
    """
    grouped=defaultdict(dict)
    for row in cohort["assignments"]:
        grouped[row["match_id"]][row["arm"]]=units[row["unit_id"]]
    pairs=[];deltas=[];cleared_deltas=[]
    for mid,matched in sorted(grouped.items()):
        c,v=matched["control"],matched["variant"]
        delta=Decimal(v["obligation_adjusted_net_cash"])-Decimal(c["obligation_adjusted_net_cash"])
        cleared=Decimal(v["cleared_net_cash"])-Decimal(c["cleared_net_cash"])
        deltas.append(delta);cleared_deltas.append(cleared)
        pairs.append(dict(match_id=mid,control=c,variant=v,cleared_cash_delta=format(cleared,"f"),
                          obligation_adjusted_delta=format(delta,"f")))
    n=len(deltas);total=sum(deltas,Decimal(0));cleared_total=sum(cleared_deltas,Decimal(0))
    if (n!=comparison["difference_variant_minus_control"]["denominator"]
            or total!=Decimal(comparison["difference_variant_minus_control"]["numerator"])
            or cleared_total!=Decimal(comparison["arms"]["variant"]["cleared_net_cash"])
                             -Decimal(comparison["arms"]["control"]["cleared_net_cash"])):
        raise ValueError("paired arithmetic inconsistent with complete population totals")
    effect=Decimal(cohort["minimum_effect"]);ordered=sorted(deltas)
    median=_ratio(ordered[n//2],1) if n%2 else _ratio(ordered[n//2-1]+ordered[n//2],2)
    omission=None
    if n>1:
        remaining=n-1;threshold=effect*remaining
        minimum=total-ordered[-1];maximum=total-ordered[0]
        omission=dict(remaining_pair_count=remaining,minimum_difference=_ratio(minimum,remaining),
                      maximum_difference=_ratio(maximum,remaining),
                      minimum_omission_match_ids=[p["match_id"] for p,d in zip(pairs,deltas) if d==ordered[-1]],
                      maximum_omission_match_ids=[p["match_id"] for p,d in zip(pairs,deltas) if d==ordered[0]],
                      omissions_meeting_declared_effect=sum(total-d>=threshold for d in deltas),
                      all_remaining_meet_declared_effect=minimum>=threshold)
    result=dict(protocol="goal5_untrusted_paired_cash_diagnostics_v1",
        design_fingerprint=comparison["design_fingerprint"],records_fingerprint=comparison["records_fingerprint"],
        currency=comparison["currency"],pair_count=n,pairs=pairs,
        total_obligation_adjusted_delta=format(total,"f"),total_cleared_cash_delta=format(cleared_total,"f"),
        obligation_adjusted_mean_difference=_ratio(total,n),median_pair_difference=median,
        minimum_pair_difference=format(ordered[0],"f"),maximum_pair_difference=format(ordered[-1],"f"),
        declared_minimum_effect=cohort["minimum_effect"],positive_pairs=sum(d>0 for d in deltas),
        negative_pairs=sum(d<0 for d in deltas),zero_pairs=sum(d==0 for d in deltas),
        pairs_meeting_declared_effect=sum(d>=effect for d in deltas),leave_one_pair_out=omission,
        actual_receipts_authenticated=False,assignment_authenticated=False,statistical_superiority_proven=False,
        best_proven=False,execution_authorized=False,authority=NOT_AUTHORIZED,
        limitations="Descriptive arithmetic for supplied declared matches; not causal inference, a significance test, "
                    "sample adequacy, or a new decision gate. Leave-one-pair-out applies ONLY to diagnostic "
                    "adjusted net cash, never changes the full eligible population or other guardrails, and does "
                    "not establish robustness, independence, or permission. No pair can be omitted from actual comparison.")
    return dict(result,diagnostics_fingerprint=_fingerprint(result))


# A supplied complete monetary record can still declare unknown categorical
# outcomes. Keep the same all-eligible denominator and route those exact
# fields separately; one customer-outcome assertion serves two guardrails.
_OUTCOME_RECOVERY_FIELDS=(
    ("fulfillment_status","DELIVERED_PENDING",("accepted_delivery",),
     "Independently verify delivery acceptance/rejection through the common cutoff; retain pending if unresolved."),
    ("customer_outcome","UNKNOWN",("customer_met","customer_not_met"),
     "Independently verify the exact customer outcome through the common cutoff; retain unknown if unresolved."),
    ("compliance","UNKNOWN",(),
     "Independently verify the exact scoped compliance outcome through the common cutoff; unknown is not compliance."),
    ("reliability","UNKNOWN",("reliability_failed",),
     "Independently verify reliability or failure through the common cutoff; retain unknown if unresolved."),
    ("complaints",None,("complaints",),
     "Independently establish complaint count and completeness through the common cutoff; absence is not zero."),
)

def _unresolved_outcome_recovery(cohort, records, observed_through, *, records_fingerprint=None,
                                  record_fingerprints=None):
    """Private projection from already validated exact eligible-unit rows.

    G3 may have supplied only some complete rows; missing rows remain missing,
    and counts are explicitly limited to supplied rows. Never impute a field
    from a receipt ID or change an existing comparison/hold decision.
    """
    by_unit={row["unit_id"]:row for row in records}
    tasks=[];missing=[]
    counts={field:0 for field,_,_,_ in _OUTCOME_RECOVERY_FIELDS}
    metrics={name:0 for name in GUARDRAIL_METRICS}
    for assignment in cohort["assignments"]:
        uid=assignment["unit_id"]
        row=by_unit.get(uid)
        if row is None:
            missing.append(uid);continue
        unresolved=[]
        for field,unknown,affected,requirement in _OUTCOME_RECOVERY_FIELDS:
            if row[field]!=unknown:continue
            counts[field]+=1
            for name in affected:metrics[name]+=1
            unresolved.append(dict(field=field,declared_value=unknown,
                affected_guardrails=list(affected),affects_compliance_gate=field=="compliance",
                required_evidence=requirement,
                independently_verified=False))
        if not unresolved:continue
        scope=dict(unit_id=uid,arm=assignment["arm"],match_id=assignment["match_id"],
            assignment_fingerprint=_fingerprint(assignment),
            record_fingerprint=record_fingerprints[uid] if record_fingerprints is not None else _fingerprint(row),
            row_receipt_ids=list(row["receipt_ids"]),row_receipts_prove_fields=False,
            observed_through=observed_through,unresolved_fields=unresolved)
        tasks.append(dict(action="REVIEW_EXACT_UNRESOLVED_OUTCOME_FIELDS",scope=scope,
            task_id=_fingerprint({"design_fingerprint":cohort["design_fingerprint"],"scope":scope})))
    result=dict(protocol="goal5_untrusted_unresolved_outcome_recovery_v1",
        design_fingerprint=cohort["design_fingerprint"],
        records_fingerprint=records_fingerprint if records_fingerprint is not None else _fingerprint(records),
        observed_through=observed_through,eligible_count=len(cohort["assignments"]),
        supplied_record_count=len(records),missing_record_unit_ids=missing,
        unresolved_field_count=sum(counts.values()),supplied_record_unresolved_field_counts=counts,
        supplied_record_guardrail_unknown_counts=metrics,tasks=tasks,
        actual_receipts_authenticated=False,assignment_authenticated=False,best_proven=False,
        execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Exact unresolved declarations in supplied validated records only. Missing records retain their original "
                   "completion work; known failures and breaches remain known adverse declarations, not unknown. "
                   "Row receipt IDs are contextual references, not field-level proof. No assignment, outcome, "
                   "new tolerance, completeness, commercial superiority or action is established.")
    return dict(result,recovery_fingerprint=_fingerprint(result))


def _guardrail_sensitivity(comparison, extras, forced_customer_not_met):
    """Exact per-metric completion ranges; never relax existing decisions.

    Binary unknowns can contribute zero or one; complaint counts have no
    declared upper cap. Each range is marginal, not a joint feasible outcome.
    """
    n=comparison["arms"]["control"]["eligible_count"]
    metrics=[]
    for g in comparison["guardrail_comparisons"]:
        metric=g["metric"]
        field,direction,unknown_field=GUARDRAIL_METRICS[metric]
        bounds={}
        for arm in ("control","variant"):
            t=extras[arm]
            known=int(t["complaints"] if metric=="complaints" else comparison["arms"][arm][field])
            unknown=t[unknown_field] if unknown_field else 0
            upper=None if metric=="complaints" and unknown else known+unknown
            if metric=="customer_met":
                upper-=forced_customer_not_met[arm]
            elif metric=="customer_not_met":
                known+=forced_customer_not_met[arm]
            bounds[arm]=(known,upper)
        c,v=bounds["control"],bounds["variant"]
        lo=None if c[1] is None else v[0]-c[1]
        hi=None if v[1] is None else v[1]-c[0]
        rlo,rhi=(lo,hi) if direction=="LOWER" else (
            None if hi is None else -hi,None if lo is None else -lo)
        rule=g["predeclared_tolerance"]
        if rule is None:
            status="NO_DECLARED_TOLERANCE"
        else:
            threshold=_amount(rule["maximum_regression_per_eligible"])*n
            if rlo is not None and rlo>threshold:
                status="SUPPLIED_CONTEXT_ALWAYS_REGRESSION"
            elif rhi is not None and rhi<=threshold:
                status="SUPPLIED_CONTEXT_ALWAYS_WITHIN_TOLERANCE"
            else:
                status="DECISION_SENSITIVE_UNKNOWN"
        def ratio(x):return None if x is None else _ratio(Decimal(x),n)
        metrics.append(dict(metric=metric,direction=direction,
            unknown_count=g["unknown_count"],status=status,
            existing_status=g["status"],predeclared_tolerance=None if rule is None else dict(rule),
            arm_count_bounds={a:dict(lower=b[0],upper=b[1]) for a,b in bounds.items()},
            difference_lower=ratio(lo),difference_upper=ratio(hi),
            regression_lower=ratio(rlo),regression_upper=ratio(rhi)))
    r=dict(protocol="goal5_untrusted_guardrail_sensitivity_v1",
        design_fingerprint=comparison["design_fingerprint"],
        records_fingerprint=comparison["records_fingerprint"],
        eligible_units_per_arm=n,metrics=metrics,
        actual_receipts_authenticated=False,assignment_authenticated=False,
        best_proven=False,execution_authorized=False,authority=NOT_AUTHORIZED,
        limitations="Marginal exact completion bounds conditional on unchanged other supplied fields, not authenticated evidence or joint feasibility. "
                    "Null endpoints are unbounded; all original holds, unknowns and review obligations remain. "
                    "No new tolerances, imputation, permission or commercial superiority.")
    return dict(r,sensitivity_fingerprint=_fingerprint(r))


def _guardrail_sensitivity_from_checked_comparison(comparison,records):
    """Reuse a checked full-population comparison, without replaying it.

    Only the two missing summary counts are projected from the same accepted
    rows. This private path must not be called on held/partial comparisons.
    """
    n=comparison["arms"]["control"]["eligible_count"]
    if (comparison["records_fingerprint"]!=_fingerprint(records)
            or comparison["arms"]["variant"]["eligible_count"]!=n
            or len(records)!=2*n):
        raise ValueError("exact checked full eligible population required")
    extras={a:dict(comparison["arms"][a],complaints=0) for a in ("control","variant")}
    forced={a:0 for a in extras}
    for row in records:
        arm=row["arm"]
        extras[arm]["complaints"]+=row["complaints"] or 0
        forced[arm]+=int(row["customer_outcome"]=="UNKNOWN" and row["fulfillment_status"]=="NOT_DELIVERED")
    with localcontext() as ctx:
        ctx.prec=40
        return _guardrail_sensitivity(comparison,extras,forced)


def compare(packet, experiment, cohort, records, *, observed_through, include_paired_diagnostics=False,
            include_unresolved_outcome_recovery=False,include_guardrail_sensitivity=False):
    validate_design(packet,experiment,cohort)
    if type(include_paired_diagnostics) is not bool:
        raise ValueError("explicit boolean paired diagnostics option required")
    if type(include_unresolved_outcome_recovery) is not bool:
        raise ValueError("explicit boolean unresolved outcome recovery option required")
    if type(include_guardrail_sensitivity) is not bool:
        raise ValueError("explicit boolean guardrail sensitivity option required")
    if not isinstance(records,list):
        raise ValueError("explicit complete outcome records required")
    gross_conversion=cohort.get("conversion_basis")=="GROSS_CUSTOMER_PAYMENT"
    initial_refs={cohort["assignment_receipt_id"],*(i for a in cohort["assignments"] for i in a["eligibility_receipt_ids"])}
    projected=[];paired_units={}
    forced_customer_not_met={"control":0,"variant":0}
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
            if include_guardrail_sensitivity and customer=="UNKNOWN" and delivery=="NOT_DELIVERED":
                forced_customer_not_met[arm]+=1
            # Existing comparator owns all assigned unit, arm, amount, unique
            # outcome/allocated cost reference and common cutoff validation.
            projected.append({"unit_id":row["unit_id"],"arm":arm,"eligible":True,
                              "delivered":delivery.startswith("DELIVERED_"),"settled_receipts":row["settled_receipts"],
                              "refunds":row["paid_refunds"],
                              "incurred_costs":str(m["paid_costs"]+m["unpaid_cost_commitments"]),
                              "human_minutes":row["human_minutes"],"receipt_ids":ids})
            if include_paired_diagnostics:
                cash=m["settled_receipts"]-m["paid_refunds"]-m["paid_costs"]
                adjusted=cash-m["unpaid_cost_commitments"]-m["outstanding_refund_obligations"]
                unit=_ids([row["unit_id"]])[0]
                paired_units[unit]=dict(unit_id=unit,row_fingerprint=_fingerprint(row),
                    **{k:format(x,"f") for k,x in m.items()},
                    customer_payments=format(paid,"f") if gross_conversion else None,
                    cleared_net_cash=format(cash,"f"),obligation_adjusted_net_cash=format(adjusted,"f"))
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
        result={"protocol":"goal5_matched_cohort_comparison_v3" if gross_conversion else "goal5_matched_cohort_comparison_v2",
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
        if include_guardrail_sensitivity:
            result["guardrail_sensitivity"]=_guardrail_sensitivity(result,extras,forced_customer_not_met)
        if include_paired_diagnostics:
            result["paired_diagnostics"]=_paired_cash_diagnostics(cohort,result,paired_units)
        if include_unresolved_outcome_recovery:
            result["unresolved_outcome_recovery"]=_unresolved_outcome_recovery(
                cohort,records,experiment["closes_at"],records_fingerprint=result["records_fingerprint"])
        return result
