"""Goal 5: scope-bound execution research and conditional experiment arithmetic.

No network/model/provider side effects. Source IDs and outcome receipts are
references, NOT authenticated evidence, commercial qualification or authority.
The GB1 plan gate and Goal 3's verified feedback remain authoritative.
"""
import argparse
import copy
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, localcontext
import hashlib
import json
from pathlib import Path
import re
import os
import tempfile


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



def _exact_json(raw, digest):
    if not isinstance(raw, bytes) or not isinstance(digest, str) or hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("exact input bytes and expected SHA-256 required")
    def pairs(items):
        result = {}
        for k, v in items:
            if k in result:
                raise ValueError("duplicate JSON key")
            result[k] = v
        return result
    def invalid(_):
        raise ValueError("nonfinite JSON number")
    try:
        value = json.loads(raw, object_pairs_hook=pairs, parse_constant=invalid)
    except (ValueError, UnicodeError, TypeError) as exc:
        raise ValueError("invalid exact JSON input") from exc
    if not isinstance(value, dict):
        raise ValueError("expected JSON object")
    return value


def _read_private_exact_json(path,expected_sha256,*,label,limit):
    """Owner-private bounded regular JSON, exact byte pin, no symlink/FIFO reads."""
    import stat
    if not all(hasattr(os,k) for k in ("O_NOFOLLOW","O_NONBLOCK","geteuid")):
        raise ValueError(f"private {label} file mode requires POSIX no-follow ownership controls")
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as handle:
        info=os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.geteuid() or stat.S_IMODE(info.st_mode)&0o077:
            raise ValueError(f"{label} input must be a private owner-held regular file")
        if info.st_size>limit:raise ValueError(f"{label} file exceeds byte bound")
        raw=handle.read(limit+1)
        if len(raw)>limit:raise ValueError(f"{label} file exceeds byte bound")
    return raw,_exact_json(raw,expected_sha256)


def ledger_research_intake(ledger_bytes, candidate, *, expected_ledger_sha256,
                           gb1_result_bytes=None, expected_gb1_sha256=None):
    """Read-only case intake; exact digests bind bytes, not authority.

    Current GB1 attach protocol emits an explicitly unqualified queue; its
    objective contract is research context only. A future positive selection
    requires the real protected GB1/G1 admission adapter, not this function.
    Historical findings are retained with their individual original scopes;
    no source is admitted as a matched execution term or proof of superiority.
    """
    state = _exact_json(ledger_bytes, expected_ledger_sha256)
    return _ledger_research_intake_from_state(state,candidate,
        expected_ledger_sha256=expected_ledger_sha256,
        gb1_result_bytes=gb1_result_bytes,expected_gb1_sha256=expected_gb1_sha256)


def _gb1_research_context(expected_ledger_sha256,gb1_result_bytes,expected_gb1_sha256):
    gb1 = None
    objective = "No GB1 objective supplied; research only"
    if gb1_result_bytes is not None or expected_gb1_sha256 is not None:
        audit = _exact_json(gb1_result_bytes, expected_gb1_sha256)
        integration = audit.get("gb2_integration")
        if (audit.get("role") != "GB1_STRUCTURAL_PLANNING_INTELLIGENCE"
                or audit.get("execution_authorized") is not False
                or audit.get("commercially_supported") is not False
                or not isinstance(integration, dict)
                or integration.get("protocol") != "gb2_gb1_plan_binding_v1"
                or integration.get("ledger_sha256") != expected_ledger_sha256
                or integration.get("status") != "NO_AUTHENTICATED_QUALIFIED_CANDIDATE"
                or "selected_plan" not in integration or integration["selected_plan"] is not None
                or type(integration.get("authenticated_qualified_count")) is not int
                or integration["authenticated_qualified_count"] != 0
                or not isinstance(audit.get("objective_contract"), dict)):
            raise ValueError("not the exact current GB1 unqualified research boundary; authorized selection adapter required")
        packets = integration.get("review_packets")
        pending = integration.get("review_pending_count")
        if not isinstance(packets, list) or type(pending) is not int or pending != len(packets):
            raise ValueError("inconsistent GB1 review queue")
        gb1 = {"result_sha256": expected_gb1_sha256, "objective_contract": audit["objective_contract"],
               "selected_plan": None, "review_pending_count_as_reported": pending,
               "authenticated_qualified_count_as_reported": 0,
               "authority": "GB1_DECLARED_CONTEXT_ONLY_NOT_AUTHENTICATED"}
        objective = "GB1 supplied objective contract, research context only; exact result SHA-256 " + expected_gb1_sha256
    return gb1, objective


