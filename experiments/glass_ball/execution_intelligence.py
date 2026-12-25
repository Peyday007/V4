"""Goal 5: scope-bound execution research and conditional experiment arithmetic.

No network/model/provider side effects. Source IDs and outcome receipts are
references, NOT authenticated evidence, commercial qualification or authority.
The GB1 plan gate and Goal 3's verified feedback remain authoritative.
"""
import argparse
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, localcontext
import hashlib
import json
from pathlib import Path
import re


SCOPE_FIELDS = ("plan_id", "business", "buyer", "offer", "geography", "channel",
                "fulfillment", "payment", "objective")
# Every required lever is retained; dependency order avoids studying copy or
# automation before the underlying offer, buyer, rights and real process.
RESEARCH = (
    ("buyer", (), "Which reachable buyer subsegments have a demonstrable urgent problem, ability to pay and trigger to buy?",
     "Buyer interviews, actual procurement/transaction evidence, denominators, reachable eligible accounts"),
    ("competitors", (), "Which alternatives and incumbent competitors solve this problem, at what exact terms, and where do buyers switch?",
     "Primary competitor offers, actual buyer alternatives, scope-matched prices and switch evidence"),
    ("permissions", (), "What legal, platform, supplier, privacy and outreach constraints govern the exact independent operator?",
     "Current primary rules and written provider terms; permission, opt-out, licensing and limits. No assumed exceptions"),
    ("offer", ("buyer", "competitors", "permissions"), "Which product or service configuration gives this buyer the most credible reason to pay while staying fulfillable?",
     "Scope-matched alternatives, direct customer requirements, supplier terms, product quality, verified margin and paid offer tests"),
    ("price", ("offer",), "Which actual price, payment terms, packages and guarantees optimize contribution and cleared cash?",
     "Matched buyer and supplier terms, refunds, fees, cash timing, paid conversion by price and commitment"),
    ("fulfillment", ("offer", "permissions"), "Which delivery process or supplier meets exact quality, capacity, cost and timing obligations?",
     "Actual supplier quotes/terms, completed sample jobs, defects, lead times, fallback capacity and liability"),
    ("positioning", ("offer", "buyer", "competitors"), "Which truthful angle or differentiation matches a buyer's demonstrated trigger and alternatives?",
     "Buyer language, objection records, competitor claims and comparable controlled conversion tests"),
    ("trust", ("offer", "fulfillment"), "Which legitimate proof, guarantee, demonstration or references reduce purchasing friction?",
     "Verifiable references, outcome evidence and actual guarantee obligations; no invented testimonials"),
    ("channel", ("buyer", "permissions", "offer"), "Which permitted acquisition channel has the best demonstrated cost per settled order and capacity?",
     "Channel reach, unit economics, deliverability/acceptance, measured conversion and compliant terms"),
    ("lead_quality", ("channel", "buyer"), "Which authorized acquisition source, eligibility rule and trigger identify genuinely reachable buyers?",
     "Lead provenance, contact permission, deduplication, qualification/false positives and conversions by source"),
    ("message", ("offer", "positioning", "trust", "channel", "lead_quality", "permissions"), "Which truthful pitch, subject, personalization and call to action produces more paid orders, not just replies?",
     "Source-supported copy variants, randomized matched tests, delivered denominator, objections, settled cash and complaints"),
    ("followup", ("message", "permissions"), "Which permitted next-contact sequence and cadence improves net cash without spam or harm?",
     "Response-linked timing, opt-outs/suppressions, complaints and incremental settled-order lift"),
    ("sales", ("price", "trust", "message"), "Which qualification, objection response, negotiation and close sequence gets valid commitments paid?",
     "Actual conversation outcomes, approved terms, decline reasons, paid conversion and human escalation cases"),
    ("payment", ("price", "permissions"), "Which collection method reliably clears funds before the relevant obligations fall due?",
     "Processor eligibility, fee/hold/refund terms, reconciled settlement, unpaid commitments and fraud controls"),
    ("onboarding", ("sales", "payment", "fulfillment"), "Which onboarding and handoff minimizes abandonment, errors and unnecessary human contact?",
     "Observed completed onboarding, time, failure/abandonment, customer questions and data permission"),
    ("retention", ("fulfillment", "onboarding"), "Which renewal, repeat-service and referral mechanism earns durable additional net cash?",
     "Observed cohorts, cancellations, repeat paid orders, support/refund costs, permission and service quality"),
    ("tooling", ("permissions", "channel", "fulfillment", "payment"), "Which existing tools or custom components automate the measured tasks cheapest and reliably?",
     "Official capabilities and terms, measured end-to-end reliability, integration/operating cost, reversible fallback, data controls"),
    ("human_handoff", ("sales", "payment", "fulfillment", "permissions"), "Which exceptional cases genuinely require a human and how can the system minimize routine calls?",
     "Observed escalation reasons, authorization thresholds, unresolved exceptions, human minutes and outcomes"),
    ("failure_recovery", ("tooling", "human_handoff", "retention"), "How can delivery, payment, messages and support fail safely without duplicate actions or lost customers?",
     "Observed failures, idempotency, retry/stop conditions, reversibility, customer notification and fallback tests"),
)
NOT_AUTHORIZED = "RESEARCH_AND_CONDITIONAL_ARITHMETIC_ONLY_NOT_EXECUTION_AUTHORITY"


