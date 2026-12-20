"""Deterministic GB1 mechanism search, distilled from V5 variables.fastReading,
fastScore and backward evidence requirements. Model suggestions are hypotheses;
no model call is spent on arithmetic and no synthetic probability is reported.
"""
from decimal import Decimal, InvalidOperation, ROUND_CEILING, ROUND_FLOOR
import re

D = Decimal
ZERO = D(0)
ONE = D(1)
FIELDS = ("mechanism", "buyer", "offer", "acquisition", "fulfillment")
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
    return {"target": target, "cap": cap, "deadline": days, "mode": mode, "preproof": preproof, "cash": cash,
            "default_preproof": "preproof_cap" not in goal, "default_cash": "starting_cash" not in goal}


def candidate(raw, evidence, excluded):
    if not isinstance(raw, dict):
        raise ValueError("candidate not an object")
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
    return p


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
    q["contacts_per_day"] = floor(D(p["contacts_per_day"]) * D("0.75" if stress else "1.25"))
    return q


def read(p, L):
    """Forward cash ledger, bounded by real time/capital/capacity.
    Every opening is a separate alternative, never an additive portfolio.
    All expenses reserve cap at booking; fees settle with receipts, costs precede receipts unless full customer prepayment funds them.
    """
    price, fixed = p["price"], p["setup_cost"]
    cost, fee = p["cost_per_sale"], price * p["fee_rate"]
    direct = cost + fee
    rate = p["reply_rate"] * p["close_rate"]
    unit = price - direct
    booked = settled = contacts = 0
    gross = spent = committed = received = peak = ZERO
    reached = None
    due = {}
    reasons = set()
    if fixed > min(L["preproof"], L["cap"], L["cash"]):
        reasons.add("PREPROOF_OR_STARTING_CAPITAL")
    elif p["setup_days"] > L["deadline"]:
        reasons.add("SETUP_AFTER_DEADLINE")
    elif unit <= 0 and (L["mode"] == "net_cash" or p["customer_prepay"]):
        reasons.add("NONPOSITIVE_UNIT_CASH")
    else:
        spent = committed = peak = fixed
        expected_before = ZERO
        for day in range(L["deadline"] + 1):
            n = due.pop(day, 0)
            settled += n
            received += price * n
            spent += (direct if p['customer_prepay'] else fee) * n
            metric = received if L["mode"] == "collected_cash" else received - spent
            if reached is None and metric >= L["target"]:
                reached = day
            if reached is not None or day < p["setup_days"] + p["sales_days"]:
                continue
            if day + p["collection_days"] > L["deadline"]:
                reasons.add("SETTLEMENT_DEADLINE")
                continue
            contacts += p["contacts_per_day"]
            expected_after = expected_before + D(p["contacts_per_day"]) * rate
            potential = floor(expected_after) - floor(expected_before)
            expected_before = expected_after
            if potential <= 0:
                reasons.add("CONVERSION_OR_CONTACTS")
                continue
            count = min(potential, p["capacity_per_day"], max(0, p["market_sales"] - booked))
            if count < potential:
                reasons.add("FULFILMENT_OR_MARKET")
            affordable = max(0, floor((L["cap"] - committed) / direct)) if direct > 0 else count
            if not p["customer_prepay"] and cost > 0:
                room = L["cash"] + received - spent
                if not settled:
                    room = min(room, L["preproof"] - spent)
                affordable = min(affordable, max(0, floor(room / cost)))
            if affordable < count:
                reasons.add("SPENDING_OR_WORKING_CAPITAL")
            count = min(count, affordable)
            if not count:
                continue
            booked += count
            gross += price * count
            committed += direct * count
            if not p["customer_prepay"]:
                spent += cost * count
                peak = max(peak, spent - received)
            if not p["collection_days"]:
                settled += count
                received += price * count
                spent += (direct if p["customer_prepay"] else fee) * count
                metric = received if L["mode"] == "collected_cash" else received - spent
                if metric >= L["target"]:
                    reached = day
            else:
                d = day + p["collection_days"]
                due[d] = due.get(d, 0) + count
    net = received - spent
    # Backward requirement: exact monetary gap before any demand assumption.
    divisor = price if L["mode"] == "collected_cash" else unit
    need = None if divisor <= 0 else ceil((L["target"] + (fixed if L["mode"] == "net_cash" else ZERO)) / divisor)
    selling_days = max(0, L["deadline"] - p["setup_days"] - p["sales_days"] - p["collection_days"] + 1)
    needed_contacts = None if need is None or rate <= 0 else ceil(D(need) / rate)
    return {
        "booked_revenue": str(gross), "collected_cash": str(received), "net_cash": str(net),
        "total_spend": str(spent), "committed_spend":str(committed), "peak_working_cash": str(max(peak, ZERO)),
        "booked_sales": booked, "settled_sales": settled, "contacts_modelled": contacts,
        "first_target_day": reached, "meets_target": reached is not None,
        "required_settled_sales": need, "required_contacts_at_assumed_conversion": needed_contacts,
        "required_contacts_per_selling_day": None if needed_contacts is None or not selling_days else ceil(D(needed_contacts) / D(selling_days)),
        "available_selling_days": selling_days, "unit_cash": str(unit), "binding": sorted(reasons),
        "cash_not_counted": "No sales collected beyond deadline; booked revenue is not cash.",
    }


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