def _ledger_research_intake_from_state(state,candidate,*,expected_ledger_sha256,
                                       gb1_result_bytes=None,expected_gb1_sha256=None,
                                       gb1_prepared=None):
    """Private invocation-local projection; never accept external parsed state."""
    candidate = _ids([candidate])[0]
    try:
        book = state["investigations"]
        if candidate not in book["candidates"]:
            raise ValueError("candidate not in exact ledger")
        dossiers = book["dossiers"][candidate]
        if not isinstance(dossiers, list) or not dossiers:
            raise ValueError("candidate has no retained investigation")
        latest = dossiers[-1]
        latest_verdict=_text(latest["verdict"])
        frame = latest["frame"]
        business, buyer, offer = (_text(frame[k]) for k in ("business", "customer", "job"))
        for dossier in dossiers:
            if dossier["candidate"]["name"] != candidate:
                raise ValueError("dossier identity mismatch")
            _text(dossier["finished_at"])
        refs = []
        for i, dossier in enumerate(dossiers):
            dossier_sha = _fingerprint(dossier)
            pages = {}
            for round_ in dossier["rounds"]:
                for page in round_["pages"]:
                    digest = page.get("sha256")
                    if isinstance(digest, str) and re.fullmatch(r"[0-9a-f]{64}", digest):
                        pages.setdefault(page["url"], set()).add(digest)
            if not isinstance(dossier["findings"], list):
                raise ValueError("invalid retained findings")
            for finding in dossier["findings"]:
                fid = _ids([finding["id"]])[0]
                url, scope = _text(finding["url"]), _text(finding["scope"])
                if not re.match(r"^https?://[^/\s]+", url):
                    raise ValueError("invalid retained source URL")
                _text(finding["quote"])
                refs.append({"finding_id": fid, "finding_sha256": _fingerprint(finding),
                    "dossier_sha256": dossier_sha, "dossier_index": i,
                    "latest_dossier": i == len(dossiers) - 1, "as_recorded_at": dossier["finished_at"],
                    "url": url, "scope": scope, "what": _text(finding["what"]),
                    "source_kind": _text(finding["source_kind"]), "basis_as_recorded": _text(finding["basis"]),
                    "quote_sha256": hashlib.sha256(finding["quote"].encode("utf-8")).hexdigest(),
                    "page_sha256": sorted(pages.get(url, set())),
                    "authority": "RETAINED_SOURCE_CONTEXT_NOT_MATCHED_OR_AUTHENTICATED"})
    except (KeyError, TypeError, AttributeError, IndexError) as exc:
        raise ValueError("incomplete or malformed candidate dossier") from exc
    gb1, objective = (gb1_prepared if gb1_prepared is not None else
                      _gb1_research_context(expected_ledger_sha256,
                                            gb1_result_bytes, expected_gb1_sha256))
    latest_sha = _fingerprint(latest)
    scope = {"plan_id": "research_only_" + candidate + "_" + latest_sha[:16],
             "business": business, "buyer": buyer, "offer": offer,
             "geography": "Not established by this intake",
             "channel": "Not established by this intake; original frame retained separately",
             "fulfillment": "Not independently verified; original transaction frame retained",
             "payment": "Not independently verified; original transaction frame retained",
             "objective": objective}
    return {"protocol": "goal5_ledger_research_intake_v1", "ledger_sha256": expected_ledger_sha256,
            "candidate": candidate, "latest_dossier_sha256": latest_sha,
            "latest_verdict": latest_verdict, "history_count": len(dossiers),
            "original_frame": frame, "source_references": refs, "gb1_context": copy.deepcopy(gb1),
            "packet": research_packet(scope, [r["finding_id"] for r in refs]),
            "qualification_authenticated": False, "execution_authorized": False,
            "authority": NOT_AUTHORIZED}


