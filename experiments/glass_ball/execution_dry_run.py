"""Goal 5: pending-root CPU work and local-only referral failure rehearsal.

No business transport, customer data, registration, messages, payment, or
production integration. Fixture PASS labels are not actual authority. The
real G1/G2/G3 protected gate owners remain unchanged.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from execution_intelligence import NOT_AUTHORIZED, _exact_json, _fingerprint, _publish_private_receipt, _text
from execution_evidence import _exact_fields, prepare_review, route_review

GATES = ("plan", "owner_action", "operator_access", "territory", "channel_attribution",
         "attribution_window", "data_permission", "not_suppressed", "current_terms", "no_prior_registration")
GATE_VALUES = ("FIXTURE_PASS", "FIXTURE_DENIED", "UNKNOWN")
EFFECTS = ("ACKNOWLEDGED", "NO_EFFECT", "AMBIGUOUS")


def _public_urls(urls):
    if not 1 <= len(urls) <= 4:
        raise ValueError("bounded exact provider lead set required")
    for url in urls:
        p = urlsplit(url)
        if (p.scheme != "https" or not p.hostname or p.username or p.password or p.query or p.fragment
                or not re.fullmatch(r"[A-Za-z0-9.-]+\.[A-Za-z]{2,}", p.hostname)
                or p.hostname.endswith((".localhost", ".local", ".internal"))
                or p.port is not None):
            raise ValueError("ordinary public HTTPS provider lead required")
    return list(urls)


def prepare_dry_run(ledger_bytes, candidate, case, *, expected_ledger_sha256, as_of):
    """Rebuild the retained-source packet; choose only its explicit pending roots."""
    _exact_fields(case, ("alternatives", "questions", "review"))
    request = prepare_review(ledger_bytes, candidate, expected_ledger_sha256=expected_ledger_sha256,
                             alternatives=case["alternatives"], questions=case["questions"])
    routing = route_review(ledger_bytes, request, case["review"], expected_ledger_sha256=expected_ledger_sha256,
                           as_of=as_of)
    alts = {a["id"]: a for a in routing["alternatives"]}
    work = []
    for q in routing["next_questions"]:
        alt = alts[q["alternative_id"]]
        item = {"protocol": "goal5_pending_root_public_read_v1", "candidate": candidate,
                "ledger_sha256": expected_ledger_sha256, "request_fingerprint": routing["request_fingerprint"],
                "review_fingerprint": routing["review_fingerprint"], "routing_fingerprint": _fingerprint(routing),
                "alternative_id": alt["id"], "alternative_scope": alt,
                "question_id": q["id"], "question": q, "source_urls": _public_urls(alt["source_urls"]),
                "as_of": as_of, "independent_review_authenticated": False,
                "execution_authorized": False, "authority": NOT_AUTHORIZED}
        item["work_fingerprint"] = _fingerprint(item)
        work.append(item)
    blueprint = {"protocol": "goal5_referral_local_rehearsal_v1", "candidate": candidate,
                 "ledger_sha256": expected_ledger_sha256, "route_fingerprint": _fingerprint(routing),
                 "as_of": as_of, "alternatives": routing["alternatives"], "root_work_items": work,
                 "all_levers": routing["all_levers"],
                 "required_gates": list(GATES), "actual_gate_proof": {g: "NOT_ESTABLISHED" for g in GATES},
                 "actual_status": "HOLD_MISSING_AUTHENTICATED_PLAN_AND_PERMISSIONS",
                 "actual_comparison": None, "actual_cleared_cash": None,
                 "comparator_design": {
                     "control": "Competent manual verification checklist and provider-approved registration, if separately authorized",
                     "variant": "Local deterministic eligibility/attribution checklist, duplicate/retry tracker and exception handoff; provider action still separately authorized",
                     "same_requirements": "Exact same provider terms, eligible unit, approvals, permitted channel, outcome cutoff and obligations; no fabricated manual or automated results",
                     "required_observations": ["complete preassigned eligible-unit cohort including no-sale and nondelivery",
                                               "cleared net cash after refunds and all incurred costs/commitments",
                                               "human minutes, duplicate/ambiguous registration, failure recovery and complaints",
                                               "provider receipts and independent G3 attribution; G2 plan and actual action authority"],
                     "superiority_proven": False},
                 "execution_authorized": False, "authority": NOT_AUTHORIZED}
    blueprint["blueprint_fingerprint"] = _fingerprint(blueprint)
    return blueprint


def collect_root(ledger_bytes, candidate, case, *, expected_ledger_sha256, as_of, work_fingerprint, reader):
    """Reuse existing GB2 public CPU collector on ONE exact provider root.

    Caller explicitly supplies the existing public reader (or controlled
    transport). No search expansion, unrelated provider, model, workflow,
    reviewer or business operation. Transport only; do not submit this result
    as a G1 protected preflight or review receipt.
    """
    import research_preflight as pre
    p = prepare_dry_run(ledger_bytes, candidate, case, expected_ledger_sha256=expected_ledger_sha256, as_of=as_of)
    work = next((w for w in p["root_work_items"] if w["work_fingerprint"] == work_fingerprint), None)
    if work is None:
        raise ValueError("not an exact pending-root work item")
    urls = set(work["source_urls"])

    class ExactPublicReader:
        # Existing collector uses search then explicit focus leads. Already
        # named provider pages first; expansion is a separate scoped question.
        errors = []
        def search(self, request):
            return []
        def read(self, item, parse):
            if item.get("url") not in urls or item.get("kind") != "web":
                raise ValueError("outside declared provider lead boundary")
            return reader.read(item, parse)

    # Distinct non-G1 protocol and question target, no fabricated focus
    # candidate/ledger identity; each alternative is collected separately.
    q = {"kind": "web", "phrase": (work["alternative_scope"]["provider"] + " exact " + work["question_id"])[:80],
         "to_learn": work["question"]["question"], "decision_target": "goal5_" + work["question_id"]}
    plan = {"protocol": "goal5_read_only_cpu_collection_input_v1", "work_fingerprint": work_fingerprint,
            "candidates": [{"name": candidate, "price_page": None, "queries": [q], "focus_question": q,
                            "focus_sources": [{"url": u} for u in work["source_urls"]]}],
            "queries": [{**q, "candidates": [candidate]}]}
    result = pre.collect(plan, ExactPublicReader(), pre.parse_page, max_queries=1,
                         pages_per_query=len(urls), max_anchors=0)
    return {"protocol": "goal5_untrusted_root_public_read_v1", "work_fingerprint": work_fingerprint,
            "alternative_id": work["alternative_id"], "question_id": work["question_id"],
            "pages": result["pages"], "screen_receipts": result["question_screen_receipts"],
            "retrieval_errors": result["retrieval_errors"], "independent_review_authenticated": False,
            "execution_authorized": False, "authority": NOT_AUTHORIZED}


def _fixture_id(value):
    if not isinstance(value, str) or not re.fullmatch(r"fixture_[A-Za-z0-9_-]{1,80}", value):
        raise ValueError("only opaque fixture identities permitted; no real client data")
    return value


def run_fixture(ledger_bytes, candidate, case, *, expected_ledger_sha256, as_of, scenario):
    """Pure ordered simulation; no action payload/sender/charge/registration.

    Exact event replays are inert. One logical request per eligible synthetic
    unit; same or changed request cannot repeat an acknowledged or ambiguous
    effect. One bounded retry only following explicitly simulated no-effect
    result with every gate rechecked. This is not durable concurrency proof.
    """
    p = prepare_dry_run(ledger_bytes, candidate, case, expected_ledger_sha256=expected_ledger_sha256, as_of=as_of)
    return _rehearse(p, scenario)


def _rehearse(p, scenario, *, max_events=512):
    """Internal reducer also used by the bounded local fixture journal."""
    return _reduce_fixture(p,scenario,gates_required=GATES,scenario_protocol="goal5_referral_fixture_v1",
                           trace_protocol="goal5_referral_fixture_trace_v1",cross_hold="CROSS_PROGRAM_UNIT_REVIEW",
                           max_events=max_events)


def _reduce_fixture(p,scenario,*,gates_required,scenario_protocol,trace_protocol,cross_hold,max_events=512,allow_fixture_resolution=False):
    """Pure common synthetic effect reducer; never a provider or action adapter."""
    _exact_fields(scenario, ("protocol", "blueprint_fingerprint", "events"))
    if (scenario["protocol"] != scenario_protocol or
            scenario["blueprint_fingerprint"] != p["blueprint_fingerprint"] or
            not isinstance(scenario["events"], list) or len(scenario["events"]) > max_events):
        raise ValueError("exact bounded synthetic scenario required")
    alts = {a["id"] for a in p["alternatives"]}
    requests, units, seen, trace = {}, {}, {}, []
    total_attempts = 0
    conflict_work=[];conflicts_by_id={};conflict_reviews=[];reviewed_work=set()
    exhaustion_reviews=[];reviewed_exhaustion=set()
    withdrawn_units={}
    exhaustion_action="Review the exhausted fixture failure; no third attempt permitted."

    def owner_context(rid,roles):
        rec=requests[rid];aid,unit,op=rec["intent"]
        return dict(request_id=rid,roles=list(roles),alternative_id=aid,unit_id=unit,operator_id=op,
            accepted_event=rec["accepted_event"],attempts=rec["attempts"],effect=rec["effect"],
            latest_gate_observation=rec["latest_gate_observation"],latest_effect_receipt=rec.get("latest_effect_receipt"))

    def current_conflict(work):
        row=dict(work,current_owner_context=[owner_context(o["request_id"],o["roles"])
                                              for o in work["owners_at_rejection"]])
        return dict(row,work_fingerprint=_fingerprint(row))

    def current_recovery_row(rid,rec,status,action):
        aid,unit,op=rec["intent"]
        possible=status in ("FIXTURE_FIRST_ATTEMPT_GATE_REVIEW","FIXTURE_RETRY_GATE_REVIEW")
        work=dict(blueprint_fingerprint=p["blueprint_fingerprint"],request_id=rid,operator_id=op,
            unit_id=unit,alternative_id=aid,attempts=rec["attempts"],status=status,
            latest_gate_observation=rec["latest_gate_observation"],latest_effect_receipt=rec.get("latest_effect_receipt"),
            fixture_attempt_possible_after_fresh_gates=possible,requires_all_gates_rechecked=True,
            required_action=action,actual_receipts_authenticated=False,execution_authorized=False)
        return dict(work,work_fingerprint=_fingerprint(work))

    for event in scenario["events"]:
        # A caller-explicit, irreversible synthetic unit withdrawal is not
        # an ordinary recheckable gate denial. It is blueprint-bound and can
        # arrive before any accepted intent. No real suppression data or
        # authorization is inferred, and prior effects are not erased.
        if allow_fixture_resolution and isinstance(event,dict) and "fixture_unit_withdrawal" in event:
            _exact_fields(event,("event_id","unit_id","fixture_unit_withdrawal"))
            eid,unit=(_fixture_id(event[k]) for k in ("event_id","unit_id"))
            withdrawal=event["fixture_unit_withdrawal"]
            _exact_fields(withdrawal,("operator_id","reason"))
            op=_fixture_id(withdrawal["operator_id"]);_text(withdrawal["reason"])
            event_fp=_fingerprint(event)
            if eid in seen:
                if seen[eid][0]!=event_fp:raise ValueError("event identity reused with different content")
                status="EXACT_EVENT_REPLAY"
            else:
                if unit in withdrawn_units:raise ValueError("synthetic unit already withdrawn; exact event replay only")
                withdrawn_units[unit]=dict(event_id=eid,event_fingerprint=event_fp,unit_id=unit,
                    operator_id=op,reason=withdrawal["reason"],request_id_at_withdrawal=units.get(unit),
                    actual_receipts_authenticated=False,execution_authorized=False)
                status="FIXTURE_UNIT_WITHDRAWN"
                seen[eid]=(event_fp,False)
            trace.append(dict(event_id=eid,request_id=None,unit_id=unit,alternative_id=None,
                event_fingerprint=event_fp,held_gates=[],fixture_attempted=False,
                human_review_required=False,execution_authorized=False,status=status))
            continue
        # Record only acknowledgment of an exact terminal synthetic failure.
        # It changes neither accepted ownership, gate observation, effect nor
        # attempt count. A later changed work fingerprint remains actionable.
        if allow_fixture_resolution and isinstance(event,dict) and "fixture_exhaustion_review" in event:
            _exact_fields(event,("event_id","request_id","operator_id","unit_id","alternative_id","fixture_exhaustion_review"))
            eid,rid,op,unit=(_fixture_id(event[k]) for k in ("event_id","request_id","operator_id","unit_id"))
            aid=event["alternative_id"];disposition=event["fixture_exhaustion_review"]
            _exact_fields(disposition,("work_fingerprint","reviewer_id","disposition","reason"))
            _fixture_id(disposition["reviewer_id"]);_text(disposition["reason"])
            if (not isinstance(aid,str) or aid not in alts or disposition["disposition"]!="KEEP_EXHAUSTED"
                    or not isinstance(disposition["work_fingerprint"],str)):
                raise ValueError("only explicit synthetic keep-exhausted review permitted")
            event_fp=_fingerprint(event)
            if eid in seen:
                if seen[eid][0]!=event_fp:raise ValueError("event identity reused with different content")
                status="EXACT_EVENT_REPLAY"
            else:
                rec=requests.get(rid)
                if rec is None or rec["intent"]!=(aid,unit,op) or rec["attempts"]!=2 or rec["effect"]!="NO_EFFECT":
                    raise ValueError("exact current terminal no-effect fixture work required")
                work=current_recovery_row(rid,rec,"FIXTURE_RETRY_EXHAUSTED_REVIEW",exhaustion_action)
                if (disposition["work_fingerprint"]!=work["work_fingerprint"]
                        or work["work_fingerprint"] in reviewed_exhaustion):
                    raise ValueError("unique review of current exact exhausted fixture work required")
                reviewed_exhaustion.add(work["work_fingerprint"])
                exhaustion_reviews.append(dict(event_id=eid,event_fingerprint=event_fp,
                    reviewer_id=disposition["reviewer_id"],disposition=disposition["disposition"],reason=disposition["reason"],
                    reviewed_work=work,actual_receipts_authenticated=False,execution_authorized=False))
                status="FIXTURE_EXHAUSTION_REVIEWED_KEEP_EXHAUSTED"
                seen[eid]=(event_fp,False)
            trace.append(dict(event_id=eid,request_id=rid,unit_id=unit,alternative_id=aid,
                event_fingerprint=event_fp,held_gates=[],fixture_attempted=False,human_review_required=False,
                execution_authorized=False,status=status))
            continue
        # Acknowledgment records review of a still-rejected synthetic intent.
        # It never changes unit ownership, gates, attempts or effect state.
        if allow_fixture_resolution and isinstance(event,dict) and "fixture_conflict_review" in event:
            _exact_fields(event,("event_id","request_id","operator_id","unit_id","alternative_id","fixture_conflict_review"))
            eid,rid,op,unit=(_fixture_id(event[k]) for k in ("event_id","request_id","operator_id","unit_id"))
            aid=event["alternative_id"];disposition=event["fixture_conflict_review"]
            _exact_fields(disposition,("conflict_id","work_fingerprint","reviewer_id","disposition","reason"))
            _fixture_id(disposition["reviewer_id"]);_text(disposition["reason"])
            if (not isinstance(aid,str) or aid not in alts or disposition["disposition"]!="KEEP_REJECTED"
                    or not isinstance(disposition["conflict_id"],str)
                    or not isinstance(disposition["work_fingerprint"],str)):
                raise ValueError("only explicit synthetic keep-rejected conflict review permitted")
            event_fp=_fingerprint(event)
            if eid in seen:
                if seen[eid][0]!=event_fp:raise ValueError("event identity reused with different content")
                status="EXACT_EVENT_REPLAY"
            else:
                original=conflicts_by_id.get(disposition["conflict_id"])
                if original is None:raise ValueError("exact original rejected fixture conflict required")
                work=current_conflict(original);intent=work["rejected_intent"]
                if ((rid,op,unit,aid)!=(intent["request_id"],intent["operator_id"],intent["unit_id"],intent["alternative_id"])
                        or disposition["work_fingerprint"]!=work["work_fingerprint"]
                        or work["work_fingerprint"] in reviewed_work):
                    raise ValueError("unique review of current exact rejected conflict required")
                reviewed_work.add(work["work_fingerprint"])
                conflict_reviews.append(dict(event_id=eid,event_fingerprint=event_fp,
                    reviewer_id=disposition["reviewer_id"],disposition=disposition["disposition"],
                    reason=disposition["reason"],reviewed_work=work,
                    actual_receipts_authenticated=False,execution_authorized=False))
                status="FIXTURE_CONFLICT_REVIEWED_KEEP_REJECTED"
                seen[eid]=(event_fp,False)
            trace.append(dict(event_id=eid,request_id=rid,unit_id=unit,alternative_id=aid,
                event_fingerprint=event_fp,held_gates=[],fixture_attempted=False,
                human_review_required=False,execution_authorized=False,status=status))
            continue
        # Generic rehearsal alone may simulate exact independent
        # reconciliation. It is not a receipt reader or an authorization,
        # and it never attempts a provider effect.
        if allow_fixture_resolution and isinstance(event,dict) and "fixture_resolution" in event:
            _exact_fields(event,("event_id","request_id","operator_id","unit_id","alternative_id","fixture_resolution"))
            eid,rid,op,unit=(_fixture_id(event[k]) for k in ("event_id","request_id","operator_id","unit_id"))
            aid=event["alternative_id"];resolution=event["fixture_resolution"]
            _exact_fields(resolution,("ambiguous_event_id","ambiguous_event_fingerprint","outcome"))
            if not isinstance(aid,str) or aid not in alts or resolution["outcome"] not in ("ACKNOWLEDGED","NO_EFFECT"):
                raise ValueError("only exact simulated effect reconciliation permitted")
            original=_fixture_id(resolution["ambiguous_event_id"])
            event_fp=_fingerprint(event);rec=requests.get(rid)
            if eid in seen:
                if seen[eid][0]!=event_fp:raise ValueError("event identity reused with different content")
                status="EXACT_EVENT_REPLAY"
            else:
                if (rec is None or rec["intent"]!=(aid,unit,op) or rec["effect"]!="AMBIGUOUS"
                        or rec.get("ambiguous_event")!=(original,resolution["ambiguous_event_fingerprint"])):
                    raise ValueError("resolution must match current exact ambiguous fixture effect")
                rec["effect"]=resolution["outcome"]
                rec.pop("ambiguous_event")
                status="FIXTURE_RECONCILED_"+rec["effect"]
                rec["latest_effect_receipt"]=dict(event_id=eid,event_fingerprint=event_fp,
                    effect=rec["effect"],status=status,
                    reconciled_ambiguity=dict(event_id=original,event_fingerprint=resolution["ambiguous_event_fingerprint"]))
                seen[eid]=(event_fp,False)
            trace.append(dict(event_id=eid,request_id=rid,unit_id=unit,alternative_id=aid,
                event_fingerprint=event_fp,held_gates=[],fixture_attempted=False,human_review_required=False,
                execution_authorized=False,status=status))
            continue
        _exact_fields(event, ("event_id", "request_id", "operator_id", "unit_id",
                              "alternative_id", "gates", "fixture_effect"))
        eid, rid, op, unit = (_fixture_id(event[k]) for k in ("event_id", "request_id", "operator_id", "unit_id"))
        aid, effect, gates = event["alternative_id"], event["fixture_effect"], event["gates"]
        _exact_fields(gates, gates_required)
        if (not isinstance(aid, str) or aid not in alts or effect not in EFFECTS or
                any(v not in GATE_VALUES for v in gates.values())):
            raise ValueError("unknown scope, fixture gate or fixture effect label")
        event_fp = _fingerprint(event)
        intent = (aid, unit, op)
        held = [g for g in gates_required if gates[g] != "FIXTURE_PASS"]
        row = {"event_id": eid, "request_id": rid, "unit_id": unit, "alternative_id": aid,
               "event_fingerprint": event_fp, "held_gates": held, "fixture_attempted": False,
               "human_review_required": False, "execution_authorized": False}
        if eid in seen:
            if seen[eid][0] != event_fp:
                raise ValueError("event identity reused with different content")
            status = "EXACT_EVENT_REPLAY"
        else:
            seen[eid] = (event_fp, False)
            rec = requests.get(rid)
            owner = units.get(unit)
            if rec is not None and rec["intent"] != intent:
                status = "REQUEST_ID_CONFLICT"
            elif owner is not None and owner != rid:
                status = (cross_hold if requests[owner]["intent"][0] != aid
                          else "DUPLICATE_UNIT_HOLD")
            elif unit in withdrawn_units:
                # No claim of ownership and no replacement of earlier gate
                # or outcome evidence. A later caller PASS cannot reopen it.
                status = "FIXTURE_UNIT_WITHDRAWN_HOLD"
            else:
                if rec is None:
                    rec = {"intent": intent, "attempts": 0, "effect": None}
                    requests[rid], units[unit] = rec, rid
                    if allow_fixture_resolution:
                        rec["accepted_event"]=dict(event_id=eid,event_fingerprint=event_fp)
                if rec["effect"] == "ACKNOWLEDGED":
                    status = "ALREADY_ACKNOWLEDGED"
                elif rec["effect"] == "AMBIGUOUS":
                    status = "RECONCILIATION_HOLD"
                elif held:
                    status = "GATE_HOLD"
                elif rec["attempts"] >= 2:
                    status = "RETRY_LIMIT_HOLD"
                else:
                    rec["attempts"] += 1
                    total_attempts += 1
                    rec["effect"] = effect
                    if effect=="AMBIGUOUS":rec["ambiguous_event"]=(eid,event_fp)
                    row["fixture_attempted"] = True
                    row["fixture_attempt_number"] = rec["attempts"]
                    status = "FIXTURE_" + effect
                    if allow_fixture_resolution:
                        rec["latest_effect_receipt"]=dict(event_id=eid,event_fingerprint=event_fp,
                            effect=effect,status=status)
                # Only a gate decision or an attempted effect on the exact
                # accepted intent can update the latest gate observation.
                # Replays, conflicting requests and ignored attempts do not
                # replace the original current recovery references.
                if allow_fixture_resolution and (status=="GATE_HOLD" or row["fixture_attempted"]):
                    rec["latest_gate_observation"]=dict(event_id=eid,event_fingerprint=event_fp,
                        fixture_gate_values=dict(gates),held_gates=list(held))
            if allow_fixture_resolution and status in ("REQUEST_ID_CONFLICT",cross_hold,"DUPLICATE_UNIT_HOLD"):
                # A rejected intent has no accepted request state and cannot
                # enter retry/reconciliation pathways. Persist exact review
                # work from its original event, including both existing
                # request and unit owners if the collision involves two.
                roles={}
                if rec is not None:roles.setdefault(rid,[]).append("REQUEST_ID_OWNER")
                if owner is not None:roles.setdefault(owner,[]).append("UNIT_OWNER")
                if not roles:raise ValueError("fixture conflict missing exact existing owner")
                original_owners=[owner_context(r,role) for r,role in roles.items()]
                identity=dict(blueprint_fingerprint=p["blueprint_fingerprint"],
                    rejected_event_id=eid,rejected_event_fingerprint=event_fp)
                conflict_work.append(dict(identity,conflict_id=_fingerprint(identity),rejection_status=status,
                    rejected_intent=dict(request_id=rid,operator_id=op,unit_id=unit,alternative_id=aid,
                        fixture_gate_values=dict(gates),held_gates=list(held),
                        requested_fixture_effect_not_attempted=effect),
                    owners_at_rejection=original_owners,status="FIXTURE_CONFLICT_REVIEW_REQUIRED",
                    required_action="Review the original rejected intent against exact existing owner history. "
                        "No rejected effect was attempted; no retry, reassignment or authority is implied.",
                    fixture_attempted=False,fixture_retry_permitted=False,actual_receipts_authenticated=False,
                    execution_authorized=False))
                conflicts_by_id[conflict_work[-1]["conflict_id"]]=conflict_work[-1]
        row["status"] = status
        row["human_review_required"] = status in {"REQUEST_ID_CONFLICT", cross_hold,
            "DUPLICATE_UNIT_HOLD", "GATE_HOLD", "RECONCILIATION_HOLD", "FIXTURE_AMBIGUOUS", "RETRY_LIMIT_HOLD"}
        if status == "EXACT_EVENT_REPLAY":
            row["human_review_required"] = seen[eid][1]
        else:
            seen[eid] = (event_fp, row["human_review_required"])
        trace.append(row)
    review_work=[]; recovery_work=[]
    if allow_fixture_resolution:
        for rid,rec in requests.items():
            if rec["effect"]=="ACKNOWLEDGED":continue
            aid,unit,op=rec["intent"]
            if rec["effect"]=="AMBIGUOUS":
                eid,fp=rec["ambiguous_event"]
                review_work.append(dict(request_id=rid,operator_id=op,unit_id=unit,alternative_id=aid,
                    ambiguous_event_id=eid,ambiguous_event_fingerprint=fp,attempts=rec["attempts"],
                    allowed_simulated_outcomes=["ACKNOWLEDGED","NO_EFFECT"],selected_outcome=None,
                    retry_possible_if_no_effect=rec["attempts"]<2 and unit not in withdrawn_units,requires_all_gates_rechecked=True,
                    status="FIXTURE_RECONCILIATION_REQUIRED",execution_authorized=False))
                status="FIXTURE_RECONCILIATION_REQUIRED"
                action="Explicitly reconcile the exact original ambiguous fixture effect; no retry while unresolved."
            elif rec["attempts"]>=2:
                status="FIXTURE_RETRY_EXHAUSTED_REVIEW"
                action=exhaustion_action
            elif rec["effect"]=="NO_EFFECT":
                status="FIXTURE_RETRY_GATE_REVIEW"
                action="Review the exact confirmed no-effect and recheck every gate before an explicit bounded fixture retry."
            else:
                status="FIXTURE_FIRST_ATTEMPT_GATE_REVIEW"
                action="Review the denied or unknown gates and recheck every gate before any explicit first fixture attempt."
            # Retain unresolved ambiguity/exhaustion review even when
            # withdrawn; only no-longer-eligible first/retry work is removed.
            if unit in withdrawn_units and status in ("FIXTURE_FIRST_ATTEMPT_GATE_REVIEW","FIXTURE_RETRY_GATE_REVIEW"):
                continue
            recovery_work.append(current_recovery_row(rid,rec,status,action))
        current_exhaustion_fps={w["work_fingerprint"] for w in recovery_work if w["status"]=="FIXTURE_RETRY_EXHAUSTED_REVIEW"}
        for reviewed in exhaustion_reviews:
            reviewed["matches_current_exhaustion"]=reviewed["reviewed_work"]["work_fingerprint"] in current_exhaustion_fps
        recovery_work=[w for w in recovery_work if not (w["status"]=="FIXTURE_RETRY_EXHAUSTED_REVIEW"
                         and w["work_fingerprint"] in reviewed_exhaustion)]
        # Original conflict review survives later accepted-owner transitions.
        # No automatic resolution or new authority; the current owner context
        # helps reviewers assess the same original immutable rejection.
        current_conflicts=[current_conflict(work) for work in conflict_work]
        current_fps={w["work_fingerprint"] for w in current_conflicts}
        for reviewed in conflict_reviews:
            reviewed["matches_current_conflict"]=reviewed["reviewed_work"]["work_fingerprint"] in current_fps
        conflict_work=[w for w in current_conflicts if w["work_fingerprint"] not in reviewed_work]
    return {"protocol": trace_protocol, "blueprint_fingerprint": p["blueprint_fingerprint"],
            "scenario_fingerprint": _fingerprint(scenario), "trace": trace, "fixture_attempts": total_attempts,
            "external_effects": 0, "actual_cleared_cash": None, "actual_human_minutes": None,
            "actual_comparison": None, "best_proven": False, "execution_authorized": False,
            "authority": NOT_AUTHORIZED,
            **({"pending_ambiguous_request_ids":[row["request_id"] for row in review_work],
                "pending_ambiguous_reviews":review_work,"current_fixture_recovery_worklist":recovery_work,
                "unadjudicated_fixture_conflict_worklist":conflict_work,
                "current_recovery_scope":"Observed accepted fixture intents only; not evidence of whole-cohort completeness or real retry permission."}
               if allow_fixture_resolution else {}),
            **({"fixture_conflict_review_history":conflict_reviews} if conflict_reviews else {}),
            **({"fixture_exhaustion_review_history":exhaustion_reviews} if exhaustion_reviews else {}),
            **({"fixture_unit_withdrawal_history":list(withdrawn_units.values())} if withdrawn_units else {})}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", type=Path, required=True)
    parser.add_argument("--ledger-sha256", required=True)
    parser.add_argument("--candidate", required=True)
    parser.add_argument("--case", type=Path, required=True)
    parser.add_argument("--as-of", required=True)
    parser.add_argument("--fixture", type=Path)
    parser.add_argument("--fixture-state", type=Path, help="dedicated local synthetic journal; never production")
    parser.add_argument("--initialize-fixture-state", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if (args.fixture_state and not args.fixture) or (args.initialize_fixture_state and not args.fixture_state):
        parser.error("fixture journal requires an exact fixture; initialization requires explicit journal path")
    if args.fixture_state:
        # Known output/path failures must precede any fixture journal commit.
        if args.output.exists() or args.output.is_symlink():
            parser.error("new local fixture receipt path required")
        if not args.output.parent.is_dir():
            parser.error("fixture receipt parent directory must exist")
        journal=args.fixture_state.resolve()
        reserved={journal,*(Path(str(journal)+suffix) for suffix in ("-journal","-wal","-shm"))}
        if any(p and p.resolve() in reserved for p in (args.ledger,args.case,args.fixture,args.output)):
            parser.error("fixture inputs and receipt must not alias journal or SQLite sidecars")
        for inp in (args.ledger, args.case, args.fixture, args.output):
            if inp and (inp.resolve() == args.fixture_state.resolve()
                        or (inp.exists() and args.fixture_state.exists() and inp.samefile(args.fixture_state))):
                parser.error("fixture journal must be separate from inputs/output")
    for path in (args.ledger, args.case, args.fixture):
        if path and (path.resolve() == args.output.resolve() or (args.output.exists() and args.output.samefile(path))):
            parser.error("output must not overwrite inputs")
    def checked(path):
        b = path.read_bytes()
        return _exact_json(b, hashlib.sha256(b).hexdigest())
    case = checked(args.case)
    b = args.ledger.read_bytes()
    kwargs = {"expected_ledger_sha256": args.ledger_sha256, "as_of": args.as_of}
    if args.fixture_state:
        from execution_dry_state import rehearse_persisted
        result = rehearse_persisted(args.fixture_state, b, args.candidate, case, **kwargs,
                                    scenario=checked(args.fixture), initialize=args.initialize_fixture_state)
    else:
        result = (run_fixture(b, args.candidate, case, **kwargs, scenario=checked(args.fixture))
                  if args.fixture else prepare_dry_run(b, args.candidate, case, **kwargs))
    # Complete owner-private receipts only, including historical fixture mode.
    try:
        _publish_private_receipt(args.output,(json.dumps(result,ensure_ascii=False,indent=2)+"\n").encode("utf-8"))
    except OSError as exc:
        if args.fixture_state:
            parser.error("fixture journal may already be committed; inspect exact journal and output, use a new receipt path, never reset")
        parser.error(str(exc))
    print(json.dumps({"blueprint_fingerprint": result["blueprint_fingerprint"],
                      "execution_authorized": False}))


if __name__ == "__main__":
    main()
