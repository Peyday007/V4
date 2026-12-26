"""Exact arithmetic over explicit, source-bound competing numeric terms.

Restrictive textual basis: no normalization, unit/FX conversion, estimated
charges, imputed values or semantic authentication. Full reviewed quotes and
their qualifications remain visible. Arithmetic does not establish actual cost,
cleared cash, comparability, commercial superiority or execution authority.
"""
from decimal import Decimal, localcontext
import re

from execution_intelligence import _text, _ids, NOT_AUTHORIZED
from execution_workbench import _fields
from execution_workbench_decisions import challenge

_AMOUNT = re.compile(r"-?(?:0|[1-9][0-9]{0,17})(?:\.[0-9]{1,8})?")


def _basis(b):
    _fields(b, ("unit", "currency", "denominator", "period"))
    for key in ("unit", "denominator", "period"):
        value = b[key]
        if _text(value) != value or len(value) > 120 or any(ord(c) < 32 for c in value):
            raise ValueError("bounded exact text basis required")
    if b["unit"] == "currency":
        if not isinstance(b["currency"], str) or not re.fullmatch("[A-Z]{3}", b["currency"]):
            raise ValueError("explicit currency code required")
    elif b["currency"] is not None:
        raise ValueError("noncurrency unit requires null currency")
    return b


def _amount(value):
    if not isinstance(value, str) or not _AMOUNT.fullmatch(value):
        raise ValueError("bounded exact decimal string required")
    return Decimal(value)


def _contains(note, value, basis):
    # Reject substring matches inside a different signed amount or unit.
    unit = basis["currency"] if basis["unit"] == "currency" else basis["unit"]
    literal = " ".join((value, unit, basis["denominator"], basis["period"]))
    return bool(re.search(r"(?<![\w.,+−\-$€£])" + re.escape(literal) + r"(?![\w-]|[.,][0-9])",
                          note["quote"]))


def _quoted_amounts(note, basis):
    unit = basis["currency"] if basis["unit"] == "currency" else basis["unit"]
    suffix = re.escape(" ".join((unit, basis["denominator"], basis["period"])))
    pattern = r"(?<![\w.,+−\-$€£])(" + _AMOUNT.pattern + r") " + suffix + r"(?![\w-]|[.,][0-9])"
    return {_amount(m.group(1)) for m in re.finditer(pattern, note["quote"])}


def compare(request, waves, task_id, criteria, mappings, measures, observations):
    return _compare(challenge(request,waves,task_id,criteria,mappings),measures,observations)