def map_mechanisms(goal, raw, claims, excluded):
    L = contract(goal)
    if excluded(goal["objective"],goal.get("category")) or FORBIDDEN.search(goal["objective"]+" "+goal.get("category","")):
        return {"verdict":"OUT_OF_SCOPE","candidates":[],"rejected":[],"reason":"Requested mechanism outside owner commercial scope."}
    evidence = {k:v for k,v in claims.items() if not excluded(v.get("url"), v.get("quote"), v.get("statement"))}
    candidates, rejected, seen = [], [], set()
    if not isinstance(raw, list):
        raw = []
    for i, one in enumerate(raw[:5]):
        try:
            p = candidate(one, evidence, excluded)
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
                "numeric_assumptions":{k:str(v) if isinstance(v,D) else v for k,v in p.items() if k not in FIELDS and k not in ("evidence_ids",)},
                "verdict":"NEEDS_EVIDENCE" if base["meets_target"] or scenarios["upside"]["meets_target"] else "INFEASIBLE_IN_TESTED_SCENARIOS",
                "scenarios":scenarios, "missing":unmet, "actions":actions(p,L,base),
            })
        except (ValueError, KeyError, InvalidOperation, TypeError, OverflowError) as e:
            rejected.append({"index":i,"reason":str(e)})
    def speed(x):
        b=x["scenarios"]["base"]
        return (not b["meets_target"], b["first_target_day"] if b["first_target_day"] is not None else L["deadline"]+1,
                not x["scenarios"]["stress"]["meets_target"], x["evidence_status"]!="RETAINED_CONTEXT_ONLY",
                D(b["peak_working_cash"]), -D(b["collected_cash"]), x["id"])
    candidates.sort(key=speed)
    possible=[x for x in candidates if x["scenarios"]["base"]["meets_target"]]
    robustness=sorted(possible,key=lambda x:(not x["scenarios"]["stress"]["meets_target"],-D(x["scenarios"]["stress"]["net_cash"]),speed(x)))
    lowcap=sorted(possible,key=lambda x:(D(x["scenarios"]["base"]["peak_working_cash"]),speed(x)))
    directions={"fastest_conditional":possible[0]["id"] if possible else None,
                "robustness":robustness[0]["id"] if robustness else None,
                "lowest_working_cash":lowcap[0]["id"] if lowcap else None}
    return {"verdict":"NEEDS_EVIDENCE" if not candidates or any(x["verdict"]=="NEEDS_EVIDENCE" for x in candidates) else "INFEASIBLE_IN_TESTED_SCENARIOS",
            "target":str(L["target"]),"target_kind":L["mode"],"cap":str(L["cap"]),"deadline_days":L["deadline"],
            "preproof_cap":str(L["preproof"]),"starting_cash":str(L["cash"]),"directions":directions,
            "candidates":candidates,"rejected":rejected,
            "limitations":"Independent alternatives, not additive revenue. Every numeric mechanism input and payment sequence is an assumption until validated; source IDs provide context only. Customer-funded costs require cleared full payment before commitment to supplier; otherwise use the non-prepay path. No verified probability, buyer, contract or guaranteed profit. Stress/upside are sensitivity directions, not forecasts."}
