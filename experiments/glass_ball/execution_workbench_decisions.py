"""Source-bound alternative decision challenges for arbitrary supplied scopes.

A matched-basis declaration and criterion mapping are caller assertions;
independent semantic review is still required. No authority receipt, ranking,
winner, market claim, plan selection or live action is produced.
"""
from execution_intelligence import NOT_AUTHORIZED, _fingerprint, _ids, _text
from execution_workbench import _fields, build
from execution_workbench_retention import _validate_history, _project_history

SCOPE_MATCH = {"MATCHED_CONTEXT", "MISMATCH", "UNKNOWN"}


def criterion_task(parent, criterion, priority="BLOCKING"):
    """Stable exact refinement identity; urgency alone never changes evidence scope."""
    return {"key":"g5criterion_"+_fingerprint({"parent":parent["task_id"],"criterion":criterion})[:32],
            "lever":parent["lever"],"priority":priority,"depends_on":parent["depends_on"],
            "question":criterion["question"],"alternatives":parent["alternatives"],
            "decision":criterion["decision_consequence"],"evidence_needed":criterion["matched_basis"]}


def challenge(request, waves, task_id, criteria, mappings):
    return _challenge(request,_validate_history(waves),task_id,criteria,mappings)


def _challenge(request,validated,task_id,criteria,mappings):
    retained = ({"workbench": build(request), "history": []} if not validated[0]
                else _project_history(request,validated))
    tasks = {t["task_id"]: t for t in retained["workbench"]["tasks"]}
    task = tasks.get(_text(task_id))
    if task is None or len(task["alternatives"]) < 2:
        raise ValueError("exact task with at least two explicit alternatives required")
    if not isinstance(criteria, list) or not 1 <= len(criteria) <= 32:
        raise ValueError("bounded material matched criteria required")
    defined = {}
    for criterion in criteria:
        _fields(criterion, ("key", "question", "matched_basis", "decision_consequence"))
        key = _ids([criterion["key"]])[0]
        if key in defined:
            raise ValueError("duplicate criterion")
        defined[key] = {k: _text(v) for k, v in criterion.items()}
    children={}
    supplied={s["key"]:s for s in request.get("supplemental",[])}
    by_key={t.get("key"):t for t in tasks.values() if t.get("key")}
    for key,criterion in defined.items():
        spec=criterion_task(task,criterion)
        child=supplied.get(spec["key"])
        if child is not None:
            if {k:v for k,v in child.items() if k!="priority"} != {k:v for k,v in spec.items() if k!="priority"}:
                raise ValueError("changed exact criterion refinement identity")
            children[key]=by_key[spec["key"]]
    eligible_tasks={task_id,*(t["task_id"] for t in children.values())}
    known, active = {}, {}
    counterevidence = []
    for entry in retained["history"]:
        for note in entry["review"]["reviewed"]:
            if note["task_id"] not in eligible_tasks:
                continue
            rid = note["review_id"]
            known.setdefault(rid, []).append(note)
            if entry["status"] == "ACTIVE":
                active.setdefault(rid, {})[_fingerprint(note)] = note
                if note["classification"] in ("CONTRADICTS", "PARTIAL", "UNKNOWN"):
                    counterevidence.append(note)
    if not isinstance(mappings, list) or len(mappings) > len(defined) * len(task["alternatives"]):
        raise ValueError("bounded explicit criterion-to-alternative mappings")
    assigned = {}
    for m in mappings:
        _fields(m, ("criterion", "alternative", "review_ids", "scope_match"))
        key = (_text(m["criterion"]), _text(m["alternative"]))
        if key[0] not in defined or key[1] not in task["alternatives"] or key in assigned:
            raise ValueError("unknown or duplicate criterion/alternative")
        ids = _ids(m["review_ids"])
        if len(set(ids)) != len(ids) or m["scope_match"] not in SCOPE_MATCH:
            raise ValueError("invalid scope classification or duplicate review ID")
        for rid in ids:
            permitted={task_id}
            if key[0] in children:permitted.add(children[key[0]]["task_id"])
            if rid not in known or any(x["alternative"] != key[1] or x["task_id"] not in permitted for x in known[rid]):
                raise ValueError("review ID is not bound to this task and alternative")
        assigned[key] = m

    # The retained replay already resolves source chronology, missing reads
    # and newer unreviewed exact body versions. Preserve the scoped pending
    # receipts here instead of promoting an older mapped quote by itself.
    # Parent associations have no criterion identity, so pending parent
    # context for an alternative is relevant to each of its declared cells
    # until separately reviewed; refined child context is cell-specific.
    pending_by_association = {}
    for unresolved in retained.get("unresolved", []):
        for item in unresolved["pending"]:
            pending_by_association.setdefault((item["task_id"], item["alternative"]), []).append(item)
    cells, research, review_queue = [], [], []
    for key, criterion in defined.items():
        for alternative in task["alternatives"]:
            m = assigned.get((key, alternative))
            ids = m["review_ids"] if m else []
            evidence = [row for rid in ids for row in active.get(rid, {}).values()]
            states = {row["classification"] for row in evidence}
            expired_or_inactive = [rid for rid in ids if rid not in active]
            child=children.get(key)
            available_child_ids=sorted(rid for rid,notes in active.items()
                if child and any(n["task_id"]==child["task_id"] and n["alternative"]==alternative for n in notes.values()))
            pending=list(pending_by_association.get((task_id, alternative), []))
            if child:
                pending.extend(pending_by_association.get((child["task_id"], alternative), []))
            if "CONTRADICTS" in states:
                status = "CONTRARY_CONTEXT"
            elif pending:
                status = "PENDING_RETAINED_SOURCE_CONTEXT"
            elif set(available_child_ids)-set(ids):
                status = "UNMAPPED_ACTIVE_CHILD_CONTEXT"
            elif not m or not evidence or expired_or_inactive:
                status = "MISSING_ACTIVE_CONTEXT"
            elif m["scope_match"] != "MATCHED_CONTEXT":
                status = "SCOPE_RECHECK_REQUIRED"
            elif states != {"SUPPORTS_CONTEXT"}:
                status = "INCOMPLETE_CONTEXT"
            elif task["blocked_by"]:
                status = "PREREQUISITES_UNRESOLVED"
            else:
                status = "CONTEXT_FOR_INDEPENDENT_REVIEW"
            cell = {"task_id": task_id, "criterion": criterion, "alternative": alternative,
                    "criterion_task_id":child["task_id"] if child else None,
                    "available_child_review_ids":available_child_ids,
                    "evidence_task_routes":sorted({tasks[n["task_id"]]["route"] for n in evidence}),
                    "scope_match": m["scope_match"] if m else "UNKNOWN",
                    "review_ids": ids, "inactive_review_ids": expired_or_inactive,
                    "evidence": evidence, "status": status,
                    "required_check": ("Independently check exact source, matched basis, applicability, "
                                       "counterevidence and decision consequence; no assumption of actual performance.")}
            if pending:
                cell["pending_source_context"] = pending
            # Retain v1 IDs for the original parent-only challenge. A newly
            # supplied exact refinement changes the cell's evidence scope.
            original_cell = {k:v for k,v in cell.items() if k not in
                             ("criterion_task_id","available_child_review_ids","evidence_task_routes")}
            cell["cell_id"] = _fingerprint(cell if child else original_cell)
            cells.append(cell)
            (review_queue if status == "CONTEXT_FOR_INDEPENDENT_REVIEW" else research).append(cell)
    return {"protocol": "goal5_untrusted_decision_challenge_v1", "origin": request["origin"],
            "scope": retained["workbench"]["scope"], "scope_fingerprint": retained["workbench"]["scope_fingerprint"],
            "task_id": task_id, "lever": task["lever"], "question": task["question"], "decision": task["decision"],
            "task_route": task["route"], "blocked_by": task["blocked_by"], "alternatives": task["alternatives"],
            "cells": cells, "remaining_research": research, "independent_review_queue": review_queue,
            "active_counterevidence": counterevidence, "retained_wave_history": retained["history"],
            "all_execution_tasks": retained["workbench"]["tasks"],
            "handoff": "Untrusted execution-research context only; G1/G2 qualification/plan and G3 actual outcome authorities unchanged.",
            "matched_scope_authenticated": False, "source_context_authenticated": False,
            "independent_review_authenticated": False, "selected_alternative": None,
            "best_proven": False, "execution_authorized": False, "authority": NOT_AUTHORIZED}
