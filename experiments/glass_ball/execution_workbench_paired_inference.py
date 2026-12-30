"""Conditional exact paired cash randomization diagnostic, not causal proof.

Replay the existing committed allocation and complete eligible outcomes before
doing arithmetic. The null model is hypothetical independent fair within-pair
assignment flips with invariant outcomes. A deterministic HMAC replay is NOT
evidence that actual assignment, seed entropy, outcomes or that model hold.
"""
from bisect import bisect_left, bisect_right
from collections import Counter
from decimal import Decimal, localcontext

from execution_intelligence import NOT_AUTHORIZED, _fingerprint
from execution_workbench_allocation import review_recorded_assignment
from execution_workbench_cohort import compare

# Fixed work bounds, not user-selected inference thresholds. No sampling or
# approximate probabilities if the exact calculation exceeds them.
_MITM_NONZERO_CAP=36
_DP_STATE_CAP=65536
_DP_WORK_CAP=1048576
_SCALE=10**6  # Existing amount owner accepts at most six decimal places.


def _micro_units(value):
    with localcontext() as ctx:
        ctx.prec=40
        scaled=Decimal(value)*_SCALE
        if scaled!=scaled.to_integral_value():
            raise ValueError("paired cash amount exceeds exact existing precision")
        return int(scaled)


def _signed_sums(weights):
    values=[0]
    for w in weights:
        values=[v-w for v in values]+[v+w for v in values]
    return values


def _mitm(weights,observed):
    split=len(weights)//2
    left=_signed_sums(weights[:split]);right=sorted(_signed_sums(weights[split:]))
    n=len(right);upper=two=0;absolute=abs(observed)
    for a in left:
        upper+=n-bisect_left(right,observed-a)
        if absolute:
            two+=n-bisect_left(right,absolute-a)+bisect_right(right,-absolute-a)
    if not absolute:two=len(left)*n
    return upper,two,dict(method="EXACT_MEET_IN_MIDDLE",left_sign_sums=len(left),
        right_sign_sums=n,nonzero_pair_cap=_MITM_NONZERO_CAP)


def _multiplicities(m):
    # C(m,k) recurrence avoids repeated expensive factorials.
    c=1
    for k in range(m+1):
        yield k,c
        if k<m:c=c*(m-k)//(k+1)


def _grouped_dp(weights,observed):
    """Exact weighted sign sums for repeated/small distinct magnitudes.

    Count all sign assignments, not distinct sums. Cap potential pairwise
    combination work before allocating a new table; stop without tail values.
    """
    dp={0:1};work=0;peak=1;groups=0
    def meta(reason=None):
        return dict(method="EXACT_GROUPED_SUM_MULTIPLICITY",groups_completed=groups,
            combinations_evaluated=work,peak_states=peak,state_cap=_DP_STATE_CAP,
            work_cap=_DP_WORK_CAP,capacity_reason=reason)
    for w,m in sorted(Counter(weights).items()):
        if len(dp)*(m+1)>_DP_WORK_CAP-work:
            return None,None,meta("COMBINATION_WORK_CAP")
        group=[((2*k-m)*w,c) for k,c in _multiplicities(m)]
        new={}
        for total,count in dp.items():
            for delta,multiplicity in group:
                x=total+delta
                work+=1
                if x not in new and len(new)==_DP_STATE_CAP:
                    # Refuse before allocating the overflowing state;
                    # never emit a truncated distribution or tail value.
                    peak=max(peak,len(new))
                    return None,None,meta("DISTINCT_SUM_STATE_CAP")
                new[x]=new.get(x,0)+count*multiplicity
        peak=max(peak,len(new));dp=new;groups+=1
    if sum(dp.values())!=1<<len(weights):
        raise ValueError("exact sign assignment multiplicity mismatch")
    return (sum(count for value,count in dp.items() if value>=observed),
            sum(count for value,count in dp.items() if abs(value)>=abs(observed)),meta())


def _format_micro_units(value):
    # Exact serialization, independent of caller's Decimal context.
    whole,fraction=divmod(abs(value),_SCALE)
    return ("-" if value<0 else "")+str(whole)+("." + f"{fraction:06d}".rstrip("0") if fraction else "")