def ledger_research_intake_batch(ledger_bytes,candidates,*,expected_ledger_sha256,
                                 gb1_result_bytes=None,expected_gb1_sha256=None):
    """Reuse exact parsed bytes within one explicit bounded research batch.

    No selection, ranking, inference, or external reads. Every explicit case
    returns its canonical single-intake packet or a visible intake error.
    Shared malformed ledger/GB1 input fails the entire invocation. A failed
    case is not a commercial rejection; all other explicit cases remain.
    """
    ids=list(_ids(candidates))
    if not 1<=len(ids)<=128 or len(ids)!=len(set(ids)):
        raise ValueError("explicit unique batch of 1 to 128 retained case IDs required")
    state=_exact_json(ledger_bytes,expected_ledger_sha256)
    book=state.get("investigations")
    if (not isinstance(book,dict) or not isinstance(book.get("candidates"),dict)
            or not isinstance(book.get("dossiers"),dict)):
        raise ValueError("malformed shared ledger investigation index")
    gb1_prepared=_gb1_research_context(expected_ledger_sha256,
                                        gb1_result_bytes,expected_gb1_sha256)
    rows=[]
    for candidate in ids:
        try:
            result=_ledger_research_intake_from_state(state,candidate,
                expected_ledger_sha256=expected_ledger_sha256,gb1_prepared=gb1_prepared)
        except ValueError as exc:
            rows.append(dict(candidate=candidate,status="INTAKE_ERROR",result=None,
                             error=str(exc)))
        else:
            rows.append(dict(candidate=candidate,status="CONTEXT_ONLY",result=result,error=None))
    contexts=sum(r["status"]=="CONTEXT_ONLY" for r in rows)
    out=dict(protocol="goal5_explicit_ledger_research_batch_v1",
             status=("CONTEXT_ONLY" if contexts==len(ids) else
                     "PARTIAL_INTAKE" if contexts else "NO_CASE_CONTEXT"),
             context_count=contexts,intake_error_count=len(ids)-contexts,
             ledger_sha256=expected_ledger_sha256,
             gb1_result_sha256=expected_gb1_sha256,
             case_count=len(ids),cases=rows,selection=None,
             qualification_authenticated=False,execution_authorized=False,
             authority=NOT_AUTHORIZED)
    return dict(out,batch_fingerprint=_fingerprint(out))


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