def _compare(packet,measures,observations):
    task_id=packet["task_id"]
    cells = {(c["criterion"]["key"], c["alternative"]): c for c in packet["cells"]}
    alternatives = packet["alternatives"]
    keys = {c["criterion"]["key"] for c in packet["cells"]}
    if not isinstance(measures, list) or not 1 <= len(measures) <= len(keys):
        raise ValueError("explicit numeric measure subset required")
    defined = {}
    for m in measures:
        _fields(m, ("criterion", "basis", "baseline"))
        key = _ids([m["criterion"]])[0]
        if key not in keys or key in defined or m["baseline"] not in alternatives:
            raise ValueError("unique numeric criterion and explicit existing baseline required")
        _basis(m["basis"])
        defined[key] = m

    known = {}
    permitted = {task_id, *(c["criterion_task_id"] for c in packet["cells"] if c["criterion_task_id"])}
    for h in packet["retained_wave_history"]:
        for n in h["review"]["reviewed"]:
            if n["task_id"] in permitted:
                known.setdefault(n["review_id"], []).append(n)
    if not isinstance(observations, list) or len(observations) > 512:
        raise ValueError("bounded explicit observations required")
    grouped = {}
    for obs in observations:
        _fields(obs, ("criterion", "alternative", "review_id", "basis", "value"))
        key = (_ids([obs["criterion"]])[0], _text(obs["alternative"]))
        rid = _ids([obs["review_id"]])[0]
        if key[0] not in defined or key not in cells or rid not in cells[key]["review_ids"]:
            raise ValueError("observation must map to exact criterion, alternative and review")
        basis = _basis(obs["basis"])
        _amount(obs["value"])
        if not any(_contains(n, obs["value"], basis) for n in known.get(rid, [])):
            raise ValueError("amount and complete literal basis not found in reviewed quote")
        items = grouped.setdefault(key, [])
        if obs in items:
            raise ValueError("duplicate numeric observation")
        items.append(obs)

    comparisons = []
    for key, measure in defined.items():
        rows = []
        for alternative in alternatives:
            cell = cells[key, alternative]
            obs = grouped.get((key, alternative), [])
            reasons = []
            if cell["status"] != "CONTEXT_FOR_INDEPENDENT_REVIEW":
                reasons.append(cell["status"])
            if set(cell["available_child_review_ids"])-set(cell["review_ids"]) and "UNMAPPED_ACTIVE_CHILD_CONTEXT" not in reasons:
                reasons.append("UNMAPPED_ACTIVE_CHILD_CONTEXT")
            if any(o["basis"] != measure["basis"] for o in obs):
                reasons.append("BASIS_MISMATCH")
            active = [o for o in obs if o["basis"] == measure["basis"] and
                      any(n["review_id"] == o["review_id"] and _contains(n, o["value"], o["basis"])
                          for n in cell["evidence"])]
            # Each mapped active quote must provide a matched exact observation;
            # stale or unmapped numbers cannot supply otherwise missing context.
            if not active or any(not any(n["review_id"] == o["review_id"] and
                                         _contains(n, o["value"], o["basis"]) for o in active)
                                 for n in cell["evidence"]):
                reasons.append("MISSING_ACTIVE_NUMERIC_CONTEXT")
            values = {_amount(o["value"]) for o in active}
            quoted = {v for n in cell["evidence"] for v in _quoted_amounts(n, measure["basis"])}
            if len(values | quoted) > 1:
                reasons.append("CONFLICTING_VALUES")
            # A local exact quoted amount is useful for provisional research
            # triage even while another alternative is missing. Never relax
            # the original all-alternative arithmetic gate. Any task conflict
            # or contrary/partial evidence prevents even local triage.
            local_reasons = list(reasons)
            if packet["active_counterevidence"] or packet["task_route"] in ("RESOLVE_CONFLICT", "DEFER_PREREQUISITES") or set(cell["evidence_task_routes"]) & {"RESOLVE_CONFLICT","DEFER_PREREQUISITES"}:
                local_reasons.append("TASK_CONTEXT_CONFLICT_OR_PREREQUISITE")
            local_value = format(next(iter(values)), "f") if len(values) == 1 and not local_reasons else None
            if (packet["active_counterevidence"] or packet["task_route"] in ("RESOLVE_CONFLICT","DEFER_PREREQUISITES")
                    or cell["evidence_task_routes"] != ["INDEPENDENT_SCOPE_AND_EVIDENCE_REVIEW"]):
                reasons.append("TASK_CONTEXT_UNRESOLVED")
            rows.append({"alternative": alternative, "cell_id": cell["cell_id"], "observations": obs,
                         "local_quote_value_for_triage": local_value, "local_reasons": local_reasons,
                         "reasons": reasons, "value": format(next(iter(values)), "f") if len(values) == 1 and not reasons else None})
        differences = []
        if all(r["value"] is not None for r in rows):
            with localcontext() as context:
                context.prec = 40
                baseline = Decimal(next(r["value"] for r in rows if r["alternative"] == measure["baseline"]))
                differences = [{"alternative": r["alternative"], "value": r["value"],
                                "difference_vs_baseline": format(Decimal(r["value"]) - baseline, "f")} for r in rows]
        comparisons.append({"criterion": key, "basis": measure["basis"], "baseline": measure["baseline"],
                            "cells": rows, "differences": differences,
                            "status": "CONDITIONAL_ARITHMETIC" if differences else "UNRESOLVED"})
    return {"protocol": "goal5_untrusted_numeric_comparison_v1", "decision_challenge": packet,
            "comparisons": comparisons, "selected_alternative": None, "actual_outcome_proven": False,
            "best_proven": False, "independent_review_authenticated": False,
            "matched_scope_authenticated": False, "execution_authorized": False, "authority": NOT_AUTHORIZED,
            "limitation": "Exact conditional arithmetic only; independent review of meaning, scope, qualifiers and all costs is required."}
