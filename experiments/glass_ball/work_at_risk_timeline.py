"""Ordered, conditional work-at-risk audit. No payment, selection or authority.

Uses GB1's reconciled objective limits and existing funding/capacity checks.
This is a deliberately bounded ledger: one full capture, one net payout,
optional full refund per intake; no instalments, disputes, credit or actual
observations. Other terms must be modeled explicitly before relying on it.
"""
import re

SCOPE = "ORDERED_INTAKE_WORK_ACCEPTANCE_CAPTURE_CLEARANCE_FULL_REFUND_AND_CLOSURE"
FIELDS = {"scope": SCOPE,
          "minimum_paid_amount_per_order": "Declared gross minimum qualifying payment for each distinct payer, in the objective currency.",
          "capture_proof_deadline_day": "Declared latest qualifying capture day; bank clearance may be later and never itself grants authorization.",
          "events": "Strictly ordered day/sequence, owner minutes and exact disjoint action fields; intake precedes work and approval; capture is not payout; closure explicitly ends all rights and retained obligations. No event is an actual receipt or permission."}

COMMON = {"day", "sequence", "owner_minutes", "kind"}
ACTIONS = {
    "FIXED_SPEND": {"amount"}, "OTHER_SPEND": {"amount"},
    "INTAKE": {"order_id","payer_id","price","work_ceiling","revision_round_limit",
               "revision_cost_ceiling","fee_ceiling","close_not_before_day"},
    "WORK_SPEND": {"order_id","amount"}, "ACCEPT": {"order_id"},
    "CAPTURE": {"order_id","amount","fee"}, "PAYOUT": {"order_id","amount"},
    "REFUND": {"order_id","amount"}, "REVISION_SPEND": {"order_id","amount"},
    "CLOSE": {"order_id"},
}


