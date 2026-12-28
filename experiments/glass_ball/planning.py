"""Deterministic GB1 mechanism search, distilled from V5 variables.fastReading,
fastScore and backward evidence requirements. Model suggestions are hypotheses;
no model call is spent on arithmetic and no synthetic probability is reported.
"""
from decimal import Decimal, InvalidOperation, ROUND_CEILING, ROUND_FLOOR
from datetime import date, datetime, timedelta, timezone
from fractions import Fraction
from math import ceil as rational_ceil, floor as rational_floor, comb
import re

D = Decimal
ZERO = D(0)
ONE = D(1)
FIELDS = ("mechanism", "buyer", "offer", "acquisition", "fulfillment")
CONTACT_COST_SCOPE = "PER_DISTINCT_ELIGIBLE_CONTACT_EXCLUDED_FROM_OTHER_COSTS"
ACQUISITION_FIELDS = {
    "acquisition_cost_per_contact": "Cash paid per distinct eligible contact, including failed contacts; paid when the contact is acquired.",
    "acquisition_cost_scope": "Explicitly declare PER_DISTINCT_ELIGIBLE_CONTACT_EXCLUDED_FROM_OTHER_COSTS; verify no duplicate fixed, per-sale or fee costs.",
}
STANDING_COST_SCOPE = "ALL_NONCANCELLABLE_STANDING_COSTS_WITHIN_DEADLINE_EXCLUDED_FROM_OTHER_COSTS"
STANDING_FIELDS = {"standing_cost_contract": "Explicit fully cash-backed noncancellable standing payment schedule, separate from setup, acquisition and unit costs. Exact dates and amounts; no obligation extends beyond modeled deadline."}
FORBIDDEN = re.compile(r"\bfederal (?:contract|procurement)|\bbroken[- ]website|\bdomain[- ]flipp|\bbuy (?:stock|inventory)\b|https?://", re.I)


def num(x, name):
    if isinstance(x, bool):
        raise ValueError("invalid " + name)
    n = D(str(x))
    if not n.is_finite() or not ZERO <= n <= D("1000000000000"):
        raise ValueError("invalid " + name)
    return n


def integer(x, name):
    n = num(x, name)
    if n != n.to_integral_value():
        raise ValueError("noninteger " + name)
    return int(n)


def ceil(n):
    return int(n.to_integral_value(rounding=ROUND_CEILING))


def floor(n):
    return int(n.to_integral_value(rounding=ROUND_FLOOR))


LOCAL_SCOPE_FIELDS={"local_scope":"Explicit currency, geographic market and scope as-of date for every local monetary input; must match the declared objective. No exchange rate or area equivalence is assumed."}
OBJECTIVE_SCOPE_FIELDS={"currency":"Explicit three-letter currency identifier for target, cap, capital and all monetary terms; no automatic conversion.",
                        "geography":"Exact intended transaction market label; no automatic geographic equivalence.",
                        "as_of":"Explicit local planning evidence reference date YYYY-MM-DD.",
                        "evidence_not_before":"Owner-specified earliest acceptable date for asserted current local term evidence; not an inferred freshness threshold."}


def validate_scope(raw,*,objective=False):
    required=set(OBJECTIVE_SCOPE_FIELDS) if objective else {"currency","geography","as_of"}
    if not isinstance(raw,dict) or set(raw)!=required:
        raise ValueError("exact "+("objective" if objective else "local")+" scope fields required")
    currency=raw["currency"];geo=raw["geography"]
    if not isinstance(currency,str) or not re.fullmatch(r"[A-Z]{3}",currency):
        raise ValueError("explicit uppercase three-letter currency identifier required")
    if not isinstance(geo,str) or not geo.strip() or len(geo)>240:
        raise ValueError("explicit geographic market required")
    for key in ("as_of","evidence_not_before") if objective else ("as_of",):
        try:
            if not isinstance(raw[key],str) or date.fromisoformat(raw[key]).isoformat()!=raw[key]:
                raise ValueError()
        except ValueError:raise ValueError("explicit "+key+" YYYY-MM-DD date required")
    if objective and raw["evidence_not_before"]>raw["as_of"]:
        raise ValueError("evidence window starts after objective reference date")
    return dict(raw)


def scope_match(L,raw):
    objective=L.get("scope")
    local=validate_scope(raw["local_scope"]) if raw.get("local_scope") is not None else None
    out={"objective_scope":objective,"local_scope":local,"verified":False,
         "currency":objective["currency"] if objective else None,
         "authority":"ASSERTED SCOPE ONLY; EXACT ACTUAL TRANSACTION AND SOURCE DATES REQUIRE INDEPENDENT VERIFICATION"}
    if objective is None and local is None:return dict(out,status="UNSCOPED_CONDITIONAL_ONLY")
    if objective is None:return dict(out,status="OBJECTIVE_SCOPE_REQUIRED")
    if local is None:return dict(out,status="MISSING_LOCAL_SCOPE")
    mismatched=[k for k in ("currency","geography","as_of") if (
        " ".join(local[k].split()).casefold()!=" ".join(objective[k].split()).casefold()
        if k=="geography" else local[k]!=objective[k])]
    return dict(out,status="OBJECTIVE_SCOPE_MISMATCH",mismatched_fields=mismatched) if mismatched else dict(out,status="ASSERTED_SCOPE_MATCH_NOT_VERIFIED")


OBJECTIVE_FUNDING_SCOPE="NEW_DISJOINT_PLAN_REMAINING_TARGET_ORIGINAL_CUMULATIVE_SPEND_CAPS_NO_PRIOR_PROOF_RELEASE"
GROSS_CASH_BASIS="GROSS_CURRENT_CASH_INCLUDES_RESERVES_AFTER_HISTORICAL_EXPENSES"
NET_CASH_BASIS="NET_DEPLOYABLE_CASH_AFTER_ALL_EXISTING_RESERVES"
OBJECTIVE_FUNDING_FIELDS={
    "scope":OBJECTIVE_FUNDING_SCOPE+"; target is incremental remaining NEW cash, not historic cash or a prior plan leg; cap is cumulative expense, NOT a peak capital ceiling.",
    "goal_id":"Exact owner goal ID matching the objective; no implicit cross-goal attribution.",
    "project_id":"Exact project for the current financial snapshot; independently verify the goal/project link.",
    "currency":"Exact objective currency; no conversion.","as_of":"Exact current objective scope date.",
    "cash_basis":"Choose "+GROSS_CASH_BASIS+" or "+NET_CASH_BASIS+"; current cash already excludes historically paid amounts.",
    "prior_goal_spent":"Actual already paid expense charged to original cumulative goal cap; absent from new incremental costs.",
    "prior_goal_held_unpaid":"All existing goal HELD and unpaid obligations counted once, disjoint from paid expenses and each other; reserve against both caps without assuming prior preproof release.",
    "other_unavailable_cash_excluding_goal_held_unpaid":"Required only for gross basis: restricted, owed or otherwise unavailable cash not already included in goal held/unpaid obligations. For net deployable basis omit it; existing cash owner already reserved all obligations.",
}


def funding_contract(goal, L):
    """Interpret an explicit, limited *asserted* opening funding snapshot.

    All subsequent plan arithmetic uses the remaining budgets and deployable
    cash. Existing reservations stay separate; no payment or release occurs.
    Legacy V5 peak capital allowance is not this cumulative spending cap.
    """
    if "objective_funding_basis" not in goal:
        return {"status":"LEGACY_UNRECONCILED_CONDITIONAL_ONLY","verified":False,
                "authority":"UNVERIFIED STARTING CASH AND CAPS; NO PRIOR SPEND, RESERVE OR PROGRESS ATTRIBUTION ESTABLISHED"}
    raw=goal["objective_funding_basis"]
    required=set(OBJECTIVE_FUNDING_FIELDS)-{"other_unavailable_cash_excluding_goal_held_unpaid"}
    if not isinstance(raw,dict):
        raise ValueError("explicit objective funding basis required")
    mode=raw.get("cash_basis")
    if mode==GROSS_CASH_BASIS:
        required.add("other_unavailable_cash_excluding_goal_held_unpaid")
    elif mode!=NET_CASH_BASIS:
        raise ValueError("unknown current cash basis; do not guess whether already netted")
    if set(raw)!=required or raw.get("scope")!=OBJECTIVE_FUNDING_SCOPE:
        raise ValueError("exact cumulative spending scope and disjoint funding basis required")
    if any(goal.get(k) is None for k in ("starting_cash","preproof_cap","target_kind")) or not L.get("scope"):
        raise ValueError("explicit objective currency, date, target kind, cash and caps required")
    if any(not isinstance(raw[k],str) or not raw[k].strip() or len(raw[k])>240 for k in ("goal_id","project_id")) or raw["goal_id"]!=goal.get("id"):
        raise ValueError("exact goal/project funding identity required")
    if raw["currency"]!=L["scope"]["currency"] or raw["as_of"]!=L["scope"]["as_of"]:
        raise ValueError("funding snapshot currency/date does not match objective")
    paid=num(raw["prior_goal_spent"],"prior goal spent")
    held=num(raw["prior_goal_held_unpaid"],"prior goal held/unpaid")
    outside=num(raw["other_unavailable_cash_excluding_goal_held_unpaid"],"other unavailable cash") if mode==GROSS_CASH_BASIS else None
    existing=paid+held
    if existing>L["cap"]:
        raise ValueError("existing paid expense and retained commitments exceed original cumulative spending cap")
    deployable=L["cash"] if outside is None else L["cash"]-held-outside
    if deployable<ZERO:
        raise ValueError("current gross cash cannot cover existing reservations and restrictions")
    # All prior exposure counts toward the new preproof ceiling. Actual prior
    # proof is not imported here. A spent preproof cap is exhausted, never
    # negative or implicitly replenished by a new plan.
    return {"status":"ASSERTED_INCREMENTAL_FUNDING_NOT_VERIFIED","verified":False,
            "scope":raw["scope"],"goal_id":raw["goal_id"],"project_id":raw["project_id"],"currency":raw["currency"],"as_of":raw["as_of"],
            "cash_basis":mode,"original_spending_cap":str(L["cap"]),"original_preproof_cap":str(L["preproof"]),
            "supplied_current_cash":str(L["cash"]),"prior_goal_spent":str(paid),"prior_goal_held_unpaid":str(held),
            "other_unavailable_cash_excluding_goal_held_unpaid":None if outside is None else str(outside),
            "existing_total_goal_exposure":str(existing),"remaining_spending_cap":str(L["cap"]-existing),
            "remaining_preproof_cap":str(max(ZERO,L["preproof"]-existing)),
            "preproof_exhausted_by_existing_exposure":existing>=L["preproof"],
            "deployable_starting_cash":str(deployable),
            "target_basis":"REMAINING_INCREMENTAL_NEW_PLAN_CASH_NOT_HISTORICAL_PROGRESS",
            "authority":"ASSERTED ONLY; verify current cash owner, goal/project attribution, disjoint paid/held/unpaid amounts and exact scope. No spend, proof release, payment or new authority."}



PEAK_FUNDING_SCOPE="NEW_PLAN_PEAK_UNRESTRICTED_FUNDING_PLUS_EXISTING_INFLIGHT_PEAK_NO_ASSUMED_RELEASE"
PEAK_FUNDING_REQUIRED_FIELDS={
    "scope":PEAK_FUNDING_SCOPE,
    "goal_id":"Exact reconciled goal ID.", "project_id":"Exact reconciled project ID.",
    "currency":"Exact funding currency.", "as_of":"Exact funding snapshot date.",
    "total_peak_funding_ceiling":"Explicit optional ceiling on concurrent peak own funding across existing inflight and this one new disjoint plan; null means unspecified. NOT cumulative expenses.",
    "existing_inflight_peak_funding":"Sum of other inflight goal allocations at their declared peak; remains reserved for the entire hypothetical plan. Not historical paid spending or an extra deduction from already reconciled deployable cash.",
}
PEAK_FUNDING_OPTIONAL_FIELDS={
    "before_proof_peak_funding_ceiling":"Optional concurrent peak funding ceiling until verified customer payment; no prior proof is imported, so applies to this new allocation's full peak at start, not cumulative preproof expense.",
    "rolling_seven_day_new_peak_ceiling":"Optional ceiling on peak newly allocated in the trailing seven elapsed days at the one new plan's start. NOT fixed-week or cumulative spending.",
    "allocation_snapshot_at":"Required with rolling ceiling: exact current ISO timestamp with explicit timezone and at most millisecond precision; local date matches funding as_of. This new plan reserves its full peak at that instant.",
    "existing_inflight_allocations":"Required with rolling ceiling: complete disjoint other linked inflight opportunities, each unique opportunity_id, peak_funding and exact first_action_at timestamp. Amounts reconcile to existing_inflight_peak_funding; missing dates cannot be assumed old.",
}
PEAK_FUNDING_FIELDS={**PEAK_FUNDING_REQUIRED_FIELDS,**PEAK_FUNDING_OPTIONAL_FIELDS}
PEAK_FUNDING_PROOF="Independently verify the exact current goal/project/currency/date peak ceilings and disjoint inflight peak allocations, unrestricted new-plan cash requirements and dated reserve/clearance schedule. When rolling seven-day ceiling is declared verify complete current inflight identities and first-action instants plus actual proposed new allocation start. No assumed prior release or proof, no conversion from cumulative caps, and no current spending authority."


def peak_snapshot_instant(raw):
    if not isinstance(raw,str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,3})?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])",raw):
        raise ValueError("exact timezone-aware allocation timestamp required")
    try:
        dt=datetime.fromisoformat(raw.replace("Z","+00:00"))
        dt.astimezone(timezone.utc) # refuse timestamps outside representable UTC range
    except (ValueError,OverflowError) as exc:raise ValueError("invalid allocation timestamp") from exc
    return dt


def peak_funding_terms(goal,L):
    if "peak_funding_contract" not in goal:return None
    raw=goal["peak_funding_contract"];funding=L["funding"]
    if (not isinstance(raw,dict) or not set(PEAK_FUNDING_REQUIRED_FIELDS)<=set(raw)<=set(PEAK_FUNDING_FIELDS)
        or raw["scope"]!=PEAK_FUNDING_SCOPE):
        raise ValueError("explicit peak funding scope and required terms needed")
    if funding["status"]!="ASSERTED_INCREMENTAL_FUNDING_NOT_VERIFIED" or any(raw[k]!=funding[k] for k in ("goal_id","project_id","currency","as_of")):
        raise ValueError("peak funding must match explicit reconciled opening funding snapshot")
    def optional_money(k):
        return None if raw.get(k) is None else num(raw[k],k)
    total=optional_money("total_peak_funding_ceiling")
    before=optional_money("before_proof_peak_funding_ceiling")
    weekly=optional_money("rolling_seven_day_new_peak_ceiling")
    existing=num(raw["existing_inflight_peak_funding"],"other inflight peak funding")
    if total is not None and existing>total:raise ValueError("existing inflight peak funding exceeds declared ceiling")
    if total is None and before is None and weekly is None:raise ValueError("at least one explicit peak funding ceiling required")
    recent=None
    normalized_allocations=None
    snapshot_at=raw.get("allocation_snapshot_at")
    allocations=raw.get("existing_inflight_allocations")
    if weekly is not None:
        snapshot=peak_snapshot_instant(snapshot_at)
        if snapshot.date().isoformat()!=raw["as_of"]:
            raise ValueError("allocation timestamp date does not match objective funding snapshot")
        now=snapshot.astimezone(timezone.utc)
        if not isinstance(allocations,list) or len(allocations)>10000:
            raise ValueError("complete bounded inflight allocation list required")
        seen=set();summed=ZERO;recent=ZERO;normalized_allocations=[]
        for item in allocations:
            if not isinstance(item,dict) or set(item)!={"opportunity_id","peak_funding","first_action_at"}:
                raise ValueError("exact linked inflight allocation identity, amount and first action required")
            ident=item["opportunity_id"]
            if not isinstance(ident,str) or not ident.strip() or ident.strip()!=ident or len(ident)>240 or ident in seen:
                raise ValueError("duplicate or invalid inflight opportunity identity")
            seen.add(ident)
            amount=num(item["peak_funding"],"inflight allocation peak")
            started=peak_snapshot_instant(item["first_action_at"]).astimezone(timezone.utc)
            if started>now:raise ValueError("inflight first action is after allocation snapshot")
            within=now-started<timedelta(days=7)
            summed+=amount
            if within:recent+=amount
            normalized_allocations.append({**item,"peak_funding":str(amount),"within_trailing_seven_days":within})
        if summed!=existing:raise ValueError("inflight allocation list does not reconcile to existing peak sum")
    elif snapshot_at is not None or allocations is not None:
        raise ValueError("dated allocation snapshot supplied without rolling ceiling")
    margins=[limit-used for limit,used in ((total,existing),(before,existing),(weekly,recent)) if limit is not None]
    return {**raw,"total_peak_funding_ceiling":None if total is None else str(total),
            "existing_inflight_peak_funding":str(existing),
            "before_proof_peak_funding_ceiling":None if before is None else str(before),
            "rolling_seven_day_new_peak_ceiling":None if weekly is None else str(weekly),
            "allocation_snapshot_at":snapshot_at,"existing_inflight_allocations":normalized_allocations,
            "existing_recent_inflight_peak_funding":None if recent is None else str(recent),
            "remaining_new_plan_peak_funding":str(max(ZERO,min(margins))),"verified":False,
            "authority":"ASSERTED ONE NEW PEAK ALLOCATION AT START; NO PRIOR PROOF, INFLIGHT RELEASE, FUTURE REALLOCATION OR ACTUAL FUNDING VERIFIED"}


def peak_funding_path_check(terms,amount):
    """One exact full-allocation check, shared across cash structures."""
    peak=max(ZERO,D(amount));existing=D(terms["existing_inflight_peak_funding"])
    combined=existing+peak
    def limit_check(key,used):
        raw=terms.get(key)
        if raw is None:
            return {"ceiling":None,"existing_plus_new_allocation":None,
                    "amount_above_ceiling":None,"fits":True,"status":"UNSPECIFIED_NOT_VERIFIED_ABSENT"}
        ceiling=D(raw);amount=used+peak
        return {"ceiling":str(ceiling),"existing_plus_new_allocation":str(amount),
                "amount_above_ceiling":str(max(ZERO,amount-ceiling)),"fits":amount<=ceiling,
                "status":"ASSERTED_CONDITIONAL_LIMIT"}
    total=limit_check("total_peak_funding_ceiling",existing)
    before=limit_check("before_proof_peak_funding_ceiling",existing)
    recent=terms.get("existing_recent_inflight_peak_funding")
    weekly=limit_check("rolling_seven_day_new_peak_ceiling",None if recent is None else D(recent))
    return {"new_plan_peak_funding":str(peak),"combined_peak_funding":str(combined),
            "amount_above_ceiling":total["amount_above_ceiling"],"total_peak":total,
            "before_proof_peak":before,"rolling_new_peak":weekly,
            "fits":all(x["fits"] for x in (total,before,weekly))}

def peak_funding_audit(terms,L,audited,p=None,batch=None):
    """Screen exact modeled paths, not a new optimizer or a spending grant."""
    def row(amount):return peak_funding_path_check(terms,amount)
    def batch_peak(scenario):
        # Cleared refundable or held gross is unavailable. Own cash backs
        # standing and refund fee reserves, plus booked unpaid processor
        # fees. Subtract the standing reserve from committed-but-unpaid
        # expenses because available_cash_after_all_reserves already nets it.
        return max([ZERO]+[L["cash"]-D(e["available_cash_after_all_reserves"])+
            max(ZERO,D(e["unpaid_committed_expense"])-D(e["standing_cost_outstanding"]))
            for e in scenario["events"]])
    if "conditional_batch_audit" in audited:
        a=audited["conditional_batch_audit"]
        paths={k:row(batch_peak(a[k])) for k in ("no_proof_release","if_independent_proof_and_authorization_at_cutoff",
                                                     "full_conversion_comparator_with_hypothetical_cutoff_approval",
                                                     "delivery_rejection_no_proof_release","delivery_rejection_after_hypothetical_cutoff_approval")}
        if p is not None and batch is not None:
            paths["zero_conversion_no_release"]=row(batch_peak(read_batch(dict(p,reply_rate=ZERO,close_rate=ZERO),L,batch)))
    elif "conditional_recurring_audit" in audited:
        a=audited["conditional_recurring_audit"]
        paths={k:row(a[k]["peak_working_cash"]) for k in ("no_proof_release","if_independent_proof_and_authorization_after_first_clearance",
                                                         "no_renewal_sensitivity","zero_conversion_no_release",*(k for k in a if k.startswith("delivery_rejection_")))}
    else:
        seq=audited["conditional_execution_sequence"]
        paths={"base":row(audited["conditional_cash"]["peak_working_cash"]),
               "no_proof_release":row(seq["no_proof_release"]["cash"]["peak_working_cash"]),
               "stress":row(audited["simultaneous_stress"]["cash"]["peak_working_cash"])}
        bounds=seq["proof_gate"]["validation_experiment"]["conditional_bounds"]
        for k in ("no_release_at_full_conversion","no_release_at_zero_conversion"):
            if k in bounds and "peak_working_cash" in bounds[k]:paths[k]=row(bounds[k]["peak_working_cash"])
        if "late_clearance_sensitivity" in audited:
            paths["late_clearance_no_release"]=row(audited["late_clearance_sensitivity"]["cash"]["peak_working_cash"])
    return {"contract":terms,**paths,"verified":False,
            "authority":"CONDITIONAL EXACT MODELED PATH SCREEN ONLY; peak unrestricted own cash and cash-backed reserves, no release of existing peak allocations or assumed prior proof. For declared caps the entire new path peak is allocated at the single snapshot/start instant; the rolling window is seven elapsed days, not net spending. Receipts may recycle new-plan cash only when actually cleared in the model. Separate cumulative expense and preproof ceilings still apply. A failed path requires revision, not arbitrary candidate rejection or increased authority."}


def attach_peak_funding(terms,L,audited,p=None,batch=None):
    if terms is None:return
    audit=peak_funding_audit(terms,L,audited,p,batch)
    audited["conditional_peak_funding_audit"]=audit
    audited["plan_defensibility"].setdefault("required_receipts",{})["peak_funding"]={"requirement":PEAK_FUNDING_PROOF,"verified":False}
    if "conditional_execution_sequence" in audited:
        seq=audited["conditional_execution_sequence"]
        seq["target_reachable_under_assumed_terms_without_release"] &= audit["no_proof_release"]["fits"]
        seq["proof_gate"]["go_requires"].append(PEAK_FUNDING_PROOF)
        seq["proof_gate"]["stop"]+=" Stop or revise before exceeding verified peak funding, including existing inflight allocations."
        experiment=seq["proof_gate"]["validation_experiment"]
        bounds=experiment["conditional_bounds"]
        bounds["peak_funding_contract"]=terms
        bounds["peak_funding_fits"]={k:audit[k]["fits"] for k in ("no_proof_release","no_release_at_full_conversion","no_release_at_zero_conversion","late_clearance_no_release") if k in audit}
        experiment["stop"]+=" The proposed pilot must also fit the verified peak funding ceiling under adverse conversion and clearance, not just cumulative preproof."
        if not all(bounds["peak_funding_fits"].values()):
            experiment["status"]="REVISE_MODELED_PILOT_PATH_FOR_PEAK_FUNDING"

        if not audit["base"]["fits"]:
            audited["verdict"]="STRUCTURAL_CORRECTION_REQUIRED"
            audited["flags"].append({"code":"PEAK_FUNDING_EXCEEDS_CEILING","reason":"Modeled base path exceeds a declared total, before-proof or rolling new peak funding ceiling; revise terms/schedule without relaxing limits."})
    else:
        key="conditional_batch_audit" if "conditional_batch_audit" in audited else "conditional_recurring_audit"
        audited[key]["required_evidence"]["peak_funding"]=PEAK_FUNDING_PROOF


OWNER_TIME_SCOPE="REMAINING_OWNER_MINUTES_FOR_THIS_NEW_PLAN_ONLY"
OWNER_LABOR_SCOPE="ALL_OWNER_WORK_FIXED_DATED_PLUS_DISJOINT_PER_CONTACT_BOOK_ACCEPT_CLEAR"
OWNER_TIME_FIELDS={"scope":OWNER_TIME_SCOPE,"total_remaining_minutes":"Explicit remaining owner minutes over the full new objective window, after other commitments and prior work.",
                   "available_minutes_by_day":"Exactly deadline_days+1 daily net available minute limits from model day zero through deadline; no assumed transfer across days.",
                   "weekly_windows":"Optional exact ordered nonoverlapping fixed-week windows {start_day,end_day,remaining_minutes}, covering every model day. Interior weeks exactly seven days; partial boundary windows use explicitly remaining time after outside commitments. No guessed week anchor, proration or carry-forward."}
RECURRING_OWNER_LABOR_SCOPE="ALL_RECURRING_OWNER_WORK_DATED_FIXED_AND_DISJOINT_CONTACT_COMMIT_ACCEPT_CLEAR_REVIEW"
BATCH_OWNER_LABOR_SCOPE="ALL_FIXED_JOINT_BATCH_OWNER_WORK_DATED_AND_DISJOINT_SHARED_AND_PER_UNIT"
PAYER_OWNER_LABOR_SCOPE="ALL_PAYER_OWNER_WORK_FIXED_DATED_AND_DISJOINT_CONTACT_BOOK_ACCEPT_FEE_VENDOR_RECONCILE"
PAYER_OWNER_WORK_KEYS={"minutes_per_vendor_booking","minutes_per_principal_clearance","minutes_per_missed_principal"}
PAYER_ADVERSE_OWNER_LABOR_SCOPE="ALL_PAYER_OWNER_WORK_FIXED_DATED_AND_DISJOINT_ACCEPT_OR_REJECT_FEE_REFUND_VENDOR_RECONCILE"
PAYER_ADVERSE_OWNER_WORK_KEYS={"minutes_per_rejection_assessment","minutes_per_rejection_resolution","minutes_per_fee_refund"}

def payer_owner_labor_terms(raw,L,route,*,adverse=False):
    scope=PAYER_ADVERSE_OWNER_LABOR_SCOPE if adverse else PAYER_OWNER_LABOR_SCOPE
    keys=PAYER_OWNER_WORK_KEYS | (PAYER_ADVERSE_OWNER_WORK_KEYS if adverse else set())
    if not isinstance(raw,dict) or raw.get("scope")!=scope or not keys<=set(raw):
        raise ValueError("exact disjoint dated vendor and principal reconciliation labor required; adverse payer requires explicit rejection assessment, resolution and fee refund work")
    base=owner_labor_terms(dict({k:v for k,v in raw.items() if k not in keys},scope=OWNER_LABOR_SCOPE),L)
    extra={k:integer(raw[k],k) for k in keys}
    if route!="COORDINATOR_ADVANCES_REIMBURSED" and (extra["minutes_per_principal_clearance"] or extra["minutes_per_missed_principal"]):
        raise ValueError("nonadvance route has no principal reconciliation events")
    return dict(base,scope=scope,**extra)
BATCH_OWNER_WORK_KEYS={"minutes_per_contact","minutes_per_booking","minutes_per_deposit_clearance",
    "cutoff_review_minutes","batch_commit_minutes","batch_cancel_minutes","joint_acceptance_minutes",
    "minutes_per_accepted_unit","joint_payout_minutes","minutes_per_payout_unit","minutes_per_refunded_unit","final_review_minutes"}
OWNER_LABOR_FIELDS={"owner_labor_contract":"Explicit all owner work: dated fixed minutes plus disjoint per attempted eligible contact, booking, accepted service and clearance minutes; no unidentified or double-counted work. Scalar independent unit, exact fixed voluntary-renewal cohort with distinct dated period reviews, prior cleared buyer eligibility and final review, or exact fixed refundable joint cohort with scope ALL_FIXED_JOINT_BATCH_OWNER_WORK_DATED_AND_DISJOINT_SHARED_AND_PER_UNIT, fixed_minutes_by_day, separate contact/booking/deposit/accepted-unit/payout-unit/refunded-unit minutes and once-per-batch cutoff review/commit/cancel/joint acceptance/joint payout/final review minutes. No generic recurring or batch labor assumption. Fixed payer-route pilot only: scope ALL_PAYER_OWNER_WORK_FIXED_DATED_AND_DISJOINT_CONTACT_BOOK_ACCEPT_FEE_VENDOR_RECONCILE, same fixed and per-contact/book/accept/clear terms plus explicit minutes_per_vendor_booking, minutes_per_principal_clearance and minutes_per_missed_principal (both principal terms explicitly zero for nonadvance routes). Further recovery is not modeled. With exact payer_adverse_contract use scope ALL_PAYER_OWNER_WORK_FIXED_DATED_AND_DISJOINT_ACCEPT_OR_REJECT_FEE_REFUND_VENDOR_RECONCILE, the same fields plus explicit minutes_per_rejection_assessment, minutes_per_rejection_resolution and minutes_per_fee_refund, separate from accepted-service work. No unspecified or duplicated work."}


def owner_time_terms(raw,deadline):
    required=set(OWNER_TIME_FIELDS)-{"weekly_windows"}
    if not isinstance(raw,dict) or not required<=set(raw)<=set(OWNER_TIME_FIELDS) or raw["scope"]!=OWNER_TIME_SCOPE:
        raise ValueError("exact remaining owner time budget required")
    daily=raw["available_minutes_by_day"]
    if not isinstance(daily,list) or len(daily)!=deadline+1:
        raise ValueError("one net owner minute limit for each model day required")
    daily=[integer(x,"daily owner minutes") for x in daily]
    if any(x>1440 for x in daily):raise ValueError("daily owner minutes exceed one person's day")
    total=integer(raw["total_remaining_minutes"],"remaining owner minutes")
    windows=None
    if "weekly_windows" in raw:
        rows=raw["weekly_windows"]
        if not isinstance(rows,list) or not rows or len(rows)>deadline+1:
            raise ValueError("explicit weekly windows must cover every objective day")
        windows=[];next_day=0
        for i,row in enumerate(rows):
            if not isinstance(row,dict) or set(row)!={"start_day","end_day","remaining_minutes"}:
                raise ValueError("exact weekly start/end days and remaining minutes required")
            start=integer(row["start_day"],"weekly start day");end=integer(row["end_day"],"weekly end day")
            minutes=integer(row["remaining_minutes"],"weekly remaining minutes")
            length=end-start+1
            if start!=next_day or end>deadline or not 1<=length<=7 or (0<i<len(rows)-1 and length!=7) or minutes>7*1440:
                raise ValueError("weekly windows must partition objective days in order; full interior weeks and explicit boundary budgets required")
            windows.append({"start_day":start,"end_day":end,"remaining_minutes":minutes})
            next_day=end+1
        if next_day!=deadline+1:raise ValueError("weekly windows do not cover all objective days")
    return {"scope":OWNER_TIME_SCOPE,"total_remaining_minutes":total,"available_minutes_by_day":daily,
            "weekly_windows":windows,"weekly_constraint_status":"ASSERTED_FIXED_WEEK_REMAINING_CAP_NOT_VERIFIED" if windows is not None else "UNSPECIFIED_WEEKLY_CONSTRAINT_NOT_MODELED",
            "authority":"ASSERTED REMAINING OWNER TIME; actual window, conflicting commitments and resources require independent evidence","verified":False}


def owner_labor_terms(raw,L):
    keys=("minutes_per_contact","minutes_per_booking","minutes_per_acceptance","minutes_per_clearance")
    if not isinstance(raw,dict) or set(raw)!={"scope","fixed_minutes_by_day",*keys} or raw["scope"]!=OWNER_LABOR_SCOPE:
        raise ValueError("exact complete disjoint owner labor terms required")
    fixed=raw["fixed_minutes_by_day"]
    if not isinstance(fixed,list) or len(fixed)>L["deadline"]+1:
        raise ValueError("explicit finite fixed owner workload required")
    days=set();rows=[]
    for row in fixed:
        if not isinstance(row,dict) or set(row)!={"day","minutes"}:raise ValueError("fixed owner work requires exact day and minutes")
        day=integer(row["day"],"fixed owner work day")
        if day>L["deadline"] or day in days:raise ValueError("fixed owner work outside window or duplicate day")
        days.add(day);rows.append({"day":day,"minutes":integer(row["minutes"],"fixed owner work minutes")})
    return {"scope":OWNER_LABOR_SCOPE,"fixed_minutes_by_day":sorted(rows,key=lambda r:r["day"]),
            **{k:integer(raw[k],k) for k in keys}}


def owner_time_read(budget,labor,events,cash):
    # Work on every attempted contact, not just successful bookings. Sum all
    # roles performed by the same owner on a day rather than granting each
    # role independent capacity. Remaining post-window service/clearance
    # work is explicitly outstanding, not erased by the cash deadline.
    daily=[0]*len(budget["available_minutes_by_day"])
    for r in labor["fixed_minutes_by_day"]:daily[r["day"]]+=r["minutes"]
    changes={"ACQUIRE_CONTACTS":("contact_delta","minutes_per_contact"),
             "BOOK":("booked_delta","minutes_per_booking"),
             "ACCEPT_SERVICE":("accepted_delta","minutes_per_acceptance"),
             "CLEAR":("settled_delta","minutes_per_clearance")}
    for e in events:
        if e["action"] in changes:
            field,term=changes[e["action"]];daily[e["day"]]+=e[field]*labor[term]
    outstanding_acceptance=(cash["booked_sales"]-cash["accepted_service_units"])*labor["minutes_per_acceptance"]
    outstanding_clearance=(cash["booked_sales"]-cash["settled_sales"])*labor["minutes_per_clearance"]
    return owner_capacity_read(budget,daily,outstanding_acceptance,outstanding_clearance)


def owner_capacity_read(budget,daily,outstanding_acceptance,outstanding_clearance):
    """One owner capacity constraint for all disjoint dated work."""
    total=sum(daily);violations=[i for i,(n,c) in enumerate(zip(daily,budget["available_minutes_by_day"])) if n>c]
    weekly_usage=[dict(w,used_minutes=sum(daily[w["start_day"]:w["end_day"]+1])) for w in budget.get("weekly_windows") or []]
    week_violations=[w["start_day"] for w in weekly_usage if w["used_minutes"]>w["remaining_minutes"]]
    fits=not violations and not week_violations and total<=budget["total_remaining_minutes"] and not outstanding_acceptance and not outstanding_clearance
    return {"fits":fits,"weekly_usage":weekly_usage,"weekly_limit_exceeded":week_violations,"weekly_constraint_status":budget["weekly_constraint_status"],"total_minutes":total,"minutes_by_day":daily,"daily_limit_exceeded":violations,
            "total_limit_exceeded":total>budget["total_remaining_minutes"],
            "outstanding_acceptance_minutes":outstanding_acceptance,"outstanding_clearance_minutes":outstanding_clearance,
            "authority":"CONDITIONAL CHECK OF THIS EXACT SCHEDULE ONLY; NO RESCHEDULING, ACTUAL LABOR PROOF OR AUTHORIZATION"}

PREPROOF_WORK_SCOPE="PREPROOF_WORK_AT_RISK_WITH_PER_INTAKE_REVISION_RESERVE"
PREPROOF_WORK_FIELDS={
    "scope":PREPROOF_WORK_SCOPE+"; isolated preproof commitment sensitivity, not a joint lifetime plan.",
    "fixed_preproof_spend":"Complete disjoint fixed preproof cash and obligations; null if not established.",
    "minimum_paid_orders":"Required distinct paid orders for proof, not a conversion forecast.",
    "maximum_attempted_intakes":"Hard limit on work accepted before proof, including rejected and unpaid drafts; null if unestablished.",
    "draft_cost_per_attempt":"Maximum drafting cost incurred even if buyer does not pay; null if unknown.",
    "review_cost_per_attempt":"Maximum independent review cost incurred even if buyer does not pay; null if unknown.",
    "revision_scope":"BOUNDED, UNLIMITED, or UNKNOWN. Monetary and workload obligations must be finite before reliance.",
    "revision_round_limit":"Maximum contracted rounds per accepted intake; integer for BOUNDED, otherwise null.",
    "revision_cost_per_round":"Maximum separate API, reviewer and other cash cost for one revision; null if unknown.",
    "payment_fee_per_paid_order":"Maximum processing expense for a paid intake, separately reserved; null if unknown.",
}


def preproof_work_exposure(raw,L,standing=None):
    """Audit a conservative cash-backed work-at-risk envelope, not a sale.

    This is a limited maximum exposure calculation for accepted preproof
    intakes. No receipts are credited; all possible payment fees and bounded
    revision costs reserve cap and backing before proof, no early release.
    Does not model collection, postproof expansion, actual labor, damages,
    multi-price outcomes or cancellation; never emits a whole-plan path.
    """
    if not isinstance(raw,dict) or set(raw)!=set(PREPROOF_WORK_FIELDS) or raw["scope"]!=PREPROOF_WORK_SCOPE:
        raise ValueError("exact separate preproof work-at-risk contract required")
    proof=integer(raw["minimum_paid_orders"],"minimum paid orders")
    attempts=None if raw["maximum_attempted_intakes"] is None else integer(raw["maximum_attempted_intakes"],"maximum attempted intakes")
    if not 1<=proof<=1000000 or attempts is not None and not 0<=attempts<=1000000:
        raise ValueError("intake and proof bounds outside supported range")
    revision=raw["revision_scope"]; rounds=raw["revision_round_limit"]
    if revision not in ("BOUNDED","UNLIMITED","UNKNOWN"):raise ValueError("invalid revision scope")
    if revision=="BOUNDED":
        rounds=integer(rounds,"revision round limit")
        if rounds>1000000:raise ValueError("revision round limit outside supported range")
    elif rounds is not None:raise ValueError("unbounded or unknown revision scope cannot claim a finite limit")
    keys=("fixed_preproof_spend","draft_cost_per_attempt","review_cost_per_attempt","revision_cost_per_round","payment_fee_per_paid_order")
    v={k:None if raw[k] is None else num(raw[k],k) for k in keys}
    unresolved=[k.upper() for k in keys if v[k] is None]
    if attempts is None:unresolved.append("MAXIMUM_ATTEMPTED_INTAKES")
    if revision!="BOUNDED":unresolved.append("FINITE_REVISION_OBLIGATION")
    if L["default_cash"]:unresolved.append("EXPLICIT_DEPLOYABLE_STARTING_CASH")
    if L["default_preproof"]:unresolved.append("EXPLICIT_PREPROOF_CAP")
    fixed,draft,review,recheck,fee=(v[k] for k in keys)
    standing_total=standing.total if standing is not None else ZERO
    minimum=None
    if all(x is not None for x in (fixed,draft,review,fee)):
        # Reserve at declared unit ceilings for the required paid intakes,
        # excluding revisions. Not a lower bound on actual realized spend
        # or evidence that these intakes will be accepted/paid.
        minimum=fixed+standing_total+proof*(draft+review+fee)
    maximum=loss=None
    if attempts is not None and revision=="BOUNDED" and all(x is not None for x in v.values()):
        work=draft+review+rounds*recheck
        loss=fixed+standing_total+attempts*work
        maximum=loss+attempts*fee
    def fits(value,limit):return None if value is None or limit is None else value<=limit
    pre_cap=None if L["default_preproof"] else L["preproof"]
    cash=None if L["default_cash"] else L["cash"]
    checks={"preproof_cap_fits":fits(maximum,pre_cap),"total_cap_fits":fits(maximum,L["cap"]),
            "cash_backing_fits":fits(maximum,cash)}
    minimum_fits=[fits(minimum,x) for x in (pre_cap,L["cap"],cash)]
    if standing is not None:
        minimum_fits.extend(fits(standing_total,x) for x in (pre_cap,L["cap"],cash))
    peak_terms=L.get("peak_funding")
    peak_max=peak_funding_path_check(peak_terms,maximum) if peak_terms is not None and maximum is not None else None
    peak_min=peak_funding_path_check(peak_terms,minimum) if peak_terms is not None and minimum is not None else None
    peak_fits=None if peak_max is None else peak_max["fits"]
    standing_peak=peak_funding_path_check(peak_terms,standing_total) if standing is not None and peak_terms is not None else None
    if attempts is not None and attempts<proof:
        status="HOLD_PROOF_THRESHOLD_EXCEEDS_INTAKE_BOUND"
    elif False in checks.values() or False in minimum_fits:
        status="HOLD_COMMITMENT_EXCEEDS_CAP_OR_CASH"
    elif peak_fits is False or (peak_min is not None and not peak_min["fits"]) or (standing_peak is not None and not standing_peak["fits"]):
        status="HOLD_PEAK_FUNDING_EXCEEDS_LIMIT"
    elif unresolved:
        status="HOLD_INCOMPLETE_OR_UNBOUNDED_EXPOSURE"
    else:
        status="CONDITIONAL_ENVELOPE_FITS_NOT_PLAN_PROOF"
    string=lambda x:None if x is None else str(x)
    standing_info={} if standing is None else {
        "standing_cost_contract":{"scope":STANDING_COST_SCOPE,"payments":standing.rows},
        "standing_cost_schedule_amount":str(standing_total),
        "standing_cost_basis":"All declared, disjoint noncancellable standing obligations reserved before proof; no sales credit.",
        "standing_cost_only_peak_funding":standing_peak}
    return {**standing_info,"protocol":"gb1_preproof_work_exposure_v1","status":status,
            "authority":"DECLARED WORST-CASE COMMITMENT ENVELOPE ONLY; NOT OBSERVED OUTCOMES OR A FULL PLAN",
            "contract":raw,"required_paid_orders":proof,"maximum_attempted_intakes":attempts,
            "required_paid_threshold_reserve_before_revisions":string(minimum),
            "maximum_no_payment_loss":string(loss),"maximum_preproof_commitment":string(maximum),
            "maximum_basis":"Fixed cost + all accepted drafts/reviews + all bounded revision rounds + fee reserve for every potentially paid intake; no revenue credit or early release." + (" Plus all separately declared standing obligations." if standing is not None else ""),
            "remaining_preproof_cap":string(pre_cap),"remaining_total_cap":str(L["cap"]),
            "asserted_deployable_starting_cash":string(cash),**checks,"unresolved":unresolved,
            "peak_funding_cap_fits":peak_fits,"conditional_preproof_peak_funding":{
                "contract":peak_terms,"paid_threshold_reserve_before_revisions":peak_min,
                "whole_preproof_envelope":peak_max,"verified":False,
                "status":"DECLARED_PREPROOF_ENVELOPE_ONLY" if peak_terms is not None else "UNSPECIFIED_NOT_VERIFIED_ABSENT",
                "authority":"Reserve the entire declared preproof envelope as one new allocation, without assuming existing inflight release or revenue. This is not full-plan peak funding."},
            "whole_plan_requires_joint_cash_model":True,"source_evidence_verified":False,
            "unassessed_constraints":["dated capacity and owner labor","whole-plan peak funding allocation","postproof spend and liabilities","settlement, refund and cancellation terms","local scope, numeric provenance and paid conversion"],
            "actual_paid_orders":None,"execution_authorized":False,
            "next_action":"Resolve exact bounded intake, revision and payment obligations, including failed drafts; confirm disjoint costs, actual cash/authority, and jointly model dated payment, capacity, refund and postproof open liabilities. Do not flatten into settled-sale costs."}


def preproof_work_diagnostic(raw,L,budget=None,*,goal):
    # Same mutually exclusive model and objective-scope boundary even when
    # opening cash or another objective input is missing. Never compare
    # stated money against an incompatible currency/market/reference date.
    if "payer_route_contract" in raw or "payer_adverse_contract" in raw:
        raise ValueError("payer route cannot overlap preproof work diagnostic")
    scoped=scope_match(L,raw)
    scoped_result={} if scoped["status"]=="UNSCOPED_CONDITIONAL_ONLY" else {"scope_contract":scoped}
    if scoped["status"] not in ("UNSCOPED_CONDITIONAL_ONLY","ASSERTED_SCOPE_MATCH_NOT_VERIFIED"):
        return dict(scoped_result,verdict=scoped["status"],
                    reason="Work-at-risk terms and objective require the same explicitly declared currency, market and reference date; no monetary comparison across incompatible scope.")
    # The work event ledger has its own cash, capacity and proof units.
    # An explicitly declared second complete operational contract is not
    # an incidental proposal description. Without a mapped disjoint joint
    # model it can invalidate even a numerically passing work scenario.
    overlap=sorted(set(raw)&{"owner_labor_contract","acquisition_cost_per_contact","acquisition_cost_scope",
                             "delivery_contract","batch_contract","recurring_contract","pilot_design_contract"})
    if overlap:
        return dict(scoped_result,verdict="UNMODELED_TERMS",unmodeled_terms=overlap,
                    reason="Explicit additional work, contact, delivery, cohort or obligation contract has no disjoint mapping into the dated work-at-risk ledger. Reconcile all terms and event units before any combined feasibility claim; do not delete or double-count the declared obligations.")
    standing=None
    if "standing_cost_contract" in raw:
        standing=StandingFlow({"standing_cost_contract":validate_standing_terms(raw["standing_cost_contract"])},L)
    envelope=preproof_work_exposure(raw["preproof_work_contract"],L,standing)
    result={**scoped_result,"verdict":"PREPROOF_WORK_DIAGNOSTIC_ONLY",
            "unassessed_proposal_fields":sorted(set(raw)-{"preproof_work_contract","dated_work_contract","mechanism","local_scope","standing_cost_contract"}),
            "conditional_preproof_work_audit":envelope,
            "plan_defensibility":{"status":"NOT_PROVEN","numeric_evidence_binding":"NOT_ESTABLISHED",
                                  "independent_review":"NOT_ESTABLISHED"}}
    # Only descriptors and linkage metadata have a defined non-economic
    # role here. A supplied scalar (even zero/null or equal to a dated
    # amount) has no proven role in the work ledger: it may overlap, conflict
    # or be an omitted obligation. Do not silently assign reference-only
    # scope, add amounts, or invent due dates. The pure dated diagnostic
    # needs no scalar proposal fields to retain its exact packet-label link.
    unknown=sorted(set(result["unassessed_proposal_fields"])-set((*FIELDS,"evidence_ids","id")))
    if unknown:
        result["unmodeled_proposal_terms"]={k:raw[k] for k in unknown}
        envelope["modeled_subset_only"]=True
        envelope["authority"]="MODELED SUBSET OF DECLARED COMMITMENTS ONLY; ADDITIONAL TERMS UNRESOLVED; NOT A COMPLETE EXPOSURE BOUND OR PLAN"
        envelope["unresolved"].append("UNBOUND_ADDITIONAL_PROPOSAL_TERMS")
        if envelope["status"]=="CONDITIONAL_ENVELOPE_FITS_NOT_PLAN_PROOF":
            envelope["status"]="HOLD_INCOMPLETE_OR_UNBOUNDED_EXPOSURE"
    if "dated_work_contract" in raw:
        from work_at_risk_timeline import audit_timeline
        result["conditional_dated_work_audit"]=audit_timeline(raw["dated_work_contract"],raw["preproof_work_contract"],envelope,L,budget,standing=standing)
    if unknown:
        # Run the existing monetary model first so known violations and
        # partial cash traces are retained. A passing subset check cannot
        # establish a passing combined check. A known modeled breach is
        # still a reason to revise/stop the stated path.
        def mark_subset(a,keys):
            a["modeled_subset_limit_checks"]={k:a[k] for k in keys if k in a}
            for k,v in a["modeled_subset_limit_checks"].items():
                if v is True:a[k]=None
        mark_subset(envelope,("preproof_cap_fits","total_cap_fits","cash_backing_fits","peak_funding_cap_fits"))
        dated=result.get("conditional_dated_work_audit")
        if dated is not None:
            dated["modeled_subset_only"]=True
            dated["authority"]="MODELED SUBSET OF DECLARED ORDERED SCENARIO; ADDITIONAL TERMS UNRESOLVED; NO COMPLETE CASH, CAPACITY OR OBJECTIVE PROOF OR AUTHORITY"
            if dated["status"]=="CONDITIONAL_DATED_DIAGNOSTIC_ONLY":
                dated["status"]="HOLD_DATED_WORK_UNRESOLVED"
            mark_subset(dated,("before_cleared_threshold_cap_fits","no_proof_release_cap_fits",
                              "total_expense_cap_fits","cash_backing_fits","owner_time_fits"))
            peak=dated.get("peak_funding_check")
            if peak is not None:mark_subset(peak,("fits",))
            metric=dated.get("conditional_objective_check")
            if metric is not None:
                metric.update(modeled_subset_amount=metric["amount"],amount=None,target_met_on_declared_path=None,
                              authority="ADDITIONAL_PROPOSAL_TERMS_UNRESOLVED; MODELED SUBSET AMOUNT ONLY; NO OBJECTIVE COMPARISON OR AUTHORITY")
    result["conditional_operating_plan"]=held_work_operating_plan(goal,raw,L,result)
    return result


def contract(goal):
    target, cap = num(goal["target"], "target"), num(goal["cap"], "cap")
    days = integer(goal["deadline_days"], "deadline")
    if not target or not 1 <= days <= 3660:
        raise ValueError("target must be positive and deadline within 1–3660 days")
    mode = goal.get("target_kind")
    if mode is None:
        text = goal["objective"].lower()
        mode = "collected_cash" if re.search(r"collect|customer payments|gross receipts", text) and not re.search(r"net|profit", text) else "net_cash"
    if mode not in ("collected_cash", "net_cash"):
        raise ValueError("target_kind must be collected_cash or net_cash")
    preproof = num(goal.get("preproof_cap", 0), "preproof_cap")
    cash = num(goal.get("starting_cash", cap), "starting_cash")
    if preproof > cap:
        raise ValueError("preproof cap exceeds spending ceiling")
    L={"target": target, "cap": cap, "deadline": days, "mode": mode, "preproof": preproof, "cash": cash,
       "default_preproof": "preproof_cap" not in goal, "default_cash": "starting_cash" not in goal,
       "default_target_kind":goal.get("target_kind") is None,
       "scope":validate_scope(goal["objective_scope"],objective=True) if "objective_scope" in goal else None}
    funding=funding_contract(goal,L)
    if "objective_funding_basis" in goal:
        L.update(cap=D(funding["remaining_spending_cap"]),preproof=D(funding["remaining_preproof_cap"]),cash=D(funding["deployable_starting_cash"]))
    L["funding"]=funding
    return L


DELIVERY_SCOPE="CASH_BACKED_SUPPLIER_COMMITMENT_THEN_ACCEPTED_SERVICE_THEN_CLEARANCE_NO_PREPAY_OR_POST_DELIVERY_CLAIMS_IN_SCENARIO"
DELIVERY_FIELDS={"delivery_contract":"Explicit independent-unit supplier commitment, accepted service lag, post-acceptance clearance lag, and positive late-clearance sensitivity. No prepay, overlapping batch/renewal, or post-delivery claims in this limited scenario."}


def delivery_terms(raw,p):
    if not isinstance(raw,dict) or set(raw)!={"scope","acceptance_lag_days","post_acceptance_clearance_days","late_clearance_sensitivity_days"} or raw["scope"]!=DELIVERY_SCOPE:
        raise ValueError("limited independent service delivery contract requires exact dates and scope")
    if p["customer_prepay"]:raise ValueError("prepaid delivery requires explicit restricted-payment/refund model")
    a=integer(raw["acceptance_lag_days"],"acceptance lag")
    c=integer(raw["post_acceptance_clearance_days"],"post-acceptance clearance lag")
    delay=integer(raw["late_clearance_sensitivity_days"],"late clearance sensitivity")
    if a+c!=p["collection_days"] or not 1<=delay<=3660:
        raise ValueError("collection_days must equal acceptance plus clearance lag; bounded positive adverse delay required")
    return {"scope":DELIVERY_SCOPE,"acceptance_lag_days":a,"post_acceptance_clearance_days":c,"late_clearance_sensitivity_days":delay}



PAYER_ROUTE_SCOPE="OWN_EARNED_FEE_ONLY_VENDOR_PAYMENT_EXCLUDED_FROM_OTHER_COSTS"
PAYER_ROUTE_FIELDS={"payer_route_contract":
    "Explicit one-off coordination payment route: scope OWN_EARNED_FEE_ONLY_VENDOR_PAYMENT_EXCLUDED_FROM_OTHER_COSTS, "
    "route BUYER_PAYS_VENDOR_DIRECT, COORDINATOR_BEAR_UNREIMBURSED or COORDINATOR_ADVANCES_REIMBURSED, "
    "vendor_amount_per_sale and reimbursement_lag_days (only for reimbursed advances). Price is ONLY separately earned coordinator fee; "
    "cost_per_sale includes all other costs, including any reimbursement collection costs, and excludes this vendor payment. "
    "Conditional diagnostic only; not a supplier quote, approved pilot or fit.",
    "payer_adverse_contract":"Optional exact fixed nonprepaid payer liability scope FIXED_NONPREPAID_PAYER_FULL_REJECTION_OR_FULL_POSTCLEARANCE_FEE_REFUND: explicit max_additional_rejection_cost_per_booked_unit, rejection_resolution_days_after_acceptance_due, max_additional_refund_cost_per_refunded_unit, refund_due_days_after_late_fee_clearance. Full gross own fee reversal and no principal recovery in either adverse branch; explicit finite costs only, joined conditional no-adverse path reserves through every declared tail and stops on adverse observation; optional matched owner-labor envelope requires exact adverse scope and explicit rejection assessment/remedy and fee refund work."}
PAYER_ADVERSE_SCOPE="FIXED_NONPREPAID_PAYER_FULL_REJECTION_OR_FULL_POSTCLEARANCE_FEE_REFUND"

def payer_adverse_terms(raw):
    amounts=("max_additional_rejection_cost_per_booked_unit","max_additional_refund_cost_per_refunded_unit")
    dates=("rejection_resolution_days_after_acceptance_due","refund_due_days_after_late_fee_clearance")
    if not isinstance(raw,dict) or set(raw)!={"scope",*amounts,*dates} or raw["scope"]!=PAYER_ADVERSE_SCOPE:
        raise ValueError("exact bounded rejection/remedy and post-clearance full own-fee refund contract required")
    timing={k:integer(raw[k],k) for k in dates}
    if any(v>3660 for v in timing.values()):raise ValueError("adverse remedy or refund lag outside model bounds")
    return {"scope":PAYER_ADVERSE_SCOPE,**{k:str(num(raw[k],k)) for k in amounts},**timing}

PAYER_ROUTE_NAMES={"BUYER_PAYS_VENDOR_DIRECT","COORDINATOR_BEAR_UNREIMBURSED","COORDINATOR_ADVANCES_REIMBURSED"}

def payer_route_terms(raw):
    if (not isinstance(raw,dict) or set(raw)!={"scope","route","vendor_amount_per_sale","reimbursement_lag_days"}
        or raw["scope"]!=PAYER_ROUTE_SCOPE or not isinstance(raw["route"],str) or raw["route"] not in PAYER_ROUTE_NAMES):
        raise ValueError("exact independent coordinator fee and disjoint vendor payer-route terms required")
    route=raw["route"]
    amount=raw["vendor_amount_per_sale"]
    if amount is None and route=="BUYER_PAYS_VENDOR_DIRECT":
        pass # Outside coordinator cash; unknown buyer's total outlay stays visible.
    else:
        amount=num(amount,"vendor_amount_per_sale")
        if amount<=ZERO:raise ValueError("positive vendor amount required; no inferred free vendor service")
    lag=raw["reimbursement_lag_days"]
    if route=="COORDINATOR_ADVANCES_REIMBURSED":
        lag=integer(lag,"reimbursement_lag_days")
        if not 0<=lag<=3660:raise ValueError("bounded reimbursement clearance lag required")
    elif lag is not None:
        raise ValueError("only an explicit advance has reimbursement timing")
    return {"scope":PAYER_ROUTE_SCOPE,"route":route,"vendor_amount_per_sale":None if amount is None else str(amount),
            "reimbursement_lag_days":lag}

def payer_route_cash_terms(p):
    r=p.get("payer_route_contract")
    if r is None:return ZERO,ZERO
    r=payer_route_terms(r)
    amount=D(r["vendor_amount_per_sale"] or "0")
    return (amount if r["route"]=="COORDINATOR_BEAR_UNREIMBURSED" else ZERO,
            amount if r["route"]=="COORDINATOR_ADVANCES_REIMBURSED" else ZERO)


def candidate(raw, evidence, excluded, *, allow_payer_route=False, allow_payer_owner_labor=False):
    if not isinstance(raw, dict):
        raise ValueError("candidate not an object")
    if "payer_route_contract" in raw and not allow_payer_route:
        raise ValueError("payer route requires its exact structural audit; never flatten into ordinary seller economics")
    if "payer_adverse_contract" in raw and ("payer_route_contract" not in raw or not allow_payer_route):
        raise ValueError("payer adverse liability cannot be detached from exact payer route")
    if "batch_contract" in raw:
        raise ValueError("batch contract requires explicit structural batch audit; never flatten into independent sales")
    if "recurring_contract" in raw:
        raise ValueError("recurring contract requires explicit structural cohort audit; never flatten into independent sales")
    text = {}
    for key in FIELDS:
        value = raw.get(key)
        if not isinstance(value, str) or not value.strip() or len(value) > 240:
            raise ValueError("missing or malformed " + key)
        text[key] = value.strip()
    combined = " ".join(text.values())
    # The ordinary small-capital route has no verified financial-services permission.
    if re.search(r'\b(?:peer[- ]to[- ]peer lending|direct deposit services|loan origination|money transmission)\b',combined,re.I):
        raise ValueError('regulated financial-service mechanism lacks verified authorization')
    if excluded(combined) or FORBIDDEN.search(combined):
        raise ValueError("outside independent commercial scope")
    if raw.get("inventory_required", False) is not False:
        raise ValueError("inventory ownership outside mechanism search scope")
    eids = raw.get("evidence_ids", [])
    if not isinstance(eids, list) or any(not isinstance(i, str) or i not in evidence for i in eids):
        raise ValueError("unknown or excluded source evidence")
    p = dict(text, evidence_ids=list(dict.fromkeys(eids)))
    for k in ("price", "cost_per_sale", "setup_cost", "fee_rate", "reply_rate", "close_rate"):
        p[k] = num(raw[k], k)
    for k in ("setup_days", "sales_days", "collection_days", "contacts_per_day", "market_sales", "capacity_per_day"):
        p[k] = integer(raw[k], k)
    if p["price"] <= 0:raise ValueError("price must be greater than zero")
    for k in ("fee_rate","reply_rate","close_rate"):
        if p[k] > ONE or (k=="fee_rate" and p[k]==ONE):raise ValueError(k+" must be a fractional rate in [0,1] (fee_rate below 1); received "+str(p[k]))
    if any(p[k] > 3660 for k in ("setup_days", "sales_days", "collection_days")):
        raise ValueError("timing outside model bounds")
    if type(raw.get("customer_prepay", False)) is not bool:
        raise ValueError("customer_prepay must be boolean")
    p["customer_prepay"] = raw.get("customer_prepay", False)
    p["inventory_required"] = False
    if raw.get("local_scope") is not None:p["local_scope"]=validate_scope(raw["local_scope"])
    if "delivery_contract" in raw:p["delivery_contract"]=delivery_terms(raw["delivery_contract"],p)
    if set(raw) & set(ACQUISITION_FIELDS):
        if raw.get("acquisition_cost_scope") != CONTACT_COST_SCOPE or raw.get("acquisition_cost_per_contact") is None:
            raise ValueError("explicit per-contact cost and disjoint acquisition cost scope required")
        p["acquisition_cost_per_contact"] = num(raw["acquisition_cost_per_contact"], "acquisition_cost_per_contact")
        p["acquisition_cost_scope"] = CONTACT_COST_SCOPE
    if "standing_cost_contract" in raw:
        p["standing_cost_contract"]=validate_standing_terms(raw["standing_cost_contract"])
    if "payer_route_contract" in raw:
        if "owner_labor_contract" in raw and not allow_payer_owner_labor:
            raise ValueError("payer owner labor requires exact budget and fixed scope audit")
        if p["customer_prepay"] or any(k in raw for k in ("batch_contract","recurring_contract","preproof_work_contract")):
            raise ValueError("payer route diagnostic supports one-off nonprepaid cash only; no overlapping work, batch or renewal model")
        if "pilot_design_contract" in raw and ("delivery_contract" not in p or "acquisition_cost_per_contact" not in p):
            raise ValueError("fixed payer-route pilot requires explicit delivery and distinct eligible-contact costs")
        p["payer_route_contract"]=payer_route_terms(raw["payer_route_contract"])
        if "payer_adverse_contract" in raw:
            if "pilot_design_contract" not in raw:
                raise ValueError("payer adverse contract requires fixed pilot")
            p["payer_adverse_contract"]=payer_adverse_terms(raw["payer_adverse_contract"])
    return p


def validate_standing_terms(raw):
    if not isinstance(raw,dict) or set(raw)!={"scope","payments"} or raw["scope"]!=STANDING_COST_SCOPE:
        raise ValueError("standing_cost_contract requires exact disjoint, fully specified noncancellable scope")
    rows=raw["payments"]
    if not isinstance(rows,list) or not 1<=len(rows)<=3661:
        raise ValueError("standing payments require a finite explicit schedule")
    seen=set(); payments=[]
    for row in rows:
        if not isinstance(row,dict) or set(row)!={"id","due_day","amount"}:
            raise ValueError("standing payment requires exact id, due_day and amount")
        key=row["id"]
        if not isinstance(key,str) or not key.strip() or len(key)>160 or key in seen:
            raise ValueError("duplicate or missing standing payment ID")
        day=integer(row["due_day"],"standing due day")
        amount=num(row["amount"],"standing amount")
        if day>3660 or amount<=0:
            raise ValueError("standing payment day or amount outside model bounds")
        seen.add(key);payments.append({"id":key,"due_day":day,"amount":str(amount)})
    return {"scope":STANDING_COST_SCOPE,"payments":sorted(payments,key=lambda x:(x["due_day"],x["id"]))}


class StandingFlow:
    """All noncancellable fixed costs reserved from initial cash at commitment.
    This deliberately does not assume future sales fund a standing liability.
    Dates after the objective deadline are not silently omitted: refuse until
    a longer obligation horizon or another contract model is supplied.
    """
    def __init__(self,p,L):
        self.explicit="standing_cost_contract" in p
        rows=p.get("standing_cost_contract",{}).get("payments",[])
        if any(row["due_day"]>L["deadline"] for row in rows):
            raise ValueError("standing obligations after deadline require an explicit longer obligation-horizon model")
        self.rows=sorted(rows,key=lambda x:(x["due_day"],x["id"]))
        self.next_payment=0
        self.total=sum((D(r["amount"]) for r in rows),ZERO)
        self.paid=self.reserve=ZERO
        self.active=False

    def activate(self):
        self.active=True
        self.reserve=self.total
        return self.total

    def payments_through(self,day):
        # Yield after updating reserve so snapshots reflect each exact payment.
        if not self.active:return
        while self.next_payment<len(self.rows) and self.rows[self.next_payment]["due_day"]<=day:
            row=self.rows[self.next_payment];self.next_payment+=1
            amount=D(row["amount"]);self.reserve-=amount;self.paid+=amount
            yield row["due_day"],row,amount

    def report(self):
        return {"standing_cost_status":"EXPLICIT_CONDITIONAL_FULLY_CASH_BACKED_SCHEDULE" if self.explicit else "UNSPECIFIED_STANDING_COST_NOT_INCLUDED",
                "standing_cost_committed":str(self.total if self.active else ZERO),
                "standing_cost_spend":str(self.paid),"standing_cost_outstanding":str(self.reserve),
                "standing_cost_schedule_amount":str(self.total)}


def variant(p, name):
    # These are consciously hypothetical sensitivity directions, not percentiles.
    if name == "base":
        return p
    stress = name == "stress"
    q = dict(p)
    for k, down, up in (("price", "0.8", "1.2"), ("cost_per_sale", "1.25", "0.8"),
                        ("reply_rate", "0.5", "1.25"), ("close_rate", "0.5", "1.25"),
                        ("setup_cost", "1.25", "0.8")):
        q[k] = p[k] * D(down if stress else up)
    for k in ("reply_rate", "close_rate"):
        q[k] = min(ONE, q[k])
    for k in ("setup_days", "sales_days", "collection_days"):
        q[k] = ceil(D(p[k]) * D("1.5" if stress else "0.8"))
    if "delivery_contract" in p:
        d=p["delivery_contract"]
        multiplier=D("1.5" if stress else "0.8")
        a=ceil(D(d["acceptance_lag_days"])*multiplier);c=ceil(D(d["post_acceptance_clearance_days"])*multiplier)
        q["delivery_contract"]=dict(d,acceptance_lag_days=a,post_acceptance_clearance_days=c)
        q["collection_days"]=a+c
    q["contacts_per_day"] = floor(D(p["contacts_per_day"]) * D("0.75" if stress else "1.25"))
    if "standing_cost_contract" in p:
        q["standing_cost_contract"]={"scope":STANDING_COST_SCOPE,
            "payments":[dict(row,amount=str(D(row["amount"])*D("1.25" if stress else "0.8"))) for row in p["standing_cost_contract"]["payments"]]}
    if "acquisition_cost_per_contact" in p:
        q["acquisition_cost_per_contact"] = p["acquisition_cost_per_contact"] * D("1.25" if stress else "0.8")
    return q


class ContactFlow:
    """Conditional paid contact schedule, with actual dated attempt costs.
    Legacy omitted contact cost is NOT evidence that contacts are free.
    Paid attempts generate only a hypothetical conversion cohort after lag.
    """
    def __init__(self, p):
        self.explicit = "acquisition_cost_per_contact" in p
        self.price = p.get("acquisition_cost_per_contact", ZERO)
        self.rate = p["reply_rate"] * p["close_rate"]
        self.expected = ZERO
        self.pending = {}
        self.contacts = 0
        self.spent = ZERO

    def attempt(self, day, count, lag, budget):
        affordable = count if not self.price else min(count, max(0, floor(budget / self.price)))
        self.contacts += affordable
        cost = self.price * affordable
        self.spent += cost
        new = self.expected + (affordable*self.rate if isinstance(self.rate,Fraction) else D(affordable)*self.rate)
        potential = (rational_floor(new)-rational_floor(self.expected) if isinstance(new,Fraction)
                     else floor(new)-floor(self.expected))
        self.expected = new
        if potential:
            self.pending[day+lag] = self.pending.get(day+lag, 0) + potential
        return affordable, cost

    def mature(self, day):
        return self.pending.pop(day, 0)

    def report(self):
        return {"acquisition_spend": str(self.spent),
                "acquisition_cost_status": "EXPLICIT_CONDITIONAL_ATTEMPT_COST_NOT_VERIFIED" if self.explicit else "UNSPECIFIED_PER_CONTACT_COST_NOT_INCLUDED",
                "acquisition_cost_per_contact": str(self.price) if self.explicit else None}


def contact_unit_after_acquisition(p):
    direct = p["price"] - p["cost_per_sale"] - p["price"]*p["fee_rate"]
    cost = p.get("acquisition_cost_per_contact", ZERO)
    rate = p["reply_rate"]*p["close_rate"]
    return Fraction(direct)-Fraction(cost)/Fraction(rate) if rate else (None if cost else Fraction(direct))


def read(p, L, *, trace=False, allow_assumed_proof_release=True, clearance_delay=0, reimbursement_failure=False):
    """Forward cash ledger, bounded by real time/capital/capacity.
    Every opening is a separate alternative, never an additive portfolio.
    All expenses reserve cap at booking; fees settle with receipts, costs precede receipts unless full customer prepayment funds them.
    Explicit standing obligations are all reserved in own cash at setup and
    paid on their due dates even after the target is reached.
    The legacy conditional scenario assumes that cleared receipts release the
    preproof cash constraint. That is a hypothesis, never authorization.
    The separate no-release scenario conservatively reserves all modelled
    expenditures (including receipt-funded costs) against the preproof cap.
    """
    route=p.get("payer_route_contract")
    borne,advance=payer_route_cash_terms(p)
    if route and (allow_assumed_proof_release or p["customer_prepay"]):
        raise ValueError("routed cash only under no-proof-release, nonprepaid independent cash diagnostic")
    if reimbursement_failure and not advance:
        raise ValueError("reimbursement failure sensitivity requires an explicit advance")
    price, fixed = p["price"], p["setup_cost"]
    cost, fee = p["cost_per_sale"]+borne+advance, price * p["fee_rate"]
    direct = cost + fee  # Gross outbound commitment, including advance principal.
    rate = p["reply_rate"] * p["close_rate"]
    unit = price - direct + (ZERO if reimbursement_failure else advance)
    reimbursement_due={}
    reimbursed=ZERO
    reimbursement_failed=False
    delivery=p.get("delivery_contract")
    clearance_delay=integer(clearance_delay,"clearance delay")
    if clearance_delay>3660 or clearance_delay and not delivery:raise ValueError("bounded late clearance sensitivity requires explicit delivery contract")
    if delivery:delivery_terms(delivery,p)
    actual_clearance_lag=p["collection_days"]+clearance_delay
    accepted=0;acceptance_due={}
    booked = settled = contacts = 0
    gross = spent = committed = received = peak = ZERO
    reached = None
    due = {}
    reasons = set()
    events = []
    flow = ContactFlow(p)
    standing = StandingFlow(p,L)
    expense_limit = L["cap"] if allow_assumed_proof_release else min(L["cap"], L["preproof"])

    def event(day, action, *, receipt=ZERO, spend=ZERO, reservation=ZERO,
              bookings=0, settlements=0, acceptances=0, contact_count=0, standing_payment_id=None, principal=ZERO):
        if trace:
            events.append({"day":day,"action":action,"receipt_delta":str(receipt),
                "spend_delta":str(spend),"commitment_delta":str(reservation),
                "booked_delta":bookings,"settled_delta":settlements,"accepted_delta":acceptances if delivery else None,"contact_delta":contact_count,
                "accepted_service_units":accepted if delivery else None,"earned_but_unpaid_cash":str(price*accepted-received) if delivery else None,
                "committed_spend":str(committed),"unpaid_committed_expense":str(committed-spent),
                "net_cash_after_pending_expense":str(received+reimbursed-committed),
                "available_cash":str(L["cash"]+received+reimbursed-spent),
                "available_cash_after_standing_reserve":str(L["cash"]+received+reimbursed-spent-standing.reserve),
                "standing_cost_outstanding":str(standing.reserve),"standing_payment_id":standing_payment_id,
                "unsettled_sales":booked-settled})
            if route:
                events[-1].update(principal_reimbursement_delta=str(principal),
                    vendor_advance_disbursed=str(advance*booked),principal_reimbursed=str(reimbursed),
                    principal_outstanding=str(advance*booked-reimbursed))
                # A joint delivery route exposes actual modeled booking
                # components separately, never a second expense posting.
                if delivery:
                    events[-1].update(vendor_payment_delta=str((borne+advance)*bookings),
                        vendor_payment_authority="COMPONENT_OF_BOOK_SPEND_NOT_ADDITIONAL_COST",
                        vendor_outside_operator_cash=route["route"]=="BUYER_PAYS_VENDOR_DIRECT")
    def reimburse(day,count):
        nonlocal reimbursed,reimbursement_failed
        if count:
            if reimbursement_failure:
                reimbursement_failed=True
                reasons.add("VENDOR_REIMBURSEMENT_MISSED_STOP_NEW_COMMITMENTS")
                event(day,"MISSED_VENDOR_REIMBURSEMENT")
                return
            amount=advance*count
            reimbursed+=amount
            event(day,"CLEAR_VENDOR_REIMBURSEMENT",principal=amount)

    def acceptance(day,count):
        nonlocal accepted
        if count:
            accepted+=count
            event(day,"ACCEPT_SERVICE",acceptances=count)
    def target_metric():
        # Every irrevocably booked expense is already owed in the cash
        # model, even when a supplier or fee will be paid from later receipts.
        # Do not mark a net target reached using a temporary cash surplus.
        return received if L["mode"]=="collected_cash" else received+reimbursed-committed

    if fixed > min(L["preproof"], L["cap"], L["cash"]):
        reasons.add("PREPROOF_OR_STARTING_CAPITAL")
    elif fixed+standing.total > min(L["preproof"],L["cap"],L["cash"]):
        reasons.add("STANDING_COMMITMENT_OR_CASH")
    elif p["setup_days"] > L["deadline"]:
        reasons.add("SETUP_AFTER_DEADLINE")
    elif price-direct+advance <= 0 and (L["mode"] == "net_cash" or p["customer_prepay"]):
        reasons.add("NONPOSITIVE_UNIT_CASH")
    else:
        spent = committed = peak = fixed
        event(0,"SETUP_SPEND",spend=fixed,reservation=fixed)
        if standing.explicit:
            committed+=standing.activate()
            peak=max(peak,spent+standing.reserve)
            event(0,"RESERVE_STANDING_COST",reservation=standing.total)
        def booking(day, potential):
            nonlocal booked, gross, committed, spent, peak, received, settled, reached
            if potential <= 0:
                reasons.add("CONVERSION_OR_CONTACTS")
                return
            count = min(potential, p["capacity_per_day"], max(0, p["market_sales"] - booked))
            if count < potential:
                reasons.add("FULFILMENT_OR_MARKET")
            active_limit = expense_limit if settled else min(expense_limit, L["preproof"])
            affordable = max(0, floor((active_limit - committed) / direct)) if direct > 0 else count
            if not p["customer_prepay"] and cost > 0:
                room = L["cash"] + received + reimbursed - spent - standing.reserve
                if not settled:
                    room = min(room, L["preproof"] - spent - standing.reserve)
                affordable = min(affordable, max(0, floor(room / cost)))
            if affordable < count:
                reasons.add("SPENDING_OR_WORKING_CAPITAL")
                if direct*count > active_limit-committed and (not settled or not allow_assumed_proof_release):
                    reasons.add("PREPROOF_COMMITMENT_CAP")
            count = min(count, affordable)
            if not count:
                return
            booked += count
            gross += price * count
            committed += direct * count
            if not p["customer_prepay"]:
                spent += cost * count
                peak = max(peak, spent + standing.reserve - received - reimbursed)
            event(day,"BOOK",spend=ZERO if p["customer_prepay"] else cost*count,
                  reservation=direct*count,bookings=count)
            if advance:
                d=day+route["reimbursement_lag_days"]
                if d==day:reimburse(day,count)
                else:reimbursement_due[d]=reimbursement_due.get(d,0)+count
            if delivery:
                d=day+delivery["acceptance_lag_days"]
                if d==day:acceptance(day,count)
                else:acceptance_due[d]=acceptance_due.get(d,0)+count
            if not actual_clearance_lag:
                settled += count
                received += price * count
                spent += (direct if p["customer_prepay"] else fee) * count
                event(day,"CLEAR",receipt=price*count,spend=(direct if p["customer_prepay"] else fee)*count,settlements=count)
                metric = target_metric()
                if metric >= L["target"]:
                    reached = day
            else:
                d = day + actual_clearance_lag
                due[d] = due.get(d, 0) + count

        for day in range(L["deadline"] + 1):
            for d,row,amount in standing.payments_through(day):
                spent+=amount
                event(d,"PAY_STANDING_COST",spend=amount,standing_payment_id=row["id"])
            if advance:reimburse(day,reimbursement_due.pop(day,0))
            if delivery:acceptance(day,acceptance_due.pop(day,0))
            n = due.pop(day, 0)
            settled += n
            received += price * n
            spent += (direct if p['customer_prepay'] else fee) * n
            if n:
                event(day,"CLEAR",receipt=price*n,spend=(direct if p['customer_prepay'] else fee)*n,settlements=n)
            metric = target_metric()
            if reached is None and metric >= L["target"]:
                reached = day
            if reached is not None or reimbursement_failed:
                continue
            if flow.explicit:
                # Honor matured cohorts before purchasing more contacts. All
                # paid acquisition occurs at acquisition, never at a successful sale.
                lag=p["sales_days"]
                if lag and day>=p["setup_days"]+lag and day+p["collection_days"]<=L["deadline"]:
                    booking(day,flow.mature(day))
                if reached is not None or reimbursement_failed or day<p["setup_days"] or booked>=p["market_sales"] or not p["capacity_per_day"]:
                    continue
                if day+lag+p["collection_days"]>L["deadline"]:
                    reasons.add("SETTLEMENT_DEADLINE")
                    continue
                active_limit=expense_limit if settled else min(expense_limit,L["preproof"])
                count, charge=flow.attempt(day,p["contacts_per_day"],lag,
                    min(active_limit-committed,L["cash"]+received+reimbursed-spent-standing.reserve))
                if count<p["contacts_per_day"]:
                    reasons.add("ACQUISITION_PREPROOF_OR_WORKING_CAPITAL")
                contacts+=count
                spent+=charge; committed+=charge
                peak=max(peak,spent+standing.reserve-received-reimbursed)
                if count:
                    event(day,"ACQUIRE_CONTACTS",spend=charge,reservation=charge,contact_count=count)
                if not lag:
                    booking(day,flow.mature(day))
            else:
                if day < p["setup_days"] + p["sales_days"]:
                    continue
                if day + p["collection_days"] > L["deadline"]:
                    reasons.add("SETTLEMENT_DEADLINE")
                    continue
                count,_=flow.attempt(day,p["contacts_per_day"],0,ZERO)
                contacts+=count
                booking(day,flow.mature(day))
    net = received + reimbursed - spent
    # Backward requirement: exact monetary gap before any demand assumption.
    acquisition_adjusted_unit=contact_unit_after_acquisition(p)
    if route and acquisition_adjusted_unit is not None:
        acquisition_adjusted_unit-=Fraction(borne+(advance if reimbursement_failure else ZERO))
    divisor = price if L["mode"] == "collected_cash" else acquisition_adjusted_unit
    # Continuous lower bound only when paid contact costs are supplied:
    # integer rounding of required contacts or wasted capacity can require more.
    need = None if divisor is None or divisor <= 0 else rational_ceil(Fraction(L["target"] + (fixed+standing.total if L["mode"] == "net_cash" else ZERO)) / Fraction(divisor))
    selling_days = max(0, L["deadline"] - p["setup_days"] - p["sales_days"] - p["collection_days"] + 1)
    needed_contacts = None if need is None or rate <= 0 else rational_ceil(Fraction(need)/Fraction(rate))
    output = {
        "booked_revenue": str(gross), "collected_cash": str(received), "net_cash": str(net),
        "total_spend": str(spent), "committed_spend":str(committed), "peak_working_cash": str(max(peak, ZERO)),
        "booked_sales": booked, "settled_sales": settled, "contacts_modelled": contacts,
        "first_target_day": reached, "meets_target": reached is not None,
        "required_settled_sales": need, "required_contacts_at_assumed_conversion": needed_contacts,
        "required_contacts_per_selling_day": None if needed_contacts is None or not selling_days else ceil(D(needed_contacts) / D(selling_days)),
        "available_selling_days": selling_days, "unit_cash": str(unit), "binding": sorted(reasons),
        **flow.report(), **standing.report(), "unit_cash_after_assumed_contact_acquisition":str(D(acquisition_adjusted_unit.numerator)/D(acquisition_adjusted_unit.denominator)) if flow.explicit and acquisition_adjusted_unit is not None else None,
        "unit_cash_after_assumed_contact_acquisition_fraction":{"numerator":acquisition_adjusted_unit.numerator,"denominator":acquisition_adjusted_unit.denominator} if flow.explicit and acquisition_adjusted_unit is not None else None,
        "required_settled_sales_authority":"NECESSARY_LOWER_BOUND_BEFORE_DISCRETE_CONTACT_ROUNDING_OR_WASTE" if flow.explicit else "CONDITIONAL_EXCLUDES_UNSPECIFIED_PER_CONTACT_COST",
        "delivery_contract_status":"EXPLICIT_CONDITIONAL_ACCEPTANCE_NOT_OBSERVED" if delivery else "UNSPECIFIED_ACTUAL_DELIVERY_OR_ACCEPTANCE",
        "accepted_service_units":accepted if delivery else None,
        "earned_but_unpaid_cash":str(price*accepted-received) if delivery else None,
        "unpaid_committed_expense":str(committed-spent),
        "net_cash_after_pending_expense":str(received+reimbursed-committed),
        "target_metric_basis":"CLEARED_GROSS_RECEIPTS" if L["mode"]=="collected_cash" else "CLEARED_RECEIPTS_LESS_ALL_INCURRED_COMMITMENTS",
        "clearance_delay_sensitivity_days":clearance_delay if delivery else None,
        "cash_not_counted": "No sales collected beyond deadline; booked revenue is not cash.",
    }
    if route:
        output.update(payer_route=route["route"],
            vendor_cost_borne=str(borne*booked),vendor_advance_disbursed=str(advance*booked),
            principal_reimbursed=str(reimbursed),principal_outstanding=str(advance*booked-reimbursed),
            vendor_amount_outside_operator_cash=(None if route["vendor_amount_per_sale"] is None else
                str(D(route["vendor_amount_per_sale"])*booked)) if route["route"]=="BUYER_PAYS_VENDOR_DIRECT" else None,
            reimbursement_failure_assumed=bool(reimbursement_failure),
            reimbursement_missed_and_new_commitments_stopped=reimbursement_failed,
            target_metric_basis="CLEARED_OWN_EARNED_FEE_RECEIPTS_EXCLUDING_VENDOR_PRINCIPAL" if L["mode"]=="collected_cash"
                else "CLEARED_OWN_FEE_PLUS_ACTUAL_MODELED_PRINCIPAL_RECOVERY_LESS_GROSS_COMMITMENTS",
            required_settled_sales_authority="NECESSARY_LOWER_BOUND_ASSUMES_DECLARED_REIMBURSEMENT_OUTCOME_NOT_PROVEN",
            cash_not_counted="Vendor direct payment is outside operator cash. Cleared principal recovery never counts as earned collections; unrecovered advances reduce net cash. Gross commitments, including advances, consume the cap even after recovery.")
    if trace:
        output["cash_events"] = events
    return output


def payer_route_audit(p,L,peak_terms=None,*,pilot=None,budget=None,labor=None):
    """Separate own earnings from pass-through principal; no proof or authorization."""
    r=p["payer_route_contract"]
    if (budget is None)!=(labor is None) or budget is not None and (pilot is None or "delivery_contract" not in p):
        raise ValueError("payer owner time requires complete matched fixed pilot")
    is_advance=r["route"]=="COORDINATOR_ADVANCES_REIMBURSED"
    def path(q, failure=False, delay=0):
        v=read(q,L,trace=True,allow_assumed_proof_release=False,reimbursement_failure=failure,clearance_delay=delay)
        v["peak_funding_check"]=None if peak_terms is None else peak_funding_path_check(peak_terms,v["peak_working_cash"])
        return v
    base=path(p)
    failure=path(p,True) if is_advance else None
    stress=path(variant(p,"stress"),is_advance)
    zero=path(dict(p,reply_rate=ZERO))
    failed=[name for name,v in (("declared",base),("reimbursement_failure",failure),("simultaneous_stress",stress),("zero_conversion",zero))
            if v is not None and v["peak_funding_check"] is not None and not v["peak_funding_check"]["fits"]]
    proofs=["actual independently accepted own coordination fee and buyer/provider role, same unit, place and date",
            "matched vendor agreement, actual payer and payment terms; prove all nonvendor costs disjoint",
            "measured demand, acquisition, delivery/acceptance, owner time, obligations, fixed pilot and downside",
            "authenticated independent whole-plan review and separate execution authorization"]
    if is_advance:proofs.insert(2,"actual advance authority, principal clearance, collection costs and nonreimbursement exposure")
    out={"contract":r,"supplied_terms":{k:str(v) if isinstance(v,D) else v for k,v in p.items()},
            "objective_limits":{"target":str(L["target"]),"target_kind":L["mode"],"deadline_days":L["deadline"],
                                "starting_cash":str(L["cash"]),"cap":str(L["cap"]),"preproof_cap":str(L["preproof"])},
            "authority":"DECLARED_CONDITIONAL_PAYER_ROUTE_ONLY_NOT_FIT_OR_AUTHORITY",
            "status":"HOLD_DECLARED_PATH_MISSES_GOAL_OR_PEAK_LIMIT" if not base["meets_target"] or failed else "HOLD_JOINT_MODEL_AND_LOCAL_EVIDENCE",
            "no_proof_release":base,"reimbursement_failure_no_proof_release":failure,
            "simultaneous_stress_no_proof_release":stress,"zero_conversion_no_proof_release":zero,
            "failed_peak_paths":failed,
            "base_booked_cohort_no_reimbursement_net_if_all_base_commitments_incurred":str(D(base["collected_cash"])-D(base["committed_spend"])) if is_advance else None,
            "sensitivity_basis":"Declared scenarios, not probabilities; missed reimbursement stops new commitments at due time without reversing existing costs/fees. Fixed base exposure is arithmetic, not a feasible replay with future cash withheld.",
            "missing_whole_plan_proofs":proofs,"execution_authorized":False}
    if "delivery_contract" in p:
        late=path(p,False,p["delivery_contract"]["late_clearance_sensitivity_days"])
        out["late_fee_clearance_no_proof_release"]=late
        if "payer_adverse_contract" in p:
            out["adverse_cash_authority"]="FIXED PILOT AND JOINED NO-ADVERSE CONDITIONAL RESERVATION/STOP ENVELOPE; ORDINARY CASH PATHS EXCLUDE REJECTION/REFUND AND DO NOT ESTABLISH SAFE SCALE"
            out["missing_whole_plan_proofs"].append("actual rejection/remedy/refund and processor terms, disjoint incurred extra costs/fee reversals, dates and residual liability; conditional joined policy and owner workload still require independent commercial proof")
        if late["peak_funding_check"] is not None and not late["peak_funding_check"]["fits"]:
            out["failed_peak_paths"].append("late_fee_clearance")
        if not late["meets_target"] or out["failed_peak_paths"]:
            out["status"]="HOLD_DECLARED_PATH_MISSES_GOAL_OR_PEAK_LIMIT"
        if pilot is not None:
            fixed=pilot_design_audit(p,L,pilot,budget=budget,labor=labor)
            if budget is not None:
                # Only the complete fixed cohort and joined policy have a
                # bound owner schedule; plain cash paths above are not.
                out["fixed_pilot_owner_labor_contract"]=labor
                out["fixed_pilot_owner_time_budget"]=budget
                out["owner_time_authority"]="ONLY FIXED PILOT AND JOINED CONDITIONAL ENVELOPE CHECKED; OTHER CASH PATHS DO NOT ESTABLISH OWNER CAPACITY"
                out["missing_whole_plan_proofs"].append("actual dated owner availability, vendor handling, accepted fee work, missed-principal collection/stop and where applicable distinct rejection assessment, resolution and full fee refund work; further recovery, disputes and exceptions remain unverified")
            out["fixed_pilot_design_audit"]=fixed
            if not fixed["fits"]:
                out["status"]="HOLD_FIXED_PAYER_ROUTE_PILOT_REQUIRES_REVISION"
        if is_advance and D(base["principal_outstanding"])>ZERO:
            out["status"]="HOLD_VENDOR_PRINCIPAL_OUTSTANDING_AT_DEADLINE"
    return out



# A separate cash *structure* in the existing GB1 audit; one finite collective
# delivery, not N independent sales or an amortized average cost. Deposits
# remain fully refundable and restricted until delivery. No assumed early
# release, unsourced slot count, recurring cycles, or partial fulfillment.
BATCH_FIELDS = {
    "minimum_paid_units": "Minimum cleared buyer payments required by the actual release terms",
    "maximum_paid_units": "Physical saleable units in the exact batch",
    "booking_cutoff_day": "Day on which the batch is committed or cancelled, after deposit clearance",
    "fulfillment_days": "Supplier commitment to completed, accepted joint delivery",
    "refund_days": "Cancellation to full customer refund",
    "shared_fulfillment_cost": "Complete fixed cash cost of the entire batch, not an allocation per unit",
    "delivery_capacity_units": "Actual total capacity of the single joint delivery",
}


PARTIAL_REFUND_SCOPE="FULL_GROSS_REFUND_ON_CANCELLED_UNITS_NO_POST_DELIVERY_CLAIMS_IN_SCENARIO"
PARTIAL_REFUND_FIELDS={
    "scope":"Explicit limited full-gross refund scenario with no post-delivery claims modelled; independently verify every actual obligation.",
    "cancelled_paid_units_at_cutoff":"Exact conditional count of already cleared paid units cancelling at cutoff, not a probability or observed demand.",
    "partial_refund_days":"Days from cutoff to gross refund of cancelled units if retained batch proceeds.",
    "refund_fee_per_unit":"Additional nonrefundable processor expense per fully refunded unit, for partial or full-batch cancellation. Reserve against every accepted order.",
}


PAYOUT_SCOPE="CONFIRMED_CASH_BACKED_ESCROW_RELEASE_AFTER_ACCEPTANCE"
PAYOUT_FIELDS={"scope":"Confirmed buyer funds in full cash-backed escrow before cutoff, inaccessible to operator until accepted delivery and dated processor payout; verify refund access.",
               "post_acceptance_payout_days":"Accepted delivery to cleared unrestricted cash; no revenue counted before actual modeled clearance."}


def batch_terms(raw,p,L):
    if not isinstance(raw,dict) or not set(BATCH_FIELDS)<=set(raw) or set(raw)-set(BATCH_FIELDS)-{"partial_refund_contract","payout_contract"}:
        raise ValueError("batch_contract requires exactly the documented fields; unknown obligations cannot disappear")
    b={k:(num(raw[k],k) if k=="shared_fulfillment_cost" else integer(raw[k],k)) for k in BATCH_FIELDS}
    if not (0 < b["minimum_paid_units"] <= b["maximum_paid_units"] <= b["delivery_capacity_units"]):
        raise ValueError("invalid batch minimum, physical maximum or delivery capacity")
    if b["booking_cutoff_day"]>L["deadline"] or any(b[k]>3660 for k in ("fulfillment_days","refund_days")):
        raise ValueError("batch cutoff or timing outside model bounds")
    if not p["customer_prepay"]:
        raise ValueError("this collective-delivery model requires fully cleared prepaid deposits")
    if "partial_refund_contract" in raw:
        r=raw["partial_refund_contract"]
        if not isinstance(r,dict) or set(r)!=set(PARTIAL_REFUND_FIELDS) or r.get("scope")!=PARTIAL_REFUND_SCOPE:
            raise ValueError("exact scoped partial_refund_contract required; unknown refund obligation cannot disappear")
        count=integer(r["cancelled_paid_units_at_cutoff"],"cancelled paid units at cutoff")
        lag=integer(r["partial_refund_days"],"partial refund days")
        fee=num(r["refund_fee_per_unit"],"refund fee per unit")
        if count>b["maximum_paid_units"] or lag>3660:
            raise ValueError("partial refund count or timing outside batch bounds")
        b["partial_refund_contract"]={"scope":PARTIAL_REFUND_SCOPE,"cancelled_paid_units_at_cutoff":count,
            "partial_refund_days":lag,"refund_fee_per_unit":str(fee)}
    if "payout_contract" in raw:
        r=raw["payout_contract"]
        if not isinstance(r,dict) or set(r)!=set(PAYOUT_FIELDS) or r.get("scope")!=PAYOUT_SCOPE:
            raise ValueError("exact cash-backed escrow and release terms required")
        lag=integer(r["post_acceptance_payout_days"],"post-acceptance payout days")
        if lag>3660:raise ValueError("payout timing outside model bounds")
        b["payout_contract"]={"scope":PAYOUT_SCOPE,"post_acceptance_payout_days":lag}
    return b


def read_batch(p,L,b,*,assume_authorized_cutoff=False,fixed_contacts=None,fixed_paid_units=None,reject_delivery=False):
    """One conditional batch: reserve fees at booking, ring-fence gross
    deposits until accepted delivery, pay full shared cost exactly once.

    Full gross refund on failure, processor fees conservatively nonrefundable.
    Rejection sensitivity assumes full supplier cost lost after commitment and
    the declared full-refund lag from delivery failure, not confirmed remedies.
    Costs paid at setup and commitment; anything else needs a different
    explicit model. Never finance a refundable obligation with itself.
    """
    price,fee=p["price"],p["price"]*p["fee_rate"]
    cutoff=b["booking_cutoff_day"]
    finish=cutoff+b["fulfillment_days"]
    payout_contract=b.get("payout_contract")
    payout_day=finish+(payout_contract["post_acceptance_payout_days"] if payout_contract else 0)
    earned_pending=ZERO
    accepted=False
    refund_day=cutoff+b["refund_days"]
    refund_contract=b.get("partial_refund_contract")
    refund_cost=D(refund_contract["refund_fee_per_unit"]) if refund_contract else ZERO
    requested_refunds=refund_contract["cancelled_paid_units_at_cutoff"] if refund_contract else 0
    partial_day=cutoff+refund_contract["partial_refund_days"] if refund_contract else cutoff
    refund_fee_reserve=refund_fee_spend=ZERO
    refunded_units=retained_units=0
    blocked=set()
    events=[]
    spent=committed=earned=deposits=refunded=restricted=ZERO
    contacts=booked=paid=fulfilled=0
    due={}
    status="NOT_STARTED"
    flow=ContactFlow(p)
    if fixed_contacts is not None:
        if not flow.explicit or assume_authorized_cutoff or not 0<=fixed_paid_units<=sum(fixed_contacts.values()):
            raise ValueError("fixed batch needs exact preproof paid-count scenario and paid-contact costs")
        # Evenly distributed integer scenario, NOT a probability estimate.
        # The design separately screens every contact converting on any day.
        flow.rate=Fraction(fixed_paid_units,sum(fixed_contacts.values()))
        flow.expected=Fraction(0)
    standing=StandingFlow(p,L)
    def emit(day,action,standing_payment_id=None):
        events.append({"day":day,"action":action,"booked_units":booked,"paid_units":paid,
            "fulfilled_units":fulfilled,"modelled_contacts":contacts,"acquisition_spend":str(flow.spent),"raw_cleared_deposits":str(deposits),
            "refunds_paid":str(refunded),"outstanding_refundable_cash":str(restricted),
            "earned_cash":str(earned),"earned_but_unpaid_cash":str(earned_pending),"spent":str(spent),"committed_spend":str(committed),
            "unpaid_committed_expense":str(committed-spent),
            "available_unrestricted_cash":str(L["cash"]+earned-spent),
            "available_cash_after_standing_reserve":str(L["cash"]+earned-spent-standing.reserve),
            "standing_cost_outstanding":str(standing.reserve),"standing_payment_id":standing_payment_id,
            "refund_fee_reserve":str(refund_fee_reserve),"refund_fee_spend":str(refund_fee_spend),
            "refunded_units":refunded_units,"retained_paid_units":retained_units,
            "available_cash_after_all_reserves":str(L["cash"]+earned-spent-standing.reserve-refund_fee_reserve),
            "cash_including_restricted_deposits":str(L["cash"]+earned-spent+restricted),
            "cash_including_all_escrow_not_operator_liquidity":str(L["cash"]+earned-spent+restricted+earned_pending)})
    if p["setup_cost"]>min(L["cap"],L["preproof"],L["cash"]):
        status="SETUP_UNAFFORDABLE"
    elif p["setup_cost"]+standing.total>min(L["cap"],L["preproof"],L["cash"]):
        status="STANDING_COMMITMENT_OR_CASH"
    elif p["setup_days"]>cutoff:
        status="SETUP_AFTER_CUTOFF"
    else:
        spent=committed=p["setup_cost"]
        emit(0,"SETUP_SPEND")
        if standing.explicit:
            committed+=standing.activate()
            emit(0,"RESERVE_STANDING_COST")
        def pay_standing(day):
            nonlocal spent
            for d,row,amount in standing.payments_through(day):
                spent+=amount
                emit(d,"PAY_STANDING_COST",standing_payment_id=row["id"])
        def clear(day,n):
            nonlocal paid,deposits,restricted,spent
            if n:
                paid+=n; deposits+=price*n; restricted+=price*n; spent+=fee*n
                emit(day,"CLEAR_REFUNDABLE_DEPOSIT")
        def book(day,potential):
            nonlocal booked, committed, refund_fee_reserve
            count=min(potential,p["capacity_per_day"],max(0,p["market_sales"]-booked),
                      max(0,b["maximum_paid_units"]-booked))
            if count<potential:blocked.add("BOOKING_OR_REACHABLE_MARKET_CAPACITY")
            if fee+refund_cost:
                allowed=max(0,floor((min(L["preproof"],L["cap"],L["cash"])-committed-refund_fee_reserve)/(fee+refund_cost)))
                if allowed<count:blocked.add("PREPROOF_OR_UNRESTRICTED_CASH_FOR_FEES")
                count=min(count,allowed)
            if not count:return
            booked+=count; committed+=fee*count; refund_fee_reserve+=refund_cost*count
            emit(day,"BOOK_REFUNDABLE_ORDER")
            if not p["collection_days"]:clear(day,count)
            else:
                d=day+p["collection_days"]; due[d]=due.get(d,0)+count
        for day in range(cutoff+1):
            pay_standing(day)
            clear(day,due.pop(day,0))
            if flow.explicit:
                lag=p["sales_days"]
                if lag and day>=p["setup_days"]+lag and day+p["collection_days"]<=cutoff:
                    book(day,flow.mature(day))
                if (day<p["setup_days"] or day+lag+p["collection_days"]>cutoff
                    or (fixed_contacts is None and booked>=min(p["market_sales"],b["maximum_paid_units"])) or not p["capacity_per_day"]):continue
                requested=p["contacts_per_day"] if fixed_contacts is None else fixed_contacts.get(day,0)
                if not requested:continue
                count,charge=flow.attempt(day,requested,lag,
                    min(L["preproof"],L["cap"],L["cash"])-committed-refund_fee_reserve)
                if count<requested:blocked.add("ACQUISITION_PREPROOF_OR_UNRESTRICTED_CASH")
                contacts+=count; committed+=charge; spent+=charge
                if count:emit(day,"ACQUIRE_CONTACTS")
                if not lag:book(day,flow.mature(day))
            else:
                if day<p["setup_days"]+p["sales_days"] or day+p["collection_days"]>cutoff:continue
                count,_=flow.attempt(day,p["contacts_per_day"],0,ZERO)
                contacts+=count
                book(day,flow.mature(day))
        # Every already cleared deposit is either accepted/earned or remains
        # refundable; never treat a partial cancellation as an earned order.
        retained_units=max(0,paid-requested_refunds)
        fulfillment_cost=b["shared_fulfillment_cost"]+p["cost_per_sale"]*retained_units
        spend_limit=L["cap"] if assume_authorized_cutoff else min(L["cap"],L["preproof"])
        def refund(day,count,action):
            nonlocal refunded, restricted, refunded_units, refund_fee_reserve, refund_fee_spend, spent, committed
            if not count:return
            pay_standing(day)
            value=price*count
            restricted-=value; refunded+=value; refunded_units+=count
            expense=refund_cost*count
            refund_fee_reserve-=expense; refund_fee_spend+=expense
            spent+=expense;committed+=expense
            emit(day,action)
        if requested_refunds>paid:status="CANCELLED_REFUND_COUNT_EXCEEDS_PAID_UNITS"
        elif retained_units<b["minimum_paid_units"]:status="CANCELLED_MINIMUM_PAID_UNITS"
        elif finish>L["deadline"]:status="CANCELLED_DELIVERY_AFTER_DEADLINE"
        elif committed+refund_fee_reserve+fulfillment_cost>spend_limit:
            status="CANCELLED_TOTAL_COMMITMENT" if assume_authorized_cutoff else "CANCELLED_PREPROOF_COMMITMENT"
        elif fulfillment_cost>L["cash"]-spent-standing.reserve-refund_fee_reserve:status="CANCELLED_UNRESTRICTED_CASH"
        else:
            committed+=fulfillment_cost; spent+=fulfillment_cost
            emit(cutoff,"COMMIT_BATCH")
            if requested_refunds and partial_day<=finish:
                refund(partial_day,requested_refunds,"PARTIAL_REFUND")
            pay_standing(finish)
            if reject_delivery:
                # No recovery or release of supplier expense, no earned cash,
                # and no release of refund backing merely because work occurred.
                status="REJECTED_DELIVERY_REFUND_OUTSTANDING"
                emit(finish,"REJECT_JOINT_DELIVERY")
                rejected_units=retained_units
                retained_units=0
                failure_refund_day=finish+b["refund_days"]
                # A previously cancelled member is not a rejected member.
                # Schedule both exact contractual clocks, not an implicit early
                # payout of all gross deposits at the earlier rejection date.
                later=[(failure_refund_day,1,rejected_units,"FULL_REFUND")]
                if requested_refunds and finish<partial_day:
                    later.append((partial_day,0,requested_refunds,"PARTIAL_REFUND"))
                for day,_,count,action in sorted(later):
                    if day<=L["deadline"]:refund(day,count,action)
                if refunded_units==paid:status="REJECTED_DELIVERY_REFUNDED"
            else:
                accepted=True
                earned_pending=price*retained_units; restricted-=earned_pending; fulfilled=retained_units
                # Release ONLY the contingent refund-fee reserve for accepted
                # units, under the explicit no-post-delivery-claims scenario.
                refund_fee_reserve-=refund_cost*retained_units
                if not payout_contract:
                    earned=earned_pending;earned_pending=ZERO
                    status="COMPLETED"
                    emit(finish,"ACCEPTED_JOINT_DELIVERY_RELEASE")
                    if requested_refunds and finish<partial_day<=L["deadline"]:
                        refund(partial_day,requested_refunds,"PARTIAL_REFUND")
                else:
                    status="COMPLETED_AWAITING_PAYOUT"
                    emit(finish,"ACCEPTED_JOINT_DELIVERY")
                    later=[(payout_day,1,"PAYOUT_CLEARED")]
                    if requested_refunds and finish<partial_day:
                        later.append((partial_day,0,"PARTIAL_REFUND"))
                    for day,_,action in sorted(later):
                        if day>L["deadline"]:continue
                        if action=="PARTIAL_REFUND":
                            refund(day,requested_refunds,action)
                        else:
                            pay_standing(day)
                            earned=earned_pending;earned_pending=ZERO
                            status="COMPLETED"
                            emit(day,action)
        if not accepted and not status.startswith("REJECTED_DELIVERY"):
            retained_units=0
            emit(cutoff,"CANCEL_BATCH")
            if refund_day<=L["deadline"] and restricted:
                refund(refund_day,paid,"FULL_REFUND")
        pay_standing(L["deadline"])
    net=earned-spent
    net_after_pending=net-refund_fee_reserve
    met=(earned if L["mode"]=="collected_cash" else net_after_pending)>=L["target"]
    return {"terminal_status":status,"booked_units":booked,"paid_units":paid,
        "fulfilled_units":fulfilled,"modelled_contacts":contacts,
        "raw_cleared_deposits":str(deposits),"refunds_paid":str(refunded),
        "outstanding_refundable_cash":str(restricted),"collected_cash":str(earned),
        "earned_but_unpaid_cash":str(earned_pending),
        "payout_contract_status":"EXPLICIT_ESCROW_RELEASE_SCENARIO_NOT_VERIFIED" if payout_contract else "POST_ACCEPTANCE_PAYOUT_HOLD_UNSPECIFIED_IMMEDIATE_RELEASE_ASSUMED",
        "conditional_payout_day":payout_day if accepted else None,
        "refund_contract_status":"EXPLICIT_PARTIAL_REFUND_SCENARIO_NOT_VERIFIED" if refund_contract else "PARTIAL_REFUND_AND_EXTRA_FEES_UNSPECIFIED_NOT_INCLUDED",
        "requested_cancelled_paid_units":requested_refunds if refund_contract else None,"retained_paid_units":retained_units,
        "refunded_units":refunded_units,"refund_fee_reserve":str(refund_fee_reserve),"refund_fee_spend":str(refund_fee_spend),
        "net_cash_after_pending_refund_fees":str(net_after_pending),
        "total_spend":str(spent),"committed_spend":str(committed),"net_cash":str(net),
        "meets_target":met,"first_target_day":payout_day if met else None,"binding":sorted(blocked),
        "events":events,**flow.report(),**standing.report(),"execution_authorized":False}


def batch_audit(p,L,b):
    """Conditional arithmetic, not a release or authorization decision."""
    strict=read_batch(p,L,b)
    approved=read_batch(p,L,b,assume_authorized_cutoff=True)
    high=read_batch(dict(p,reply_rate=ONE,close_rate=ONE),L,b,assume_authorized_cutoff=True)
    return {"protocol":"gb1_single_refundable_batch_v1",
        "authority":"HYPOTHETICAL SINGLE BATCH; NO LOCAL EVIDENCE, PROOF RELEASE OR EXECUTION",
        "supplied_unit_terms":{k:str(v) if isinstance(v,D) else v for k,v in p.items()},
        "supplied_batch_terms":{k:str(v) if isinstance(v,D) else v for k,v in b.items()},
        "no_proof_release":strict,
        "if_independent_proof_and_authorization_at_cutoff":approved,
        "full_conversion_comparator_with_hypothetical_cutoff_approval":high,
        "delivery_rejection_no_proof_release":read_batch(p,L,b,reject_delivery=True),
        "delivery_rejection_after_hypothetical_cutoff_approval":read_batch(p,L,b,assume_authorized_cutoff=True,reject_delivery=True),
        "required_evidence":{**BATCH_FIELDS,**ACQUISITION_FIELDS,**STANDING_FIELDS,
            "partial_refund_contract":PARTIAL_REFUND_FIELDS,
            "payout_contract":PAYOUT_FIELDS,
            "payment_terms":"Every buyer deposit must be confirmed in cash-backed escrow before cutoff, full refund remains cash-backed until acceptance or refund. Verify processor custody, payment clearance and payout availability; independently verify fees and refund mechanism.",
            "scope":"Same exact payer, unit, batch size, supplier, local price and currency; no allocated per-slot average substituted for full joint commitment.",
            "other_costs":"Setup and acquisition, all cost-per-sale and shared costs itemized once, supplier timing, tax, refund, chargeback and liability terms. Current model has no other cash events; unsupported ones must be modeled before relying on this audit.",
            "market":"Distinct eligible buyers, actual cleared order conversion, commitment threshold, physical slot count, delivery dates and obligations.",
            "proof":"Authenticate independent review of the exact objective and source/local terms. Explicit owner proof release is required before any above-preproof commitment. No model output is authority."},
        "limitations":"One finite delivery only. All buyers pay one uniform price; costs are paid at setup, fully cash-backed dated standing obligations, explicitly priced contact attempts, per-deposit fee (nonrefundable), then one joint commitment. Refund gross on modeled cancellation; optional explicit cutoff cancellation of paid units with a separate refund fee reserve; all retained units are jointly delivered. Optional dated post-acceptance payout from confirmed cash-backed escrow is a distinct cash event; later payout outside deadline remains earned but unpaid. Full rejection after joint commitment is a separate sensitivity, assuming all supplier expense lost and gross refunds due at the declared refund lag from rejection; actual remedy, longer delays, additional inspection/claim costs, post-acceptance chargeback, partial delivery failure and unfunded processor refund terms remain independently unresolved. A real supplier may permit refundable funds to be used against verified guarantees, not assumed here. Discounted tiers, recurring periods, multiple batches, deposits with different refund rules or extra cash events require explicit modeling.",
        "execution_authorized":False,"independently_verified":False}


# One finite cohort, with separately accepted voluntary service periods.
# A periodic service label is never evidence of a renewal. No automatic
# renewal, obligations beyond the last modeled acceptance, customer prepay,
# or post-delivery claims are covered by this deliberately narrow scenario.
RECURRING_SCOPE="ONE_DISTINCT_COHORT_VOLUNTARY_RENEWALS_POST_ACCEPTANCE_CLEARANCE_NO_PREPAY_OR_POST_DELIVERY_CLAIMS_IN_SCENARIO"
RECURRING_FIELDS={
    "scope":RECURRING_SCOPE,
    "acquisition_days":"Finite number of acquisition days from setup completion; each modeled contact is a different eligible buyer.",
    "periods":"Finite ordered list of unique period IDs, commitment day, lag until accepted service, and conditional renewal_fraction (null for initial service, 0–1 thereafter). One uniform price/cost/fee per accepted service, fee on clearing, no prepayment or claims in this limited scenario.",
    "scope_of_unit_terms":"market_sales is the unique reachable initial buyers; capacity_per_day is accepted service units per day; collection_days is acceptance to actual unrestricted cash clearance. Verify all scope, cost, capacity and obligations independently.",
}


def recurring_terms(raw,p,L):
    if not isinstance(raw,dict) or set(raw)!={"scope","acquisition_days","periods"} or raw["scope"]!=RECURRING_SCOPE:
        raise ValueError("recurring_contract requires exact limited voluntary-renewal scope and explicit finite periods")
    if p["customer_prepay"]:
        raise ValueError("recurring contract only covers accepted service before cleared cash, not prepay")
    if "acquisition_cost_per_contact" not in p:
        raise ValueError("recurring cohort requires explicit disjoint per-contact acquisition cost (including zero only as an explicit assumption)")
    days=integer(raw["acquisition_days"],"acquisition days")
    rows=raw["periods"]
    if not 1<=days<=3660 or not isinstance(rows,list) or not 1<=len(rows)<=3661:
        raise ValueError("recurring contract requires bounded acquisition and finite period schedule")
    periods=[];ids=set()
    previous_clearance=None
    for index,row in enumerate(rows):
        if not isinstance(row,dict) or set(row)!={"id","commit_day","acceptance_lag_days","renewal_fraction"}:
            raise ValueError("recurring period requires exact id, commitment, acceptance lag and renewal fraction; unresolved extra liabilities require another explicit model")
        key=row["id"]
        if not isinstance(key,str) or not key.strip() or len(key)>160 or key in ids:
            raise ValueError("duplicate or invalid recurring period ID")
        commit=integer(row["commit_day"],"period commit day")
        lag=integer(row["acceptance_lag_days"],"acceptance lag days")
        accepted=commit+lag; cleared=accepted+p["collection_days"]
        if accepted>L["deadline"]:
            raise ValueError("service obligation after deadline requires explicit longer obligation horizon")
        if index==0:
            if row["renewal_fraction"] is not None or commit<p["setup_days"]+days-1+p["sales_days"]:
                raise ValueError("initial period must follow the full acquisition cohort and sales lag, with no renewal fraction")
            renewal=None
        else:
            # Distinct commitment days keep daily capacity and chronology
            # exact, even when acceptance and settlement are instantaneous.
            if commit<previous_clearance or commit<=periods[-1]["acceptance_day"]:
                raise ValueError("voluntary renewal must follow previous service acceptance and cleared cash; periods cannot overlap")
            renewal=num(row["renewal_fraction"],"conditional renewal fraction")
            if renewal>ONE:raise ValueError("renewal fraction must be in [0,1]")
        periods.append({"id":key,"commit_day":commit,"acceptance_lag_days":lag,"acceptance_day":accepted,
                        "clearance_day":cleared,"renewal_fraction":None if renewal is None else str(renewal)})
        ids.add(key);previous_clearance=cleared
    return {"scope":RECURRING_SCOPE,"acquisition_days":days,"periods":periods}


def recurring_owner_labor_terms(raw,L,r):
    """All fixed-cohort owner work; per-period review/eligibility is separate.
    Fixed minutes exclude these per-event and review tasks, and include
    setup, standing payments, exception/reconciliation and other fixed work.
    No generic recurring first-proof release labor schedule is inferred.
    """
    keys={"minutes_per_renewal_eligibility_check","inter_period_review_minutes","final_review_minutes"}
    if not isinstance(raw,dict) or raw.get("scope")!=RECURRING_OWNER_LABOR_SCOPE or not keys<=set(raw):
        raise ValueError("complete disjoint fixed-recurring owner work required")
    labor=owner_labor_terms(dict({k:v for k,v in raw.items() if k not in keys},scope=OWNER_LABOR_SCOPE),L)
    reviews=raw["inter_period_review_minutes"]
    if not isinstance(reviews,list) or len(reviews)!=len(r["periods"])-1:
        raise ValueError("one explicit owner review duration per inter-period review required")
    checked=[]
    for row,period in zip(reviews,r["periods"][:-1]):
        if not isinstance(row,dict) or set(row)!={"period_id","minutes"} or row["period_id"]!=period["id"]:
            raise ValueError("owner review duration must match exact ordered recurring period ID")
        checked.append({"period_id":row["period_id"],"minutes":integer(row["minutes"],"period review minutes")})
    return dict(labor,scope=RECURRING_OWNER_LABOR_SCOPE,inter_period_review_minutes=checked,
                minutes_per_renewal_eligibility_check=integer(raw["minutes_per_renewal_eligibility_check"],"renewal eligibility minutes per previously cleared buyer"),
                final_review_minutes=integer(raw["final_review_minutes"],"final review minutes"))


def recurring_owner_time_read(budget,labor,adverse,review_day,cash):
    daily=[0]*len(budget["available_minutes_by_day"])
    for row in labor["fixed_minutes_by_day"]:daily[row["day"]]+=row["minutes"]
    changes={"ACQUIRE_CONTACTS":("contact_delta","minutes_per_contact"),
             "COMMIT_PERIOD":("units","minutes_per_booking"),
             "ACCEPT_SERVICE":("units","minutes_per_acceptance"),
             "REJECT_SERVICE":("units","minutes_per_acceptance"),
             "CLEAR_PERIOD":("units","minutes_per_clearance")}
    for e in cash["events"]:
        if e["action"] in changes:
            field,term=changes[e["action"]];daily[e["day"]]+=e[field]*labor[term]
    # Reserve every scheduled review, even if a later period is stopped.
    # Check every preceding cleared buyer for eligibility; never count only
    # the ones who renew. This is conservative, not a count of observed calls.
    review_work=[]
    for row,period,receipt in zip(labor["inter_period_review_minutes"],adverse[:-1],cash["periods"][:-1]):
        day=period["inter_period_review_day"]
        eligibility=receipt["cleared_units"]*labor["minutes_per_renewal_eligibility_check"]
        daily[day]+=row["minutes"]+eligibility
        review_work.append({"period_id":row["period_id"],"day":day,"fixed_review_minutes":row["minutes"],
                            "previously_cleared_buyers_checked":receipt["cleared_units"],"eligibility_minutes":eligibility})
    daily[review_day]+=labor["final_review_minutes"]
    committed=sum(row["committed_units"] for row in cash["periods"])
    rejected=cash["rejected_service_units"]
    # Rejection uses acceptance inspection time as an explicit proxy; it
    # is terminal for this limited no-claim scenario, no clearance task.
    outstanding_acceptance=(committed-cash["accepted_service_units"]-rejected)*labor["minutes_per_acceptance"]
    outstanding_clearance=(committed-cash["settled_service_units"]-rejected)*labor["minutes_per_clearance"]
    return dict(owner_capacity_read(budget,daily,outstanding_acceptance,outstanding_clearance),
        reserved_inter_period_reviews=review_work,final_review_day=review_day,
        final_review_minutes=labor["final_review_minutes"])


def read_recurring(p,L,r,*,assume_authorized_after_first_clearance=False,no_renewal=False,zero_conversion=False,
                   fixed_contacts=None,fixed_period_units=None,rejected_period=None):
    """Use existing cash/cap and contact/standing owners for one cohort.
    Conditional only: each service is separately opted in, committed in
    unrestricted cash, accepted and then paid. Declined/non-renewing buyers
    have no service obligation; no future recurring cash is inferred.
    """
    if rejected_period is not None and (type(rejected_period) is not int or not 0<=rejected_period<len(r["periods"])):
        raise ValueError("rejection must identify one exact modeled period")
    if (fixed_contacts is None)!=(fixed_period_units is None):
        raise ValueError("fixed recurring path requires both exact contact and period-unit counts")
    fixed_path=fixed_contacts is not None
    if fixed_path and (assume_authorized_after_first_clearance or no_renewal or zero_conversion
        or "acquisition_cost_per_contact" not in p or len(fixed_period_units)!=len(r["periods"])
        or any(type(n) is not int or n<0 for n in fixed_period_units)
        or fixed_period_units[0]>sum(fixed_contacts.values())
        or any(b>a for a,b in zip(fixed_period_units,fixed_period_units[1:]))):
        raise ValueError("fixed recurring path requires disjoint declining exact cohort counts and no proof release")
    flow=ContactFlow(dict(p,reply_rate=ZERO) if zero_conversion or fixed_path else p)
    standing=StandingFlow(p,L)
    fixed=p["setup_cost"];price=p["price"];cost=p["cost_per_sale"];fee=price*p["fee_rate"];direct=cost+fee
    spent=committed=received=earned=peak=ZERO
    initial=accepted=settled=0
    events=[];history=[];reasons=set()
    rows=[dict(row,requested_units=0,committed_units=0,accepted_units=0,cleared_units=0,rejected_units=0) for row in r["periods"]]
    commitments={row["commit_day"]:i for i,row in enumerate(rows)}
    acceptance_dates={row["acceptance_day"]:i for i,row in enumerate(rows)}
    clearing_dates={row["clearance_day"]:i for i,row in enumerate(rows)}
    start_ok=fixed+standing.total<=min(L["cap"],L["preproof"],L["cash"])
    def snapshot(day,action,*,spend=ZERO,receipt=ZERO,reservation=ZERO,period_id=None,units=0,contact_count=0,standing_payment_id=None):
        events.append({"day":day,"action":action,"period_id":period_id,"units":units,"contact_delta":contact_count,
                       "standing_payment_id":standing_payment_id,"spend_delta":str(spend),"receipt_delta":str(receipt),
                       "commitment_delta":str(reservation),"committed_spend":str(committed),
                       "unpaid_committed_expense":str(committed-spent),"available_cash":str(L["cash"]+received-spent),
                       "available_cash_after_standing_reserve":str(L["cash"]+received-spent-standing.reserve),
                       "standing_cost_outstanding":str(standing.reserve),"earned_but_unpaid_cash":str(earned-received)})
    def clear(day,row):
        nonlocal received,spent,settled
        n=row["accepted_units"]
        if not n:return
        received+=price*n;spent+=fee*n;settled+=n;row["cleared_units"]=n
        snapshot(day,"CLEAR_PERIOD",spend=fee*n,receipt=price*n,period_id=row["id"],units=n)
    def accept(day,row):
        nonlocal earned,accepted,committed
        n=row["committed_units"]
        if not n:return
        if rejected_period is not None and row["id"]==rows[rejected_period]["id"]:
            # Service was bought and rejected before acceptance. Keep the
            # sunk cost, release only the fee defined as contingent on actual
            # cash clearance, and stop all later voluntary periods.
            row["rejected_units"]=n
            committed-=fee*n
            reasons.add("SERVICE_REJECTED_NO_CLEARANCE_STOP_NEW_PERIODS")
            snapshot(day,"REJECT_SERVICE",reservation=-fee*n,period_id=row["id"],units=n)
            return
        earned+=price*n;accepted+=n;row["accepted_units"]=n
        snapshot(day,"ACCEPT_SERVICE",period_id=row["id"],units=n)
    if not start_ok:
        reasons.add("PREPROOF_OR_STARTING_CAPITAL")
    else:
        spent=committed=peak=fixed
        snapshot(0,"SETUP_SPEND",spend=fixed,reservation=fixed)
        if standing.explicit:
            committed+=standing.activate();peak=max(peak,spent+standing.reserve)
            snapshot(0,"RESERVE_STANDING_COST",reservation=standing.total)
        for day in range(L["deadline"]+1):
            for d,row,amount in standing.payments_through(day):
                spent+=amount
                snapshot(d,"PAY_STANDING_COST",spend=amount,standing_payment_id=row["id"])
            # Previous service/receipt events mature before a new decision.
            ai=acceptance_dates.get(day);ci=clearing_dates.get(day);bi=commitments.get(day)
            if ai is not None and ai!=bi:accept(day,rows[ai])
            if ci is not None and ci!=bi:clear(day,rows[ci])
            scheduled=(fixed_contacts.get(day,0) if fixed_path else p["contacts_per_day"]) if p["setup_days"]<=day<p["setup_days"]+r["acquisition_days"] else 0
            if scheduled:
                count,charge=flow.attempt(day,scheduled,p["sales_days"],
                    min(L["preproof"]-committed,L["cash"]+received-spent-standing.reserve))
                spent+=charge;committed+=charge;peak=max(peak,spent+standing.reserve-received)
                if count:
                    snapshot(day,"ACQUIRE_CONTACTS",spend=charge,reservation=charge,contact_count=count)
                if count<scheduled:reasons.add("ACQUISITION_PREPROOF_OR_WORKING_CAPITAL")
            if bi is not None:
                row=rows[bi]
                # Every purchased contact has matured by initial commitment;
                # renewals are limited to prior *cleared* buyers, not a new
                # lead cohort or automatic billing. Fractions are hypotheses.
                if fixed_path:
                    requested=min(fixed_period_units[bi],flow.contacts,p["market_sales"]) if bi==0 else min(
                        fixed_period_units[bi],rows[bi-1]["cleared_units"])
                else:
                    requested=min(floor(flow.expected),p["market_sales"]) if bi==0 else floor(
                        D(rows[bi-1]["cleared_units"])*(ZERO if no_renewal else D(row["renewal_fraction"])))
                approved=assume_authorized_after_first_clearance and bool(rows[0]["cleared_units"])
                active_limit=L["cap"] if approved else L["preproof"]
                room=L["cash"]+received-spent-standing.reserve
                affordable=max(0,floor((active_limit-committed)/direct)) if direct else requested
                if cost:affordable=min(affordable,max(0,floor(room/cost)))
                n=min(requested,p["capacity_per_day"],affordable)
                row["requested_units"]=requested;row["committed_units"]=n
                if not requested:reasons.add("NO_INITIAL_CONVERSION_OR_RENEWALS")
                if n<requested:
                    reasons.add("PERIOD_CAPACITY" if n==p["capacity_per_day"] else "PERIOD_COMMITMENT_OR_CASH")
                if bi==0:initial=n
                if n:
                    spent+=cost*n;committed+=direct*n;peak=max(peak,spent+standing.reserve-received)
                    snapshot(day,"COMMIT_PERIOD",spend=cost*n,reservation=direct*n,period_id=row["id"],units=n)
                if ai==bi:accept(day,row)
                if ci==bi:clear(day,row)
            # Deduct all incurred, unpaid expense reservations, including
            # standing and fee obligations, from net target. Record only
            # sustainable milestones: a subsequent cost can undo an early pass.
            history.append((day,received if L["mode"]=="collected_cash" else received-committed))
    reached=None
    if history and history[-1][1]>=L["target"]:
        for day,metric in reversed(history):
            if metric<L["target"]:break
            reached=day
    return {"unique_initial_buyers":initial,"accepted_service_units":accepted,"settled_service_units":settled,
            "contacts_modelled":flow.contacts,"collected_cash":str(received),"earned_but_unpaid_cash":str(earned-received),
            "rejected_service_units":sum(row["rejected_units"] for row in rows),
            "total_spend":str(spent),"committed_spend":str(committed),"unpaid_committed_expense":str(committed-spent),
            "net_cash":str(received-spent),"net_cash_after_pending_expense":str(received-committed),
            "peak_working_cash":str(max(peak,ZERO)),"meets_target":reached is not None,"first_target_day":reached,
            "binding":sorted(reasons),"periods":rows,"events":events,**flow.report(),**standing.report()}


def recurring_audit(p,L,r):
    return {"protocol":"gb1_finite_voluntary_service_cohort_v1",
            "authority":"CONDITIONAL SINGLE COHORT; NOT ACTUAL RENEWAL OR PAYMENT EVIDENCE",
            "supplied_unit_terms":{k:str(v) if isinstance(v,D) else v for k,v in p.items()},
            "supplied_recurring_terms":r,
            "no_proof_release":read_recurring(p,L,r),
            "if_independent_proof_and_authorization_after_first_clearance":read_recurring(p,L,r,assume_authorized_after_first_clearance=True),
            "no_renewal_sensitivity":read_recurring(p,L,r,assume_authorized_after_first_clearance=True,no_renewal=True),
            "zero_conversion_no_release":read_recurring(p,L,r,zero_conversion=True),
            "delivery_rejection_initial_no_release":read_recurring(p,L,r,rejected_period=0),
            **({"delivery_rejection_first_renewal_after_hypothetical_approval":read_recurring(p,L,r,assume_authorized_after_first_clearance=True,rejected_period=1)} if len(r["periods"])>1 else {}),
            **({"delivery_rejection_last_renewal_after_hypothetical_approval":read_recurring(p,L,r,assume_authorized_after_first_clearance=True,rejected_period=len(r["periods"])-1)} if len(r["periods"])>2 else {}),
            "required_evidence":{**RECURRING_FIELDS,**ACQUISITION_FIELDS,**STANDING_FIELDS,
                "distinct_cohort":"Actual unique eligible contacts, initial paid and accepted buyers, dated separate opt-in/acceptance/cleared renewal receipts for the same cohort. A single sale, periodic service label or reply is not renewal evidence.",
                "obligations":"Verify exact price, disjoint cost, acceptance, supplier commitment, payment holds, cancellation, return/refund, chargeback, tax and ongoing obligations for every term. Model other obligations before relying on this audit.",
                "authorization":"Independent challenge and explicit owner authorization before any above-preproof commitment; conditional first clearance releases nothing."},
            "limitations":"One finite distinct acquisition cohort; same price, supplier cost and fee in each accepted period. Each period is separately voluntarily opted into, fully funded before service, accepted and paid afterward. Separate service-rejection sensitivity retains all incurred supplier cost with no recovery, releases only the contingent fee due on collected cash (no collection), and stops new periods. Actual rejection remedy, continuing obligations, or other noncontingent fees are not established. No prepaid balance, automatic renewal, overlapping periods, post-acceptance claims, unmodeled mandatory future service, extra fees or price changes. A different contract needs explicit modeling. No extrapolation after the final supplied period.",
            "independently_verified":False,"execution_authorized":False}


RECURRING_PILOT_SCOPE="FIXED_VOLUNTARY_RENEWAL_COHORT_NO_PROOF_RELEASE"


def recurring_pilot_design_audit(p,L,r,raw,*,budget=None,labor=None):
    """Exact finite voluntary cohort, no IID or revenue transfer assumption.
    Screen the whole declared envelope before simulating dated outcomes using
    the same recurring ledger. Initial service is not renewal proof.
    """
    keys={"scope","sample_size","contact_schedule","observation_cutoff_day","review_day",
          "max_committed_expense","minimum_paid_delivered_cleared_by_period",
          "late_acceptance_days","late_clearance_days","inter_period_review_days"}
    if not isinstance(raw,dict) or set(raw)!=keys or raw["scope"]!=RECURRING_PILOT_SCOPE:
        raise ValueError("exact fixed voluntary-renewal cohort design required")
    n=integer(raw["sample_size"],"recurring sample size")
    periods=r["periods"]
    if not 1<=n<=512 or not 2<=len(periods)<=12:
        raise ValueError("fixed recurring pilot requires 1–512 eligible contacts and 2–12 explicitly bounded service periods")
    thresholds=raw["minimum_paid_delivered_cleared_by_period"]
    if not isinstance(thresholds,list) or len(thresholds)!=len(periods):
        raise ValueError("separate exact acceptance and cleared-payment threshold required for each period")
    counts=[];previous=n
    for threshold,period in zip(thresholds,periods):
        if (not isinstance(threshold,dict) or set(threshold)!={"period_id","units"}
            or threshold["period_id"]!=period["id"]):
            raise ValueError("renewal thresholds must match exact ordered period identity")
        units=integer(threshold["units"],"period minimum accepted and cleared units")
        if not 1<=units<=previous:
            raise ValueError("period minimum must be positive, cannot exceed preceding cleared cohort")
        counts.append(units);previous=units
    schedule=raw["contact_schedule"]
    if not isinstance(schedule,list) or not 1<=len(schedule)<=n:
        raise ValueError("explicit finite initial contact schedule required")
    contacts=[];last=-1
    for row in schedule:
        if not isinstance(row,dict) or set(row)!={"day","contacts"}:
            raise ValueError("exact contact day and count required")
        day=integer(row["day"],"contact day");count=integer(row["contacts"],"eligible contact count")
        if not last<day<=L["deadline"] or not 1<=count<=n:
            raise ValueError("invalid fixed recurring contact day or count")
        contacts.append({"day":day,"contacts":count});last=day
    if sum(row["contacts"] for row in contacts)!=n:
        raise ValueError("fixed contact schedule must cover the entire initial cohort")
    observation=integer(raw["observation_cutoff_day"],"observation cutoff")
    review=integer(raw["review_day"],"review day")
    if not last<=observation<=review<=L["deadline"]:
        raise ValueError("fixed recurring review dates not chronological")
    cap=num(raw["max_committed_expense"],"recurring pilot cap")
    delays={key:integer(raw[key],key) for key in ("late_acceptance_days","late_clearance_days","inter_period_review_days")}
    if any(v>3660 for v in delays.values()) or delays["inter_period_review_days"]<1:
        raise ValueError("explicit positive inter-period review time and bounded adverse delays required")
    failures=[]
    if contacts[0]["day"]<p["setup_days"] or last>=p["setup_days"]+r["acquisition_days"]:
        failures.append("CONTACT_OUTSIDE_DECLARED_ACQUISITION_WINDOW")
    if last+p["sales_days"]>periods[0]["commit_day"]:
        failures.append("INITIAL_COMMITMENT_CENSORS_CONTACT_MATURITY")
    if any(row["contacts"]>p["contacts_per_day"] for row in contacts):
        failures.append("DAILY_CONTACT_CAPACITY")
    if n>p["capacity_per_day"] or n>p["market_sales"]:
        failures.append("ALL_CONVERSION_AND_RENEWAL_CAPACITY_OR_MARKET_BOUND")
    pp=dict(p,collection_days=p["collection_days"]+delays["late_clearance_days"])
    adverse=[];prior_review=None
    for i,row in enumerate(periods):
        accepted=row["acceptance_day"]+delays["late_acceptance_days"]
        clear=accepted+pp["collection_days"]
        # No next commitment on the same calendar day as the previous
        # evidence reconciliation. A date-only audit cannot prove the order.
        check=clear+delays["inter_period_review_days"] if i<len(periods)-1 else None
        if prior_review is not None and row["commit_day"]<=prior_review:
            failures.append("RENEWAL_BEFORE_PRIOR_ADVERSE_CLEARANCE_AND_REVIEW:"+row["id"])
        if clear>observation:failures.append("OBSERVATION_CUTOFF_CENSORS_PERIOD:"+row["id"])
        adverse.append(dict(row,acceptance_lag_days=row["acceptance_lag_days"]+delays["late_acceptance_days"],
            acceptance_day=accepted,clearance_day=clear,inter_period_review_day=check))
        prior_review=check
    # Full possible initial and recurring obligations, fees, all attempts
    # and standing costs are backed before the pilot; no recycling a first
    # receipt or releasing a reserve on a hypothetical renewal.
    unit=p["cost_per_sale"]+p["price"]*p["fee_rate"]
    gross=p["setup_cost"]+StandingFlow(p,L).total+n*p["acquisition_cost_per_contact"]+n*len(periods)*unit
    if gross>min(cap,L["preproof"],L["cap"]):failures.append("ALL_OUTCOME_COMMITMENT_CAP")
    if gross>L["cash"]:failures.append("ALL_OUTCOME_CASH_BACKING_WITHOUT_RECEIPTS")
    peak=L.get("peak_funding");peak_checks={}
    if peak:
        existing=D(peak["existing_inflight_peak_funding"])
        for key,prior in (("total_peak_funding_ceiling",existing),("before_proof_peak_funding_ceiling",existing),
                          ("rolling_seven_day_new_peak_ceiling",peak.get("existing_recent_inflight_peak_funding"))):
            ceiling=peak.get(key)
            if ceiling is not None:
                required=D(prior)+gross;fits=required<=D(ceiling)
                peak_checks[key]={"ceiling":ceiling,"required":str(required),"fits":fits}
                if not fits:failures.append("PILOT_"+key.upper())
    scenarios={}
    if not failures:
        fixed={row["day"]:row["contacts"] for row in contacts}
        rr=dict(r,periods=[{k:v for k,v in row.items() if k!="inter_period_review_day"} for row in adverse])
        cases={"threshold":counts,"all_conversion_all_renewal":[n]*len(periods),
            "zero_conversion":[0]*len(periods),"initial_only":[counts[0]]+[0]*(len(periods)-1)}
        # A failure of any one period is not made a pass by success in a
        # different period, including cases where the cash target is met.
        for i,minimum in enumerate(counts):
            lower=minimum-1
            # Do not undertake another voluntary service once a threshold
            # has failed. Previously incurred standing payments still run.
            cases["below_threshold_period_"+str(i)]=counts[:i]+[lower]+[0]*(len(periods)-i-1)
        rejection_cases={}
        for i in range(len(periods)):
            # Threshold and maximum exposure; earlier accepted receipts are
            # retained, all subsequent services stop, not simply no renewal.
            for name,units in (("service_rejection_period_"+str(i),counts[:i+1]+[0]*(len(periods)-i-1)),
                               ("full_cohort_service_rejection_period_"+str(i),[n]*(i+1)+[0]*(len(periods)-i-1))):
                cases[name]=units;rejection_cases[name]=i
        for name,units in cases.items():
            reject=rejection_cases.get(name)
            expected_cleared=[u if i!=reject else 0 for i,u in enumerate(units)]
            cash=read_recurring(pp,L,rr,fixed_contacts=fixed,fixed_period_units=units,rejected_period=reject)
            cleared=[row["cleared_units"] for row in cash["periods"]]
            failed=next((i for i,(a,b) in enumerate(zip(cleared,counts)) if a<b),None)
            cash["meets_fixed_thresholds"]=failed is None
            cash["stopped_after_period_id"]=periods[failed]["id"] if failed is not None else None
            cash["expected_scenario_units"]=units
            scenarios[name]=cash
            if (cash["contacts_modelled"]!=n or cleared!=expected_cleared
                or any(row["committed_units"]!=u or row["accepted_units"]!=expected_cleared[i] or row["rejected_units"]!=(u if i==reject else 0) for i,(row,u) in enumerate(zip(cash["periods"],units)))
                or (failed is not None and any(row["committed_units"] for row in cash["periods"][failed+1:]))
                or D(cash["earned_but_unpaid_cash"]) or D(cash["unpaid_committed_expense"])
                or D(cash["committed_spend"])>gross
                or D(cash["collected_cash"])!=p["price"]*sum(expected_cleared)
                or any(D(e["available_cash_after_standing_reserve"])<0 for e in cash["events"])):
                failures.append("INCOMPLETE_OR_UNFUNDED_"+name.upper())
        if not scenarios["threshold"]["meets_fixed_thresholds"]:
            failures.append("THRESHOLD_NOT_ACCEPTED_AND_CLEARED")
    cash_fits=not failures
    owner=None
    if (budget is None)!=(labor is None):raise ValueError("matched recurring owner budget and labor required")
    if budget is not None:
        # A cash-infeasible or incomplete scenario is not schedulable proof.
        schedules={name:recurring_owner_time_read(budget,labor,adverse,review,cash)
                   for name,cash in scenarios.items()} if cash_fits else {}
        owner={"budget":budget,"labor":labor,"fits":bool(schedules) and all(x["fits"] for x in schedules.values()),
               "scenarios":schedules,"verified":False,
               "authority":"RESERVE ALL FIXED WORK AND REVIEW TIMES; DISTINCT ALL-CONTACT AND PER-PERIOD WORK; NO LABOR EVIDENCE OR AUTHORIZATION"}
        if not owner["fits"]:failures.append("OWNER_TIME_FULL_COHORT_OR_SCHEDULE_UNRESOLVED")
    fits=not failures
    objective=fits and scenarios["threshold"]["meets_target"] and D(scenarios["threshold"]["net_cash_after_pending_expense"])>0
    return {"protocol":"gb1_fixed_voluntary_renewal_pilot_v1",
        **({"cash_design_fits":cash_fits,"owner_time":owner} if owner is not None else {}),
        "authority":"CONTROLLED CONDITIONAL FINITE COHORT; NOT OBSERVED RENEWAL, PROOF RELEASE OR AUTHORIZATION",
        "contract":{"scope":RECURRING_PILOT_SCOPE,"sample_size":n,"contact_schedule":contacts,
            "observation_cutoff_day":observation,"review_day":review,"max_committed_expense":str(cap),
            "minimum_paid_delivered_cleared_by_period":[{"period_id":row["id"],"units":k} for row,k in zip(periods,counts)],**delays},
        "all_outcome_own_cash_envelope":str(gross),"peak_funding_checks":peak_checks,"fits":fits,
        "objective_path_fits":bool(objective),"failures":failures,"scenarios":scenarios,
        "adverse_timeline":adverse,
        "proof_rule":"At every period check separately opted-in prior cleared buyer identities, accepted service, unrestricted cash, disjoint fees/costs, failed attempts and all obligations. Reconcile previous clearance before next renewal; reject any new commitment after a failed service, retain its sunk cost and verify remedies, fee release and any residual liabilities; no automatic billing, authority release or replacements. After fixed cohort review require every declared threshold and independently verified cash, risks and remaining objective. No higher-rate extrapolation, new cohort or further periods; revise or stop if any threshold or objective fails even when initial receipts were positive.",
        "limitations":"One declared finite distinct acquisition cohort; uniform per-period price/cost/fee, individually voluntary service, adverse acceptance and settlement delays. No prepaid or post-delivery claims, automatic mandatory commitments, full rejection after service commitment models nonrecoverable unit cost and no earned cash; inspection time uses declared acceptance workload as proxy, actual additional remediation and ongoing liabilities, noncontingent fees or unmodeled price/timing shifts require separate evidence/model. No statistical independence, empirical renewal rate or transfer across cohorts inferred. Whole-cohort conservative funding screen, not an optimized pilot or proof every alternative infeasible.",
        "independently_verified":False,"execution_authorized":False}


BATCH_PILOT_SCOPE="FIXED_REFUNDABLE_JOINT_BATCH_COHORT_NO_PROOF_RELEASE"


def batch_owner_labor_terms(raw,L):
    """Disjoint fixed work (including setup, standing and exceptions), shared
    batch operations, and per-unit tasks for one finite refundable cohort."""
    if not isinstance(raw,dict) or set(raw)!={"scope","fixed_minutes_by_day",*BATCH_OWNER_WORK_KEYS} or raw["scope"]!=BATCH_OWNER_LABOR_SCOPE:
        raise ValueError("complete disjoint fixed batch owner labor required")
    fixed=owner_labor_terms({"scope":OWNER_LABOR_SCOPE,"fixed_minutes_by_day":raw["fixed_minutes_by_day"],
        "minutes_per_contact":0,"minutes_per_booking":0,"minutes_per_acceptance":0,"minutes_per_clearance":0},L)["fixed_minutes_by_day"]
    return {"scope":BATCH_OWNER_LABOR_SCOPE,"fixed_minutes_by_day":fixed,
            **{k:integer(raw[k],k) for k in sorted(BATCH_OWNER_WORK_KEYS)}}


def batch_owner_time_read(budget,labor,cash,cutoff,review):
    """Actual modeled event counts, not inferred labor or paid observations."""
    daily=[0]*len(budget["available_minutes_by_day"])
    for row in labor["fixed_minutes_by_day"]:daily[row["day"]]+=row["minutes"]
    daily[cutoff]+=labor["cutoff_review_minutes"]
    daily[review]+=labor["final_review_minutes"]
    prior={"modelled_contacts":0,"booked_units":0,"paid_units":0,"refunded_units":0}
    unit_actions={"ACQUIRE_CONTACTS":("modelled_contacts","minutes_per_contact"),
        "BOOK_REFUNDABLE_ORDER":("booked_units","minutes_per_booking"),
        "CLEAR_REFUNDABLE_DEPOSIT":("paid_units","minutes_per_deposit_clearance"),
        "FULL_REFUND":("refunded_units","minutes_per_refunded_unit"),
        "PARTIAL_REFUND":("refunded_units","minutes_per_refunded_unit")}
    for e in cash["events"]:
        action=e["action"];day=e["day"]
        if action in unit_actions:
            field,key=unit_actions[action];daily[day]+=(e[field]-prior[field])*labor[key]
        elif action=="COMMIT_BATCH":daily[day]+=labor["batch_commit_minutes"]
        elif action=="CANCEL_BATCH":daily[day]+=labor["batch_cancel_minutes"]
        elif action=="ACCEPTED_JOINT_DELIVERY":
            daily[day]+=labor["joint_acceptance_minutes"]+e["fulfilled_units"]*labor["minutes_per_accepted_unit"]
        elif action=="REJECT_JOINT_DELIVERY":
            daily[day]+=labor["joint_acceptance_minutes"]+e["retained_paid_units"]*labor["minutes_per_accepted_unit"]+labor["batch_cancel_minutes"]
        elif action=="PAYOUT_CLEARED":
            daily[day]+=labor["joint_payout_minutes"]+e["fulfilled_units"]*labor["minutes_per_payout_unit"]
        prior={k:e[k] for k in prior}
    # Cash audit already requires all deposits reconciled before the review.
    return owner_capacity_read(budget,daily,0,0)


def batch_owner_envelope(p,L,b,rows,budget,labor,review,delays):
    """Upper bound for every declared date window and either cutoff branch.
    Contacts all attempted, up to all can pay, mixed deposit/refund/payout
    delays in the stated ranges. Within a window, each paid unit is either
    retained or refunded; do not count it as both. Shared work once.
    Bounds for different windows need not occur in the same realization."""
    n=sum(r["contacts"] for r in rows);cutoff=b["booking_cutoff_day"]
    finish=cutoff+b["fulfillment_days"];minimum=b["minimum_paid_units"]
    common=[(r["day"],r["day"],r["minutes"]) for r in labor["fixed_minutes_by_day"]]
    common.extend([(cutoff,cutoff,labor["cutoff_review_minutes"]),(review,review,labor["final_review_minutes"])])
    for row in rows:
        day,count=row["day"],row["contacts"];book=day+p["sales_days"];deposit=book+p["collection_days"]
        common.extend([(day,day,count*labor["minutes_per_contact"]),(book,book,count*labor["minutes_per_booking"]),
                       (deposit,deposit+delays["late_deposit_clearance_days"],count*labor["minutes_per_deposit_clearance"])])
    payout=finish+b["payout_contract"]["post_acceptance_payout_days"]
    partial=cutoff+b["partial_refund_contract"]["partial_refund_days"];full=cutoff+b["refund_days"]
    accepted=[(finish,finish,labor["minutes_per_accepted_unit"]),
              (payout,payout+delays["late_payout_days"],labor["minutes_per_payout_unit"])]
    refunded=[(partial,partial+delays["late_refund_days"],labor["minutes_per_refunded_unit"])]
    cancel_refunded=[(full,full+delays["late_refund_days"],labor["minutes_per_refunded_unit"])]
    rejected_refunded=[(finish+b["refund_days"],finish+b["refund_days"]+delays["late_refund_days"],labor["minutes_per_refunded_unit"])]
    shared=[(cutoff,cutoff,labor["batch_commit_minutes"]),(finish,finish,labor["joint_acceptance_minutes"]),
            (payout,payout+delays["late_payout_days"],labor["joint_payout_minutes"])]
    def upper(lo,hi):
        def work(tasks):return sum(m for a,b,m in tasks if a<=hi and b>=lo)
        a=work(accepted);r=work(refunded)
        success=work(shared)+max(n*a,minimum*a+(n-minimum)*r)
        failure=work([(cutoff,cutoff,labor["batch_cancel_minutes"])])+n*work(cancel_refunded)
        # Full post-commitment rejection: inspection of all paid units,
        # cancellation handling, refunds at either early partial or later
        # rejection window. Do not claim exact remediation workload.
        reject_shared=work([(cutoff,cutoff,labor["batch_commit_minutes"]),(finish,finish,labor["joint_acceptance_minutes"]+labor["batch_cancel_minutes"])])
        reject_inspection=work([(finish,finish,labor["minutes_per_accepted_unit"])])
        # Early partial refunds can coexist with rejection, but no unit is refunded twice.
        retained_rejection=reject_inspection+work(rejected_refunded)
        partial_rejection=max(work(refunded),work(rejected_refunded))
        rejection=reject_shared+max(n*retained_rejection,minimum*retained_rejection+(n-minimum)*partial_rejection)
        return work(common)+max(success,failure,rejection)
    horizon=L["deadline"]
    daily=[upper(i,i) for i in range(horizon+1)]
    weeks=[dict(w,upper_minutes=upper(w["start_day"],w["end_day"])) for w in budget.get("weekly_windows") or []]
    total=upper(0,horizon)
    violations=[i for i,(a,c) in enumerate(zip(daily,budget["available_minutes_by_day"])) if a>c]
    week_violations=[w["start_day"] for w in weeks if w["upper_minutes"]>w["remaining_minutes"]]
    return {"fits":not violations and not week_violations and total<=budget["total_remaining_minutes"],
            "total_minutes":total,"daily_upper_minutes":daily,"weekly_upper_minutes":weeks,
            "daily_limit_exceeded":violations,"weekly_limit_exceeded":week_violations,
            "total_limit_exceeded":total>budget["total_remaining_minutes"],
            "authority":"CONSERVATIVE ALL-OUTCOME WINDOW BOUNDS; ONE CUTOFF BRANCH; DISTINCT RETAINED OR REFUNDED UNITS; FULL REJECTION PROXY COUNTS INSPECTION AND CANCELLATION; NO LABOR PROOF"}


def batch_pilot_design_audit(p,L,b,raw,*,budget=None,labor=None):
    """One fixed jointly accepted batch. No IID assumption, no extrapolation
    to a second batch, no use of deposits or hypothetical proof release."""
    keys={"scope","sample_size","contact_schedule","observation_cutoff_day","review_day",
          "max_committed_expense","minimum_paid_delivered_cleared","late_deposit_clearance_days",
          "late_payout_days","late_refund_days"}
    if not isinstance(raw,dict) or set(raw)!=keys or raw["scope"]!=BATCH_PILOT_SCOPE:
        raise ValueError("exact fixed joint batch pilot design required")
    if "acquisition_cost_per_contact" not in p or "partial_refund_contract" not in b or "payout_contract" not in b:
        raise ValueError("fixed batch requires explicit attempt costs, cutoff refunds and escrow payout")
    n=integer(raw["sample_size"],"batch sample size")
    k=integer(raw["minimum_paid_delivered_cleared"],"minimum accepted and cleared units")
    cancelled=b["partial_refund_contract"]["cancelled_paid_units_at_cutoff"]
    if not 1<=k<=n<=512 or not b["minimum_paid_units"]<=k<=n-cancelled:
        raise ValueError("fixed batch threshold outside retained cohort or supplier minimum")
    schedule=raw["contact_schedule"]
    if not isinstance(schedule,list) or not 1<=len(schedule)<=n:
        raise ValueError("explicit finite fixed batch contact schedule required")
    rows=[];last=-1
    for r in schedule:
        if not isinstance(r,dict) or set(r)!={"day","contacts"}:raise ValueError("exact contact day and count required")
        day=integer(r["day"],"contact day");count=integer(r["contacts"],"eligible contact count")
        if not last<day<=L["deadline"] or not 1<=count<=n:raise ValueError("invalid fixed batch contact day or count")
        rows.append({"day":day,"contacts":count});last=day
    if sum(r["contacts"] for r in rows)!=n:raise ValueError("fixed schedule must cover entire batch cohort")
    observation=integer(raw["observation_cutoff_day"],"observation cutoff")
    review=integer(raw["review_day"],"review day")
    if not last<=observation<=review<=L["deadline"]:raise ValueError("fixed batch dates not chronological")
    cap=num(raw["max_committed_expense"],"batch pilot cap")
    delays={key:integer(raw[key],key) for key in ("late_deposit_clearance_days","late_payout_days","late_refund_days")}
    if any(v>3660 for v in delays.values()):raise ValueError("batch delay outside model bounds")
    cutoff=b["booking_cutoff_day"];finish=cutoff+b["fulfillment_days"]
    pp=dict(p,collection_days=p["collection_days"]+delays["late_deposit_clearance_days"])
    bb=dict(b,refund_days=b["refund_days"]+delays["late_refund_days"],
            partial_refund_contract=dict(b["partial_refund_contract"],
                partial_refund_days=b["partial_refund_contract"]["partial_refund_days"]+delays["late_refund_days"]),
            payout_contract=dict(b["payout_contract"],
                post_acceptance_payout_days=b["payout_contract"]["post_acceptance_payout_days"]+delays["late_payout_days"]))
    payout=finish+bb["payout_contract"]["post_acceptance_payout_days"]
    full_refund=cutoff+bb["refund_days"];partial_refund=cutoff+bb["partial_refund_contract"]["partial_refund_days"]
    rejection_refund=finish+bb["refund_days"]
    failures=[]
    if rows[0]["day"]<p["setup_days"]:failures.append("CONTACT_BEFORE_SETUP")
    if any(r["contacts"]>p["contacts_per_day"] for r in rows):failures.append("DAILY_CONTACT_CAPACITY")
    if any(r["contacts"]>p["capacity_per_day"] for r in rows) or n>min(p["market_sales"],b["maximum_paid_units"],b["delivery_capacity_units"]):
        failures.append("ALL_CONVERSION_BOOKING_OR_MARKET_BOUND")
    if last+p["sales_days"]+pp["collection_days"]>cutoff:failures.append("BOOKING_CUTOFF_CENSORS_ADVERSE_DEPOSITS")
    if max(payout,full_refund,partial_refund,rejection_refund)>observation:failures.append("OBSERVATION_CUTOFF_CENSORS_ACCEPTANCE_PAYOUT_OR_REFUND")
    # A conservative envelope backs even mutually exclusive refunds and
    # accepted-unit expenses, without relying on gross or earned receipts.
    gross=p["setup_cost"]+StandingFlow(p,L).total+n*(p["acquisition_cost_per_contact"]+p["price"]*p["fee_rate"]+
            D(b["partial_refund_contract"]["refund_fee_per_unit"])+p["cost_per_sale"])+b["shared_fulfillment_cost"]
    if gross>min(cap,L["preproof"],L["cap"]):failures.append("ALL_OUTCOME_COMMITMENT_CAP")
    if gross>L["cash"]:failures.append("ALL_OUTCOME_CASH_BACKING_WITHOUT_RECEIPTS")
    peak=L.get("peak_funding");peak_checks={}
    if peak:
        existing=D(peak["existing_inflight_peak_funding"])
        for key,prior in (("total_peak_funding_ceiling",existing),("before_proof_peak_funding_ceiling",existing),
                          ("rolling_seven_day_new_peak_ceiling",peak.get("existing_recent_inflight_peak_funding"))):
            ceiling=peak.get(key)
            if ceiling is not None:
                required=D(prior)+gross;fits=required<=D(ceiling)
                peak_checks[key]={"ceiling":ceiling,"required":str(required),"fits":fits}
                if not fits:failures.append("PILOT_"+key.upper())
    scenarios={}
    if not failures:
        fixed={r["day"]:r["contacts"] for r in rows}
        cases=[("threshold",k+cancelled,cancelled),("all_conversion",n,cancelled),("zero_conversion",0,0),
               ("cutoff_failure",b["minimum_paid_units"]+cancelled-1,cancelled),("full_retention",n,0),
               ("delivery_rejection_after_commitment",n,0)]
        if cancelled:cases.append(("mixed_cutoff_cancellation_and_delivery_rejection",n,cancelled))
        if k>b["minimum_paid_units"]:cases.append(("below_proof_fulfills",k+cancelled-1,cancelled))
        for name,paid,cancel_count in cases:
            # A counterfactual low/zero uptake cannot cancel more paid units
            # than it has; maximum uptake without cancellation is tested too.
            scenario_b=dict(bb,partial_refund_contract=dict(bb["partial_refund_contract"],
                            cancelled_paid_units_at_cutoff=cancel_count))
            r=read_batch(pp,L,scenario_b,fixed_contacts=fixed,fixed_paid_units=paid,
                         reject_delivery=name in ("delivery_rejection_after_commitment","mixed_cutoff_cancellation_and_delivery_rejection"))
            scenarios[name]=r
            if (r["modelled_contacts"]!=n or r["paid_units"]!=paid or
                D(r["outstanding_refundable_cash"]) or D(r["earned_but_unpaid_cash"]) or D(r["refund_fee_reserve"]) or
                D(r["committed_spend"])>gross or any(D(e["available_cash_after_all_reserves"])<0 for e in r["events"])):
                failures.append("INCOMPLETE_OR_UNFUNDED_"+name.upper())
        t=scenarios["threshold"]
        if t["fulfilled_units"]!=k or t["terminal_status"]!="COMPLETED" or D(t["collected_cash"])!=p["price"]*k:
            failures.append("THRESHOLD_NOT_ACCEPTED_AND_CLEARED")
        if scenarios["cutoff_failure"]["fulfilled_units"] or D(scenarios["cutoff_failure"]["collected_cash"]):
            failures.append("CUTOFF_FAILURE_NOT_CANCELLED")
        for name in ("delivery_rejection_after_commitment","mixed_cutoff_cancellation_and_delivery_rejection"):
            if name not in scenarios:continue
            rejected=scenarios[name]
            if (rejected["terminal_status"]!="REJECTED_DELIVERY_REFUNDED" or rejected["fulfilled_units"] or
                D(rejected["collected_cash"]) or rejected["refunded_units"]!=n):
                failures.append("DELIVERY_REJECTION_NOT_RECONCILED" if name=="delivery_rejection_after_commitment"
                                else "MIXED_CUTOFF_CANCELLATION_AND_REJECTION_NOT_RECONCILED")
    cash_fits=not failures
    owner=None
    if (budget is None)!=(labor is None):raise ValueError("matched fixed batch owner budget and labor required")
    if budget is not None:
        schedules={name:batch_owner_time_read(budget,labor,cash,cutoff,review)
                   for name,cash in scenarios.items()} if cash_fits else {}
        envelope=batch_owner_envelope(p,L,b,rows,budget,labor,review,delays) if cash_fits else None
        owner={"budget":budget,"labor":labor,"scenarios":schedules,"all_outcome_envelope":envelope,
               "fits":bool(envelope and envelope["fits"] and all(v["fits"] for v in schedules.values())),
               "verified":False,"authority":"MODELED WORK AND CONSERVATIVE ALL-OUTCOME CAPACITY; NO ACTUAL WORK OR AUTHORIZATION"}
        if not owner["fits"]:failures.append("OWNER_TIME_FULL_COHORT_OR_SCHEDULE_UNRESOLVED")
    fits=not failures
    objective=fits and scenarios["threshold"]["meets_target"] and D(scenarios["threshold"]["net_cash_after_pending_refund_fees"])>0
    return {"protocol":"gb1_fixed_joint_batch_pilot_v1",
        **({"cash_design_fits":cash_fits,"owner_time":owner} if owner is not None else {}),
        "authority":"CONTROLLED CONDITIONAL JOINT COHORT; NO INDEPENDENT DEMAND OR CONVERSION PROBABILITY, NO PROOF RELEASE",
        "contract":{"scope":BATCH_PILOT_SCOPE,"sample_size":n,"contact_schedule":rows,
            "observation_cutoff_day":observation,"review_day":review,"max_committed_expense":str(cap),
            "minimum_paid_delivered_cleared":k,**delays},
        "all_outcome_own_cash_envelope":str(gross),"peak_funding_checks":peak_checks,"fits":fits,
        "objective_path_fits":bool(objective),"failures":failures,"scenarios":scenarios,
        "adverse_timeline":{"booking_cutoff_day":cutoff,"accepted_delivery_day":finish,"payout_day":payout,
                            "full_refund_day":full_refund,"partial_refund_day":partial_refund,
                            "post_commitment_rejection_refund_day":rejection_refund},
        "proof_rule":"After fixed review only: verify distinct eligible contacts, every deposit, retained paid unit, accepted joint delivery, unrestricted payout, refund and fee, failed-order costs, full post-commitment delivery rejection (no supplier cost recovery or earned cash assumed), gross refunds, and standing obligations; below threshold, no proof, even if the supplier minimum was met. If objective is unmet, revise or stop; no second batch or scale inferred.",
        "limitations":"One uniform-price jointly delivered batch, declared cutoff cancellation count for threshold and all-conversion scenarios, zero cancellation in zero-conversion and full-retention controls; full supplier loss and refund-lag sensitivity on rejection, no post-acceptance claims or other unsupported obligations. Verify actual rejection workload, inspection, remedies and refund deadlines before relying on these bounds. Exact paid-count scenarios, not empirical probabilities. Conservative backing includes mutually exclusive costs; failure does not prove every different design infeasible.",
        "execution_authorized":False,"independently_verified":False}


PILOT_SCOPE="FIXED_ELIGIBLE_COHORT_NO_REPLACEMENT_NO_RECEIPT_REUSE_NO_EARLY_GO"
PILOT_FIELDS={"pilot_design_contract":"Fixed preproof cohort: for a finite voluntary renewal pilot use FIXED_VOLUNTARY_RENEWAL_COHORT_NO_PROOF_RELEASE with sample_size, contact_schedule, observation_cutoff_day, review_day, max_committed_expense, minimum_paid_delivered_cleared_by_period [{period_id,units}], late_acceptance_days, late_clearance_days, inter_period_review_days; no first-sale or cohort transfer. For joint refundable batch use FIXED_REFUNDABLE_JOINT_BATCH_COHORT_NO_PROOF_RELEASE and exact sample_size, contact_schedule, observation_cutoff_day, review_day, max_committed_expense, minimum_paid_delivered_cleared, late_deposit_clearance_days, late_payout_days, late_refund_days; no independent-unit probabilities. For independent-unit cohort: scope, sample_size (1–512), exact [{day,contacts}] schedule, observation_cutoff_day, review_day, max_committed_expense, minimum_paid_delivered_cleared, conversion_floor, one_sided_alpha, design_alternative_rate, minimum_power. Explicit delivery and attempted-contact cost; no cohort replacement, no early success release, no reliance on pilot receipts for funding."}


def pilot_rate(v,name):
    x=num(v,name)
    # Bound rational arithmetic and avoid huge exponent attack. Precision is
    # explicit; no silently rounded probability thresholds.
    if not ZERO<x<ONE or x.as_tuple().exponent < -6:
        raise ValueError(name+" must be a fraction strictly between 0 and 1, at most six decimal places")
    return x


def binomial_upper_tail(n,k,p):
    """Exact one-sided binomial tail, conditional on the declared IID model."""
    p=Fraction(p);a,b=p.numerator,p.denominator;failure=b-a
    return Fraction(sum(comb(n,j)*a**j*failure**(n-j) for j in range(k,n+1)),b**n)


def fixed_payer_adverse_owner_envelope(L,p,rows,budget,labor):
    """Maximum mixed-branch work, rather than simultaneous mutually exclusive
    acceptance/rejection. Per-event intervals are explicit conservative
    completion windows. A task counts once for total and once per intersecting
    week; its full workload may land on any day of its window. Different units
    may follow different branches. No owner-time credit for an adverse stop.
    """
    if labor.get("scope")!=PAYER_ADVERSE_OWNER_LABOR_SCOPE:
        raise ValueError("explicit adverse owner labor scope required")
    risk=p["payer_adverse_contract"];route=p["payer_route_contract"]
    delivery=p["delivery_contract"];horizon=L["deadline"]
    lag=p["sales_days"];accept=lag+delivery["acceptance_lag_days"]
    earliest_clear=lag+p["collection_days"];late_clear=earliest_clear+delivery["late_clearance_sensitivity_days"]
    refund_end=late_clear+risk["refund_due_days_after_late_fee_clearance"]
    rejection_end=accept+risk["rejection_resolution_days_after_acceptance_due"]
    def event(name,start,end=None,m=None):
        return (start,start if end is None else end,labor[name] if m is None else m,name)
    common=[event("minutes_per_contact",0),event("minutes_per_booking",lag),
            event("minutes_per_vendor_booking",lag)]
    if route["route"]=="COORDINATOR_ADVANCES_REIMBURSED":
        # On any branch the advance may already have cleared or may miss;
        # reserve the larger disjoint due-date task exactly once. Any later
        # collection, dispute or repayment reversal remains separate evidence.
        due=lag+route["reimbursement_lag_days"]
        common.append(event("max_minutes_per_principal_clearance_or_missed_principal",due,m=max(
            labor["minutes_per_principal_clearance"],labor["minutes_per_missed_principal"])))
    accepted=[event("minutes_per_acceptance",accept),event("minutes_per_clearance",earliest_clear,late_clear)]
    branch={
        "accepted_retained_fee":common+accepted,
        "rejected":common+[event("minutes_per_rejection_assessment",accept),
                            event("minutes_per_rejection_resolution",accept,rejection_end)],
        "accepted_fee_refunded":common+accepted+[event("minutes_per_fee_refund",earliest_clear,refund_end)]}
    totals={name:sum(m for _,_,m,_ in events) for name,events in branch.items()}
    ceiling=max(totals.values())
    # Per-unit daily maximum on relative interval boundaries, not independent
    # maxima of tasks from incompatible branches. Apply each piecewise
    # constant segment with a difference array (bounded by the objective).
    cuts=sorted({t for events in branch.values() for a,b,m,_ in events for t in (a,b+1)})
    segments=[]
    for start,end in zip(cuts,cuts[1:]):
        top=max(sum(m for a,b,m,_ in events if a<=start<=b) for events in branch.values())
        if top:segments.append((start,end-1,top))
    fixed=[0]*(horizon+1)
    for r in labor["fixed_minutes_by_day"]:fixed[r["day"]]+=r["minutes"]
    delta=[0]*(horizon+2);total=sum(fixed)
    weeks=[dict(w,upper_minutes=sum(fixed[w["start_day"]:w["end_day"]+1])) for w in budget.get("weekly_windows") or []]
    outside=[];adverse_days=set();cohorts=[]
    for row in rows:
        day,c=row["day"],row["contacts"];total+=c*ceiling
        for start,end,m in segments:
            a,b=day+start,day+end
            if a<=horizon:delta[a]+=c*m;delta[min(b+1,horizon+1)]-=c*m
        for w in weeks:
            w["upper_minutes"]+=c*max(sum(m for a,b,m,_ in events if day+a<=w["end_day"] and day+b>=w["start_day"]) for events in branch.values())
        last=max(b for events in branch.values() for a,b,m,_ in events if m or a==b)
        # Even explicitly zero-duration duties do not erase the time needed
        # for financial reconciliation; the separate cash cutoff still holds.
        if day+last>horizon:outside.append({"contact_day":day,"contacts":c,"last_work_day":day+last})
        for events in (branch["rejected"],branch["accepted_fee_refunded"]):
            for a,b,m,name in events:
                if name in PAYER_ADVERSE_OWNER_WORK_KEYS and m:
                    adverse_days.update(range(day+a,min(day+b,horizon)+1))
        cohorts.append({"contact_day":day,"contacts":c,"maximum_total_minutes":c*ceiling,
                        "rejection_resolution_latest_day":day+rejection_end,
                        "refund_work_latest_day":day+refund_end})
    daily=[];running=0
    for i,minutes in enumerate(fixed):
        running+=delta[i];daily.append(minutes+running)
    fits=(total<=budget["total_remaining_minutes"] and all(x<=c for x,c in zip(daily,budget["available_minutes_by_day"]))
          and all(w["upper_minutes"]<=w["remaining_minutes"] for w in weeks) and not outside)
    return {"fits":fits,"total_minutes":total,"daily_upper_minutes":daily,"weekly_upper_minutes":weeks,
            "per_unit_branch_minutes":totals,"per_unit_event_windows":{k:[{"term":name,"earliest_relative_contact_day":a,"latest_relative_contact_day":b,"minutes":m} for a,b,m,name in events] for k,events in branch.items()},
            "cohort_rows":cohorts,"work_outside_objective_window":outside,"possible_adverse_owner_work_days":sorted(adverse_days),
            "authority":"CONDITIONAL MAXIMUM ACROSS MUTUALLY EXCLUSIVE PER-UNIT PATHS FOR EACH TOTAL/DAY/WEEK; MIXED COHORTS AND ALL OUTSTANDING WORK RESERVED, NO NEW COMMITMENT ON ADVERSE OBSERVATION. Declared disjoint work windows only; actual workload, residual disputes, later recovery and owner capacity not verified.",
            "observations_verified":False,"execution_authorized":False}


def fixed_cohort_owner_envelope(L,p,rows,budget,labor):
    """Conservative dated work for all contacts/orders and mixed clearances."""
    if budget is None:return None
    if labor is None:raise ValueError("complete owner labor required for pilot")
    if "payer_adverse_contract" in p:
        return fixed_payer_adverse_owner_envelope(L,p,rows,budget,labor)
    daily=[0]*(L["deadline"]+1);fixed=0
    for row in labor["fixed_minutes_by_day"]:
        daily[row["day"]]+=row["minutes"];fixed+=row["minutes"]
    intervals=[];delivery=p["delivery_contract"]
    route=p.get("payer_route_contract");payer=route is not None
    extra=0
    if payer:
        if labor.get("scope")!=PAYER_OWNER_LABOR_SCOPE:
            raise ValueError("payer owner envelope requires explicit vendor and principal work")
        extra=labor["minutes_per_vendor_booking"]
        if route["route"]=="COORDINATOR_ADVANCES_REIMBURSED":
            extra+=max(labor["minutes_per_principal_clearance"],labor["minutes_per_missed_principal"])
    lag=p["sales_days"];clear=p["collection_days"];adverse=delivery["late_clearance_sensitivity_days"]
    for row in rows:
        day,c=row["day"],row["contacts"];book=day+lag;accept=book+delivery["acceptance_lag_days"]
        for at,m in ((day,"minutes_per_contact"),(book,"minutes_per_booking"),(accept,"minutes_per_acceptance")):
            if at<=L["deadline"]:daily[at]+=c*labor[m]
        intervals.append((book+clear,book+clear+adverse,c*labor["minutes_per_clearance"]))
        if payer:
            if book<=L["deadline"]:daily[book]+=c*labor["minutes_per_vendor_booking"]
            if route["route"]=="COORDINATOR_ADVANCES_REIMBURSED":
                principal=book+route["reimbursement_lag_days"]
                # A due advance may clear or miss. Reserve the larger
                # mutually exclusive workload once; never assume recovery.
                intervals.append((principal,principal,c*max(labor["minutes_per_principal_clearance"],labor["minutes_per_missed_principal"])))
    # Difference array keeps long joined schedules bounded by actual horizon.
    changes=[0]*(len(daily)+1)
    for a,b,m in intervals:
        if a<len(daily):
            changes[a]+=m;changes[min(b+1,len(daily))]-=m
    envelope=[];running=0
    for i,base in enumerate(daily):
        running+=changes[i];envelope.append(base+running)
    total=fixed+sum(row["contacts"] for row in rows)*(extra+sum(labor[x] for x in ("minutes_per_contact","minutes_per_booking","minutes_per_acceptance","minutes_per_clearance")))
    weeks=[dict(w,upper_minutes=sum(daily[w["start_day"]:w["end_day"]+1])+sum(m for a,b,m in intervals if a<=w["end_day"] and b>=w["start_day"])) for w in budget.get("weekly_windows") or []]
    fits=(total<=budget["total_remaining_minutes"] and all(x<=c for x,c in zip(envelope,budget["available_minutes_by_day"]))
          and all(w["upper_minutes"]<=w["remaining_minutes"] for w in weeks)
          and all(b<=L["deadline"] for _,b,_ in intervals))
    out={"fits":fits,"total_minutes":total,"daily_upper_minutes":envelope,"weekly_upper_minutes":weeks,
            "authority":"Conservative all-contact/all-order mixed-clearance workload; total counts each clearance once."}
    if payer:
        out["authority"]="Full all-contact/all-order dated workload including vendor handling, mixed fee clearance and maximum clear-or-miss principal work once at due date. Further recovery, rejection and refund tasks remain unresolved; no capacity or execution proof."
    return out


def terminal_contact_count(before,capacity,rate,gap,unit_gain,contact_cost):
    """Find the smallest contact addition crossing this conditional target.

    The fixed design's cumulative floor is not a smooth expected-value
    curve: cash drops on unsuccessful contact increments. Check only the
    first contact yielding each additional success. Monotonicity is proven
    on that subsequence when gain covers the largest possible jump in
    contact cost. Otherwise scan an exactly bounded relevant success range;
    never claim a minimum after an incomplete search.
    """
    rate=Fraction(rate);gap=Fraction(gap);gain=Fraction(unit_gain);cost=Fraction(contact_cost)
    previous=rational_floor(rate*before)
    maximum=rational_floor(rate*(before+capacity))-previous
    def no(status="NO_TARGET_CROSSING_IN_BOUND"):
        return {"status":status,"minimum_target_contacts":None}
    if gap<=0:return {"status":"MINIMUM_TARGET_COUNT","minimum_target_contacts":0}
    if maximum<=0 or gain<=0:return no()
    def contacts(k):return rational_ceil(Fraction(previous+k,1)/rate)-before
    def value(k):return k*gain-contacts(k)*cost
    def yes(k):return {"status":"MINIMUM_TARGET_COUNT","minimum_target_contacts":contacts(k)}
    # First crossing occurs at a success boundary, not on the falling/flat
    # contact-cost plateau immediately afterward. Includes collected-cash
    # objective with cost zero in the metric (cash backing checked separately).
    inverse=1/rate
    if gain>=cost*rational_ceil(inverse):
        if value(maximum)<gap:return no()
        lo,hi=1,maximum
        while lo<hi:
            mid=(lo+hi)//2
            if value(mid)>=gap:hi=mid
            else:lo=mid+1
        return yes(lo)
    if gain<=cost*rational_floor(inverse):
        return yes(1) if value(1)>=gap else no()
    # Ambiguous staircase: exact linear upper bound from ceil(x)>=x.
    # Skip only increments mathematically incapable of meeting the gap.
    slope=gain-cost*inverse;offset=cost*(before-previous*inverse)
    lo,hi=1,maximum
    if slope>0:
        lo=max(lo,rational_ceil((gap-offset)/slope))
    elif slope<0:
        hi=min(hi,rational_floor((offset-gap)/(-slope)))
    elif offset<gap:
        return no()
    if lo>hi:return no()
    if slope<=0:
        # One period advances rate.numerator successes and rate.denominator
        # contacts. With nonpositive slope later periods cannot improve
        # any earlier phase, so earlier search can cover all possible wins.
        hi=min(hi,rate.numerator)
    if lo>hi:return no()
    upper=min(hi,lo+4095)
    for k in range(lo,upper+1):
        if value(k)>=gap:return yes(k)
    return no() if upper==hi else no("BOUNDED_SEARCH_INCOMPLETE")


class JoinedOwnerReservation:
    """Incremental precommit capacity accounting on the same fixed-cohort
    envelope used by the final audit. Fixed and pilot work enter once.
    Separate day/week/total bounds are additive across distinct cohorts;
    never recycle work merely because payment clears or a branch stops.
    """
    def __init__(self,L,p,rows,budget,labor):
        self.L,self.p,self.budget=L,p,budget
        self.marginal_labor=dict(labor,fixed_minutes_by_day=[])
        pilot=fixed_cohort_owner_envelope(L,p,rows,budget,labor)
        if not pilot["fits"]:raise ValueError("owner pilot envelope must fit before considering scale")
        self.total=pilot["total_minutes"]
        self.daily=list(pilot["daily_upper_minutes"])
        self.weeks=[w["upper_minutes"] for w in pilot["weekly_upper_minutes"]]
        self.limited_days=[]
    def reserve(self,day,count):
        if not count:return 0
        marginal=fixed_cohort_owner_envelope(self.L,self.p,[{"day":day,"contacts":1}],
                                             self.budget,self.marginal_labor)
        allowed=count;binding=[]
        def cap(remaining,per_one,label):
            nonlocal allowed,binding
            if not per_one:return
            room=max(0,remaining//per_one)
            if room<allowed:allowed,binding=room,[label]
            elif room==allowed and allowed<count:
                if len(binding)<4:binding.append(label)
        if marginal.get("work_outside_objective_window"):
            allowed=0;binding=["OUTSIDE_OBJECTIVE_WINDOW"]
        cap(self.budget["total_remaining_minutes"]-self.total,marginal["total_minutes"],"TOTAL_OWNER_MINUTES")
        for i,(used,limit,m) in enumerate(zip(self.daily,self.budget["available_minutes_by_day"],marginal["daily_upper_minutes"])):
            cap(limit-used,m,"DAY_"+str(i))
        for i,(used,w) in enumerate(zip(self.weeks,marginal["weekly_upper_minutes"])):
            cap(w["remaining_minutes"]-used,w["upper_minutes"],"WEEK_START_"+str(w["start_day"]))
        if allowed<count:
            self.limited_days.append({"day":day,"cash_and_supply_backed_contacts_before_owner_limit":count,
                                     "allocated_contacts":allowed,"binding_owner_constraints":binding})
        self.total+=allowed*marginal["total_minutes"]
        self.daily=[a+allowed*b for a,b in zip(self.daily,marginal["daily_upper_minutes"])]
        self.weeks=[a+allowed*w["upper_minutes"] for a,w in zip(self.weeks,marginal["weekly_upper_minutes"])]
        return allowed
    def matches(self,final):
        return (self.total==final["total_minutes"] and self.daily==final["daily_upper_minutes"] and
                self.weeks==[w["upper_minutes"] for w in final["weekly_upper_minutes"]])


def joined_pilot_threshold_path(p,L,canonical,zero,gross,*,budget=None,labor=None):
    """One conservative reservation policy conditional on a pilot passing at
    exactly its threshold, and a fresh, separately authorized scale cohort.

    No forecast of pilot outcomes, no use of receipts before review, no
    authority from a computed path. Every contact's *full* potential unit and
    acquisition costs are cash-backed until adverse reconciliation. The
    conditional path assumes exactly the modeled completed orders incur unit
    costs; uncertain failed-order costs remain an explicit sensitivity.
    """
    n=canonical["sample_size"];k=canonical["minimum_paid_delivered_cleared"]
    review=canonical["review_day"];rate=Fraction(D(canonical["conversion_floor"]))
    lag=p["sales_days"];clear=p["collection_days"];adverse=p["delivery_contract"]["late_clearance_sensitivity_days"]
    route=p.get("payer_route_contract")
    borne,advance=payer_route_cash_terms(p)
    principal_lag=route["reimbursement_lag_days"] if advance else 0
    # Conservatively keep the entire cohort reservation until BOTH earned
    # fee clearance and any promised vendor-principal clearance. Separate
    # dates remain visible; no credit for a faster unproven partial receipt.
    delay=lag+max(clear+adverse,principal_lag)
    direct=p["cost_per_sale"]+p["price"]*p["fee_rate"]+borne+advance;contact=p["acquisition_cost_per_contact"]
    liability=p.get("payer_adverse_contract")
    reserve_direct=direct
    if liability:
        risk=payer_adverse_unit_terms(p)
        reserve_direct=risk["maximum"]
        delay=lag+max(delay-lag,risk["rejection_lag"],risk["refund_lag"])
    envelope=reserve_direct+contact
    # Setup, all standing commitments and all pilot contacts charged once.
    # At review, only the declared threshold paid units are modeled cleared.
    committed=zero+k*direct;received=k*p["price"];principal_recovered=k*advance
    pilot={"eligible_contacts":n,"conditional_cleared_units":k,"committed_expense":str(committed),
           "cleared_receipts":str(received),"full_envelope_reserved_before_review":str(gross),
           "net_cash":str(received+principal_recovered-committed),"review_day":review}
    if route:
        pilot.update(cleared_vendor_principal=str(principal_recovered),
                     vendor_principal_advanced=str(k*advance),
                     principal_not_earned_revenue=True)
    reserved=ZERO;peak=gross;scale_contacts=cleared=pending_success=0;pending={};schedule=[]
    owner_reservation=JoinedOwnerReservation(L,p,canonical["contact_schedule"],budget,labor) if budget is not None else None
    peak_contract=L.get("peak_funding") or {}
    # This objective declares ONE allocation of the entire new plan peak
    # at its start. Pilot clearance does not allocate a second peak or
    # release the asserted before-proof ceiling for the joined schedule.
    # Consume the canonical minimum of all declared margins, rather than
    # recalculate an incomplete subset of the peak contract here.
    limit=min(L["cash"],D(peak_contract["remaining_new_plan_peak_funding"])) if peak_contract else L["cash"]
    peak_limited_days=[]
    def metric(cash,expense,principal=ZERO):
        return cash if L["mode"]=="collected_cash" else cash+principal-expense
    def reconcile(day):
        nonlocal reserved,committed,received,cleared,pending_success,principal_recovered
        for row in pending.pop(day,[]):
            c,b=row["contacts"],row["conditional_cleared_units"]
            reserved-=c*reserve_direct;committed+=b*direct;received+=b*p["price"];cleared+=b;pending_success-=b
            principal_recovered+=b*advance
    # Conservative distinct cohort allocation: reserve market/fulfillment
    # slots for all possible orders, including all original pilot contacts.
    for day in range(review+1,L["deadline"]+1):
        reconcile(day)
        if metric(received+pending_success*p["price"],committed+pending_success*direct,
                  principal_recovered+pending_success*advance)>=L["target"]:continue
        if day+delay>L["deadline"]:continue
        count=min(p["contacts_per_day"],p["capacity_per_day"],max(0,p["market_sales"]-n-scale_contacts))
        # All reserved future costs count toward cumulative cap and the
        # same single allocation's peak; do not reuse unsettled receipts.
        room=min(L["cap"]-committed-reserved,L["cash"]+received+principal_recovered-committed-reserved)
        if room<0:count=0
        elif envelope>0:count=min(count,max(0,floor(room/envelope)))
        peak_room=limit+received+principal_recovered-committed-reserved
        peak_count=0 if peak_room<0 else min(count,max(0,floor(peak_room/envelope))) if envelope>0 else count
        if peak_contract and peak_count<count:peak_limited_days.append(day)
        count=peak_count
        if not count:continue
        # Terminal day: trim only when an exact smaller count reaches the
        # target at this same declared cumulative floor. A larger call can
        # actually miss a net target by spending on extra nonconversions.
        projected=metric(received+pending_success*p["price"],committed+pending_success*direct,
                         principal_recovered+pending_success*advance)
        terminal=terminal_contact_count(scale_contacts,count,rate,L["target"]-projected,
                                       p["price"] if L["mode"]=="collected_cash" else p["price"]+advance-direct,
                                       ZERO if L["mode"]=="collected_cash" else contact)
        raw_count=count
        if terminal["minimum_target_contacts"] is not None:count=terminal["minimum_target_contacts"]
        if owner_reservation is not None:count=owner_reservation.reserve(day,count)
        if not count:continue
        before=scale_contacts;scale_contacts+=count
        success=rational_floor(rate*scale_contacts)-rational_floor(rate*before)
        committed+=count*contact;reserved+=count*reserve_direct
        peak=max(peak,committed+reserved-received-principal_recovered)
        row={"contact_day":day,"contacts":count,"booking_day":day+lag,
             "acceptance_day":day+lag+p["delivery_contract"]["acceptance_lag_days"],
             "adverse_clearance_day":day+lag+clear+adverse,"conditional_cleared_units":success,
             "full_incremental_cost_reserved":str(count*envelope),
             "cumulative_expense_and_reservation":str(committed+reserved),
             "cash_backed_available":str(L["cash"]+received+principal_recovered-committed-reserved)}
        if terminal["status"]!="NO_TARGET_CROSSING_IN_BOUND":
            row["terminal_contact_search"]=dict(terminal,cash_supply_contacts_before_target_limit=raw_count,
                allocated_contacts=count,minimum_reached_in_this_cohort=terminal["minimum_target_contacts"]==count,
                authority="CONDITIONAL EXACT FIXED-FLOOR TARGET CROSSING ONLY; NOT OBSERVED CONVERSION OR GLOBALLY MINIMAL SCHEDULE")
        if route:
            row.update(vendor_principal_clearance_day=day+lag+principal_lag if advance else None,
                       reconciliation_day=day+delay,
                       vendor_principal_advanced_if_completed=str(success*advance),
                       conditional_earned_fee_receipt=str(success*p["price"]),
                       conditional_vendor_principal_receipt=str(success*advance),
                       cumulative_vendor_principal_already_recovered=str(principal_recovered))
        if liability:
            row.update(adverse_rejection_resolution_day=day+lag+risk["rejection_lag"],
                       adverse_fee_refund_due_day=day+lag+risk["refund_lag"],
                       gross_adverse_reserve_per_contact=str(reserve_direct),
                       if_adverse_observed={
                           "decision":"STOP_NEW_COMMITMENTS_AND_RECONCILE_ALL_OUTSTANDING_LIABILITIES",
                           "worst_gross_spend_and_reservation":str(committed+reserved),
                           "cash_floor_after_all_current_reserved_outflows_no_new_receipts":str(L["cash"]+received+principal_recovered-committed-reserved),
                           "net_cash_floor_after_all_current_reserved_outflows_no_new_receipts":str(received+principal_recovered-committed-reserved),
                           "remaining_gross_reserved":str(reserved),
                           "new_commitments_authorized":False,"proof_released":False,
                           "authority":"Cash-backed stop envelope for this conditional reached state with all in-flight liabilities reserved and no future fee or principal recovery credit; not an observed event."})
        schedule.append(row);pending.setdefault(day+delay,[]).append(row);pending_success+=success
        if not delay:reconcile(day)
    failure=[]
    if pending or reserved:failure.append("UNRECONCILED_SCALE_COMMITMENTS")
    if metric(received,committed,principal_recovered)<L["target"]:
        failure.append("TARGET_UNREACHED_AT_DECLARED_FLOOR_IN_JOINED_POLICY")
        if owner_reservation is not None and owner_reservation.limited_days:
            failure.append("JOINED_OWNER_TIME_LIMITED_SCALE")
        if peak_limited_days:failure.append("JOINED_PEAK_FUNDING_LIMITED_SCALE")
    full_peak_check=peak_funding_path_check(peak_contract,peak) if peak_contract else None
    if committed>L["cap"] or peak>limit or (full_peak_check is not None and not full_peak_check["fits"]):
        failure.append("JOINED_FUNDING_ENVELOPE_EXCEEDED")
    if received+principal_recovered<committed:failure.append("JOINED_LOSS_MAKING_COLLECTIONS")
    rows=canonical["contact_schedule"]+[{"day":r["contact_day"],"contacts":r["contacts"]} for r in schedule]
    owner=fixed_cohort_owner_envelope(L,p,rows,budget,labor)
    if owner is not None and not owner["fits"]:failure.append("JOINED_OWNER_TIME_ENVELOPE")
    if owner_reservation is not None and not owner_reservation.matches(owner):
        failure.append("JOINED_OWNER_RESERVATION_RECONCILIATION_FAILED")
    # Replay the identical conditional schedule with all reserved unit costs
    # consumed, even for failed orders. Only previously reconciled failures
    # differ from the base: pending orders are already fully reserved there.
    # Keep the receipt timing/count unchanged; this is exposure analysis,
    # not a new reachable schedule after a cap/cash violation.
    failed_cost=(n-k)*direct
    settled_index=0;stress_rows=[];stress_peak=gross
    for row in schedule:
        day=row["contact_day"]
        while settled_index<len(schedule) and schedule[settled_index].get("reconciliation_day",schedule[settled_index]["adverse_clearance_day"])<=day:
            settled=schedule[settled_index]
            failed_cost+=(settled["contacts"]-settled["conditional_cleared_units"])*direct
            settled_index+=1
        exposure=D(row["cumulative_expense_and_reservation"])+failed_cost
        available=D(row["cash_backed_available"])-failed_cost
        peak_needed=L["cash"]-available
        stress_peak=max(stress_peak,peak_needed)
        breaches=[]
        if exposure>L["cap"]:breaches.append("CUMULATIVE_COMMITMENT_CAP")
        if available<ZERO:breaches.append("UNRESTRICTED_CASH_BACKING")
        if peak_needed>limit and limit<L["cash"]:breaches.append("CONSERVATIVE_PEAK_FUNDING_ENVELOPE")
        stress_rows.append({"contact_day":day,"previous_failed_unit_costs":str(failed_cost),
            "cumulative_expense_and_reservation":str(exposure),"cash_backed_available":str(available),
            "peak_own_funding_required":str(max(ZERO,peak_needed)),"breached_constraints":breaches})
    first_unsafe=next((row["contact_day"] for row in stress_rows if row["breached_constraints"]),None)
    all_cost=committed+(n-k+scale_contacts-cleared)*direct
    stress_target=metric(received,all_cost,principal_recovered)>=L["target"]
    stress_ok=first_unsafe is None and all_cost<=L["cap"] and stress_peak<=limit
    out={"authority":"CONDITIONAL FIXED REVIEW THEN SCALE POLICY; NOT A PREDICTION OR PROOF OF OPTIMALITY",
            "fits":not failure,"failures":failure,"pilot":pilot,"scale_contact_schedule":schedule,
            "scale_contacts":scale_contacts,"scale_cleared_units":cleared,"cleared_units":k+cleared,
            "cleared_receipts":str(received),"committed_expense":str(committed),"net_cash":str(received+principal_recovered-committed),
            "target_metric":str(metric(received,committed,principal_recovered)),"peak_full_reservation_exposure":str(peak),
            "owner_time":owner,"all_contact_unit_cost_sensitivity":{"committed_expense":str(all_cost),
                "net_cash":str(received+principal_recovered-all_cost),"fits_cumulative_cap":all_cost<=L["cap"],
                "meets_target":stress_target,"scale_commitment_stress":stress_rows,
                "first_unsafe_commitment_day":first_unsafe,"chronological_commitment_fits":stress_ok,
                "peak_full_reservation_exposure":str(stress_peak),
                "decision":"HOLD_RECONCILE_FAILED_COSTS_OR_REVISE" if not stress_ok or not stress_target or all_cost>received+principal_recovered else "LIMITED_STRESS_PASSES_UNVERIFIED",
                "authority":"FULL FAILED-UNIT COST STRESS ON SAME CONDITIONAL SCHEDULE; NOT AN EXECUTABLE ALTERNATE. DOES NOT INCLUDE EXTRA FAILED-ORDER OR POST-DELIVERY OBLIGATIONS BEYOND MODELLED UNIT AND ATTEMPT COSTS."},
            "limitations":"No post-review activity before a completed review; at every actual step re-reconcile unique buyers, incurred failed-order costs, available cash, supply, commitments, owner time and observed conversion/transferability. This is one conditional schedule at the declared floor, not a guaranteed count or proof no other policy fits. All order slots are reserved until adverse reconciliation; no assumed release of real authority.",
            "proof_released":False,"execution_authorized":False,"observations_verified":False}
    if peak_contract:
        out["peak_funding_check"]=full_peak_check
        out["peak_funding_limited_days"]=peak_limited_days
        out["all_contact_unit_cost_sensitivity"]["peak_funding_check"]=peak_funding_path_check(peak_contract,stress_peak)
    if owner_reservation is not None:
        out["owner_capacity_allocation"]={
            "limited_days":owner_reservation.limited_days,"final_envelope_matches_incremental_reservation":owner_reservation.matches(owner),
            "authority":"CONDITIONAL EARLIEST-FEASIBLE GREEDY SCALE WITH FULL ALL-OUTCOME OWNER RESERVE BEFORE EACH CONTACT; NOT A GLOBAL OPTIMALITY OR INFEASIBILITY PROOF"}
    if route:
        out.update(cleared_vendor_principal=str(principal_recovered),
                   reconciliation_policy="CASH_AND_CAP_BACKED_FULL_ENVELOPE_UNTIL_BOTH_MODELED_CLEARANCES; PRINCIPAL_EXCLUDED_FROM_EARNED_RECEIPTS",
                   target_collection_basis="OWN_EARNED_FEE_ONLY")
        if advance:
            # No principal recovery is NOT permission to scale the same
            # hypothetical schedule with less cash. Stop before review/scale;
            # show the threshold cohort's incurred expenses and loss, plus
            # conservative all-order exposure. No substitution of a paid count
            # for matched fee, vendor, acceptance and recovery receipts.
            out["reimbursement_failure_at_pilot_review"]={
                "decision":"STOP_NEW_COMMITMENTS_NO_REIMBURSEMENT_PROOF",
                "conditional_earned_fee_receipts":pilot["cleared_receipts"],
                "conditional_vendor_principal_received":"0",
                "outstanding_vendor_principal":str(k*advance),
                "committed_expense":pilot["committed_expense"],
                "net_cash":str(k*p["price"]-D(pilot["committed_expense"])),
                "all_contact_cost_exposure_net_cash":str(k*p["price"]-gross),
                "scale_authorized":False,"execution_authorized":False,
                "authority":"FIXED_THRESHOLD_COHORT_EXPOSURE_ONLY_NOT_A_NEW_REACHABLE_SCHEDULE"}
    if liability:
        out["all_contact_unit_cost_sensitivity"]["authority"]+=" Ordinary unit-cost diagnostic only; explicit adverse liability uses the distinct stop-and-reserve policy, never continuation after rejection/refund."
        out["reconciliation_policy"]="CASH_AND_CAP_BACKED_MAXIMUM_MUTUALLY_EXCLUSIVE_OUTFLOWS_UNTIL_FEE_PRINCIPAL_REJECTION_AND_REFUND_TAILS_CLOSED; NO PRINCIPAL_IN_EARNED_COLLECTIONS"
        out["adverse_stop_policy"]={
            "decision":"STOP_NEW_COMMITMENTS_AND_RECONCILE_ALL_OUTSTANDING_LIABILITIES",
            "conditional_threshold_requires":"No rejected service or fee refunded; all modeled obligations and principal cleared through the declared tail, fixed cohort reconciled and independently reviewed before any scale.",
            "maximum_outflow_reserved_per_contact":str(reserve_direct),
            "bound_recovery_policy":"No new fee or principal credit on adverse stop; existing reconciled fee/principal considered only after declared tail. If unresolved at due, retain reserves, stop and reconstruct; no automatic scale.",
            "scale_authorized":False,"proof_released":False,"execution_authorized":False,
            "limitations":"Conditional no-adverse path at exact threshold only. STOP snapshots are conservative reserved-cash floors, not observed outcomes or alternate target-reaching schedules. Additional later debts, actual terms and owner labor capacity remain unverified. Where supplied, the joined dated adverse owner-work envelope is conditional and no authorization."}
    return out


def payer_adverse_unit_terms(p):
    """Same shared maximum per-unit exposure and relative tails at pilot and scale."""
    r=p["payer_adverse_contract"];d=p["delivery_contract"];borne,advance=payer_route_cash_terms(p)
    booking=p["cost_per_sale"]+borne+advance;fee=p["price"]*p["fee_rate"]
    reject_extra=D(r["max_additional_rejection_cost_per_booked_unit"])
    refund_extra=D(r["max_additional_refund_cost_per_refunded_unit"])
    ordinary=booking+fee;rejected=booking+reject_extra;refunded=ordinary+p["price"]+refund_extra
    return {"booking":booking,"fee":fee,"reject_extra":reject_extra,"refund_extra":refund_extra,
            "ordinary":ordinary,"rejected":rejected,"refunded":refunded,
            "maximum":max(ordinary,rejected,refunded),
            "rejection_lag":d["acceptance_lag_days"]+r["rejection_resolution_days_after_acceptance_due"],
            "refund_lag":p["collection_days"]+d["late_clearance_sensitivity_days"]+r["refund_due_days_after_late_fee_clearance"]}


def fixed_payer_adverse_exposure(p,rows,zero):
    """Both mutually exclusive full-cohort endpoints. No accepted own fee
    on rejected service; refund gross fee on post-clearance reversal.
    Conservatively assume no vendor recovery in either adverse endpoint.
    Reserve the maximum gross outbound commitments with no receipt reuse.
    """
    r=p["payer_adverse_contract"];delivery=p["delivery_contract"]
    risk=payer_adverse_unit_terms(p);_,advance=payer_route_cash_terms(p)
    booking=risk["booking"];fee=risk["fee"];reject_extra=risk["reject_extra"];refund_extra=risk["refund_extra"]
    n=sum(row["contacts"] for row in rows)
    reject_gross=zero+n*risk["rejected"]
    refund_gross=zero+n*risk["refunded"]
    ordinary_gross=zero+n*risk["ordinary"]
    cohorts=[]
    for row in rows:
        c=row["contacts"];book=row["day"]+p["sales_days"];accept=book+delivery["acceptance_lag_days"]
        clear=book+p["collection_days"]+delivery["late_clearance_sensitivity_days"]
        cohorts.append({"contact_day":row["day"],"contacts":c,"booking_day":book,
            "gross_booking_cost":str(c*booking),"acceptance_due_day":accept,
            "rejection_resolution_day":accept+r["rejection_resolution_days_after_acceptance_due"],
            "additional_rejection_outflow":str(c*reject_extra),
            "adverse_fee_clearance_day":clear,"conditional_gross_fee_collected":str(c*p["price"]),
            "fee_processing_cost":str(c*fee),
            "refund_due_day":clear+r["refund_due_days_after_late_fee_clearance"],
            "gross_fee_refund":str(c*p["price"]),"additional_refund_outflow":str(c*refund_extra)})
    principal=str(n*advance)
    def endpoint(gross,receipts,refunded):
        return {"gross_outflow":str(gross),"gross_own_fee_collected":str(receipts),
                "own_fee_refunded":str(refunded),"retained_own_fee":str(receipts-refunded),
                "principal_recovered":"0","principal_outstanding":principal,"net_cash":str(receipts-gross),
                "decision":"STOP_NO_SCALE_RECONCILE_ALL_OBLIGATIONS","meets_accepted_retained_fee_proof":False}
    return {"contract":r,"full_cohort_size":n,
            "maximum_gross_outflow_across_mutually_exclusive_endpoints":str(max(ordinary_gross,reject_gross,refund_gross)),
            "fixed_setup_standing_and_contact_outflow":str(zero),
            "cohort_rows":cohorts,"all_rejected":endpoint(reject_gross,ZERO,ZERO),
            "all_fee_refunded":endpoint(refund_gross,n*p["price"],n*p["price"]),
            "last_rejection_or_refund_due_day":max(max(x["rejection_resolution_day"],x["refund_due_day"]) for x in cohorts),
            "authority":"CONTROLLED FINITE LIABILITY EXPOSURE; conservative gross backing without receipt reuse, no principal recovery. Mutually exclusive per-engagement adverse endpoints, maximum per-unit exposure also bounds mixtures; other remedies, disputes, legal rights, longer tails and owner work are unverified.",
            "execution_authorized":False,"scale_authorized":False,"observations_verified":False}


def pilot_design_audit(p,L,raw,*,budget=None,labor=None):
    if not isinstance(raw,dict) or set(raw)!={"scope","sample_size","contact_schedule","observation_cutoff_day","review_day",
            "max_committed_expense","minimum_paid_delivered_cleared","conversion_floor","one_sided_alpha",
            "design_alternative_rate","minimum_power"} or raw["scope"]!=PILOT_SCOPE:
        raise ValueError("exact fixed-cohort pilot design contract required")
    if "delivery_contract" not in p or "acquisition_cost_per_contact" not in p or p["customer_prepay"]:
        raise ValueError("fixed pilot requires explicit independent-unit delivery and all attempted-contact costs")
    n=integer(raw["sample_size"],"pilot sample size");k=integer(raw["minimum_paid_delivered_cleared"],"minimum paid delivered cleared")
    if not 1<=k<=n<=512:raise ValueError("fixed pilot requires 1 <= success count <= sample size <= 512")
    schedule=raw["contact_schedule"]
    if not isinstance(schedule,list) or not 1<=len(schedule)<=n:
        raise ValueError("explicit finite fixed contact schedule required")
    rows=[];last=-1
    for row in schedule:
        if not isinstance(row,dict) or set(row)!={"day","contacts"}:raise ValueError("exact contact day and count required")
        day=integer(row["day"],"contact day");count=integer(row["contacts"],"eligible contact count")
        if not last<day<=L["deadline"] or not 1<=count<=n:
            raise ValueError("contact days must be unique, ordered and within objective; positive count required")
        rows.append({"day":day,"contacts":count});last=day
    if sum(r["contacts"] for r in rows)!=n:raise ValueError("fixed contact schedule must sum to the entire declared eligible cohort")
    cutoff=integer(raw["observation_cutoff_day"],"observation cutoff day")
    review=integer(raw["review_day"],"pilot review day")
    if not last<=cutoff<=review<=L["deadline"]:raise ValueError("contact, observation and review dates must be chronological within deadline")
    cap=num(raw["max_committed_expense"],"pilot committed expense cap")
    floor_rate=pilot_rate(raw["conversion_floor"],"conversion floor")
    alpha=pilot_rate(raw["one_sided_alpha"],"one-sided alpha")
    alt=pilot_rate(raw["design_alternative_rate"],"design alternative rate")
    power=pilot_rate(raw["minimum_power"],"minimum power")
    if alt<=floor_rate:raise ValueError("design alternative must exceed the tested conversion floor")
    canonical={"scope":PILOT_SCOPE,"sample_size":n,"contact_schedule":rows,"observation_cutoff_day":cutoff,
        "review_day":review,"max_committed_expense":str(cap),"minimum_paid_delivered_cleared":k,
        "conversion_floor":str(floor_rate),"one_sided_alpha":str(alpha),"design_alternative_rate":str(alt),"minimum_power":str(power)}
    delivery=p["delivery_contract"];lag=p["sales_days"];clear=p["collection_days"]
    adverse=delivery["late_clearance_sensitivity_days"]
    borne,advance=payer_route_cash_terms(p)
    joint_delay=max(clear+adverse,p["payer_route_contract"]["reimbursement_lag_days"] if advance else 0)
    failures=[]
    if rows[0]["day"]<p["setup_days"]:failures.append("CONTACT_BEFORE_SETUP")
    if any(r["contacts"]>p["contacts_per_day"] for r in rows):failures.append("DAILY_CONTACT_CAPACITY")
    # A fixed complete cohort must be safe even if every eligible buyer orders.
    # Never truncate that denominator or discard a paid order to make it fit.
    if any(r["contacts"]>p["capacity_per_day"] for r in rows) or n>p["market_sales"]:
        failures.append("ALL_CONVERSION_FULFILLMENT_OR_MARKET_BOUND")
    if last+lag+joint_delay>cutoff:failures.append("CUTOFF_CENSORS_ADVERSE_CLEARANCE")
    first_new_clear=review+1+lag+max(clear,p["payer_route_contract"]["reimbursement_lag_days"] if advance else 0)
    standing=StandingFlow(p,L).total
    zero=p["setup_cost"]+standing+n*p["acquisition_cost_per_contact"]
    gross=zero+n*(p["cost_per_sale"]+p["price"]*p["fee_rate"]+borne+advance)
    liability=None
    if "payer_adverse_contract" in p:
        if (budget is None)!=(labor is None) or labor is not None and labor["scope"]!=PAYER_ADVERSE_OWNER_LABOR_SCOPE:
            raise ValueError("joined payer adverse owner work requires matched explicit rejection/refund labor")
        liability=fixed_payer_adverse_exposure(p,rows,zero)
        gross=D(liability["maximum_gross_outflow_across_mutually_exclusive_endpoints"])
        if liability["last_rejection_or_refund_due_day"]>cutoff:
            failures.append("CUTOFF_CENSORS_ADVERSE_REMEDY_OR_REFUND")
    if gross>min(cap,L["preproof"],L["cap"]):failures.append("ALL_CONVERSION_COMMITMENT_CAP")
    if gross>L["cash"]:failures.append("ALL_CONVERSION_CASH_BACKING_WITHOUT_RECEIPTS")
    # Reserve the full envelope once, even if there are zero or delayed
    # receipts. This is a sufficient conservative screen, not exact net peak.
    peak=L.get("peak_funding");peak_checks={}
    if peak:
        existing=D(peak["existing_inflight_peak_funding"])
        for key,prior in (("total_peak_funding_ceiling",existing),("before_proof_peak_funding_ceiling",existing),
                          ("rolling_seven_day_new_peak_ceiling",peak.get("existing_recent_inflight_peak_funding"))):
            ceiling=peak.get(key)
            if ceiling is not None:
                required=D(prior)+gross;fits=required<=D(ceiling)
                peak_checks[key]={"ceiling":ceiling,"required":str(required),"fits":fits}
                if not fits:failures.append("PILOT_"+key.upper())
    owner=fixed_cohort_owner_envelope(L,p,rows,budget,labor)
    if owner is not None and not owner["fits"]:failures.append("PILOT_OWNER_TIME_ENVELOPE")
    # The minimum rate must at least address the original objective's actual
    # arithmetic lower bound. It is necessary, never sufficient after pilot.
    available=max(0,L["deadline"]-p["setup_days"]-lag-max(clear,p["payer_route_contract"]["reimbursement_lag_days"] if advance else 0)+1)*p["contacts_per_day"]
    required=ceil(L["target"]/p["price"])
    # For net-cash objectives, the necessary bound uses earned fee less
    # actual borne vendor expense; recovered principal is never revenue.
    lower=conversion_threshold(dict(p,cost_per_sale=p["cost_per_sale"]+borne),L,{"required_settled_sales":required},available)
    if lower is None or Fraction(floor_rate)<lower:failures.append("CONVERSION_FLOOR_BELOW_OBJECTIVE_NECESSITY")
    null=binomial_upper_tail(n,k,floor_rate);alternative=binomial_upper_tail(n,k,alt)
    alpha_fits=null<=Fraction(alpha);power_fits=alternative>=Fraction(power)
    if not alpha_fits:failures.append("FALSE_POSITIVE_RULE_EXCEEDS_DECLARED_ALPHA")
    if not power_fits:failures.append("SAMPLE_UNDERPOWERED_AT_DECLARED_ALTERNATIVE")
    joined=None
    if liability is not None:
        liability["pilot_exposure_fits"]=not failures
    if not failures:
        joined=joined_pilot_threshold_path(p,L,canonical,zero,gross,budget=budget,labor=labor)
        if not joined["fits"]:
            failures.extend(joined["failures"])
            # A complete fixed pilot can itself meet the objective. A scale
            # window is necessary only if additional cleared units are needed.
            if first_new_clear>L["deadline"] and "TARGET_UNREACHED_AT_DECLARED_FLOOR_IN_JOINED_POLICY" in joined["failures"]:
                failures.append("NO_POST_REVIEW_SCALE_WINDOW")
    def displayed(x):return str(D(x.numerator)/D(x.denominator))
    out={"contract":canonical,"status":"CONDITIONAL_ONLY_NOT_AUTHORIZED","fits":not failures,"failures":failures,
        "sample_size":n,"maximum_all_outcome_commitment":str(gross),"zero_conversion_commitment":str(zero),
        "funding_basis":"FULL_COMMITTED_COST_CASH_BACKED_WITHOUT_ANY_RECEIPT_REUSE; sufficient conservative envelope, not exact net peak",
        "peak_funding_checks":peak_checks,"owner_time":owner,"joined_threshold_path":joined,"last_adverse_clearance_day":last+lag+joint_delay,
        "first_possible_post_review_clearance_day":first_new_clear,
        "objective_conversion_necessary_fraction":None if lower is None else {"numerator":lower.numerator,"denominator":lower.denominator},
        "statistical_rule":{"minimum_completed_paid_units":k,"null_upper_tail_approx":displayed(null),
            "power_at_declared_alternative_approx":displayed(alternative),"alpha_fits":alpha_fits,"power_fits":power_fits,
            "independence_verified":False,"authority":"Exact rational comparisons under a proposed fixed IID Bernoulli design; no observed probability, representative sample or transferability established."},
        "stop_go":{"stop":"Stop new commitments on scope/permission/cost/capacity/cash/deadline breach or safety stop. Keep all assigned eligible units including nondelivery and zero outcome. No replacement or early success; incomplete/censored cohort cannot pass. No funding expansion.",
            "review":"After fixed cutoff reconcile unique eligible assigned buyers, accepted delivery, cleared cash, refunds/liabilities and all costs; count at most one completed paid delivered unit per buyer. Require the declared threshold, validated sample assumptions, actual net economics, fresh remaining objective schedule and funding, independent review and explicit owner authorization; no automatic go.",
            "observations_verified":False,"proof_released":False,"execution_authorized":False},
        "verified":False}
    if liability is not None:
        out["adverse_liability_audit"]=liability
        out["last_adverse_clearance_day"]=max(out["last_adverse_clearance_day"],liability["last_rejection_or_refund_due_day"])
        risk=payer_adverse_unit_terms(p)
        out["first_post_review_full_liability_reconciliation_day"]=review+1+lag+max(joint_delay,risk["rejection_lag"],risk["refund_lag"])
        out["stop_go"]["stop"]+=" Any rejected or refunded accepted fee: stop new commitments, reconcile gross additional remedy/refund and outstanding principal, no proof or scale."
    return out


def attach_pilot_design(p,L,raw,audited,*,budget=None,labor=None):
    design=pilot_design_audit(p,L,raw,budget=budget,labor=labor)
    experiment=audited["conditional_execution_sequence"]["proof_gate"]["validation_experiment"]
    experiment["fixed_design_audit"]=design
    experiment["predeclared_design"]={"sample_size":design["sample_size"],"statistical_acceptance_rule":design["statistical_rule"],
        "requirement":"Declared conditional design only; verify original fixed assignment, exact observations, IID/transfer assumptions, adverse economics and separate authorization."}
    experiment["status"]="BOUNDED_DESIGN_CONDITIONAL_NOT_AUTHORIZED" if design["fits"] else "REVISE_FIXED_COHORT_PILOT"
    audited["supplied_terms"]["pilot_design_contract"]=design["contract"]
    audited["evidence_required"].update(PILOT_FIELDS)
    audited["plan_defensibility"]["required_receipts"]["failed_order_costs_and_obligations"]={
        "requirement":"Independently establish actual expenses and refundable or continuing obligations for failed contacts, bookings, delivery rejection, delayed settlement and post-delivery claims. Reconcile every incurred cost and outstanding liability before freeing its reserve. Compare the exact dated full failed-unit cost stress against cumulative commitment, available cash, peak funding and target; if the stress fails, substantiate a lower complete cost bound or revise/stop and recompute. Extra or unbounded obligations outside the limited delivery contract require an appropriate dated work/liability model; never assume zero cost or release based on a paid threshold alone.",
        "verified":False}
    if not design["fits"]:
        audited["verdict"]="STRUCTURAL_CORRECTION_REQUIRED"
        audited["flags"].append({"code":"FIXED_PILOT_DESIGN_REQUIRES_REVISION","reason":"Exact declared fixed cohort does not pass the conservative design screen; revise without changing owner constraints or count definitions."})
    else:
        # The declared bounded schedule has its own full-outcome funding
        # and owner-time reservation. A different generic daily-contact
        # policy may exceed those limits even when the fixed path fits.
        # Preserve the failed comparator and every substantive commercial
        # flag; transfer ONLY the two exact schedule-specific flags when
        # the corresponding fixed constraint is independently recomputed.
        joined=design["joined_threshold_path"]
        comparator_only=set()
        if L.get("peak_funding") and joined.get("peak_funding_check",{}).get("fits") is True:
            comparator_only.add("PEAK_FUNDING_EXCEEDS_CEILING")
        if budget is not None and joined.get("owner_time",{}).get("fits") is True:
            comparator_only.add("OWNER_TIME_SCHEDULE_EXCEEDS_BUDGET_OR_LEAVES_WORK")
        comparator_flags=[flag for flag in audited["flags"] if flag["code"] in comparator_only]
        if comparator_flags:
            audited["generic_comparator_flags"]=comparator_flags
            audited["flags"]=[flag for flag in audited["flags"] if flag["code"] not in comparator_only]
        if not audited["flags"]:
            audited["verdict"]="CONDITIONAL_ARITHMETIC_PASS"
    audited["conditional_cash_path_authority"]="GENERIC_COMPARATOR_ONLY; FIXED_THRESHOLD_NOT_OBSERVED"

def validation_experiment_contract(p,L,traced_cash,no_release):
    """Bound a *proposed* pilot under the same no-release cash model.

    No simulated settlement establishes real paid demand, delivery, or an
    adequate sample. Even the full-conversion scenario stops at the objective
    under supplied terms; it is not a maximum real cohort or capacity claim.
    """
    full=read(dict(p,reply_rate=ONE,close_rate=ONE),L,allow_assumed_proof_release=False)
    required=traced_cash['required_settled_sales']
    contacts=traced_cash['available_selling_days']*p['contacts_per_day']
    latest=L['deadline']-p['collection_days']
    lower=conversion_threshold(p,L,traced_cash,contacts)
    fraction=({"numerator":lower.numerator,"denominator":lower.denominator} if "acquisition_cost_per_contact" in p else {"numerator":required,"denominator":contacts}) if lower is not None else None
    def scenario(r):
        fields=('settled_sales','booked_sales','committed_spend','total_spend',
                                  'meets_target','first_target_day','binding','contacts_modelled','acquisition_spend','standing_cost_spend','standing_cost_committed','accepted_service_units','earned_but_unpaid_cash','unpaid_committed_expense','net_cash_after_pending_expense','target_metric_basis')
        if L.get("peak_funding"):fields+=("peak_working_cash",)
        return {k:r[k] for k in fields}
    out={'protocol':'gb1_preproof_validation_contract_v1',
            'status':'DESIGN_REQUIRED_NOT_AUTHORIZED' if full['settled_sales'] else 'NO_SETTLEMENT_IN_CONDITIONAL_FULL_CONVERSION_PATH',
            'authority':'CONDITIONAL_ARITHMETIC_ONLY_NOT_A_PILOT_RESULT_OR_APPROVAL',
            'offer':{k:p[k] for k in FIELDS},'price':str(p['price']),
            'conditional_bounds':{
                'preproof_commitment_cap':str(min(L['preproof'],L['cap'])),
                'starting_cash':str(L['cash']),'deadline_day':L['deadline'],
                'latest_booking_day':latest if latest>=0 else None,
                'required_settled_units_for_objective':required,
                'maximum_modelled_eligible_contacts':contacts,
                'required_conversion_fraction':fraction,
                'no_release_at_assumed_conversion':scenario(no_release),
                'no_release_at_full_conversion':scenario(full),
                'limitation':'Both paths hold supplied prices, scope, setup, timing, capacity and costs fixed; the paid-contact schedule is a daily capped policy, not an optimization or a proof of attainable maximum; all sales are hypothetical. Full conversion is only a mathematical comparison under the same model and stops once its objective is reached. Settled cash is not proved delivery.'},
            'predeclared_design':{'sample_size':None,'statistical_acceptance_rule':None,
                'requirement':'Before authorizing any test, specify a justified sample size, offer and channel, comparable cohort, test horizon, preproof budget, independent review rule and measurable adverse/failure thresholds. Do not infer sample size or confidence from the mathematical conversion requirement.'},
            'required_observations':{
                'eligible_contacts':'Deduplicated unique eligible buyer identities, contact date, scope, exact offer/price/currency and acquisition channel; keep delivery and reply counts separate from the eligible denominator.',
                'paid_orders':'Link unique paid buyers and transactions to those contacts and exact offer. Count at most one completed cleared unit per contacted buyer for the current one-sale-per-contact conversion model; record repeat orders separately and require a different explicit model to include them.',
                'delivery':'Verify supplier/owner acceptance, actual fulfillment, customer acceptance, and elapsed time; no booked or unpaid order is a delivered paid outcome.',
                'clearance':'Record cleared cash dates, amounts, processing fees and any holds; cash arrival alone is not commercial proof.',
                'obligations':'Itemize setup, acquisition and direct costs exactly once, actual supplier commitments, taxes, refund and chargeback exposure, remediation and liabilities; retain both spend and outstanding commitments.',
                'review':'Authenticate independent review of the exact objective/current evidence packet, actual denominator, adverse observations, economic arithmetic and transfer to the remaining reachable buyer cohort and capacity.'},
            'stop':'Do not exceed preproof or available cash, or book a unit that cannot meet evidence, supplier/payment, delivery and deadline constraints. Revise or stop when the predeclared test fails; no release on first payment.',
            'go':'Review the predeclared matched cohort and actual economics, fulfillment, net cash, downside and remaining objective feasibility. Only verified independent review plus explicit owner authorization may change the proof gate.',
            'proof_released':False,'execution_authorized':False}
    if L.get("peak_funding"):
        zero=read(dict(p,reply_rate=ZERO,close_rate=ZERO),L,allow_assumed_proof_release=False)
        out["conditional_bounds"]["no_release_at_zero_conversion"]=scenario(zero)
    return out


def conditional_execution_sequence(p,L,traced_cash):
    """Expose the actual modelled event sequence without a second cash model.

    A first payment is never an independently proven acquisition cohort,
    fulfilled order, or owner approval to release the spending gate.
    """
    events=traced_cash["cash_events"]
    no_release=read(p,L,trace=True,allow_assumed_proof_release=False)
    strict_events=no_release.pop("cash_events")
    first_clear=next((e["day"] for e in events if e["action"]=="CLEAR"),None)
    exceeds=next((e["day"] for e in events if D(e["committed_spend"])>L["preproof"]),None)
    limit=min(L["preproof"],L["cap"])
    setup=p["setup_cost"]+StandingFlow(p,L).total
    return {
        "status":"CONDITIONAL_ONLY","execution_authorized":False,
        "cash_events":events,"first_modelled_clearance_day":first_clear,
        "first_modelled_reservation_above_preproof_day":exceeds,
        "requires_proof_release":exceeds is not None,
        "target_reachable_under_assumed_terms_without_release":no_release["meets_target"],
        "authority":"ASSUMED TERMS AND COHORT; NO EXECUTION OR PROOF RELEASE",
        "event_meaning":{"SETUP_SPEND":"Assumed setup paid and reserved.",
            "RESERVE_STANDING_COST":"At day zero reserve all supplied noncancellable obligations against proof cap and ring-fenced own cash.",
            "PAY_STANDING_COST":"Pay exact dated fixed liability from its previously reserved cash; do not reserve twice.",
            "ACQUIRE_CONTACTS":"Cash paid for each modeled distinct eligible contact at acquisition, including failed conversion. Separate from unit or setup costs under the supplied disjoint-scope assumption.",
            "BOOK":"Assumed sale booked; all unit expense reserved against cap; non-prepaid supplier costs paid now.",
            "ACCEPT_SERVICE":"Explicit modelled service acceptance after supplier commitment, before clearance; not actual delivery proof.",
            "CLEAR":"Assumed cleared receipt, with associated costs paid in the model. A prepaid order still requires verified actual fulfillment."},
        "no_proof_release":{"cash":no_release,"cash_events":strict_events,
            "rule":"Reserve total modelled expense against the preproof cap for the entire scenario, regardless of receipts. This is conditional arithmetic at assumed conversion, not a proof experiment or permission."},
        "proof_gate":{"released":False,"first_clearance_is_proof":False,
            "current_max_committed_expense":str(limit),
            "max_incremental_commitment_over_setup":str(limit-setup if setup<=min(limit,L["cash"]) else ZERO),
            "initial_fixed_commitment_includes_standing":str(setup),
            "validation_experiment":validation_experiment_contract(p,L,traced_cash,no_release),
            "thresholds_for_full_objective":{
                "required_settled_sales":traced_cash["required_settled_sales"],
                "required_eligible_contacts_at_assumed_conversion":traced_cash["required_contacts_at_assumed_conversion"],
                "latest_sale_booking_day":L["deadline"]-p["collection_days"] if p["collection_days"]<=L["deadline"] else None,
                "latest_clearance_day":L["deadline"],
                "authority":"Objective-dependent thresholds, not experiment sample size or verified success probability."},
            "stop":"No commitments above preproof cap; stop earlier for unavailable cash, permissions, supplier or delivery, adverse economics, failed demand, or late clearance. No external action without owner authorization.",
            "go_requires":["Verified exact local payer, collecting entity, supplier, currency, offer and terms",
                "Independent paid-order and eligible-contact cohort evidence at the proposed offer, price and channel",
                "Cleared cash, delivery capacity and complete cost/refund/tax/obligation reconciliation",
                "Independent review of an objective-specific feasible plan and explicit owner authorization"]},
        "unmodelled_sequence":["Actual prospect contact and conversion stages (booked volume is conditional)",
            "Actual supplier delivery/acceptance and refund exposure/tax dates require verification; modeled acceptance dates are conditional" if "delivery_contract" in p else "Separate supplier delivery, customer acceptance, refund exposure and tax/payment dates",
            "Proof experiment design and independent validation; no automated transition or owner spending consent"]}


def actions(p, L, b):
    n = b["required_settled_sales"]
    last = max(0, L["deadline"] - p["collection_days"])
    return [
        {"day": 0, "action": f"Validate demand from {p['buyer']} for {p['offer']}; agree direct customer price, supplier/capacity, costs, settlement and permissions. Spend nothing above pre-proof cap."},
        {"day": 0, "action": f"Test acquisition: {p['acquisition']}. Verify reachable prospects, replies and closes against the backward requirement of {n if n is not None else 'an unknown number of'} settled sales."},
        {"day": min(last, max(1, p["setup_days"])), "action": f"Secure delivery route: {p['fulfillment']}; proceed only if customer orders, available capacity and real payment timing satisfy the cap and deadline. Otherwise revise or stop."},
        {"day": last, "action": "Stop commitments that cannot settle within the objective window; reconcile actual spend, outstanding invoices and cleared cash."},
        {"day": L["deadline"], "action": "Measure cleared customer cash and incurred costs; unpaid bookings never count as cash."},
    ]


# The model's proposal is a starting point, not the whole decision space.
# Keep external conditions fixed: a change in a quote, price or collection term
# is not evidence that the world will support it.
DECISION_KEYS = ("setup_cost", "contacts_per_day", "collection_days", "customer_prepay", "price")
DECISION_GATES = {
    "setup_cost": "Obtain a revised scope and actual operating cost before assuming reduced setup expense.",
    "contacts_per_day": "Demonstrate prospect availability, throughput and acquisition expense at the revised effort.",
    "collection_days": "Negotiate the specified terms and verify actual processor/bank clearance within that time.",
    "customer_prepay": "Verify full customer payment clears before any supplier commitment; otherwise retain original payment ordering.",
    "price": "Validate actual buyer willingness to pay at this price and re-estimate conversion and acquisition cost.",
}
CONDITION_KEYS = ("cost_per_sale", "fee_rate", "reply_rate", "close_rate", "setup_days", "sales_days", "market_sales", "capacity_per_day", *ACQUISITION_FIELDS, *STANDING_FIELDS)


def _serialize(value):
    return str(value) if isinstance(value, D) else value


def _metric(reading, L):
    return D(reading["collected_cash"] if L["mode"] == "collected_cash" else reading["net_cash_after_pending_expense"])


def backward_requirements(p, L, reading):
    """Exact arithmetic of what the original proposal would need, not a market forecast."""
    n = reading["required_settled_sales"]
    standing=StandingFlow(p,L).total
    fixed=p["setup_cost"]+standing
    budget = min(L["preproof"], L["cap"], L["cash"])
    direct = p["cost_per_sale"] + p["price"] * p["fee_rate"]
    selling_days = reading["available_selling_days"]
    contact_cost=p.get("acquisition_cost_per_contact",ZERO)
    rate=p["reply_rate"]*p["close_rate"]
    per_unit_bound=Fraction(direct)+Fraction(contact_cost)/Fraction(rate) if rate else None
    cap_sales=(0 if not rate else max(0,rational_floor(Fraction(L["cap"]-fixed)/per_unit_bound)) if per_unit_bound else None) if "acquisition_cost_per_contact" in p else (None if not direct else max(0, floor((L["cap"] - fixed) / direct)))
    latest_collection_any = L["deadline"] - p["setup_days"] - p["sales_days"]
    contacts = reading["required_contacts_at_assumed_conversion"]
    days_needed = (ceil(D(contacts) / p["contacts_per_day"]) if contacts is not None and p["contacts_per_day"] else None)
    if n is not None and days_needed is not None and p["capacity_per_day"]:
        days_needed = max(days_needed, ceil(D(n) / p["capacity_per_day"]))
    elif not p["capacity_per_day"]:
        days_needed = None
    total_expense_for_n = fixed + direct*n if n is not None else None
    if contact_cost:
        total_expense_for_n = total_expense_for_n+contact_cost*contacts if total_expense_for_n is not None and contacts is not None else None
    return {
        "setup_budget_max": str(max(ZERO,budget-standing)),
        "minimum_setup_budget_reduction": str(max(ZERO, fixed - budget)) if standing<=budget else None,
        "minimum_total_initial_commitment_reduction":str(max(ZERO,fixed-budget)),
        "standing_cost_schedule_amount":str(standing),
        "standing_cost_deficit_even_with_zero_setup":str(max(ZERO,standing-budget)),
        "minimum_settled_sales_at_original_price": n,
        "count_and_cost_authority":reading["required_settled_sales_authority"],
        "max_sales_under_total_cap_at_original_terms": cap_sales,
        "market_sale_shortfall_at_original_price": None if n is None else max(0, n - p["market_sales"]),
        "total_expense_for_required_sales_at_original_terms": None if total_expense_for_n is None else str(total_expense_for_n),
        "total_expense_excess_at_original_terms": None if total_expense_for_n is None else str(max(ZERO, total_expense_for_n - L["cap"])),
        "latest_collection_days_for_any_sale": latest_collection_any if latest_collection_any >= 0 else None,
        "minimum_collection_days_reduction_for_any_sale": None if latest_collection_any < 0 else max(0, p["collection_days"] - latest_collection_any),
        "available_selling_days_at_original_terms": selling_days,
        "required_contacts_at_original_conversion": contacts,
        "required_contacts_per_selling_day_at_original_timing": reading["required_contacts_per_selling_day"],
        "minimum_selling_days_at_original_effort_and_capacity": days_needed,
        "latest_collection_days_for_required_sales_at_original_effort": None if days_needed is None or days_needed > latest_collection_any + 1 else latest_collection_any + 1 - days_needed,
        "binding": list(reading["binding"]),
        "conditions_unverified": ["actual paid conversion", "reachable buyers", "contact cost and nonduplicated cost scope", "supplier capacity and cost", "fees", "time to close and fulfill"],
    }


def _price_choices(q, L):
    """Reverse-solve threshold prices for bounded sale counts under frozen conditions."""
    rate = q["reply_rate"] * q["close_rate"]
    fixed=q["setup_cost"]+StandingFlow(q,L).total
    days = max(0, L["deadline"] - q["setup_days"] - q["sales_days"] - q["collection_days"] + 1)
    potential = min(floor(D(days) * q["contacts_per_day"] * rate), q["market_sales"], days * q["capacity_per_day"])
    if q["cost_per_sale"]:
        potential = min(potential, max(0, floor((L["cap"] - fixed) / q["cost_per_sale"])))
    if not potential:
        return [q["price"]]
    # Largest mechanically reachable volume plus several smaller routes.  No
    # extra volume, response rate or margin is invented to make the target fit.
    counts = sorted({n for n in (1, 2, 3, 4, potential//2, potential) if 1 <= n <= potential})
    out = {q["price"]}
    for n in counts:
        acquired_cost=q.get("acquisition_cost_per_contact",ZERO)*rational_ceil(Fraction(n)/Fraction(rate)) if rate else ZERO
        minimum = (L["target"] / n if L["mode"] == "collected_cash" else
                   (L["target"] + fixed + n*q["cost_per_sale"]+acquired_cost) / (n*(ONE-q["fee_rate"])))
        minimum = minimum.quantize(D("0.01"), rounding=ROUND_CEILING)
        # The cap is contractual. Don't relax it or treat collection as authority
        # to commit unlimited expense. Infeasible threshold prices remain visible
        # through backward_requirements rather than being promoted to a route.
        if ZERO < minimum <= D("1000000000000") and fixed + acquired_cost + n*(q["cost_per_sale"] + minimum*q["fee_rate"]) <= L["cap"]:
            out.add(minimum)
    return sorted(out)


def conversion_threshold(p,L,reading,available_contacts):
    required=reading["required_settled_sales"]
    if not available_contacts:return None
    if "acquisition_cost_per_contact" in p and L["mode"]=="net_cash":
        direct=p["price"]-p["cost_per_sale"]-p["price"]*p["fee_rate"]
        if direct<=0:return None
        return (Fraction(L["target"]+p["setup_cost"]+StandingFlow(p,L).total)/available_contacts+Fraction(p["acquisition_cost_per_contact"]))/Fraction(direct)
    return Fraction(required,available_contacts) if required is not None else None


def conversion_requirements(p, L, reading):
    """Required paid conversion at this exact offer, without inventing market rates."""
    required = reading["required_settled_sales"]
    available_contacts = reading["available_selling_days"] * p["contacts_per_day"]
    assumed = p["reply_rate"] * p["close_rate"]
    lower = conversion_threshold(p,L,reading,available_contacts)
    fraction = ({"numerator":lower.numerator,"denominator":lower.denominator} if "acquisition_cost_per_contact" in p else {"numerator":required,"denominator":available_contacts}) if lower is not None else None
    # Even universal conversion cannot fix unavailable capacity, insufficient
    # money or settlement timing. This is an arithmetic ceiling, not a forecast.
    full = read(dict(p,reply_rate=ONE,close_rate=ONE),L)
    zero = read(dict(p,reply_rate=ZERO),L)
    return {
        "rate_provenance":"MODEL_ASSUMPTION_NOT_OBSERVED",
        "assumed_paid_sales_per_contact":str(assumed),
        "minimum_required_settled_sales":required,
        "maximum_modelled_contacts_before_deadline":available_contacts,
        "required_paid_sales_per_contact_lower_bound":None if lower is None else str(D(lower.numerator)/D(lower.denominator)),
        "required_conversion_fraction":fraction,
        "threshold_authority":"NECESSARY_CONTINUOUS_BOUND_NOT_SUFFICIENT_WITH_CAPACITY_LAG_OR_CASH" if "acquisition_cost_per_contact" in p else "CONDITIONAL_EXCLUDES_UNSPECIFIED_PER_CONTACT_COST",
        "possible_even_at_full_conversion":full["meets_target"],
        "zero_conversion_sensitivity":{
            "paid_sales_per_contact":"0", "settled_sales":zero["settled_sales"], "net_cash":zero["net_cash"],
            "collected_cash":zero["collected_cash"],
            "acquisition_spend":zero["acquisition_spend"],"standing_cost_spend":zero["standing_cost_spend"],
            "note":"No customer demand proven; no-sales arithmetic includes modeled setup, standing costs and any explicitly priced failed contacts. Not an expected outcome or observed expenditure."
        },
        "assumption_range_tested":{
            "lower":"0","upper":str(assumed),"upper_is_model_assumption":True,
            "upper_net_cash":reading["net_cash"],"upper_collected_cash":reading["collected_cash"],
            "not_market_range_or_probability":True
        },
        "validation_gate":{
            "offer":p["offer"],"buyer":p["buyer"],"acquisition":p["acquisition"],
            "price":str(p["price"]),"collection_days_max":p["collection_days"],
            "measure":"Track unique eligible contacted buyers, qualified replies, paid orders and actual cleared payments for the same offer, price and acquisition channel; retain denominators and dates.",
            "criterion":("The full-conversion comparator does not meet this contract under the supplied modeled acquisition policy; change the binding financial, timing or capacity terms first."
                         if not full["meets_target"] else
                         "Validate enough reachable eligible contacts, verified supplier capacity and actual price/collection terms for the required settled sales; measure paid conversion against the stated mathematical lower bound. A reply, lead or unsigned interest is not a paid sale."),
        },
    }


def commercial_review(p,L,base):
    """Keep conditional arithmetic but prevent unsupported rates or semantic mismatches
    from being promoted as commercially defensible directions.
    Evidence IDs are source context, never a matched buyer's observed conversion cohort.
    """
    flags=[]
    # Even an explicit gross-collection target is not a commercially
    # attractive direction if achieving it consumes more than it collects.
    if base['meets_target'] and (D(base['unit_cash'])<=ZERO or D(base['net_cash_after_pending_expense'])<ZERO):
        flags.append({'code':'LOSS_MAKING_COLLECTIONS','reason':'Gross receipts meet the objective only with nonpositive unit economics or an operating cash loss. Do not present this as a defensible profit mechanism.'})
    if "acquisition_cost_per_contact" in p:
        adjusted=contact_unit_after_acquisition(p)
        if adjusted is None or adjusted<=0:
            flags.append({"code":"NONPOSITIVE_ACQUISITION_ADJUSTED_CONTRIBUTION","reason":"At the supplied conditional conversion, attempted-contact costs consume the contribution or conversion is zero. No defensible scale assumption."})
    # Majority-of-prospects and majority-of-replies claims are explicit
    # high-dependency flags, not claimed universal market conversion benchmarks.
    if p["reply_rate"] > D("0.5"):
        flags.append({"code":"UNVERIFIED_MAJORITY_REPLY","assumption":str(p["reply_rate"]),
                      "reason":"Assumes a majority of contacted prospects reply; no observed matching cohort provided."})
    if p["close_rate"] > D("0.5"):
        flags.append({"code":"UNVERIFIED_MAJORITY_CLOSE","assumption":str(p["close_rate"]),
                      "reason":"Assumes a majority of qualified replies pay; no observed matching cohort provided."})
    if re.search(r'\b(?:logistics|transport|freight|moving)\b',p["mechanism"],re.I) and re.search(r'\b(?:logo design|graphic design|branding design)\b',p["offer"],re.I):
        flags.append({"code":"MECHANISM_OFFER_MISMATCH","reason":"A logistics/transport label does not establish a logistics transaction when the stated offer is design. Correct the mechanism and specify who pays whom and for what."})
    return {
        "status":"UNSUPPORTED_FLAGGED_HYPOTHESIS" if flags else "UNSUPPORTED_HYPOTHESIS",
        "commercially_supported":False,
        "conditional_rank_eligible":not flags,
        "flags":flags,
        "evidence_status":"No matched acquisition cohort, paid demand, price or settlement evidence supplied; retained source statements are not proof.",
        "conversion_requirements":conversion_requirements(p,L,base),
        "limitation":"Majority dependency flags are screening rules only. Absence of a flag does not establish commercial plausibility; the conditional rank is arithmetic only."
    }


def decision_exploration(p, L, original):
    """Bounded deterministic decision sweep; no model and no invented external conditions.

    We deliberately keep the original scenario/verdict separate. Proposed
    revisions are purely mathematical requirements and cannot make the original
    candidate pass acceptance; every changed decision needs external evidence.
    """
    from itertools import product
    budget = min(L["preproof"], L["cap"], L["cash"])
    budget_choices = sorted({x for x in (p["setup_cost"], min(p["setup_cost"], budget), ZERO) if x <= budget})
    latest = L["deadline"] - p["setup_days"] - p["sales_days"]
    timing = sorted({x for x in (p["collection_days"], min(p["collection_days"], 7), min(p["collection_days"], 3), 0) if x <= latest})
    # A small deterministic effort sweep, not a manipulated reply/close rate.
    contacts = sorted({p["contacts_per_day"], min(1000000000000, p["contacts_per_day"]*2), min(1000000000000, p["contacts_per_day"]*4)})
    prepay = [p["customer_prepay"]] if p["customer_prepay"] else [False, True]
    configs = []
    for setup, effort, lag, advance in product(budget_choices, contacts, timing, prepay):
        q = dict(p, setup_cost=setup, contacts_per_day=effort, collection_days=lag, customer_prepay=advance)
        for price in _price_choices(q,L):
            q2 = dict(q, price=price)
            if any(q2[k] != p[k] for k in DECISION_KEYS):
                configs.append(q2)
    # Bound forward work by deadline as well as candidate count. Evenly select
    # the sorted search grid when a large goal needs a smaller work budget.
    # All values originate from fixed conditions and deterministic choices.
    def closeness(q):
        changes = sum(q[k] != p[k] for k in DECISION_KEYS)
        magnitude = sum(abs(D(q[k]) - D(p[k])) / max(ONE, abs(D(p[k]))) for k in DECISION_KEYS if k != "customer_prepay")
        return changes, magnitude, tuple(str(q[k]) for k in DECISION_KEYS)
    configs.sort(key=closeness)
    budget_reads = min(384, max(12, 24000//(L["deadline"]+1)))
    if len(configs) > budget_reads:
        indexes = [i*(len(configs)-1)//(budget_reads-1) for i in range(budget_reads)]
        tested = [configs[i] for i in indexes]
    else:
        tested = configs
    results = [(p, original)] + [(q, read(q,L)) for q in tested]
    def closest_target(x):
        q,r = x
        return (*closeness(q)[:2], r["first_target_day"], D(r["peak_working_cash"]), closeness(q)[2])
    def best_value(x):
        q,r = x
        return (-_metric(r,L), *closeness(q))
    def descriptor(x):
        q,r = x
        changes = [{"variable":k,"original":_serialize(p[k]),"required":_serialize(q[k]),"status":"UNVERIFIED_DECISION_REQUIREMENT","evidence_gate":DECISION_GATES[k]} for k in DECISION_KEYS if p[k] != q[k]]
        return {"status":"MATHEMATICAL_ONLY_NOT_MARKET_SUPPORTED",
                "reading":r,"changes":changes,
                "decision_values":{k:_serialize(q[k]) for k in DECISION_KEYS},
                "fixed_unverified_conditions":{k:_serialize(p[k]) for k in CONDITION_KEYS if k in p},
                "next_actions":[c["evidence_gate"] for c in changes],
                "conditional_requirements":backward_requirements(q,L,r),
                "conversion_requirements":conversion_requirements(q,L,r),
                "conversion_transfer_status":"INVALIDATED_BY_PRICE_CHANGE_REQUIRES_NEW_MATCHED_COHORT" if q["price"] != p["price"] else "UNVERIFIED_ORIGINAL_ASSUMPTION",
                "price_conversion_note":"A changed selling price does not preserve observed buyer response; the original modeled conversion is reused only to expose a mathematical dependency. Revalidate paid conversion at the changed price." if q["price"] != p["price"] else "Buyer response remains unverified.",
                "actions":actions(q,L,r),
                "evidence_gate":"Verify all changed decision terms and unchanged buyer response, capacity, costs and permissions together; no execution or promotion based on arithmetic alone."}
    reaching = [x for x in results if x[1]["meets_target"]]
    nearest = min(reaching,key=closest_target) if reaching else None
    return {"status":"MATHEMATICAL_ONLY_NOT_MARKET_SUPPORTED",
            "original_reading_preserved":True,"original_backward_requirements":backward_requirements(p,L,original),
            "grid_size":len(configs)+1,"evaluations":len(results),"bounded_partial_grid":len(tested)<len(configs),
            "closest_target_reaching":None if nearest is None else descriptor(nearest),
            "highest_tested_outcome":descriptor(min(results,key=best_value)),
            "limitations":"Not a forecast or supported plan. Controllable offer, terms and effort are proposed only; fulfillment, conversion and market conditions remain fixed unknowns. No cap or timing constraint was relaxed."}


def map_mechanisms(goal, raw, claims, excluded):
    if "peak_funding_contract" in goal:
        return {"verdict":"PEAK_FUNDING_REQUIRES_STRUCTURAL_AUDIT","candidates":[],"rejected":[],"reason":"Legacy search cannot audit explicit peak funding."}
    if "owner_time_budget" in goal:
        return {"verdict":"OWNER_TIME_REQUIRES_STRUCTURAL_AUDIT","candidates":[],"rejected":[],"reason":"Legacy search cannot audit an explicit owner time budget."}
    L = contract(goal)
    if excluded(goal["objective"],goal.get("category")) or FORBIDDEN.search(goal["objective"]+" "+goal.get("category","")):
        return {"verdict":"OUT_OF_SCOPE","candidates":[],"rejected":[],"reason":"Requested mechanism outside owner commercial scope."}
    evidence = {k:v for k,v in claims.items() if not excluded(v.get("url"), v.get("quote"), v.get("statement"))}
    candidates, rejected, seen = [], [], set()
    if not isinstance(raw, list):
        raw = []
    for i, one in enumerate(raw[:5]):
        try:
            if isinstance(one,dict) and "owner_labor_contract" in one:raise ValueError("owner labor requires structured time audit")
            if isinstance(one,dict) and "pilot_design_contract" in one:raise ValueError("fixed cohort pilot requires structured audit")
            p = candidate(one, evidence, excluded)
            if "delivery_contract" in p:raise ValueError("explicit service delivery requires structural audit, not legacy timing/prepay exploration")
            scoped=scope_match(L,p)
            if scoped["status"] not in ("UNSCOPED_CONDITIONAL_ONLY","ASSERTED_SCOPE_MATCH_NOT_VERIFIED"):
                raise ValueError(scoped["status"])
            key = re.sub(r"\W+", " ", p["mechanism"].casefold()).strip()
            if key in seen:
                raise ValueError("duplicate mechanism")
            seen.add(key)
            scenarios = {s:read(variant(p, s), L) for s in ("base", "stress", "upside")}
            base = scenarios["base"]
            unmet = ["actual demand/paid conversions", "direct customer pricing and fees", "supplier costs and capacity", "payment settlement timing", "owner execution permissions and acquisition capacity"]
            if L["default_cash"]:
                unmet.append("starting cash assumed equal to spending ceiling; confirm actual accessible capital")
            if L["default_preproof"]:
                unmet.append("pre-proof expenditure assumed zero; provide authorized cap if appropriate")
            candidates.append({
                "id":"mechanism-"+str(i+1), **{k:p[k] for k in FIELDS},
                "evidence_ids":p["evidence_ids"],
                "evidence_status":"RETAINED_CONTEXT_ONLY" if p["evidence_ids"] else "UNSUPPORTED_HYPOTHESIS",
                "scope_contract":scoped,
                "numeric_assumptions":{k:str(v) if isinstance(v,D) else v for k,v in p.items() if k not in FIELDS and k not in ("evidence_ids",)},
                "verdict":"NEEDS_EVIDENCE" if base["meets_target"] or scenarios["upside"]["meets_target"] else "INFEASIBLE_IN_TESTED_SCENARIOS",
                "scenarios":scenarios, "decision_exploration":decision_exploration(p,L,base), "commercial_review":commercial_review(p,L,base), "missing":unmet, "actions":actions(p,L,base),
            })
        except (ValueError, KeyError, InvalidOperation, TypeError, OverflowError) as e:
            rejected.append({"index":i,"reason":str(e)})
    def speed(x):
        b=x["scenarios"]["base"]
        return (not x["commercial_review"]["conditional_rank_eligible"], not b["meets_target"], b["first_target_day"] if b["first_target_day"] is not None else L["deadline"]+1,
                not x["scenarios"]["stress"]["meets_target"], x["evidence_status"]!="RETAINED_CONTEXT_ONLY",
                D(b["peak_working_cash"]), -D(b["collected_cash"]), x["id"])
    candidates.sort(key=speed)
    possible=[x for x in candidates if x["commercial_review"]["conditional_rank_eligible"] and x["scenarios"]["base"]["meets_target"]]
    robustness=sorted(possible,key=lambda x:(not x["scenarios"]["stress"]["meets_target"],-D(x["scenarios"]["stress"]["net_cash_after_pending_expense"]),speed(x)))
    lowcap=sorted(possible,key=lambda x:(D(x["scenarios"]["base"]["peak_working_cash"]),speed(x)))
    directions={"fastest_conditional":possible[0]["id"] if possible else None,
                "robustness":robustness[0]["id"] if robustness else None,
                "lowest_working_cash":lowcap[0]["id"] if lowcap else None}
    rankable = [x for x in candidates if x["commercial_review"]["conditional_rank_eligible"]]
    counterfactual = [x for x in rankable if x["decision_exploration"]["closest_target_reaching"] is not None]
    def near(x):
        r=x["decision_exploration"]["closest_target_reaching"]
        return (len(r["changes"]),r["reading"]["first_target_day"],D(r["reading"]["peak_working_cash"]),x["id"])
    conditional = {"status":"MATHEMATICAL_ONLY_NOT_MARKET_SUPPORTED",
                   "closest_target_reaching_mechanism":min(counterfactual,key=near)["id"] if counterfactual else None,
                   "highest_tested_outcome_mechanism":min(rankable,key=lambda x:(-_metric(x["decision_exploration"]["highest_tested_outcome"]["reading"],L),x["id"]))["id"] if rankable else None,
                   "limitation":"Separate from original feasibility verdict and supported planning directions; obtain evidence before changing any term."}
    return {"verdict":"NEEDS_EVIDENCE" if not candidates or any(x["verdict"]=="NEEDS_EVIDENCE" for x in candidates) else "INFEASIBLE_IN_TESTED_SCENARIOS",
            "target":str(L["target"]),"target_kind":L["mode"],"cap":str(L["cap"]),"deadline_days":L["deadline"],
            "preproof_cap":str(L["preproof"]),"starting_cash":str(L["cash"]),"objective_funding_basis":L["funding"],"directions":directions,
            "candidates":candidates,"rejected":rejected,"conditional_reconstruction":conditional,
            "commercial_verdict":"NO_COMMERCIALLY_SUPPORTED_PLAN",
            "commercial_directions":{"fastest_supported":None,"robustness_supported":None,"lowest_working_cash_supported":None},
            "conditional_rank_note":"All directions are mathematical hypotheses; flagged unsupported optimistic conversion or mechanism/offer mismatch is excluded from rank. No retained source ID establishes acquired/paid buyer evidence.",
            "limitations":"Independent alternatives, not additive revenue. Every numeric mechanism input and payment sequence is an assumption until validated; source IDs provide context only. Customer-funded costs require cleared full payment before commitment to supplier; otherwise use the non-prepay path. No verified probability, buyer, contract or guaranteed profit. Stress/upside are sensitivity directions, not forecasts."}

# GB1 supplies the planning structure to Brain. It never selects an opportunity,
# writes a business plan, invents market parameters, or approves commercial demand.
STRUCTURAL_INPUTS = {
    "price": "Offer-specific price or actual paid amount",
    "cost_per_sale": "Supplier/fulfillment quote for this exact offer",
    "setup_cost": "Itemized fixed setup costs; separate any per-contact acquisition cash from fixed and per-sale expenses",
    "fee_rate": "Applicable transaction fee terms",
    "reply_rate": "Measured eligible-prospect reply rate with denominator",
    "close_rate": "Measured paid-order rate among replies with denominator",
    "setup_days": "Time to establish prerequisites",
    "sales_days": "Measured or explicitly hypothetical contact-to-sale duration",
    "collection_days": "Sale-to-cleared-cash terms, including holds",
    "contacts_per_day": "Reachable eligible prospect volume and acquisition throughput",
    "market_sales": "Reachable paid demand ceiling, not total market size",
    "capacity_per_day": "Verified supplier and owner fulfillment throughput",
    "customer_prepay": "Cleared cash precedes supplier commitment",
    "inventory_required": "Whether inventory ownership is required",
}


def scalar_fixed_pilot_terminal_stages(pilot):
    """Review and reconciliation are deadline obligations, not positive outcomes.

    The fields describe conditional stage resolution, never actual completion or
    an authority to execute. Shared by assembly and exact fit recomputation.
    """
    contract0=pilot["contract"]
    joined=pilot.get("joined_threshold_path")
    scale=joined["scale_contact_schedule"] if joined is not None else []
    return {
        "proof_review":{
            "depends_on":[],
            "conditional_review_day":contract0["review_day"],
            "resolution_rule":"RECORD_AT_FIXED_REVIEW_EVEN_IF_NOT_RUN_STOPPED_OR_NO_PAYMENT; MARK_HOLD_ON_UNRECONCILED_LIABILITY; NO_SUCCESS_PREREQUISITE",
            "required_resolutions_by_pilot_branch":{
                "NOT_RUN":["record_denied_or_missing_authorization_or_prerequisite","record_no_actual_cohort_or_commitment_or_reconcile_any_incurred_setup"],
                "STOPPED_OR_BELOW_THRESHOLD":["retain_all_assigned_eligible_buyers_and_zero_or_failed_outcomes","reconcile_incurred_expense_and_all_liabilities","record_no_proof_no_scale"],
                "CENSORED_OR_UNRECONCILED":["record_incomplete_cohort_or_outstanding_liability","hold_new_commitments_and_continue_reconciliation_no_proof"],
                "COMPLETE":["reconcile_exact_eligible_cohort_payment_acceptance_and_all_costs","compare_declared_threshold_and_remaining_objective_without_imputed_payment"]},
            "go_requires":["matched_paid_fulfilled_cohort","exact_obligation_and_cash_receipts","authenticated_independent_review","explicit_owner_authorization"],
            "required_evidence":"At fixed review record actual status even when the pilot never ran, stopped or has no cleared sales. "+pilot["stop_go"]["review"],
            "allowed_review_decisions":["STOP_OR_HOLD","NO_SCALE_NEEDED","SCALE_AUTHORIZED"],
            "go_rule":"Only a complete reconciled cohort and fresh evidence of objective fit, actual remaining funding, capacity and independent review with distinct current owner authorization can permit scale. If the actual objective is already met, reconcile instead; no automatic release."},
        "scale":{
            "depends_on":["proof_review"],
            "conditional_dependency_on_review_decision":"SCALE_AUTHORIZED",
            "conditional_post_review_schedule":scale,
            "on_stop_or_hold_or_no_scale_needed":"DO_NOT_COMMIT; RECORD_NOT_RUN_AND_RECONCILE"},
        "reconcile":{
            "depends_on":["proof_review"],"depends_on_any":[],
            "required_resolutions_by_review_branch":{
                "STOP_OR_HOLD":["record_scale_not_authorized_or_not_run","reconcile_all_incurred_pilot_obligations"],
                "NO_SCALE_NEEDED":["record_no_additional_scale_commitments","reconcile_actual_objective_and_all_pilot_obligations"],
                "SCALE_AUTHORIZED":["record_scale_terminal_outcomes_and_all_obligations"]},
            "resolution_rule":"RECORD_DEADLINE_RESULT_EVEN_IF_STOPPED_OR_UNRECONCILED; KEEP_OUTSTANDING_LIABILITIES_OPEN; NO_SUCCESS_PREREQUISITE"}
    }


def scalar_fixed_path_outcome(pilot):
    """Project only the fixed design's own conditional reconciled amounts.

    Never use the generic assumed-conversion cash trace to label the fixed
    threshold outcome. Target achievement is conditional on this exact
    unobserved cohort and, where present, separately approved scale.
    """
    joined=pilot.get("joined_threshold_path")
    fits=bool(pilot["fits"] and joined and joined["fits"])
    return {"outcome_basis":"FIXED_REVIEW_THRESHOLD_CONDITIONAL_NOT_OBSERVED",
        "joined_threshold_path":joined,"fixed_design_fits":fits,
        "settled_sales":joined["cleared_units"] if joined else None,
        "collected_cash":joined["cleared_receipts"] if joined else None,
        "net_cash":joined["net_cash"] if joined else None,
        "committed_spend":joined["committed_expense"] if joined else None,
        "target_metric":joined["target_metric"] if joined else None,
        "meets_target":fits,
        "no_proof_release_meets_target":bool(fits and not joined["scale_contacts"]),
        "stress_meets_target":bool(fits and joined["all_contact_unit_cost_sensitivity"]["decision"]=="LIMITED_STRESS_PASSES_UNVERIFIED"),
        "first_target_day":None,
        "binding":pilot["failures"],
        "generic_cash_path_authority":"COMPARATOR_ONLY_NOT_FIXED_REVIEW_EXECUTION_SCHEDULE"}


def generic_terminal_resolution(kind,deadline,*,review):
    """Resolution obligations for an unfixed comparator, not a pilot schedule.

    A stop, missed authorization, failed delivery or censored payment never
    removes the duty to record and reconcile. A comparator cannot release
    proof or authorize a follow-on commitment merely because review is recorded.
    """
    scope={
        "work_at_risk": ["record_every_attempt_including_unpaid_rejected_refunded_and_unreconciled_intakes",
                         "reconcile_incurred_work_revisions_fees_standing_costs_refund_reserves_and_open_obligations"],
        "scalar": ["record_exact_bookings_delivery_acceptance_and_clearance_or_absence",
                   "reconcile_incurred_setup_acquisition_supplier_costs_fees_refunds_and_liabilities"],
        "batch": ["record_cutoff_retained_paid_units_delivery_rejection_payout_and_refunds_or_absence",
                  "reconcile_refundable_cash_incurred_supplier_costs_fees_and_all_remaining_liabilities"],
        "recurring": ["record_each_period_not_run_stopped_rejected_accepted_or_cleared_and_exact_buyer_cohort",
                      "reconcile_period_costs_standing_costs_unpaid_cash_refunds_and_all_remaining_liabilities"],
    }[kind]
    result={"depends_on":[],"depends_on_any":[],
        "resolution_rule":"RECORD_ACTUAL_STATUS_EVEN_IF_NOT_RUN_STOPPED_REJECTED_OR_UNRECONCILED; NO_SUCCESS_PREREQUISITE",
        "required_resolutions_by_branch":{
            "NOT_RUN":["record_missing_authorization_or_prerequisite_or_earlier_stop",
                       "record_no_actual_new_commitment_or_reconcile_any_incurred_expense",*scope],
            "STOPPED_OR_BELOW_THRESHOLD":[*scope,"stop_new_commitments_record_no_proof_no_release"],
            "CENSORED_OR_UNRECONCILED":[*scope,"retain_unknown_or_outstanding_liability_open_hold_new_commitments_no_imputed_cash"],
            "COMPLETE":[*scope,"compare_actual_remaining_objective_without_imputed_payment"]},
        "established":False}
    if kind=="work_at_risk":
        result["required_resolutions_by_branch"].update(
            ZERO_PAID_OR_REJECTED=[*scope,"record_zero_qualifying_paid_orders_or_rejection_stop_new_intakes_no_proof_release"],
            REFUNDED_OR_REVERSED=[*scope,"invalidate_affected_payment_proof_retain_refund_and_closure_obligations_no_replacement"])
    if review:
        result.update(conditional_review_day=None,review_due_no_later_than_day=deadline,
            review_trigger="On missing prerequisite, stop, decisive adverse outcome or at latest the objective deadline; an actual bounded review date must be declared in the reconstructed plan. Review before any proposed further commitment.",
            allowed_review_decisions=["STOP_OR_HOLD","OBJECTIVE_MET_NO_FURTHER_COMMITMENT","REQUEST_SEPARATE_RECONSTRUCTION"],
            go_rule="No approval, proof release or next commitment flows from this comparator review. Record actual evidence and, only if justified, reconstruct a bounded objective-specific plan for independent review and separate explicit current owner authorization.",
            required_evidence="Record actual outcome or absence even if there was no delivery or clearance. Retain all incurred and unresolved obligations; a positive actual objective conclusion needs complete reconciled independent evidence.")
    else:
        result.update(day=deadline,required_evidence="Reconcile actual objective and all incurred or outstanding liabilities by the deadline even if no work, successful review, delivery, refund or payment occurred. Keep unresolved items open after deadline; no inferred financial or market success.")
    return result


def held_work_operating_plan(goal,raw,L,audited):
    """Expose a held work worksheet via the existing operating-plan interface.

    Only audited event references and declared bounds enter the worksheet.
    They are not actual observations, a joint commercial model or an approved
    schedule. In particular capture does not release a commitment cap.
    """
    e=audited["conditional_preproof_work_audit"]
    d=audited.get("conditional_dated_work_audit") or {}
    terms=e["contract"]
    proofs={
        "local_scope":"Authenticate exact local buyer, payer, offer, unit, geography, currency, date and matching source/transaction evidence.",
        "funding_and_authority":"Establish deployable remaining cash, disjoint funding and existing commitments, preproof and total caps, peak cash allocation, current permission and owner authorization.",
        "bounded_contract":"Authenticate finite all-attempt intake, work, review, revision and cancellation obligations, costs, fees and disjoint standing costs; no unlimited-revision or unpriced liabilities.",
        "eligible_cohort":"Prove eligible distinct prospects and acquisition channel, denominators including nonresponses and failures, exact contact costs and conservative paid demand; no substitution of acceptance for payment.",
        "work_and_acceptance":"Receipt-link each intake, work, review, revision, actual cost, labor, acceptance or rejection, including unpaid and failed work.",
        "capture_and_payout":"Obtain original capture, fee and bank-cleared payout receipts linked to distinct eligible payers, amounts and dates; compare against declared cutoff and objective deadline separately.",
        "refund_and_closure":"Verify refund, reversal, dispute, tax, chargeback, closure and all outstanding liabilities including unused reserves and obligations beyond the deadline.",
        "capacity":"Prove actual owner and provider labor/capacity including setup, failures, concurrent commitments and postdeadline reconciliation and delivery.",
        "joint_economics":"Reconcile all declared and omitted economic terms in a complete dated model with downside, no-proof-release funding and exact objective metric; resolve every unmodeled or conflicting term.",
        "independent_challenge":"Authenticate independent candidate evidence, objective fit, whole-plan commercial challenge and separate current authorization before any new commitment.",
    }
    audited["plan_defensibility"]["required_receipts"]={k:{"requirement":v,"verified":False} for k,v in proofs.items()}
    def refs(*kinds):
        return [{k:r.get(k) for k in ("day","sequence","kind","order_id")}
                for r in d.get("events",[]) if r["kind"] in kinds]
    def stage(id,role,deps,proof,events=(),**kw):
        return {"id":id,"responsible_role":role,"depends_on":deps,
                "conditional_event_refs":refs(*events),
                "required_evidence":proofs[proof],"established":False,**kw}
    basis=d.get("proof_threshold_basis",{})
    stages=[
        stage("scope","plan owner and independent reviewer",[],"local_scope"),
        stage("terms","plan owner and providers",["scope"],"bounded_contract"),
        stage("cohort_and_capacity","research and fulfillment owners",["scope","terms"],"eligible_cohort",
              capacity_evidence=proofs["capacity"]),
        stage("authorization","owner and independent reviewer",["terms","cohort_and_capacity"],"funding_and_authority",
              authorization_established=False,additional_gate=proofs["independent_challenge"]),
        stage("reserve_commitments","cash and reconciliation owner",["authorization"],"funding_and_authority",
              ("FIXED_SPEND",),standing_cost_contract=e.get("standing_cost_contract"),
              rule="Reserve all fixed and standing obligations before intake; the references indicate asserted debit dates, not a requirement to pay every future bill before intake. Reconcile already incurred costs even if not run."),
        stage("bounded_intake","acquisition and intake owner",["authorization","reserve_commitments"],"eligible_cohort",("INTAKE",),
              maximum_attempted_intakes=e["maximum_attempted_intakes"],minimum_paid_orders=e["required_paid_orders"],
              rule="All attempts consume the declared maximum, including abandoned, unpaid, rejected and refunded orders. No replacement, scale or automatic cap release."),
        stage("work_and_acceptance","fulfillment owner",["bounded_intake"],"work_and_acceptance",
              ("WORK_SPEND","REVISION_SPEND","ACCEPT"),
              revision_scope=terms["revision_scope"],revision_round_limit=terms["revision_round_limit"],
              rule="Retain each incurred work or revision cost even without acceptance; do not start an unfunded or unauthorized intake."),
        stage("capture","payment reconciliation owner",["work_and_acceptance"],"capture_and_payout",("CAPTURE",),
              rule="Require actual matched acceptance and payment; captured or promised amounts are not bank clearance."),
        stage("capture_checkpoint","plan owner and independent reviewer",[],"capture_and_payout",
              day=basis.get("capture_proof_deadline_day"),minimum_paid_amount_per_order=basis.get("minimum_paid_amount_per_order"),
              resolution_rule="Record actual qualifying capture or absence at the declared cutoff, even if not run, rejected or refunded. If no validated cutoff exists require one before authorization. No release of proof or spending cap."),
        stage("payout","payment reconciliation owner",["capture"],"capture_and_payout",("PAYOUT",),
              rule="Retain actual bank clearance, fees, distinct payer identity and refund reversals separately."),
        stage("refund","payment reconciliation owner",[],"refund_and_closure",("REFUND",),
              rule="Resolve refunds and reversals whenever due, including before payout; original proof is not immutable."),
        stage("closure","fulfillment and reconciliation owners",[],"refund_and_closure",("CLOSE",),
              rule="Discharge or retain every obligation, including rejected/unpaid work and postdeadline obligations; no new intake."),
        {"id":"proof_review","responsible_role":"plan owner and independent reviewer",
         **generic_terminal_resolution("work_at_risk",L["deadline"],review=True)},
        {"id":"reconcile","responsible_role":"plan owner and independent reviewer",
         **generic_terminal_resolution("work_at_risk",L["deadline"],review=False)},
    ]
    # Distinguish the audit's conditional arithmetic from a proved plan or
    # a fixed pilot authorizing further exposure. Do not turn True here into
    # generic meets_target: the work path is intentionally not fit-verifiable.
    outcome={"preproof_envelope_status":e["status"],"dated_status":d.get("status"),
             "maximum_preproof_commitment":e["maximum_preproof_commitment"],
             "maximum_no_payment_loss":e["maximum_no_payment_loss"],
             "unresolved_envelope_inputs":e["unresolved"],
             "missing_dated_basis":d.get("missing",[]),
             "unmodeled_proposal_terms":audited.get("unmodeled_proposal_terms",{}),
             "modeled_subset_only":e.get("modeled_subset_only",False),
             "conditional_objective_check":d.get("conditional_objective_check"),
             "peak_required_opening_cash":d.get("peak_required_opening_cash"),
             "at_objective_deadline":d.get("at_objective_deadline"),"final":d.get("final"),
             "postdeadline_owner_minutes":d.get("postdeadline_owner_minutes"),
             "postdeadline_owner_capacity":d.get("postdeadline_owner_capacity"),
             "standing_cost_contract":e.get("standing_cost_contract"),
             "meets_target":False,"no_proof_release_meets_target":False}
    return {"protocol":"gb1_conditional_operating_plan_v1","objective":goal,
            "status":"HOLD_WORK_AT_RISK_REQUIRES_JOINT_MODEL_AND_EVIDENCE",
            "authority":"HELD WORK-AT-RISK WORKSHEET; ASSERTED TERMS AND CONDITIONAL EVENTS ONLY; NO FIT OR PLAN PROOF",
            "roles_assigned":False,"stages":stages,"modeled_outcome":outcome,
            "next_action":"RESOLVE EXACT BOUNDED TERMS, JOINT CASH, CAPACITY AND ORIGINAL RECEIPTS OR STOP; NO FIT DISPATCH OR COMMITMENT",
            "alternatives":[{"decision":"RECONSTRUCT","condition":"Only with evidence of disjoint finite terms, eligible cohort, realistic dates, cash and capacity under original objective constraints; recompute and independently challenge."},
                            {"decision":"HOLD_OR_STOP","condition":"If decisive evidence is absent, exposure, capacity or objective fails, stop new intake and reconcile existing obligations; compare a separately evidenced mechanism without assuming better conversion."}],
            "fallback":"Missing authorization, failed proof, reversal or cap/contract breach stops new commitments; record and reconcile even if not run. Retain late obligations and require independent revalidation before any new path.",
            "proof_release_authorized":False,"execution_authorized":False,"commercially_supported":False}


def conditional_operating_plan(goal,p,L,audited,*,batch=None,recurring=None):
    """Arrange the existing audit into gated work. Do not invent a delivery
    date, supplier, buyer, empirical conversion, permission or plan score.
    Every role is an unassigned responsibility, never a claimed engagement.
    """
    batch_audit_result=audited.get("conditional_batch_audit")
    pilot=None
    common=[
        {"id":"scope","responsible_role":"plan owner and independent reviewer","depends_on":[],
         "offer":{k:p[k] for k in FIELDS},"objective_scope":L.get("scope"),"local_scope":p.get("local_scope"),"required_evidence":"Exact local payer, underlying buyer demand, currency, place/date, supplier, offer, permissions, full obligations and matched cost/price.",
         "established":False},
        {"id":"pilot_design","responsible_role":"plan owner and independent reviewer","depends_on":["scope"],
         "preproof_cap":str(L["preproof"]),"starting_cash":str(L["cash"]),"objective_funding_basis":L["funding"],
         "required_evidence":"Predeclare unique eligible cohort, experiment, adverse thresholds, sample size, budget and actual observation window; no outreach or payment yet.",
         "established":False},
        {"id":"pilot_authorization","responsible_role":"owner","depends_on":["scope","pilot_design"],
         "required_evidence":"Explicit bounded authorization to run the pilot; no permission inferred from the cash model.","established":False},
        {"id":"setup","responsible_role":"plan owner","depends_on":["pilot_authorization"],
         "conditional_start_day":0,"conditional_duration_days":p["setup_days"],"assumed_setup_cost":str(p["setup_cost"]),"standing_cost_contract":p.get("standing_cost_contract"),
         "required_evidence":"Actual prerequisite completion, itemized setup/acquisition and standing commitments, dated invoices, full disjoint scope, accessible reserved cash and cancellation/renewal terms.","established":False},
    ]
    peak=audited.get("conditional_peak_funding_audit")
    def peak_fits(path):return peak is None or peak[path]["fits"]
    if peak:
        common[1]["peak_funding_contract"]=peak["contract"]
        common[1]["required_evidence"]+=" "+PEAK_FUNDING_PROOF
    if "conditional_execution_sequence" in audited:
        pilot=audited["conditional_execution_sequence"]["proof_gate"]["validation_experiment"].get("fixed_design_audit")
        if pilot is not None:common[1]["fixed_design_audit"]=pilot
    proofs=["matched_paid_fulfilled_cohort","exact_obligation_and_cash_receipts","authenticated_independent_review","explicit_owner_authorization"]
    if recurring is not None:
        a=audited["conditional_recurring_audit"]
        strict=a["no_proof_release"];approved=a["if_independent_proof_and_authorization_after_first_clearance"]
        metrics=("unique_initial_buyers","accepted_service_units","settled_service_units","rejected_service_units","collected_cash","earned_but_unpaid_cash","net_cash_after_pending_expense","committed_spend","first_target_day","meets_target")
        outcome={k:{m:a[k][m] for m in metrics} for k in ("no_proof_release","if_independent_proof_and_authorization_after_first_clearance","no_renewal_sensitivity","zero_conversion_no_release",*(k for k in a if k.startswith("delivery_rejection_")))}
        status="CONDITIONAL_FEASIBLE_PENDING_EVIDENCE" if strict["meets_target"] and D(strict["net_cash_after_pending_expense"])>0 and peak_fits("no_proof_release") else "HYPOTHETICAL_RENEWAL_PROOF_APPROVAL_NEEDED" if approved["meets_target"] and D(approved["net_cash_after_pending_expense"])>0 and peak_fits("if_independent_proof_and_authorization_after_first_clearance") else "CONDITIONAL_PATH_BLOCKED"
        if peak:outcome["peak_funding_fits"]={k:v["fits"] for k,v in peak.items() if isinstance(v,dict) and "fits" in v}
        fixed=audited.get("conditional_recurring_pilot_audit")
        timeline=recurring["periods"]
        if fixed is not None:
            common[1]["fixed_design_audit"]=fixed
            timeline=fixed["adverse_timeline"]
            outcome={"fixed_recurring_threshold":{m:fixed["scenarios"]["threshold"][m] for m in metrics} if fixed["scenarios"] else None,
                     "fixed_recurring_design_fits":fixed["fits"],"fixed_recurring_objective_path_fits":fixed["objective_path_fits"],
                     "fixed_recurring_peak_funding_checks":fixed["peak_funding_checks"],
                     "fixed_recurring_service_rejection":{k:{m:v[m] for m in metrics} for k,v in fixed["scenarios"].items() if "service_rejection_period_" in k},
                     "generic_comparators_not_fixed_plan":outcome}
            status="CONDITIONAL_FEASIBLE_PENDING_EVIDENCE" if fixed["objective_path_fits"] else "CONDITIONAL_PATH_BLOCKED"
            if "owner_time" in fixed:
                common[1]["required_evidence"]+=" Independently verify net dated owner capacity and all-outcome workload, including every contact, period commitment, acceptance, clearance, renewal eligibility and reserved review/reconciliation work without overlap."
                outcome["fixed_recurring_owner_time_fits"]=fixed["owner_time"]["fits"]
                outcome["fixed_recurring_cash_design_fits"]=fixed["cash_design_fits"]
        stages=common+[{"id":"acquisition","responsible_role":"acquisition operator","depends_on":["setup"],
                        "conditional_window_days":[p["setup_days"],p["setup_days"]+recurring["acquisition_days"]-1],
                        "required_evidence":"Distinct eligible initial cohort and actual dated attempt costs; do not charge renewed buyers as new contacts.",
                        "established":False}]
        if fixed is not None:
            stages[-1]["fixed_pilot_contact_schedule"]=fixed["contract"]["contact_schedule"]
            stages[-1]["no_release_modelled_acquisition_spend"]=fixed["scenarios"].get("threshold",{}).get("acquisition_spend")
        prior="acquisition";proof=None
        all_clearances=[]
        for index,row in enumerate(timeline):
            # Index-based stage IDs cannot collide with free-form period IDs.
            commit=f"period_{index}_commit";accept=f"period_{index}_accept";clear=f"period_{index}_clear"
            dependencies=[prior] if proof is None else [prior,proof]
            stages.extend([
                {"id":commit,"period_id":row["id"],"responsible_role":"supplier and collecting operator","depends_on":dependencies,
                 "conditional_day":row["commit_day"],"conditional_renewal_fraction":row["renewal_fraction"],
                 "required_evidence":"Actual separate voluntary order/renewal, prior cleared cohort identity for renewal, verified unit price/cost, available capacity and cash before commitment. Authorize any above-preproof commitment separately.","established":False},
                {"id":accept,"period_id":row["id"],"responsible_role":"fulfillment operator","depends_on":[commit],
                 "conditional_day":row["acceptance_day"],"required_evidence":"Accepted delivery, supplier performance and no unresolved claims; keep any actual refund or later liability outside this limited model visible.",
                 "on_rejection":"STOP_NEW_PERIODS_RETAIN_INCURRED_COST_RECONCILE_REMEDIES_NO_PAYMENT_NO_PROOF","established":False},
                {"id":clear,"period_id":row["id"],"responsible_role":"collecting operator","depends_on":[accept],
                 "conditional_day":row["clearance_day"],"required_evidence":"Actual unrestricted cleared payment, exact transaction, fee, acceptance and cohort link; pending earned cash does not count.","established":False}])
            prior=clear;all_clearances.append(clear)
            if fixed is None and index:
                stages[-3].update(
                    conditional_dependency_on_review_decision="SEPARATELY_RECONSTRUCTED_AND_AUTHORIZED",
                    authorized_in_current_plan=False,
                    prior_stop_rule="STICKY_STOP_OR_HOLD_FROM_ANY_PRIOR_PERIOD; NO_RESTART_WITHIN_THIS_PLAN",
                    required_evidence="Prior exact cleared cohort and separate renewal opt-in, actual costs, capacity, funding and independently reviewed reconstructed bounded plan with distinct current owner authorization. No first-receipt proof release.")
            if fixed is not None:
                commit_stage=stages[-3]
                commit_stage.pop("conditional_renewal_fraction")
                commit_stage["minimum_paid_delivered_cleared"]=fixed["contract"]["minimum_paid_delivered_cleared_by_period"][index]["units"]
                commit_stage["maximum_fixed_pilot_committed_expense"]=fixed["contract"]["max_committed_expense"]
                commit_stage["on_prior_hold"]="DO_NOT_COMMIT; RECORD_NOT_RUN_AND_RECONCILE"
                if index:
                    commit_stage["conditional_dependency_on_review_decision"]="CONTINUE_AUTHORIZED_FIXED_COHORT"
                    commit_stage["prior_stop_rule"]="STICKY_STOP_OR_HOLD_IN_ANY_PRIOR_PERIOD; NO_RESTART_WITHIN_THIS_PLAN"
                stages[-1]["resolution_rule"]="RECORD_CLEARED_OR_UNCLEARED_OR_NOT_RUN; NO_IMPUTED_PAYMENT"
                commit_stage["required_evidence"]="Check separate opt-in and prior cleared cohort identities before commitment, actual costs, permissions and funding. No commitment above the original preproof/whole-cohort limits; no replacement or first-receipt release."
                if index<len(timeline)-1:
                    prior=f"period_{index}_review"
                    stages.append({"id":prior,"period_id":row["id"],"responsible_role":"collecting operator and independent reviewer",
                        "depends_on":[],"conditional_review_day":row["inter_period_review_day"],
                        "resolution_rule":"RECORD_DATED_REVIEW_EVEN_IF_NOT_RUN_STOPPED_REJECTED_OR_UNCLEARED; NO_SUCCESS_PREREQUISITE",
                        "required_resolutions_by_period_branch":{
                            "NOT_RUN":["record_denied_missing_prerequisite_or_prior_stop","record_no_new_commitment_or_reconcile_any_incurred_expense"],
                            "STOPPED_REJECTED_OR_BELOW_THRESHOLD":["record_actual_cohort_acceptance_rejection_and_payment","reconcile_incurred_cost_remedies_and_liabilities","stop_all_new_period_commitments"],
                            "CENSORED_OR_UNRECONCILED":["record_missing_acceptance_clearance_or_open_liability","hold_all_new_commitments_and_continue_reconciliation"],
                            "COMPLETE":["reconcile_exact_period_threshold_eligible_previous_cleared_buyers_and_new_opt_in","recheck_available_cash_capacity_costs_and_all_constraints"]},
                        "allowed_review_decisions":["STOP_OR_HOLD","CONTINUE_AUTHORIZED_FIXED_COHORT"],
                        "continue_rule":"Only a complete current reconciled period meeting its own threshold, every prior review continued, matched cleared buyer identities, verified next separate opt-in, current actual capacity and funding, and still-valid explicit owner authority within the fixed original cohort may permit the scheduled next commitment. No proof release or restart after any stop/hold; reconstruct a new plan before reconsideration.",
                        "on_threshold_failure":"STOP_NEW_COMMITMENTS_RECONCILE_PRIOR_LIABILITIES",
                        "required_evidence":"Reconcile exact accepted and cleared units, fees, liabilities and buyer identities; verify new separate renewal opt-in before subsequent commitment. If threshold or adverse constraints fail, stop new commitments and retain existing obligations; no proof or authority release.","established":False})
                    if "owner_time" in fixed:
                        labor=fixed["owner_time"]["labor"]
                        stages[-1]["conditional_owner_review_minutes"]=labor["inter_period_review_minutes"][index]["minutes"]
                        stages[-1]["conditional_owner_eligibility_minutes_per_previously_cleared_buyer"]=labor["minutes_per_renewal_eligibility_check"]
            elif index==0:
                proof="initial_proof_review"
                stages.append({"id":proof,"responsible_role":"independent reviewer and owner",
                               **generic_terminal_resolution("recurring",L["deadline"],review=True),"go_requires":proofs})
        if fixed is not None:
            stages.append({"id":"proof_review","responsible_role":"independent reviewer and owner","depends_on":[],
                "conditional_review_day":fixed["contract"]["review_day"],"required_evidence":fixed["proof_rule"],
                "required_resolutions_by_pilot_branch":{
                    "NOT_RUN":["record_denied_or_missing_prerequisite","record_no_actual_cohort_or_reconcile_incurred_setup"],
                    "STOPPED_REJECTED_OR_BELOW_THRESHOLD":["retain_all_original_cohort_and_period_outcomes","reconcile_incurred_cost_and_all_liabilities","record_no_proof_no_new_period"],
                    "CENSORED_OR_UNRECONCILED":["record_unresolved_period_or_outstanding_liability","hold_new_commitments_continue_reconciliation"],
                    "COMPLETE":["reconcile_every_period_threshold_and_exact_eligible_cohort","compare_actual_remaining_objective_without_imputed_payment"]},
                "go_requires":proofs,
                "go_rule":"Only complete reconciled independently verified evidence of every declared period and current objective can support a positive conclusion. This is the terminal review of the fixed cohort; even a positive result permits no further period, new cohort or proof release.",
                "allowed_review_decisions":["STOP_OR_HOLD","OBJECTIVE_MET_NO_FURTHER_COMMITMENT"],
                "resolution_rule":"REVIEW_EVEN_IF_STOPPED_OR_NO_PAYMENT; NO_SUCCESS_PREREQUISITE","established":False})
            if "owner_time" in fixed:stages[-1]["conditional_owner_final_review_minutes"]=fixed["owner_time"]["labor"]["final_review_minutes"]
        stages.append({"id":"reconcile","responsible_role":"plan owner and independent reviewer","depends_on":["proof_review"] if fixed is not None else all_clearances,
                       "day":L["deadline"],"required_evidence":"Reconcile every period's accepted/cleared cohort, acquisition, incurred costs, unpaid fees and standing liability; preserve late payouts and missing or cancelled renewals.","established":False})
        if fixed is None:
            stages[-1].update(generic_terminal_resolution("recurring",L["deadline"],review=False))
        else:
            stages[-1].update(resolution_rule="RECORD_DEADLINE_RESULT_EVEN_IF_NOT_RUN_STOPPED_OR_UNRECONCILED; KEEP_OUTSTANDING_LIABILITIES_OPEN; NO_SUCCESS_PREREQUISITE",
                required_resolutions_by_review_branch={"STOP_OR_HOLD":["record_not_run_or_stopped_periods","reconcile_all_incurred_obligations"],
                    "OBJECTIVE_MET_NO_FURTHER_COMMITMENT":["record_actual_current_objective_result","reconcile_all_incurred_obligations_no_new_commitment"]})
        return {"protocol":"gb1_conditional_operating_plan_v1","objective":goal,"status":status,
                "authority":"OPERATING DEPENDENCIES AND CONDITIONAL MILESTONES; NOT A VERIFIED COMMERCIAL PLAN",
                "roles_assigned":False,"stages":stages,"modeled_outcome":outcome,
                "next_action":"REVISE_TERMS_OR_STOP; NO UNAUTHORIZED COMMITMENT" if status=="CONDITIONAL_PATH_BLOCKED" else "VALIDATE EXACT INITIAL AND RENEWED COHORTS; NO UNAUTHORIZED COMMITMENT",
                "fallback":"If initial demand, repeat opt-in, cost, acceptance, clearance or permissions fail, stop new commitments, preserve incurred obligations and rerun the audit. No extrapolation from receipt or service frequency.",
                "execution_authorized":False,"commercially_supported":False}
    if batch_audit_result is None:
        cash=audited["conditional_cash"];seq=audited["conditional_execution_sequence"]
        no_release=seq["no_proof_release"]["cash"];stress=audited["simultaneous_stress"]["cash"]
        earliest=p["setup_days"]+p["sales_days"];latest=L["deadline"]-p["collection_days"]
        def window(action):
            days=[e["day"] for e in seq["cash_events"] if e["action"]==action]
            return [min(days),max(days)] if days else None
        body=[
            {"id":"acquisition","responsible_role":"acquisition operator","depends_on":["setup"],
             "assumed_booking_window_days":[earliest,latest] if earliest<=latest else None,
             "modelled_contacts":cash["contacts_modelled"],"modelled_acquisition_spend":cash["acquisition_spend"],"acquisition_cost_status":cash["acquisition_cost_status"],"modeled_contact_purchase_window":window("ACQUIRE_CONTACTS"),"required_contacts_at_assumed_conversion":cash["required_contacts_at_assumed_conversion"],
             "assumed_contacts_per_day":p["contacts_per_day"],"assumed_booking_capacity_per_day":p["capacity_per_day"],
             "reachable_demand_ceiling":p["market_sales"],"required_evidence":"Verified acquisition channel, exact dated unique buyers and measured contact-to-order timing; bookings proxy, not actual contact records.","established":False},
            {"id":"bookings","responsible_role":"collecting operator","depends_on":["acquisition"],"modelled_window_days":window("BOOK"),
             "modelled_booked_units":cash["booked_sales"],"required_evidence":"Actual contract, order, payer, committed cost, refund terms and preproof cap before each booking.","established":False},
            {"id":"fulfillment","responsible_role":"supplier and fulfillment operator","depends_on":["bookings"],"actual_delivery_deadline":None,"modelled_acceptance_window_days":window("ACCEPT_SERVICE") if "delivery_contract" in p else None,
             "required_evidence":"Actual supplier acceptance, delivery schedule, capacity, customer acceptance and all remediation/refund obligations. Cash clearing does NOT establish delivery.","established":False},
            {"id":"clearance","responsible_role":"collecting operator","depends_on":["fulfillment"] if "delivery_contract" in p else ["bookings"],"conditional_window_days":window("CLEAR"),
             "actual_receipts_verified":False,"required_evidence":"Exact bank/processor clearance, supplier commitments and paid expenses; match order and delivery; no automatic proof release.","established":False},
            {"id":"proof_review","responsible_role":"independent reviewer and owner","depends_on":["fulfillment","clearance"],"requires":proofs,
             "established":False},
            {"id":"scale","responsible_role":"owner","depends_on":["proof_review"],"first_modeled_reservation_above_preproof_day":seq["first_modelled_reservation_above_preproof_day"],
             "required_evidence":"If proof fails, stop/revise, not automatic scaling. Only explicit authorized current validated plan.","established":False},
        ]
        # Distinguish cash-ordering from delivery/acceptance. The source
        # must establish actual contract timing; it is not inferred here.
        supplier={"id":"supplier_commitment","responsible_role":"owner and supplier",
                  "depends_on":["clearance" if p["customer_prepay"] else "bookings"],
                  "modeled_payment_order":"CLEARED_RECEIPT_BEFORE_SUPPLIER_COST" if p["customer_prepay"] else "SUPPLIER_COST_AT_BOOKING_BEFORE_OR_SAME_DAY_AS_CLEARANCE",
                  "required_evidence":"Actual supplier commitment/payment terms, unrestricted cash and remaining refund/chargeback obligations; modeled expense timing alone does not establish actual contract.","established":False}
        by_id={x["id"]:x for x in body}
        by_id["fulfillment"]["depends_on"]=["supplier_commitment"]
        order=["acquisition","bookings","clearance","supplier_commitment","fulfillment","proof_review","scale"] if p["customer_prepay"] else ["acquisition","bookings","supplier_commitment","fulfillment","clearance","proof_review","scale"]
        by_id["supplier_commitment"]=supplier
        body=[by_id[k] for k in order]
        outcome={k:cash[k] for k in ("settled_sales","collected_cash","net_cash","net_cash_after_pending_expense","unpaid_committed_expense","target_metric_basis","committed_spend","first_target_day","meets_target","binding")}
        outcome["no_proof_release_meets_target"]=no_release["meets_target"]
        outcome["stress_meets_target"]=stress["meets_target"]
        if "delivery_contract" in p:
            late=audited["late_clearance_sensitivity"]["cash"]
            outcome["accepted_service_units"]=cash["accepted_service_units"]
            outcome["late_clearance_no_release"]={k:late[k] for k in ("accepted_service_units","settled_sales","earned_but_unpaid_cash","unpaid_committed_expense","net_cash_after_pending_expense","meets_target")}
        owner_audit=audited.get("conditional_owner_time_audit")
        strict_fits=no_release["meets_target"] and peak_fits("no_proof_release") and (owner_audit is None or owner_audit["no_proof_release"]["fits"])
        if owner_audit:
            outcome["owner_time_fits"]={k:owner_audit[k]["fits"] for k in ("base","no_proof_release","stress","late_clearance_no_release")}
            outcome["no_proof_release_meets_target"]=strict_fits
            outcome["stress_meets_target"]=stress["meets_target"] and owner_audit["stress"]["fits"]
        if peak:
            outcome["no_proof_release_meets_target"]=strict_fits
            outcome["stress_meets_target"] &= peak_fits("stress")
        # The legacy generic cash path can begin scaling at the first
        # receipt. With an explicit fixed pilot, it is only a comparator.
        pilot=seq["proof_gate"]["validation_experiment"].get("fixed_design_audit")
        if pilot is not None:
            joined=pilot.get("joined_threshold_path")
            outcome=dict(scalar_fixed_path_outcome(pilot),generic_comparators_not_fixed_plan=outcome)
            contract0=pilot["contract"];rows=contract0["contact_schedule"]
            first,last=rows[0]["day"],rows[-1]["day"];lag=p["sales_days"];clear=p["collection_days"]
            after=p["delivery_contract"]["acceptance_lag_days"]
            adverse=p["delivery_contract"]["late_clearance_sensitivity_days"]
            by_id["acquisition"].update(fixed_pilot_contact_schedule=rows,
                modeled_contact_purchase_window=[first,last],modelled_contacts=contract0["sample_size"],
                modelled_acquisition_spend=str(contract0["sample_size"]*p["acquisition_cost_per_contact"]),
                assumed_booking_window_days=[first+lag,last+lag])
            by_id["bookings"].update(modelled_window_days=[first+lag,last+lag],
                modelled_booked_units=None,maximum_pilot_units=contract0["sample_size"])
            by_id["fulfillment"]["modelled_acceptance_window_days"]=[first+lag+after,last+lag+after]
            by_id["clearance"]["conditional_window_days"]=[first+lag+clear,last+lag+clear+adverse]
            terminal=scalar_fixed_pilot_terminal_stages(pilot)
            by_id["proof_review"].pop("requires")
            by_id["proof_review"].update(terminal["proof_review"])
            by_id["scale"].update(terminal["scale"])
            scale=terminal["scale"]["conditional_post_review_schedule"]
            by_id["scale"]["first_modeled_reservation_above_preproof_day"]=next(
                (r["contact_day"] for r in scale if D(r["cumulative_expense_and_reservation"])>L["preproof"]),None)
            by_id["scale"]["required_evidence"]+=" Recompute from actual complete pilot outcomes, costs, remaining budget and separately authorized plan; only the joined schedule is a fixed-review conditional path."
            strict_fits=outcome["no_proof_release_meets_target"]
        else:
            by_id["proof_review"].pop("requires")
            by_id["proof_review"].update(generic_terminal_resolution("scalar",L["deadline"],review=True),go_requires=proofs)
            by_id["scale"].update(conditional_dependency_on_review_decision="SEPARATELY_RECONSTRUCTED_AND_AUTHORIZED",
                authorized_in_current_plan=False,
                on_stop_or_hold_or_no_scale_needed="DO_NOT_COMMIT; RECORD_NOT_RUN_AND_RECONCILE",
                required_evidence="No scale authority from unfixed comparator. Require exact bounded reconstructed plan, independently verified cohort, current funding and separate explicit owner authorization before any further commitment.")
        fit=audited["verdict"]=="CONDITIONAL_ARITHMETIC_PASS"
        status=("CONDITIONAL_FEASIBLE_PENDING_EVIDENCE" if strict_fits else "HYPOTHETICAL_PROOF_RELEASE_REQUIRED") if fit else "CONDITIONAL_PATH_BLOCKED"
    else:
        strict=batch_audit_result["no_proof_release"];approved=batch_audit_result["if_independent_proof_and_authorization_at_cutoff"]
        cutoff=batch["booking_cutoff_day"]
        body=[
            {"id":"acquisition","responsible_role":"acquisition operator","depends_on":["setup"],
             "assumed_booking_window_days":[p["setup_days"]+p["sales_days"],cutoff-p["collection_days"]] if p["setup_days"]+p["sales_days"]<=cutoff-p["collection_days"] else None,
             "acquisition_cost_status":strict["acquisition_cost_status"],"no_release_modelled_acquisition_spend":strict["acquisition_spend"],"required_evidence":"Actual eligible distinct contacts, paid acquisition cost even if unsuccessful, disjoint cost scope, offer-specific paid orders, processing/settlement terms, supplier deadline.","established":False},
            {"id":"refundable_deposits","responsible_role":"collecting operator","depends_on":["acquisition"],
             "required_evidence":"Full refundable cleared gross cash remains segregated, fees paid out of accessible unrestricted capital. No proof release on deposit.","established":False},
            {"id":"cutoff_approval","responsible_role":"owner and independent reviewer","depends_on":["refundable_deposits"],
             "conditional_only_if_commitment_above_preproof":True,
             "required_evidence":"Existing independently verified proof of the proposed paid AND fulfilled mechanism, local obligation/cash terms and explicit owner release. Same-batch deposits alone do not supply proof of fulfilled demand; if unavailable apply no-release path.","established":False},
            {"id":"batch_cutoff","responsible_role":"owner and independent reviewer","depends_on":["refundable_deposits"],"conditional_dependency_if_above_preproof":"cutoff_approval","day":cutoff,
             "required_minimum_paid_units":batch["minimum_paid_units"],"maximum_paid_units":batch["maximum_paid_units"],
             "partial_refund_contract":batch.get("partial_refund_contract"),
             "threshold_basis":"RETAINED_CLEARED_PAID_UNITS_AFTER_CUTOFF_CANCELLATIONS",
             "required_evidence":"Verify cleared paid unit threshold, exact shared supplier expense, unrestricted cash, deadline, obligations, preproof cap and any independently verified authorization. Otherwise cancel.","established":False},
            {"id":"accepted_delivery","responsible_role":"supplier and fulfillment operator","depends_on":["batch_cutoff"],
             "conditional_day":cutoff+batch["fulfillment_days"],"required_evidence":"Actual complete joint delivery/customer acceptance before funds become eligible for release; verify residual obligations and payout.","established":False},
            {"id":"refund","responsible_role":"collecting operator","depends_on":["batch_cutoff"],"conditional_cancellation_refund_day":cutoff+batch["refund_days"],
             "conditional_partial_refund_day":cutoff+batch["partial_refund_contract"]["partial_refund_days"] if "partial_refund_contract" in batch else None,
             "conditional_post_commitment_rejection_refund_day":cutoff+batch["fulfillment_days"]+batch["refund_days"],
             "required_evidence":"Upon full cancellation, refund every cleared deposit in full; in a retained batch refund the explicitly cancelled units at their separate due date. Keep gross refunds and extra refund fee reserves cash-backed until paid. Full cancellation is alternative to delivery; partial cancellation may coexist with delivery. On rejected delivery, keep supplier costs incurred and refund all remaining deposits; no payout or proof.","established":False},
            {"id":"proof_review","responsible_role":"independent reviewer and owner","depends_on":["accepted_delivery"],"conditional_dependency_if_partial_refunds":"refund","required_evidence":"Reconcile refunds/fees and every outstanding obligation before any proof release.","requires":proofs,"established":False},
        ]
        if "payout_contract" in batch:
            body.insert(-1,{"id":"payout_clearance","responsible_role":"collecting operator and processor",
                "depends_on":["accepted_delivery"],"conditional_day":cutoff+batch["fulfillment_days"]+batch["payout_contract"]["post_acceptance_payout_days"],
                "required_evidence":"Actual cleared unrestricted payment; accepted but held funds are not available cash or objective collections.","established":False})
            body[-1]["depends_on"].append("payout_clearance")
        metrics=("terminal_status","paid_units","retained_paid_units","fulfilled_units","collected_cash","net_cash","net_cash_after_pending_refund_fees","committed_spend","outstanding_refundable_cash","earned_but_unpaid_cash","refund_fee_reserve","first_target_day","meets_target")
        outcome={"no_proof_release":{k:strict[k] for k in metrics},
                 "hypothetical_cutoff_approval":{k:approved[k] for k in metrics},
                 "delivery_rejection_no_proof_release":{k:batch_audit_result["delivery_rejection_no_proof_release"][k] for k in metrics},
                 "delivery_rejection_after_hypothetical_cutoff_approval":{k:batch_audit_result["delivery_rejection_after_hypothetical_cutoff_approval"][k] for k in metrics}}
        status="CONDITIONAL_FEASIBLE_PENDING_EVIDENCE" if strict["meets_target"] and D(strict["net_cash_after_pending_refund_fees"])>0 and peak_fits("no_proof_release") else "HYPOTHETICAL_CUTOFF_APPROVAL_NEEDED" if approved["meets_target"] and D(approved["net_cash_after_pending_refund_fees"])>0 and peak_fits("if_independent_proof_and_authorization_at_cutoff") else "CONDITIONAL_PATH_BLOCKED"
        fixed=audited.get("conditional_batch_pilot_audit")
        if fixed is not None:
            common[1]["fixed_design_audit"]=fixed
            by_id={r["id"]:r for r in body}
            by_id["acquisition"]["fixed_pilot_contact_schedule"]=fixed["contract"]["contact_schedule"]
            by_id["acquisition"]["no_release_modelled_acquisition_spend"]=fixed["scenarios"].get("threshold",{}).get("acquisition_spend")
            by_id["acquisition"]["assumed_booking_window_days"]=None
            by_id["batch_cutoff"].pop("conditional_dependency_if_above_preproof")
            by_id["batch_cutoff"]["required_evidence"]+=" Fixed pilot: no above-preproof commitment, even if deposits clear."
            by_id["batch_cutoff"]["maximum_fixed_pilot_committed_expense"]=fixed["contract"]["max_committed_expense"]
            by_id["batch_cutoff"].update(depends_on=[],
                resolution_rule="RECORD_CUTOFF_EVEN_IF_NOT_RUN_ZERO_DEPOSITS_OR_UNRECONCILED; NO_SUCCESS_PREREQUISITE",
                required_resolutions_by_cutoff_branch={
                    "NOT_RUN":["record_denied_missing_prerequisite_or_earlier_stop","record_no_actual_deposit_or_reconcile_any_incurred_expense"],
                    "CANCEL_OR_HOLD":["record_actual_retained_cleared_paid_units_or_none","do_not_commit_supplier","keep_full_refund_and_fee_obligations_cash_backed"],
                    "COMMIT_AUTHORIZED_FIXED_BATCH":["verify_actual_retained_cleared_paid_units_after_cancellations","verify_actual_supplier_terms_unrestricted_cash_and_preproof_capacity","verify_current_explicit_bounded_owner_authority"]},
                allowed_cutoff_decisions=["NOT_RUN","CANCEL_OR_HOLD","COMMIT_AUTHORIZED_FIXED_BATCH"],
                commit_rule="Only actual completed acquisition and matched cleared refundable deposits, verified retained supplier minimum, exact supplier terms, cash, all costs and reserves, no prior stop, and current explicit authorization within the original fixed pilot may permit commitment. If missing, cancel or hold and reconcile; never release escrow or proof.")
            by_id["accepted_delivery"]["conditional_dependency_on_cutoff_decision"]="COMMIT_AUTHORIZED_FIXED_BATCH"
            by_id["accepted_delivery"]["on_rejection"]="RECORD_REJECTED_DELIVERY; RETAIN_INCURRED_COST_AND_REFUND_REMAINING_DEPOSITS; NO_PAYOUT"
            by_id["payout_clearance"]["conditional_dependency_on_delivery_resolution"]="ACCEPTED"
            by_id["refund"]["required_refund_triggers"]=["CANCELLED_WITH_CLEARED_DEPOSITS","PARTIAL_CANCELLATION_WITH_CLEARED_DEPOSITS","REJECTED_DELIVERY_WITH_OUTSTANDING_DEPOSITS"]
            by_id["refund"]["trigger_rule"]="Resolve actual refund triggers irrespective of delivery success; if no deposit or cancellation, record none, not an invented refund. Keep any unresolved liability open; no new payment authority."
            by_id["proof_review"]["minimum_paid_delivered_cleared"]=fixed["contract"]["minimum_paid_delivered_cleared"]
            body.remove(by_id["cutoff_approval"])
            by_id["proof_review"]["conditional_review_day"]=fixed["contract"]["review_day"]
            by_id["proof_review"]["required_evidence"]=fixed["proof_rule"]
            by_id["proof_review"]["depends_on"]=[]
            by_id["proof_review"].pop("conditional_dependency_if_partial_refunds",None)
            by_id["proof_review"].pop("requires")
            by_id["proof_review"]["go_requires"]=proofs
            by_id["proof_review"]["allowed_review_decisions"]=["STOP_OR_HOLD","OBJECTIVE_MET_NO_FURTHER_COMMITMENT"]
            by_id["proof_review"]["go_rule"]="Only complete reconciled independently verified retained paid-unit threshold, accepted delivery, unrestricted cash and current objective may support a positive conclusion. No further batch, expansion or proof release is permitted by this review."
            by_id["proof_review"]["required_resolutions_by_cutoff_branch"]={
                "NOT_RUN":["record_denied_missing_prerequisite_or_earlier_stop","record_no_actual_cohort_or_reconcile_incurred_setup"],
                "COMMITTED":["accepted_delivery","payout_clearance","refund_if_applicable"],
                "CANCELLED":["refund_all_deposits_or_record_none","delivery_and_payout_not_applicable"],
                "REJECTED_DELIVERY":["refund_all_remaining_deposits","reconcile_nonrecoverable_supplier_costs","record_rejection_and_no_payout_no_proof"],
                "CENSORED_OR_UNRECONCILED":["record_missing_cutoff_acceptance_payout_or_refund","hold_new_commitments_and_reconcile_remaining_liabilities"]}
            by_id["proof_review"]["resolution_rule"]="RECORD_REVIEW_EVEN_IF_NOT_RUN_CANCELLED_OR_NO_PAYMENT; MARK_HOLD_ON_UNRECONCILED_LIABILITY; NO_SUCCESS_PREREQUISITE"
            by_id["payout_clearance"]["conditional_day"]=fixed["adverse_timeline"]["payout_day"]
            by_id["refund"]["conditional_cancellation_refund_day"]=fixed["adverse_timeline"]["full_refund_day"]
            by_id["refund"]["conditional_partial_refund_day"]=fixed["adverse_timeline"]["partial_refund_day"]
            by_id["refund"]["conditional_post_commitment_rejection_refund_day"]=fixed["adverse_timeline"]["post_commitment_rejection_refund_day"]
            outcome={"fixed_batch_threshold":{k:fixed["scenarios"]["threshold"][k] for k in metrics} if fixed["scenarios"] else None,
                     "fixed_batch_design_fits":fixed["fits"],"fixed_batch_objective_path_fits":fixed["objective_path_fits"],
                     "fixed_batch_delivery_rejection":{k:fixed["scenarios"]["delivery_rejection_after_commitment"][k] for k in metrics} if fixed["scenarios"] else None,
                     "generic_comparators_not_fixed_plan":outcome}
            status="CONDITIONAL_FEASIBLE_PENDING_EVIDENCE" if fixed["objective_path_fits"] else "CONDITIONAL_PATH_BLOCKED"
            if "owner_time" in fixed:
                common[1]["required_evidence"]+=" Independently verify complete disjoint dated owner work and all-outcome capacity for either cutoff branch, mixed clearances, per-unit and shared tasks, fixed review and reconciliation."
                outcome["fixed_batch_owner_time_fits"]=fixed["owner_time"]["fits"]
                outcome["fixed_batch_cash_design_fits"]=fixed["cash_design_fits"]
                by_id["proof_review"]["conditional_owner_final_review_minutes"]=fixed["owner_time"]["labor"]["final_review_minutes"]
        else:
            by_id={r["id"]:r for r in body}
            by_id["batch_cutoff"].update(depends_on=[],depends_on_any=[],
                resolution_rule="RECORD_CUTOFF_EVEN_IF_NOT_RUN_ZERO_DEPOSITS_OR_UNRECONCILED; NO_SUCCESS_PREREQUISITE",
                allowed_cutoff_decisions=["NOT_RUN","CANCEL_OR_HOLD","COMMIT_SEPARATELY_AUTHORIZED_BATCH"],
                required_resolutions_by_cutoff_branch={
                    "NOT_RUN":["record_denied_or_missing_prerequisite","record_no_actual_deposits_or_reconcile_incurred_expenses"],
                    "CANCEL_OR_HOLD":["record_retained_cleared_paid_units_or_none","do_not_commit_supplier","keep_refunds_and_fees_cash_backed"],
                    "COMMIT_SEPARATELY_AUTHORIZED_BATCH":["verify_actual_retained_cleared_unit_threshold","verify_supplier_terms_funding_all_costs_and_reserves","verify_fresh_independently_reviewed_bounded_plan_and_current_explicit_owner_authority"]},
                commit_rule="Record the dated cutoff regardless of success. No actual commitment authority in this unfixed comparator; any future commitment requires a separately reconstructed, independently reviewed bounded plan and explicit current authorization. If not run, below threshold or unresolved, cancel or hold and reconcile.",
                authorized_in_current_plan=False)
            by_id["accepted_delivery"].update(conditional_dependency_on_cutoff_decision="COMMIT_SEPARATELY_AUTHORIZED_BATCH",
                on_rejection="RECORD_REJECTED_DELIVERY; RETAIN_INCURRED_COST_AND_REFUND_REMAINING_DEPOSITS; NO_PAYOUT")
            if "payout_clearance" in by_id:
                by_id["payout_clearance"]["conditional_dependency_on_delivery_resolution"]="ACCEPTED"
            by_id["refund"].update(required_refund_triggers=["CANCELLED_WITH_CLEARED_DEPOSITS","PARTIAL_CANCELLATION_WITH_CLEARED_DEPOSITS","REJECTED_DELIVERY_WITH_OUTSTANDING_DEPOSITS"],
                trigger_rule="Resolve actual refund triggers irrespective of successful delivery. Record none if no deposits or cancellations; keep unresolved liabilities open. No new payment authority.")
            by_id["proof_review"].pop("requires")
            by_id["proof_review"].pop("conditional_dependency_if_partial_refunds",None)
            by_id["proof_review"].update(generic_terminal_resolution("batch",L["deadline"],review=True),go_requires=proofs)
    if peak:
        if batch_audit_result is not None and audited.get("conditional_batch_pilot_audit") is not None:
            outcome["fixed_batch_peak_funding_checks"]=audited["conditional_batch_pilot_audit"]["peak_funding_checks"]
        else:outcome["peak_funding_fits"]={k:v["fits"] for k,v in peak.items() if isinstance(v,dict) and "fits" in v}
    stages=common+body+[
        {"id":"reconcile","responsible_role":"plan owner and independent reviewer","depends_on":([] if batch_audit_result else ["fulfillment","clearance"]),
         "depends_on_any":(["payout_clearance" if "payout_contract" in batch else "accepted_delivery","refund"] if batch_audit_result else []),
         "day":L["deadline"],"required_evidence":"Reconcile actual accepted delivery or cancellation, cleared/earned cash, all outstanding obligations, expenses and objective result. Distinguish unpaid/refundable balances.","established":False}]
    if batch_audit_result is not None and audited.get("conditional_batch_pilot_audit") is not None:
        stages[-1]["depends_on"]=["proof_review"]
        stages[-1]["depends_on_any"]=[]
        stages[-1].update(resolution_rule="RECORD_DEADLINE_RESULT_EVEN_IF_NOT_RUN_CANCELLED_REJECTED_OR_UNRECONCILED; KEEP_OUTSTANDING_LIABILITIES_OPEN; NO_SUCCESS_PREREQUISITE",
            required_resolutions_by_review_branch={"STOP_OR_HOLD":["record_not_run_cancelled_rejected_or_incomplete_batch","reconcile_all_refunds_escrow_incurred_costs_and_remaining_liabilities"],
                "OBJECTIVE_MET_NO_FURTHER_COMMITMENT":["record_actual_current_objective_result","reconcile_all_incurred_obligations_no_new_batch"]})
    if batch_audit_result is None and pilot is not None:
        stages[-1].update(scalar_fixed_pilot_terminal_stages(pilot)["reconcile"])
    elif batch_audit_result is None or audited.get("conditional_batch_pilot_audit") is None:
        stages[-1].update(generic_terminal_resolution("scalar" if batch_audit_result is None else "batch",L["deadline"],review=False))
    return {"protocol":"gb1_conditional_operating_plan_v1","objective":goal,"status":status,
        "authority":"OPERATING DEPENDENCIES AND CONDITIONAL MILESTONES; NOT A VERIFIED COMMERCIAL PLAN",
        "roles_assigned":False,"stages":stages,"modeled_outcome":outcome,
        "next_action":"REVISE_TERMS_OR_STOP; NO UNAUTHORIZED COMMITMENT" if status=="CONDITIONAL_PATH_BLOCKED" else "VALIDATE EXACT LOCAL TERMS AND BOUNDED PILOT; NO UNAUTHORIZED COMMITMENT",
        "fallback":"If the predeclared trial, scope, cost, cash, capacity, timing or permissions fail, preserve evidence, stop new commitments and rerun the full audit on revised evidenced inputs. Do not assume better conversion or change owner constraints silently.",
        "execution_authorized":False,"commercially_supported":False}


def compare_conditional_approaches(items):
    # Independent alternatives; never add cash or rank unverified hypotheses
    # by fictional demand. Keep blocked cases alongside base-pass scenarios.
    rows=[];unmodelled=[]
    for a in items:
        p=a.get("conditional_operating_plan")
        if p:
            rows.append({"index":a["index"],"audit_verdict":a["verdict"],"status":p["status"],
                         "modeled_outcome":p["modeled_outcome"],"next_action":p["next_action"]})
        else:unmodelled.append({"index":a["index"],"verdict":a["verdict"]})
    return {"authority":"CONDITIONAL HYPOTHESES ONLY; NO COMMERCIAL RANKING",
            "audited_approaches":rows,"not_auditable":unmodelled,"selected_approach":None,
            "execution_authorized":False}


def structural_guidance(goal, proposals, claims, excluded, *, admitted_source_ids=()):
    """An objective-derived planning contract plus audit of Brain's supplied terms."""
    if excluded(goal["objective"],goal.get("category")) or FORBIDDEN.search(goal["objective"]+" "+goal.get("category","")):
        return {"verdict":"OUT_OF_SCOPE","reason":"Requested mechanism outside owner commercial scope."}
    missing_goal=[k for k in ("starting_cash","preproof_cap","target_kind") if goal.get(k) is None]
    goal_fields={'objective','target','cap','deadline_days','starting_cash','preproof_cap','target_kind','category','id','objective_scope','objective_funding_basis','owner_time_budget','peak_funding_contract'}
    unmodeled_goal_terms=sorted(set(goal)-goal_fields)
    scope_error=None
    if "objective_scope" in goal:
        try:validate_scope(goal["objective_scope"],objective=True)
        except ValueError as exc:scope_error=str(exc)
    base_goal={k:v for k,v in goal.items() if k not in missing_goal and not (scope_error and k=="objective_scope") and k!="objective_funding_basis"}
    try:
        L=contract(base_goal)
    except (ValueError,InvalidOperation,TypeError,KeyError,OverflowError) as exc:
        # The core contract failed: do not synthesize usable amounts or audit
        # any proposal. Retain the raw declarations separately for correction.
        # Candidate evidence/routing remains independent of this objective.
        error = str(exc) if not isinstance(exc,InvalidOperation) else "invalid numeric objective declaration"
        return {"role":"GB1_STRUCTURAL_PLANNING_INTELLIGENCE",
                "objective_contract":{"target":None,"target_kind":None,"spending_cap":None,
                    "deadline_days":None,"starting_cash":None,"preproof_cap":None,"scope":None,
                    "funding_basis":{"status":"INVALID_OBJECTIVE_CORE","verified":False}},
                "objective_core_error":error,"objective_scope_error":scope_error,
                "declared_objective":dict(goal),"missing_objective_inputs":missing_goal,
                "unmodeled_goal_terms":unmodeled_goal_terms,"required_inputs":STRUCTURAL_INPUTS,
                "proposals":[],"verdict":"INVALID_OBJECTIVE_CORE",
                "execution_authorized":False,"commercially_supported":False,
                "next_actor":"Resolve the invalid core objective contract before any objective-specific calculation."}
    funding_error=None
    if "objective_funding_basis" in goal:
        try:
            L=contract(dict(base_goal,objective_funding_basis=goal["objective_funding_basis"]))
        except (ValueError,InvalidOperation,TypeError,KeyError) as exc:
            funding_error=str(exc)
    peak_error=None;peak_terms=None
    try:peak_terms=peak_funding_terms(goal,L)
    except (ValueError,InvalidOperation,TypeError,KeyError) as exc:peak_error=str(exc)
    if peak_terms is not None:L["peak_funding"]=peak_terms
    time_error=None;time_budget=None
    if "owner_time_budget" in goal:
        try:time_budget=owner_time_terms(goal["owner_time_budget"],L["deadline"])
        except (ValueError,InvalidOperation,TypeError,KeyError) as exc:time_error=str(exc)
    result={"role":"GB1_STRUCTURAL_PLANNING_INTELLIGENCE",
        "objective_contract":{"target":str(L["target"]),"target_kind":goal.get("target_kind"),"spending_cap":None if funding_error else str(L["cap"]),"deadline_days":L["deadline"],
            "starting_cash":str(L["cash"]) if not (L["default_cash"] or funding_error) else None,
            "preproof_cap":str(L["preproof"]) if not (L["default_preproof"] or funding_error) else None,"scope":L["scope"],
            "owner_time_budget":time_budget,"peak_funding_contract":peak_terms,
            "funding_basis":{"status":"INVALID_OBJECTIVE_FUNDING_BASIS","verified":False,"error":funding_error} if funding_error else L["funding"]},
        "missing_objective_inputs":missing_goal,
        "unmodeled_goal_terms":unmodeled_goal_terms,
        "required_inputs":STRUCTURAL_INPUTS,
        "structural_constraints":[
            {"id":"unit_economics","condition":"ordinary net direct unit cash = price * (1 - fee_rate) - cost_per_sale; subtract all eligible paid contact attempts and fixed costs separately; explicit payer routes additionally distinguish vendor-borne expense and outstanding advance principal from own fees"},
            {"id":"target","condition":"net-cash target must cover fixed, unit and attempted-contact expenses; backward sales counts are necessary bounds at assumed conversion, not an authorization; collections target requires ceil(target / price)"},
            {"id":"acquisition","condition":"required paid conversion >= required settled sales / reachable eligible prospects before deadline; never substitute replies for paid orders"},
            {"id":"capacity","condition":"settled sales bounded by eligible prospects, fulfillment capacity, reachable demand and spending cap"},
            {"id":"timing","condition":"setup + contact-to-sale + sale-to-cleared-cash must fit deadline; count cleared receipts only"},
            {"id":"liquidity","condition":"setup and prepayment obligations must fit preproof cap and accessible cash; supplier commitments must have cleared funds or authorized working cash"},
            {"id":"provenance","condition":"each commercially material number needs matching evidence or explicit hypothesis; a source fact does not prove paid demand"},
            {"id":"readiness","condition":"unverified permissions, dependencies, price, paid demand, capacity or settlement cannot authorize execution"}],
        "proposals":[],"verdict":"INVALID_OBJECTIVE_PEAK_FUNDING" if peak_error else "INVALID_OWNER_TIME_BUDGET" if time_error else "INVALID_OBJECTIVE_FUNDING_BASIS" if funding_error else "INVALID_OBJECTIVE_SCOPE" if scope_error else "UNMODELED_OBJECTIVE_TERMS" if unmodeled_goal_terms else "MISSING_OBJECTIVE_INPUTS" if missing_goal else "STRUCTURAL_GUIDANCE_READY",
        "execution_authorized":False,"commercially_supported":False,
        "next_actor":"Brain supplies its own candidate terms; GB1 computes required thresholds and identifies exact structural failures."}
    result["optional_preproof_work_contract"] = PREPROOF_WORK_FIELDS
    from work_at_risk_timeline import FIELDS as DATED_WORK_FIELDS
    result["optional_dated_work_contract"] = DATED_WORK_FIELDS
    result["optional_batch_contract"] = BATCH_FIELDS
    result["optional_batch_partial_refund_contract"] = PARTIAL_REFUND_FIELDS
    result["optional_batch_payout_contract"] = PAYOUT_FIELDS
    result["optional_acquisition_terms"] = ACQUISITION_FIELDS
    result["optional_standing_terms"] = STANDING_FIELDS
    result["optional_recurring_contract"] = RECURRING_FIELDS
    result["optional_objective_scope"] = OBJECTIVE_SCOPE_FIELDS
    result["optional_local_scope"] = LOCAL_SCOPE_FIELDS
    result["optional_delivery_contract"] = DELIVERY_FIELDS
    result["optional_payer_route_contract"] = PAYER_ROUTE_FIELDS
    result["optional_pilot_design_contract"] = PILOT_FIELDS
    result["objective_scope_error"] = scope_error
    result["optional_objective_funding_basis"] = OBJECTIVE_FUNDING_FIELDS
    result["objective_funding_basis_error"] = funding_error
    result["optional_owner_time_budget"]=OWNER_TIME_FIELDS
    result["optional_owner_labor_terms"]=OWNER_LABOR_FIELDS
    result["owner_time_budget_error"]=time_error
    result["optional_peak_funding_contract"]=PEAK_FUNDING_FIELDS
    result["objective_peak_funding_error"]=peak_error
    if scope_error or funding_error or time_error or peak_error:return result
    if proposals is None:return result
    if not isinstance(proposals,list):raise ValueError("Brain proposals must be a list")
    if unmodeled_goal_terms:return result
    # A bounded work-at-risk envelope is useful even when the owner has not
    # supplied opening funding; never make the default cash a backing claim.
    if missing_goal:
        for index,raw in enumerate(proposals):
            if not isinstance(raw,dict) or "preproof_work_contract" not in raw:continue
            one={"index":index,"commercially_supported":False,"execution_authorized":False,"objective_funding_basis":L["funding"]}
            try:
                one.update(preproof_work_diagnostic(raw,L,time_budget,goal=goal))
            except (ValueError,KeyError,InvalidOperation,TypeError,OverflowError) as exc:
                one.update(verdict="INVALID",reason=str(exc))
            result["proposals"].append(one)
        return result
    evidence={k:v for k,v in claims.items() if not excluded(v.get("url"),v.get("quote"),v.get("statement"))}
    for index,raw in enumerate(proposals):
        one={"index":index,"commercially_supported":False,"execution_authorized":False,"objective_funding_basis":L["funding"]}
        try:
            if not isinstance(raw,dict):raise ValueError("proposal not an object")
            if "preproof_work_contract" in raw:
                # This distinct structure cannot be silently projected into
                # scalar/batch/renewal successful-sale arithmetic.
                one.update(preproof_work_diagnostic(raw,L,time_budget,goal=goal))
                result["proposals"].append(one);continue
            missing=[k for k in (*FIELDS,*STRUCTURAL_INPUTS) if k not in raw or raw[k] is None]
            if missing:
                one.update(verdict="MISSING_INPUTS",missing=missing);result["proposals"].append(one);continue
            # An extra financial or operational term must not disappear from
            # the audit. A conditional batch commitment, tax, deposit, or
            # other obligation can otherwise produce a falsely passing ledger.
            # GB1 cannot assume its effect: Brain must normalize the term into
            # supported inputs when economically equivalent or obtain a model
            # that explicitly covers it. Other proposals remain independent.
            unknown=sorted(set(raw)-set((*FIELDS,*STRUCTURAL_INPUTS,"evidence_ids","id","batch_contract","recurring_contract",*ACQUISITION_FIELDS,*STANDING_FIELDS,*LOCAL_SCOPE_FIELDS,*DELIVERY_FIELDS,*OWNER_LABOR_FIELDS,*PILOT_FIELDS,*PAYER_ROUTE_FIELDS)))
            if unknown:
                one.update(verdict="UNMODELED_TERMS",unmodeled_terms=unknown,
                           reason="Proposal includes terms outside this cash model; normalize only when economically equivalent, otherwise require explicit structural support before relying on the audit.")
                result["proposals"].append(one);continue
            scoped=scope_match(L,raw)
            one["scope_contract"]=scoped
            if scoped["status"] not in ("UNSCOPED_CONDITIONAL_ONLY","ASSERTED_SCOPE_MATCH_NOT_VERIFIED"):
                one.update(verdict=scoped["status"],reason="Financial terms must use one explicitly matched currency, market and reference date; scope mismatch is not a comparable monetary calculation.")
                result["proposals"].append(one);continue
            if "payer_route_contract" in raw:
                p=candidate(raw,evidence,excluded,allow_payer_route=True,allow_payer_owner_labor=time_budget is not None)
                labor=None
                if time_budget is not None or "owner_labor_contract" in raw:
                    if time_budget is None or "owner_labor_contract" not in raw or "pilot_design_contract" not in raw:
                        raise ValueError("payer owner time requires matched budget and exact fixed pilot with all owner work")
                    labor=payer_owner_labor_terms(raw["owner_labor_contract"],L,p["payer_route_contract"]["route"],adverse="payer_adverse_contract" in p)
                if "pilot_design_contract" in raw and raw["pilot_design_contract"] is None:
                    raise ValueError("fixed payer route pilot must be explicit, not null")
                one.update(verdict="PAYER_ROUTE_CONDITIONAL_AUDIT_NOT_FIT_VERIFIED",
                           conditional_payer_route_audit=payer_route_audit(p,L,peak_terms,pilot=raw.get("pilot_design_contract"),budget=time_budget,labor=labor),
                           plan_defensibility={"status":"NOT_PROVEN","independent_review":"NOT_ESTABLISHED","numeric_evidence_binding":"NOT_ESTABLISHED"})
                result["proposals"].append(one);continue
            labor=None
            if time_budget is not None or "owner_labor_contract" in raw:
                if time_budget is None or "owner_labor_contract" not in raw:
                    raise ValueError("matched objective owner time budget and complete labor contract required")
                if "recurring_contract" in raw:
                    if "batch_contract" in raw or "delivery_contract" in raw or "pilot_design_contract" not in raw:
                        raise ValueError("owner labor for recurring requires fixed cohort and dated reviews, not generic or overlapping model")
                elif "batch_contract" in raw:
                    if "delivery_contract" in raw or "pilot_design_contract" not in raw or not set(ACQUISITION_FIELDS)<=set(raw):
                        raise ValueError("owner labor requires exact fixed joint cohort, not generic or overlapping model")
                    labor=batch_owner_labor_terms(raw["owner_labor_contract"],L)
                else:
                    if "delivery_contract" not in raw or not set(ACQUISITION_FIELDS)<=set(raw):
                        raise ValueError("owner labor requires explicit scalar delivery or exact fixed cohort")
                    labor=owner_labor_terms(raw["owner_labor_contract"],L)
            if "delivery_contract" in raw and ("batch_contract" in raw or "recurring_contract" in raw):
                raise ValueError("scalar delivery cannot overlap batch or recurring cash structures")
            if "recurring_contract" in raw:
                if "batch_contract" in raw:raise ValueError("combined batch and recurring obligations require an explicit joint cash model")
                p=candidate({k:v for k,v in raw.items() if k!="recurring_contract"},evidence,excluded)
                r=recurring_terms(raw["recurring_contract"],p,L)
                one.update(verdict="RECURRING_CONDITIONAL_AUDIT_NOT_FIT_VERIFIED",
                           conditional_recurring_audit=recurring_audit(p,L,r),
                           plan_defensibility={"status":"NOT_PROVEN","numeric_evidence_binding":"NOT_ESTABLISHED","independent_review":"NOT_ESTABLISHED"})
                attach_peak_funding(peak_terms,L,one,p)
                if "pilot_design_contract" in raw:
                    if time_budget is not None:labor=recurring_owner_labor_terms(raw["owner_labor_contract"],L,r)
                    one["conditional_recurring_pilot_audit"]=recurring_pilot_design_audit(p,L,r,raw["pilot_design_contract"],budget=time_budget,labor=labor)
                one["conditional_operating_plan"]=conditional_operating_plan(goal,p,L,one,recurring=r)
                result["proposals"].append(one);continue
            if "batch_contract" in raw:
                p=candidate({k:v for k,v in raw.items() if k!="batch_contract"},evidence,excluded)
                b=batch_terms(raw["batch_contract"],p,L)
                fixed=batch_pilot_design_audit(p,L,b,raw["pilot_design_contract"],budget=time_budget,labor=labor) if "pilot_design_contract" in raw else None
                one.update(verdict="BATCH_CONDITIONAL_AUDIT_NOT_FIT_VERIFIED",
                           conditional_batch_audit=batch_audit(p,L,b),
                           plan_defensibility={"status":"NOT_PROVEN","numeric_evidence_binding":"NOT_ESTABLISHED","independent_review":"NOT_ESTABLISHED"})
                attach_peak_funding(peak_terms,L,one,p,b)
                if fixed is not None:
                    one["conditional_batch_pilot_audit"]=fixed
                one["conditional_operating_plan"]=conditional_operating_plan(goal,p,L,one,batch=b)
                result["proposals"].append(one);continue
            p=candidate(raw,evidence,excluded)
            traced_cash=read(p,L,trace=True)
            base={k:v for k,v in traced_cash.items() if k!="cash_events"}
            review=commercial_review(p,L,base)
            unadmitted=sorted(set(p['evidence_ids'])-set(admitted_source_ids))
            if unadmitted:
                review['flags'].append({'code':'UNADMITTED_CONTEXT_REFERENCE','evidence_ids':unadmitted,'reason':'Historical source IDs lack verified exact-quote admission and cannot support this proposal.'})
            conversion=review["conversion_requirements"]
            conversion["rate_provenance"]="BRAIN_SUPPLIED_ASSUMPTION_NOT_OBSERVED"
            stress=read(variant(p,'stress'),L,trace=labor is not None)
            required_proof={
                'transaction_identity':'One specific payer, independent collecting operator, deliverable, supplier and transaction geography; no cross-market benchmark treated as quote.',
                'net_cash':'Offer-specific cleared receipts, supplier cost, fees, refunds, taxes and other incurred costs.',
                'acquisition':'Reachable unique eligible buyers through the specified channel, paid conversion with matching offer, price, denominator and date.',
                'capacity':'Actual supplier commitment and owner fulfillment capacity, including setup and delivery dates.',
                'cash_sequence':'Actual processor/clearing and supplier commitment terms, deposits/holds and peak available working cash.',
                'opening_funding':'Independently verify the opening objective/project/currency/date, remaining incremental target, original cumulative spending and preproof caps, prior paid expenses and disjoint existing reservations/obligations, actual deployable cash, and no double counting with the new plan. Unreconciled legacy terms cannot establish this proof.',
                'permissions_and_risk':'Required permissions, contracts, refunds, liability and failure obligations; unresolved obligations cannot be silently normalized.',
                'validation_stop_go':'Bounded preproof experiment, measurable threshold, deadline, failure trigger and safe stop before spending or committing beyond proof.',
                'adversarial_review':'Independent challenge of all assumptions jointly for this exact objective and transaction; resolve contradictory evidence.'
            }
            one.update(verdict="CONDITIONAL_ARITHMETIC_PASS" if base["meets_target"] and not review["flags"] else "STRUCTURAL_CORRECTION_REQUIRED",
                supplied_terms={k:str(p[k]) if isinstance(p[k],D) else p[k] for k in (*FIELDS,*STRUCTURAL_INPUTS,*ACQUISITION_FIELDS,*STANDING_FIELDS,*LOCAL_SCOPE_FIELDS,*DELIVERY_FIELDS) if k in p},
                conditional_cash=base,required_thresholds=backward_requirements(p,L,base),
                conditional_execution_sequence=conditional_execution_sequence(p,L,traced_cash),
                simultaneous_stress={'authority':'CONDITIONAL_SENSITIVITY_NOT_MARKET_FORECAST','cash':stress},
                plan_defensibility={'status':'NOT_PROVEN','required_receipts':{k:{'requirement':v,'verified':False} for k,v in required_proof.items()},'numeric_evidence_binding':'NOT_ESTABLISHED','independent_review':'NOT_ESTABLISHED',
                                     'source_context':{'admitted_reference_ids':sorted(set(p['evidence_ids'])-set(unadmitted)),'unadmitted_reference_ids':unadmitted,'authority':'CONTEXT_ONLY_NOT_OFFER_SPECIFIC_NUMERIC_PROOF'}},
                conversion_requirements=conversion,flags=review["flags"],
                evidence_required={**STRUCTURAL_INPUTS,**ACQUISITION_FIELDS,**STANDING_FIELDS,**LOCAL_SCOPE_FIELDS,**DELIVERY_FIELDS},
                evidence_status="UNVERIFIED_BRAIN_INPUTS; retained source IDs are context only")
            if "delivery_contract" in p:
                delayed=read(p,L,trace=True,allow_assumed_proof_release=False,
                    clearance_delay=p["delivery_contract"]["late_clearance_sensitivity_days"])
                one["late_clearance_sensitivity"]={"authority":"CONDITIONAL NO-PROOF-RELEASE; BOOKINGS USE SUPPLIED PLANNED DATES, CLEARANCE DELAYED AFTER COMMITMENT","cash":delayed}
            if labor is not None:
                seq=one["conditional_execution_sequence"];late=one["late_clearance_sensitivity"]["cash"]
                strict=seq["no_proof_release"]
                stress_events=stress.pop("cash_events")
                schedule={"base":owner_time_read(time_budget,labor,traced_cash["cash_events"],base),
                          "no_proof_release":owner_time_read(time_budget,labor,strict["cash_events"],strict["cash"]),
                          "stress":owner_time_read(time_budget,labor,stress_events,stress),
                          "late_clearance_no_release":owner_time_read(time_budget,labor,late["cash_events"],late)}
                one["conditional_owner_time_audit"]={"budget":time_budget,"labor":labor,**schedule,"verified":False}
                seq["target_reachable_under_assumed_terms_without_release"]=strict["cash"]["meets_target"] and schedule["no_proof_release"]["fits"]
                seq["proof_gate"]["go_requires"].append("Verify complete dated owner workload and net remaining total/day/explicit fixed-week capacity before any workload or commitment.")
                seq["proof_gate"]["stop"] += " Stop or revise when the owner time schedule cannot fit; no assumed extra labor."
                one["supplied_terms"]["owner_labor_contract"]=labor
                one["evidence_required"].update(OWNER_LABOR_FIELDS)
                one["plan_defensibility"]["required_receipts"]["owner_time"]={"requirement":"Authenticate remaining owner time, dated net availability, exact fixed-week boundary and remaining capacity if specified, all fixed and per-event owner labor, no overlapping commitments, and actual ability to complete the exact schedule including failed attempts and pending work.","verified":False}
                if not schedule["base"]["fits"]:
                    one["verdict"]="STRUCTURAL_CORRECTION_REQUIRED"
                    one["flags"].append({"code":"OWNER_TIME_SCHEDULE_EXCEEDS_BUDGET_OR_LEAVES_WORK","reason":"Cash-feasible schedule is not owner-time feasible; revise dated workload or terms without relaxing owner constraints."})
            attach_peak_funding(peak_terms,L,one,p)
            if "pilot_design_contract" in raw:
                attach_pilot_design(p,L,raw["pilot_design_contract"],one,budget=time_budget,labor=labor)
            one["conditional_operating_plan"]=conditional_operating_plan(goal,p,L,one)
        except (ValueError,KeyError,InvalidOperation,TypeError,OverflowError) as exc:
            one.update(verdict="INVALID",reason=str(exc))
        result["proposals"].append(one)
    result["verdict"]="STRUCTURAL_AUDIT_COMPLETE"
    result["conditional_approach_comparison"]=compare_conditional_approaches(result["proposals"])
    return result