def _publish_private_receipt(path,raw):
    """Publish complete private bytes atomically; never clobber a destination.

    A process interruption during serialization/write may leave a private
    same-directory staging file, never a partial authoritative output. Like
    fixture journal initialization, require a local filesystem with atomic
    no-clobber hard links and directory sync. After a successful link an
    uncertain sync/cleanup outcome requires readback, not deletion/reset.
    """
    path=Path(path)
    dirfd=os.open(path.parent,os.O_RDONLY|getattr(os,"O_DIRECTORY",0))
    staged=None;published=False;primary=None
    try:
        fd,name=tempfile.mkstemp(prefix=".goal5-private-receipt-",dir=path.parent)
        staged=Path(name)
        try:
            handle=os.fdopen(fd,"wb")
        except BaseException:
            os.close(fd)
            raise
        with handle:
            if handle.write(raw)!=len(raw):
                raise OSError("incomplete private receipt write")
            handle.flush()
            os.fsync(handle.fileno())
        os.link(staged,path)
        published=True
        try:
            os.fsync(dirfd)
        except OSError as exc:
            raise OSError("private receipt may already be published; inspect exact output before retry") from exc
    except BaseException as exc:
        primary=exc
        raise
    finally:
        cleanup=[]
        try:
            if staged is not None:staged.unlink(missing_ok=True)
        except OSError as exc:
            cleanup.append(exc)
        try:
            os.close(dirfd)
        except OSError as exc:
            cleanup.append(exc)
        if cleanup:
            message=("private receipt already published; inspect exact output before retry" if published
                     else "private receipt staging cleanup failed")
            if primary is None:
                raise OSError(message) from cleanup[0]
            if hasattr(primary,"add_note"):
                primary.add_note(message)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--scope", type=Path, help="JSON exact scope, not an execution grant")
    mode.add_argument("--ledger", type=Path, help="Exact GB2 ledger for research-only intake")
    p.add_argument("--ledger-sha256")
    case_mode=p.add_mutually_exclusive_group()
    case_mode.add_argument("--candidate")
    case_mode.add_argument("--batch-candidates",type=Path,help="Exact JSON object with explicit candidate IDs")
    p.add_argument("--batch-candidates-sha256")
    p.add_argument("--gb1-result", type=Path)
    p.add_argument("--gb1-sha256")
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    for source in (args.scope, args.ledger, args.gb1_result,args.batch_candidates):
        if source and (source.resolve() == args.output.resolve()
                       or (args.output.exists() and source.exists() and args.output.samefile(source))):
            p.error("output must not overwrite any input")
    if args.scope:
        if any((args.ledger_sha256, args.candidate, args.gb1_result, args.gb1_sha256,
                args.batch_candidates,args.batch_candidates_sha256)):
            p.error("ledger/GB1 arguments require --ledger")
        packet = result = research_packet(json.loads(args.scope.read_text()))
    else:
        if (not args.ledger_sha256 or not (args.candidate or args.batch_candidates)
                or bool(args.gb1_result)!=bool(args.gb1_sha256)
                or bool(args.batch_candidates)!=bool(args.batch_candidates_sha256)):
            p.error("ledger intake requires exact ledger hash and explicit case(s); GB1 and batch files require hashes")
        ledger_bytes=args.ledger.read_bytes()
        kwargs=dict(expected_ledger_sha256=args.ledger_sha256,
                    gb1_result_bytes=args.gb1_result.read_bytes() if args.gb1_result else None,
                    expected_gb1_sha256=args.gb1_sha256)
        if args.batch_candidates:
            manifest=_exact_json(args.batch_candidates.read_bytes(),args.batch_candidates_sha256)
            if set(manifest)!={"candidates"}:
                p.error("explicit batch candidate manifest must contain exactly candidates")
            result=ledger_research_intake_batch(ledger_bytes,manifest["candidates"],**kwargs)
            packet=None
        else:
            result=ledger_research_intake(ledger_bytes,args.candidate,**kwargs)
            packet=result["packet"]
    try:
        _publish_private_receipt(args.output,(json.dumps(result, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    except OSError as exc:
        p.error(str(exc))
    if packet is None:
        print(json.dumps({"status":result["status"],"case_count":result["case_count"],
                          "intake_errors":result["intake_error_count"],
                          "batch_fingerprint":result["batch_fingerprint"],"execution_authorized":False}))
        # A complete private partial receipt is available for inspection;
        # nonzero exit prevents an unattended consumer treating it as all-green.
        if result["intake_error_count"]:
            raise SystemExit(1)
    else:
        print(json.dumps({"scope_fingerprint": packet["scope_fingerprint"],
                          "levers": len(packet["research"]), "next": packet["next_research_levers"],
                          "execution_authorized": False}))


if __name__ == "__main__":
    main()