def audit_timeline(raw, terms, envelope, L, budget=None, *, standing=None):
    # Lazy import avoids creating a second funding/capacity contract.
    from decimal import Decimal
    from planning import num, integer, ZERO, peak_funding_path_check, owner_capacity_read
    if not isinstance(raw,dict) or set(raw)!=set(FIELDS) or raw["scope"]!=SCOPE:
        raise ValueError("exact separate dated work-at-risk contract required")
    rows=raw["events"]
    if not isinstance(rows,list) or len(rows)>2000:
        raise ValueError("bounded ordered dated work events required (at most 2000 in this diagnostic)")
    base_names=("fixed_preproof_spend","maximum_attempted_intakes","draft_cost_per_attempt",
                "review_cost_per_attempt","revision_round_limit","revision_cost_per_round","payment_fee_per_paid_order")
    basis_missing=[k for k in base_names if terms[k] is None]
    if terms["revision_scope"]!="BOUNDED":basis_missing.append("finite_revision_obligation")
    if basis_missing:
        return {"protocol":"gb1_dated_work_audit_v1","status":"HOLD_INCOMPLETE_OR_UNBOUNDED_TIMELINE_BASIS",
                "missing":basis_missing,"execution_authorized":False,"actual_observations":False}
    proof=integer(terms["minimum_paid_orders"],"minimum proof orders")
    payment_floor=num(raw["minimum_paid_amount_per_order"],"minimum qualifying paid amount")
    cutoff=integer(raw["capture_proof_deadline_day"],"proof capture deadline")
    if not payment_floor or cutoff>L["deadline"]:
        raise ValueError("positive qualifying payment floor and proof capture deadline within objective required")
    fixed=num(terms["fixed_preproof_spend"],"fixed preproof spend")
    max_attempts=integer(terms["maximum_attempted_intakes"],"maximum preproof attempts")
    work_max=num(terms["draft_cost_per_attempt"],"draft cost")+num(terms["review_cost_per_attempt"],"review cost")
    rounds_max=integer(terms["revision_round_limit"],"revision limit")
    round_cost_max=num(terms["revision_cost_per_round"],"revision cost")
    fee_max=num(terms["payment_fee_per_paid_order"],"fee ceiling")
    paid=bank=captured=refunded=gross_cleared=ZERO
    orders={};trace=[];violations=[];prior_day=-1;prior_seq=0
    first_capture=first_clear=None;reversals=[];pre_attempts=0
    usage=[0]*(L["deadline"]+1);post_minutes=0;post_usage={}
    # Every disjoint noncancellable obligation is cash-backed from day zero.
    pre_peak=peak_expense=peak_cash=fixed+(standing.activate() if standing is not None else ZERO)
    standing_trace=[]

    def payers(clear=False):
        return {o["payer"] for o in orders.values() if o["captured"] and not o["refunded"] and o["price"]>=payment_floor
                and o["capture_day"]<=cutoff and (not clear or o["payout"])}
    def snapshot():
        # Expense and liquidity differ: captured fees are expense already,
        # but the escrowed gross is not deployable. Reserve just the fee
        # before payout or the full possible refund after payout until close.
        outstanding=fixed+(standing.reserve if standing is not None else ZERO);refund_hold=ZERO
        for o in orders.values():
            if o["closed"]:continue
            outstanding+=o["work_remaining"]+o["rounds_remaining"]*o["round_cost"]+o["fee_remaining"]
            if o["captured"] and not o["refunded"]:
                refund_hold+=o["price"] if o["payout"] else o["fee"]
        # Gross cleared net of *cleared* refunds (never subtract uncaptured
        # or never-cleared payment from collected gross).
        cleared_net=gross_cleared-sum((o["price"] for o in orders.values() if o["payout"] and o["refunded"]),ZERO)
        return {**(standing.report() if standing is not None else {}),"bank_cash_delta":str(bank),"cumulative_expense":str(paid),
                "retained_expense_commitments":str(outstanding),"committed_expense":str(paid+outstanding),
                "retained_refund_cash_reserve":str(refund_hold),"net_bank_after_all_retained_reserves":str(bank-outstanding-refund_hold),
                "net_captured_after_refunds":str(captured-refunded),"gross_cleared_net_refunds":str(cleared_net),
                "captured_distinct_unrefunded_payers":len(payers()),"cleared_distinct_unrefunded_payers":len(payers(True)),
                "open_intakes":sorted(k for k,o in orders.items() if not o["closed"]),
                "fixed_reserve_remaining":str(fixed),
                "required_opening_cash":str(max(ZERO,outstanding+refund_hold-bank))}
    deadline_snapshot=snapshot()

    def pay_standing_through(day):
        nonlocal paid,bank,deadline_snapshot
        if standing is None:return
        for due,row,amount in standing.payments_through(min(day,L["deadline"])):
            paid+=amount;bank-=amount
            # Payment converts a reserved liability into expense: committed
            # expense and required opening cash are unchanged. These are
            # generated contractual debits, not declared intake events.
            deadline_snapshot=snapshot()
            standing_trace.append({"day":due,"standing_payment_id":row["id"],"amount":str(amount),
                **deadline_snapshot})

    def identity(value):
        if not isinstance(value,str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,240}",value):
            raise ValueError("explicit bounded order and payer IDs required")
        return value.casefold()
    def fail(text):raise ValueError(text)
    for row in rows:
        if not isinstance(row,dict) or not isinstance(row.get("kind"),str) or row["kind"] not in ACTIONS:
            fail("unknown work timeline action")
        kind=row["kind"]
        if set(row)!=COMMON|ACTIONS[kind]:fail("exact dated "+kind+" event fields required")
        if any(row[k] is None for k in ("day","sequence","owner_minutes")):
            fail("explicit event day, order and owner workload required; date-only archives are not ordered authority")
        day=integer(row["day"],"event day");seq=integer(row["sequence"],"event sequence")
        minutes=integer(row["owner_minutes"],"owner minutes")
        if day<prior_day or seq<=prior_seq or day>L["deadline"]+3660:
            fail("explicit strictly increasing event sequence and chronological days required")
        if minutes>1440:fail("one person's event minutes exceed a day")
        pay_standing_through(day)
        prior_day,prior_seq=day,seq
        loc={"day":day,"sequence":seq}
        before_clear=len(payers(True))>=proof
        if kind in ("OTHER_SPEND","INTAKE") and day>L["deadline"]:
            fail("new intake or unsupported new expense after objective deadline")
        if kind=="FIXED_SPEND":
            amount=num(row["amount"],"fixed spend")
            if amount>fixed:fail("fixed payment exceeds reserved fixed cost")
            fixed-=amount;paid+=amount;bank-=amount
        elif kind=="OTHER_SPEND":
            amount=num(row["amount"],"separate immediate expense")
            paid+=amount;bank-=amount
            # The modeled payment threshold never grants actual release of
            # the separately declared preproof expense contract.
            violations.append(dict(loc,reason=("UNDECLARED_OTHER_SPEND_WITHOUT_PROOF_RELEASE" if before_clear
                                               else "UNDECLARED_OTHER_SPEND_BEFORE_CLEARED_THRESHOLD")))
        elif kind=="INTAKE":
            oid=identity(row["order_id"]);payer=identity(row["payer_id"])
            if oid in orders:fail("duplicate intake ID")
            price=num(row["price"],"order price");work=num(row["work_ceiling"],"work ceiling")
            rounds=integer(row["revision_round_limit"],"revision rounds")
            round_cost=num(row["revision_cost_ceiling"],"revision cost");fee=num(row["fee_ceiling"],"fee ceiling")
            closing=integer(row["close_not_before_day"],"earliest contractual closure")
            if not price or fee>price or rounds>1000000 or not day<=closing<=L["deadline"]+3660:
                fail("invalid bounded intake obligation")
            # Count the conditional threshold path separately, but keep
            # every attempted intake within the original contract while no
            # actual proof release exists. Closed/refunded orders still count.
            out_of_terms=(work>work_max or rounds>rounds_max or round_cost>round_cost_max or fee>fee_max)
            if not before_clear:
                pre_attempts+=1
            if not before_clear and (pre_attempts>max_attempts or out_of_terms):
                violations.append(dict(loc,reason="INTAKE_EXCEEDS_DECLARED_PREPROOF_BOUND"))
            elif len(orders)+1>max_attempts or out_of_terms:
                violations.append(dict(loc,reason="INTAKE_EXCEEDS_DECLARED_BOUND_WITHOUT_PROOF_RELEASE"))
            orders[oid]={"payer":payer,"price":price,"work_remaining":work,"rounds_remaining":rounds,
                         "round_cost":round_cost,"fee_remaining":fee,"close_day":closing,
                         "accepted":False,"captured":False,"payout":False,"refunded":False,
                         "closed":False,"fee":ZERO,"capture_day":None}
        else:
            oid=identity(row["order_id"])
            if oid not in orders or orders[oid]["closed"]:fail(kind+" requires prior open intake")
            o=orders[oid]
            if kind=="WORK_SPEND":
                amount=num(row["amount"],"work payment")
                if amount>o["work_remaining"]:fail("work exceeds committed ceiling")
                o["work_remaining"]-=amount;paid+=amount;bank-=amount
            elif kind=="ACCEPT":
                if o["accepted"]:fail("duplicate acceptance")
                o["accepted"]=True
            elif kind=="CAPTURE":
                amount=num(row["amount"],"capture");fee=num(row["fee"],"processor fee")
                if not o["accepted"] or o["captured"] or amount!=o["price"] or fee>o["fee_remaining"]:
                    fail("full capture requires prior acceptance, exact price and reserved fee")
                o["captured"]=True;o["capture_day"]=day;o["fee"]=fee;o["fee_remaining"]=ZERO
                # Processor withholds fee; no bank movement at capture.
                captured+=amount;paid+=fee
            elif kind=="PAYOUT":
                amount=num(row["amount"],"net bank payout")
                if not o["captured"] or o["payout"] or o["refunded"] or amount!=o["price"]-o["fee"]:
                    fail("single payout requires captured unrefunded order and exact net amount")
                o["payout"]=True;gross_cleared+=o["price"];bank+=amount
            elif kind=="REFUND":
                amount=num(row["amount"],"full refund")
                if not o["captured"] or o["refunded"] or amount!=o["price"]:
                    fail("single full refund requires captured order and exact gross amount")
                # If processor still holds gross minus fee, only the retained
                # fee needs a bank debit. If already paid out, debit full gross.
                bank-=amount if o["payout"] else o["fee"]
                o["refunded"]=True;refunded+=amount
            elif kind=="REVISION_SPEND":
                amount=num(row["amount"],"revision payment")
                if not o["accepted"] or not o["rounds_remaining"] or amount>o["round_cost"]:
                    fail("revision requires accepted work and remaining bounded round")
                o["rounds_remaining"]-=1;paid+=amount;bank-=amount
            elif kind=="CLOSE":
                if day<o["close_day"] or (o["captured"] and not(o["payout"] or o["refunded"])):
                    fail("closure before contractual boundary or unresolved processor funds")
                # Caller declares contractual closure of ALL remaining
                # payment/expense/revision/refund rights, not inferred from
                # a refusal, elapsed deadline, processor collection or refund.
                o["closed"]=True
        after_capture=len(payers())>=proof;after_clear=len(payers(True))>=proof
        if after_capture and first_capture is None:first_capture=loc
        if after_clear and first_clear is None:first_clear=loc
        if before_clear and not after_clear:reversals.append(loc)
        snap=snapshot()
        exposure=num(snap["committed_expense"],"committed expense")
        need=num(snap["required_opening_cash"],"required opening cash")
        peak_expense=max(peak_expense,exposure);peak_cash=max(peak_cash,need)
        # Count the event establishing the hypothetical threshold against
        # the old limit; reversal reactivates it. Never authorize release.
        if not before_clear or not after_clear:pre_peak=max(pre_peak,exposure)
        if day<=L["deadline"]:
            usage[day]+=minutes;deadline_snapshot=snap
        else:
            post_minutes+=minutes
            if minutes:post_usage[day]=post_usage.get(day,0)+minutes
        trace.append(dict(loc,kind=kind,order_id=row.get("order_id"),
                          open_intake_count=len(snap["open_intakes"]),**{k:v for k,v in snap.items() if k!="open_intakes"}))
    pay_standing_through(L["deadline"])
    final=snapshot()
    def check(value,limit):return None if limit is None else value<=limit
    pre_cap=None if L["default_preproof"] else L["preproof"]
    opening=None if L["default_cash"] else L["cash"]
    before_fits=check(pre_peak,pre_cap);strict_fits=check(peak_expense,pre_cap)
    total_fits=peak_expense<=L["cap"];cash_fits=check(peak_cash,opening)
    peak=peak_funding_path_check(L["peak_funding"],peak_cash) if L.get("peak_funding") else None
    capacity=owner_capacity_read(budget,usage,0,0) if budget else None
    # The owner budget ends at the objective deadline. Later required
    # reconciliation is a retained workload with unknown availability,
    # not a demonstrated breach of the declared earlier window. A single
    # owner still cannot perform more than 1440 minutes on any one day.
    physical=[{"day":day,"minutes":minutes} for day,minutes in enumerate(usage) if minutes>1440]
    physical.extend({"day":day,"minutes":minutes} for day,minutes in sorted(post_usage.items()) if minutes>1440)
    owner_fits=(False if physical or (capacity is not None and not capacity["fits"])
                else None if capacity is None or post_minutes else True)
    later_info={}
    if post_minutes:
        later_info["postdeadline_owner_capacity"]={
            "status":"PHYSICAL_DAY_LIMIT_EXCEEDED" if any(r["day"]>L["deadline"] for r in physical)
                     else "UNRESOLVED_OUTSIDE_DECLARED_WINDOW",
            "minutes_by_day":[{"day":day,"minutes":minutes} for day,minutes in sorted(post_usage.items())],
            "authority":"DECLARED WORKLOAD ONLY; NO POST-DEADLINE AVAILABILITY OR AUTHORIZATION ESTABLISHED"}
    if physical:later_info["physical_owner_day_violations"]=physical
    hold=(False in (before_fits,strict_fits,total_fits,cash_fits,owner_fits) or violations
          or (peak is not None and not peak["fits"])
          or envelope["status"] in ("HOLD_COMMITMENT_EXCEEDS_CAP_OR_CASH","HOLD_PEAK_FUNDING_EXCEEDS_LIMIT","HOLD_PROOF_THRESHOLD_EXCEEDS_INTAKE_BOUND"))
    incomplete=(opening is None or pre_cap is None or L["default_target_kind"] or capacity is None or final["open_intakes"]
                or fixed or post_minutes or first_clear is None or len(payers(True))<proof
                # Post-deadline reconciliation may close real liabilities in
                # this declared scenario but cannot backfill timed proof.
                or deadline_snapshot["cleared_distinct_unrefunded_payers"]<proof
                or envelope["status"]=="HOLD_INCOMPLETE_OR_UNBOUNDED_EXPOSURE")
    status=("HOLD_DATED_LIMIT_OR_CONTRACT_BREACH" if hold else
            "HOLD_DATED_WORK_UNRESOLVED" if incomplete else "CONDITIONAL_DATED_DIAGNOSTIC_ONLY")
    # The generic contract's legacy text hint is not a declared financial
    # metric. Retain both exact cash totals and definite cap breaches but
    # do not compare either to the objective until its kind is supplied.
    if L["default_target_kind"]:
        objective={"target_kind":None,"target":str(L["target"]),"metric":None,"amount":None,
                   "target_met_on_declared_path":None,
                   "authority":"TARGET_KIND_REQUIRED; DECLARE COLLECTED_CASH OR NET_CASH; NO TARGET COMPARISON OR AUTHORITY"}
    else:
        metric_key="gross_cleared_net_refunds" if L["mode"]=="collected_cash" else "net_bank_after_all_retained_reserves"
        objective_metric=Decimal(deadline_snapshot[metric_key])
        objective={"target_kind":L["mode"],"target":str(L["target"]),
                   "metric":metric_key,"amount":str(objective_metric),"target_met_on_declared_path":objective_metric>=L["target"],
                   "authority":"CONDITIONAL DEADLINE ARITHMETIC ONLY; NOT COMMERCIAL VIABILITY OR EXECUTION AUTHORITY"}
    standing_info={} if standing is None else {
        "standing_payment_events":standing_trace,
        "standing_payment_order":"Reserved at opening; scheduled debits before declared events on the same day, even if no intake occurs."}
    return {**standing_info,**later_info,"protocol":"gb1_dated_work_audit_v1","status":status,
            "authority":"DECLARED ORDERED SCENARIO ONLY; NO ACTUAL PAYMENT, REVIEW, SOURCE, CAPACITY OR BUDGET RELEASE AUTHORITY",
            "contract":raw,"conditional_objective_check":objective,
            "preproof_envelope_status":envelope["status"],
            "proof_threshold_basis":{"minimum_distinct_payers":proof,"minimum_paid_amount_per_order":str(payment_floor),
                                     "capture_proof_deadline_day":cutoff,"excludes_refunded_orders":True,"conditional_only":True},
            "first_capture_threshold":first_capture,
            "first_cleared_threshold":first_clear,"proof_reversal_events":reversals,"before_cleared_threshold_attempts":pre_attempts,
            "before_cleared_threshold_peak_expense":str(pre_peak),"before_cleared_threshold_cap_fits":before_fits,
            "maximum_committed_expense":str(peak_expense),"no_proof_release_cap_fits":strict_fits,
            "total_expense_cap_fits":total_fits,"peak_required_opening_cash":str(peak_cash),"cash_backing_fits":cash_fits,
            "peak_funding_check":peak,"owner_time_check":capacity,"owner_time_fits":owner_fits,
            "postdeadline_owner_minutes":post_minutes,"declared_preproof_term_violations":violations,
            "at_objective_deadline":deadline_snapshot,"final":final,"events":trace,
            "limitations":["only single full captures/payouts/refunds, no chargebacks or instalments",
                           "pre-payout refunds debit the retained processor fee from own cash immediately (conservative scenario)",
                           "all modeled units cash-backed including all remaining expense and potential refund obligations",
                           "closure dates and event/order identities are assertions requiring exact source and contractual verification",
                           "demand, actual conversion, supplier capacity, all post-deadline owner time, tax, risk, local scope and independent proof unverified"],
            "actual_observations":False,"execution_authorized":False}