def _margin_diagnostic(deltas,cohort,assignment):
    """Exact sharp constant additive margin null, never an average-effect bound."""
    margin=_micro_units(cohort["minimum_effect"])
    if margin<=0:
        raise ValueError("positive declared practical margin required")
    shifted=[d-margin for d in deltas]
    observed=sum(shifted);weights=[abs(d) for d in shifted if d]
    distribution=None;computation=None
    if not assignment["recorded_design_exact"]:
        status="RECORDED_ASSIGNMENT_REVIEW_REQUIRED"
    else:
        upper,two,computation=(_mitm(weights,observed) if len(weights)<=_MITM_NONZERO_CAP else
                               _grouped_dp(weights,observed))
        if upper is None:
            status="EXACT_DISTRIBUTION_CAPACITY_HELD"
        else:
            count=1<<len(weights)
            if not 0<upper<=count or not 0<two<=count:
                raise ValueError("conditional margin tail count outside exact distribution")
            distribution=dict(
                variant_greater_or_equal=dict(numerator=str(upper),denominator=str(count)),
                two_sided_at_least_as_extreme=dict(numerator=str(two),denominator=str(count)),
                denominator_basis="ZERO_SHIFTED_DELTAS_CANCEL_IN_BOTH_NUMERATOR_AND_DENOMINATOR_ONLY_ALL_ELIGIBLE_UNITS_RETAINED")
            status="CONDITIONAL_EXACT_FAIR_SIGN_FLIP_DIAGNOSTIC"
    return dict(protocol="goal5_untrusted_paired_cash_practical_margin_diagnostic_v1",status=status,
        outcome="OBLIGATION_ADJUSTED_NET_CASH_VARIANT_MINUS_CONTROL",
        null_model="SHARP_CONSTANT_ADDITIVE_DECLARED_MARGIN_INDEPENDENT_FAIR_WITHIN_PAIR_FLIPS",
        currency=cohort["currency"],declared_minimum_effect=cohort["minimum_effect"],pair_count=len(deltas),
        nonzero_shifted_pair_count=len(weights),zero_shifted_pair_count=len(deltas)-len(weights),
        observed_total_difference_above_margin=_format_micro_units(observed),
        observed_per_preassigned_eligible_unit_above_margin=dict(numerator=_format_micro_units(observed),denominator=len(deltas)),
        conditional_randomization_distribution=distribution,exact_computation=computation,
        randomization_authenticated=False,actual_receipts_authenticated=False,
        statistical_superiority_proven=False,commercial_superiority_proven=False,execution_authorized=False,
        limitations="Hypothetical sharp constant additive effect equal to the predeclared amount on every eligible unit. "
        "Subtract that amount from each observed matched variant-control cash difference before fair independent sign flips. "
        "This is NOT a general test of a composite average-effect null, a minimum-effect confidence bound, "
        "actual causal inference, statistical significance, commercial superiority or authority. "
        "Assignment/seed, exposure, interference, outcomes and costs still require independent evidence. "
        "No alpha or automatic practical-effect decision; all cohort guardrails and the full eligible denominator remain unchanged.")


def _paired_deltas_from_checked_comparison(comparison,cohort):
    """Internal only: use the exact paired result of the existing full comparison."""
    paired=comparison["paired_diagnostics"];total=comparison["difference_variant_minus_control"]
    deltas=[_micro_units(row["obligation_adjusted_delta"]) for row in paired["pairs"]]
    if (comparison["design_fingerprint"]!=cohort["design_fingerprint"]
            or paired["design_fingerprint"]!=cohort["design_fingerprint"]
            or paired["records_fingerprint"]!=comparison["records_fingerprint"]
            or len(deltas)!=total["denominator"] or len(deltas)!=paired["pair_count"]
            or sum(deltas)!=_micro_units(total["numerator"])):
        raise ValueError("paired null-model outcome inconsistent with full population totals")
    return deltas