def _fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     allow_nan=False).encode()).hexdigest()


def _text(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 4000:
        raise ValueError("missing or malformed text")
    return value.strip()


def _ids(values):
    if not isinstance(values, list):
        raise ValueError("expected reference list")
    if any(not isinstance(v, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,160}", v)
           for v in values):
        raise ValueError("invalid opaque reference")
    return values


def _scope(scope):
    if not isinstance(scope, dict) or set(scope) != set(SCOPE_FIELDS):
        raise ValueError("scope must be explicit, complete and bounded")
    return {k: _text(scope[k]) for k in SCOPE_FIELDS}


def research_packet(scope, evidence_ids=None):
    scope = _scope(scope)
    ids = list(dict.fromkeys(_ids([] if evidence_ids is None else evidence_ids)))
    context = (f"Business: {scope['business']}. Buyer: {scope['buyer']}. "
               f"Offer: {scope['offer']}. Geography: {scope['geography']}. "
               f"Channel: {scope['channel']}. Fulfillment: {scope['fulfillment']}. "
               f"Payment: {scope['payment']}. Objective: {scope['objective']}.")
    packet = {
        "protocol": "goal5_execution_research_v1",
        "scope": scope,
        "scope_fingerprint": _fingerprint(scope),
        "retained_evidence_ids": ids,
        "research": [
            {"lever": lever, "depends_on": list(dependencies), "question": f"{question} {context}",
             "evidence_needed": needed, "proven": False}
            for lever, dependencies, question, needed in RESEARCH
        ],
        "next_research_levers": [lever for lever, dependencies, _, _ in RESEARCH if not dependencies],
        "best_proven": False, "execution_authorized": False, "authority": NOT_AUTHORIZED,
        "instruction": ("Keep every lever. Investigate material dependencies before derivative tasks. "
                        "Retained references are context only. Independently verify matched primary terms, "
                        "then compare valid controlled results including cleared receipts, refunds, all "
                        "incurred costs, human time, constraints and failures. Unknown is not rejection. "
                        "Do not send, spend, charge, contact, deploy or qualify anything from this packet."),
    }
    packet["packet_fingerprint"] = _fingerprint(packet)
    return packet


def _verify_plan(packet):
    if not isinstance(packet, dict) or packet != research_packet(packet.get("scope"), packet.get("retained_evidence_ids")):
        raise ValueError("research packet not canonical or changed")
    return packet


def _time(value):
    try:
        if not isinstance(value, str) or not value.endswith("Z"):
            raise ValueError
        at = datetime.fromisoformat(value[:-1] + "+00:00")
        if at.tzinfo != timezone.utc:
            raise ValueError
        return at
    except (TypeError, ValueError, OverflowError):
        raise ValueError("explicit UTC experiment time required") from None


def experiment_packet(packet, *, lever, control, variant, assigned, starts_at, closes_at):
    packet = _verify_plan(packet)
    if lever not in {r["lever"] for r in packet["research"]}:
        raise ValueError("unknown research lever")
    control, variant = _text(control), _text(variant)
    if control == variant:
        raise ValueError("no contrast between experiment arms")
    if not isinstance(assigned, dict) or set(assigned) != {"control", "variant"}:
        raise ValueError("explicit two-arm assignment required")
    assignments = {arm: list(_ids(units)) for arm, units in assigned.items()}
    all_ids = assignments["control"] + assignments["variant"]
    if not all(assignments.values()) or len(all_ids) != len(set(all_ids)):
        raise ValueError("nonempty, disjoint, unique preassigned units required")
    if _time(starts_at) >= _time(closes_at):
        raise ValueError("positive common observation window required")
    exp = {
        "protocol": "goal5_execution_experiment_v1",
        "scope_fingerprint": packet["scope_fingerprint"], "packet_fingerprint": packet["packet_fingerprint"],
        "lever": lever, "control": control, "variant": variant, "assigned": assignments,
        "starts_at": starts_at, "closes_at": closes_at,
        "primary_metric": "settled receipts minus refunds and all incurred costs per preassigned unit",
        "required_before_launch": [
            "Separate exact GB1 plan and owner-authorized action, spending and contact limits",
            "Authenticated, pre-outcome random assignment or valid matched allocation and common exposure window",
            "Comparable buyer, offer, price, geography, delivery and other non-tested conditions",
            "Independent evidence for truthful terms, permission, opted-out suppression and valid provider access",
            "Fixed scope, minimum practical effect, sample-size rationale, refund/settlement observation window and stop rules",
            "Complete payment, expense, incurred commitment, delivery, complaint and human-time ledgers",
        ],
        "execution_authorized": False, "authority": NOT_AUTHORIZED,
    }
    exp["experiment_fingerprint"] = _fingerprint(exp)
    return exp


def _amount(value):
    if isinstance(value, bool) or not isinstance(value, (int, str, Decimal)):
        raise ValueError("explicit decimal amount required")
    try:
        n = Decimal(value)
        if not n.is_finite() or n < 0 or n > Decimal("1000000000000") or n.as_tuple().exponent < -6:
            raise ValueError
        return n
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError("invalid nonnegative amount") from None


def compare(packet, experiment, records, *, observed_through):
    """Reconcile conditional arithmetic for every assigned unit. A positive
    difference is descriptive; identifiers do not authenticate events, establish
    randomization, significance or generalization. Never attribute failure or
    automatically pick a winner from this result."""
    packet = _verify_plan(packet)
    if not isinstance(experiment, dict):
        raise ValueError("missing experiment")
    keys = ("lever", "control", "variant", "assigned", "starts_at", "closes_at")
    if any(k not in experiment for k in keys) or experiment != experiment_packet(
            packet, **{k: experiment[k] for k in keys}):
        raise ValueError("experiment context changed or noncanonical")
    if _time(observed_through) != _time(experiment["closes_at"]):
        raise ValueError("use the exact common observation cutoff")
    expected = {unit: arm for arm, units in experiment["assigned"].items() for unit in units}
    if not isinstance(records, list) or len(records) != len(expected):
        raise ValueError("complete preassigned population required")
    seen, receipts = set(), set()
    totals = {arm: {"assigned_count": len(units), "eligible_count": 0, "delivered_count": 0,
                    "paid_count": 0, "settled_receipts": Decimal(0), "refunds": Decimal(0),
                    "incurred_costs": Decimal(0), "human_minutes": 0}
              for arm, units in experiment["assigned"].items()}
    required = {"unit_id", "arm", "eligible", "delivered", "settled_receipts",
                "refunds", "incurred_costs", "human_minutes", "receipt_ids"}
    with localcontext() as ctx:
        ctx.prec = 40
        for row in records:
            if not isinstance(row, dict) or set(row) != required:
                raise ValueError("exact complete row required")
            unit, arm = row["unit_id"], row["arm"]
            if not isinstance(unit, str) or unit in seen or unit not in expected or arm != expected[unit]:
                raise ValueError("duplicate, unseen or wrong-arm unit")
            if type(row["eligible"]) is not bool or type(row["delivered"]) is not bool:
                raise ValueError("explicit outcomes required")
            minutes = row["human_minutes"]
            if type(minutes) is not int or minutes < 0:
                raise ValueError("nonnegative integer human minutes required")
            r = _ids(row["receipt_ids"])
            if not r or len(r) != len(set(r)) or receipts.intersection(r):
                raise ValueError("unique outcome/allocated-cost references required")
            receipts.update(r)
            seen.add(unit)
            t = totals[arm]
            t["eligible_count"] += row["eligible"]
            t["delivered_count"] += row["delivered"]
            t["human_minutes"] += minutes
            for k in ("settled_receipts", "refunds", "incurred_costs"):
                t[k] += _amount(row[k])
            t["paid_count"] += _amount(row["settled_receipts"]) > 0
        for t in totals.values():
            net = t["settled_receipts"] - t["refunds"] - t["incurred_costs"]
            t["net_cash"] = net
            t["net_cash_per_assigned_unit"] = net / Decimal(t["assigned_count"])
        a, b = (totals[arm]["net_cash_per_assigned_unit"] for arm in ("control", "variant"))
        leader = "control" if a > b else "variant" if b > a else "tie"
        return {
            "protocol": "goal5_execution_comparison_v1",
            "experiment_fingerprint": experiment["experiment_fingerprint"],
            "records_fingerprint": _fingerprint(records),
            "arms": {arm: {k: str(v) if isinstance(v, Decimal) else v for k, v in t.items()}
                     for arm, t in totals.items()},
            "conditional_cash_leader": leader,
            "difference_variant_minus_control": str(b-a),
            "actual_receipts_authenticated": False, "best_proven": False,
            "commercial_failure_attributed": False,
            "execution_authorized": False, "authority": NOT_AUTHORIZED,
            "limitations": "Supplied records only; allocation, observations, all shared costs, complaint outcomes and receipt authenticity not established. No statistically or commercially established winner.",
        }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--scope", type=Path, required=True, help="JSON exact scope, not an execution grant")
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    packet = research_packet(json.loads(args.scope.read_text()))
    args.output.write_text(json.dumps(packet, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"scope_fingerprint": packet["scope_fingerprint"],
                      "levers": len(packet["research"]), "next": packet["next_research_levers"],
                      "execution_authorized": False}))


if __name__ == "__main__":
    main()