def diagnose(packet,commitment,seed_hex,expected_commitment_fingerprint,experiment,cohort,records,*,observed_through,
             include_practical_margin_diagnostic=False):
    """Replay the original comparison and separately compute conditional tails.

    No p-value threshold, success rule, inference acceptance or substitution of
    proposed for recorded arms. A nonexact recorded design is retained and held.
    The existing primary obligation-adjusted cash effect includes cleared cash,
    paid costs/refunds and outstanding commitments/refund obligations for ALL
    originally assigned eligible units. Other guardrails remain in comparison.
    """
    if type(include_practical_margin_diagnostic) is not bool:
        raise ValueError("explicit boolean practical margin diagnostic option required")
    assignment=review_recorded_assignment(packet,commitment,seed_hex,
        expected_commitment_fingerprint,experiment,cohort)
    comparison=compare(packet,experiment,cohort,records,observed_through=observed_through,
        include_paired_diagnostics=True,include_unresolved_outcome_recovery=True)
    deltas=_paired_deltas_from_checked_comparison(comparison,cohort)
    observed=sum(deltas)
    weights=[abs(d) for d in deltas if d]
    distribution=None;computation=None
    if not assignment["recorded_design_exact"]:
        status="RECORDED_ASSIGNMENT_REVIEW_REQUIRED"
    else:
        upper,two,computation=(_mitm(weights,observed) if len(weights)<=_MITM_NONZERO_CAP else
                               _grouped_dp(weights,observed))
        if upper is None:
            status="EXACT_DISTRIBUTION_CAPACITY_HELD"
        else:
            count=1<<len(weights)
            if not 0<upper<=count or not 0<two<=count:
                raise ValueError("conditional tail count outside exact distribution")
            distribution=dict(outcome="OBLIGATION_ADJUSTED_NET_CASH_VARIANT_MINUS_CONTROL",
                null_model="SHARP_NO_EFFECT_INDEPENDENT_FAIR_WITHIN_PAIR_FLIPS",
                pair_count=len(deltas),nonzero_pair_count=len(weights),
                zero_pair_count=len(deltas)-len(weights),
                observed_total_difference=comparison["difference_variant_minus_control"]["numerator"],
                observed_per_preassigned_eligible_unit=comparison["difference_variant_minus_control"],
                variant_greater_or_equal=dict(numerator=str(upper),denominator=str(count)),
                two_sided_at_least_as_extreme=dict(numerator=str(two),denominator=str(count)),
                denominator_basis="ZERO_DELTAS_CANCEL_IN_BOTH_NUMERATOR_AND_DENOMINATOR_ONLY_ALL_ELIGIBLE_UNITS_RETAINED",
                computation=computation)
            status="CONDITIONAL_EXACT_FAIR_SIGN_FLIP_DIAGNOSTIC"
    result=dict(protocol="goal5_untrusted_paired_cash_randomization_diagnostic_v1",
        status=status,assignment_review=assignment,comparison=comparison,
        conditional_randomization_distribution=distribution,exact_computation=computation,
        randomization_authenticated=False,assignment_authenticated=False,actual_receipts_authenticated=False,
        statistical_superiority_proven=False,commercial_superiority_proven=False,best_proven=False,
        independent_review_required=True,execution_authorized=False,authority=NOT_AUTHORIZED,
        limitations="Exact combinatorial tail counts only under the hypothetical sharp zero-effect independent fair within-pair flip model. "
        "The HMAC replay does not prove uniform or independent random assignment, original pre-outcome commitment or seed entropy, "
        "actual exposure, absence of spillover/interference, full receipt/cost/obligation completeness or outcome correctness. "
        "The test is not a minimum-effect confidence bound, generalization, actual causal inference, significance gate or authority. "
        "No alpha or decision threshold is inferred; conditional tail counts cannot override practical effect, all guardrails, "
        "compliance, independent review or original all-eligible denominators. Capacity hold emits no approximate tail count.")
    if include_practical_margin_diagnostic:
        result["practical_margin_diagnostic"]=_margin_diagnostic(deltas,cohort,assignment)
    return dict(result,diagnostic_fingerprint=_fingerprint(result))
