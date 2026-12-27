"""Goal 5's reusable, read-only execution research workbench.

Accept an explicitly supplied opportunity, never discover one. Reuse the
existing lever map. Plan the next research wave from scoped, dated source
context, not from claims of commercial truth. External evidence references
and origin are caller assertions; neither is authenticated by this CPU tool.
"""
import argparse
import json
from pathlib import Path

from execution_intelligence import (
    NOT_AUTHORIZED, _fingerprint, _ids, _text, _time, research_packet,
)

ORIGINS = {"OWNER_SUPPLIED", "GB1_SUPPLIED", "FIXTURE"}
STATUSES = {"CONTEXT_READY", "UNRESOLVED", "CONFLICT"}
PRIORITY_POLICIES = {"DECLARED_ONLY", "INHERIT_BLOCKING_PREREQUISITES"}
CONFLICT_POLICIES = {"RECHECK_ALL_ALTERNATIVES", "FOCUS_EXACT_RETAINED_CONFLICT", "FOCUS_NEW_CONFLICT_EVIDENCE"}


def _fields(value, expected):
    if not isinstance(value, dict) or set(value) != set(expected):
        raise ValueError("unexpected or missing fields")


def _inherit_blocking_prerequisites(tasks):
    """Raise scheduling urgency only along current unresolved dependency edges.

    Tasks are already in validated topological order. Propagate the IDs of
    explicitly blocking decisions in reverse order, without changing task
    identity, evidence, or routes. Ready prerequisites do not need re-fetch.
    Preserve the declared priority and exact originating decisions for audit.
    """
    causes = {key: ({task["task_id"]} if task.get("priority") == "BLOCKING" else set())
              for key, task in tasks.items()}
    for key, task in reversed(list(tasks.items())):
        if not causes[key]:
            continue
        for dep in task["blocked_by"]:
            causes[dep].update(causes[key])
    for key, task in tasks.items():
        inherited = causes[key] - {task["task_id"]}
        if inherited:
            task["declared_priority"] = task.get("priority", "MATERIAL")
            task["priority"] = "BLOCKING"
            task["priority_inherited_from"] = sorted(inherited)


def build(request):
    """Return next research tasks, provisional review queue and every unknown.

    Persist the input and findings unchanged between calls. Exact task IDs
    bind findings to scope, focus and the preceding dependency definitions.
    A context-ready input can prevent duplicate *retrieval*, never waive
    independent review, admit a source, establish feasibility or prove a winner.
    """
    required = {"origin", "scope", "as_of", "focus", "findings"}
    if not isinstance(request, dict) or not required <= set(request) <= required | {"supplemental", "priority_policy", "conflict_policy"}:
        raise ValueError("unexpected or missing fields")
    if request["origin"] not in ORIGINS:
        raise ValueError("explicit supplied opportunity or labeled fixture required")
    policy = request.get("priority_policy", "DECLARED_ONLY")
    if not isinstance(policy, str) or policy not in PRIORITY_POLICIES:
        raise ValueError("explicit supported scheduling priority policy required")
    conflict_policy = request.get("conflict_policy", "RECHECK_ALL_ALTERNATIVES")
    if not isinstance(conflict_policy, str) or conflict_policy not in CONFLICT_POLICIES:
        raise ValueError("explicit supported conflict research policy required")
    now = _time(request["as_of"])
    packet = research_packet(request["scope"])
    focus = request["focus"]
    lever_names = {r["lever"] for r in packet["research"]}
    if not isinstance(focus, dict) or not set(focus) <= lever_names:
        raise ValueError("focus must name an existing execution lever")
    tasks = {}
    for row in packet["research"]:
        lever = row["lever"]
        task = dict(row, alternatives=[], decision="Compare feasible alternatives; retain unknowns.")
        if lever in focus:
            item = focus[lever]
            _fields(item, ("question", "alternatives", "decision"))
            if not isinstance(item["alternatives"], list) or not 2 <= len(item["alternatives"]) <= 32:
                raise ValueError("name at least two credible competing alternatives")
            alternatives = [_text(a) for a in item["alternatives"]]
            if len(set(alternatives)) != len(alternatives):
                raise ValueError("duplicate alternatives")
            task.update(question=_text(item["question"]) + "\nScope: " + row["question"],
                        alternatives=alternatives, decision=_text(item["decision"]))
        task["task_id"] = _fingerprint({
            "origin": request["origin"], "scope": packet["scope_fingerprint"],
            "task": task, "prerequisites": [tasks[d]["task_id"] for d in row["depends_on"]],
        })
        tasks[lever] = task

    # A specific decision pivot may be independent of a broad default lever.
    # Keep the complete default map intact; a narrow question cannot by itself
    # settle or unlock that broad lever. Explicit ordered dependencies may
    # name default levers or earlier supplemental tasks only (no cycles).
    supplemental = request.get("supplemental", [])
    if not isinstance(supplemental, list) or len(supplemental) > 32:
        raise ValueError("bounded supplemental decision questions required")
    for item in supplemental:
        _fields(item, ("key", "lever", "priority", "depends_on", "question",
                       "alternatives", "decision", "evidence_needed"))
        key = _ids([item["key"]])[0]
        if key in tasks or item["lever"] not in lever_names:
            raise ValueError("unique supplemental key and known execution lever required")
        if item["priority"] not in ("BLOCKING", "MATERIAL", "LATER"):
            raise ValueError("explicit decision priority required")
        deps = _ids(item["depends_on"])
        if len(set(deps)) != len(deps) or any(dep not in tasks for dep in deps):
            raise ValueError("dependencies must name distinct earlier tasks")
        if not isinstance(item["alternatives"], list) or (len(item["alternatives"])!=0 and not 2 <= len(item["alternatives"]) <= 32):
            raise ValueError("single-proposition verification or at least two credible alternatives required")
        alternatives = [_text(a) for a in item["alternatives"]]
        if len(set(alternatives)) != len(alternatives):
            raise ValueError("duplicate alternatives")
        task = {"key": key, "lever": item["lever"], "depends_on": deps,
                "question": _text(item["question"]), "evidence_needed": _text(item["evidence_needed"]),
                "alternatives": alternatives, "decision": _text(item["decision"]), "proven": False}
        task["task_id"] = _fingerprint({"origin": request["origin"], "scope": packet["scope_fingerprint"],
                                        "task": task, "prerequisites": [tasks[d]["task_id"] for d in deps]})
        # Priority is scheduling guidance only, not a change to evidence scope.
        task["priority"] = item["priority"]
        tasks[key] = task

    history, orphaned, seen = [], [], set()
    grouped = {r["task_id"]: [] for r in tasks.values()}
    if not isinstance(request["findings"], list) or len(request["findings"]) > 5000:
        raise ValueError("expected bounded finding history")
    duplicates = 0
    for item in request["findings"]:
        _fields(item, ("task_id", "status", "source_ids", "summary", "valid_until"))
        task_id = _text(item["task_id"])
        if len(task_id) != 64 or any(c not in "0123456789abcdef" for c in task_id):
            raise ValueError("malformed task id")
        if item["status"] not in STATUSES:
            raise ValueError("only unverified context statuses accepted")
        ids = _ids(item["source_ids"])
        if item["status"] == "CONTEXT_READY" and not ids:
            raise ValueError("source references required for context reuse")
        _text(item["summary"])
        expiry = _time(item["valid_until"])
        key = _fingerprint(item)
        if key in seen:
            duplicates += 1
            continue
        seen.add(key)
        history.append(item)
        if task_id not in grouped:
            orphaned.append(item)
        else:
            grouped[task_id].append((item, expiry))

    next_tasks, reviews, deferred = [], [], []
    context_ready = set()
    for lever, task in tasks.items():
        all_items = grouped[task["task_id"]]
        active = [item for item, expiry in all_items if expiry > now]
        states = {item["status"] for item in active}
        blockers = [dep for dep in task["depends_on"] if dep not in context_ready]
        task["source_context"] = [item for item, _ in all_items]
        task["blocked_by"] = blockers
        task["independent_review_required"] = True
        # An expired conflict is not current evidence; it remains in history.
        # Conflicting active inputs never become ready based on positive counts.
        if blockers:
            task["route"] = "DEFER_PREREQUISITES"
            deferred.append(task)
        elif "CONFLICT" in states or states == {"CONTEXT_READY", "UNRESOLVED"}:
            task["route"] = "RESOLVE_CONFLICT"
            next_tasks.append(task)
        elif states == {"CONTEXT_READY"}:
            task["route"] = "INDEPENDENT_SCOPE_AND_EVIDENCE_REVIEW"
            context_ready.add(lever)
            reviews.append(task)
        else:
            task["route"] = ("REFRESH_SOURCE_CONTEXT" if all_items and not active
                             else "RETRIEVE_PRIMARY_CONTEXT")
            next_tasks.append(task)

    if policy == "INHERIT_BLOCKING_PREREQUISITES":
        _inherit_blocking_prerequisites(tasks)
    order = {"BLOCKING": 0, "MATERIAL": 1, "LATER": 2}
    next_tasks.sort(key=lambda task: order[task.get("priority", "MATERIAL")])
    return {
        **({"priority_policy": policy} if "priority_policy" in request else {}),
        **({"conflict_policy": conflict_policy} if "conflict_policy" in request else {}),
        "protocol": "goal5_execution_workbench_v1",
        "origin": request["origin"], "scope": packet["scope"],
        "scope_fingerprint": packet["scope_fingerprint"], "as_of": request["as_of"],
        "tasks": list(tasks.values()), "next_tasks": next_tasks,
        "review_queue": reviews, "history": history, "orphaned_findings": orphaned,
        "metrics": {
            "total_levers": len(lever_names), "total_tasks": len(tasks),
            "next_retrieval_or_conflict_tasks": len(next_tasks),
            "deferred_tasks": len(deferred), "reused_context_tasks": len(reviews),
            "duplicate_findings": duplicates,
        },
        "source_context_authenticated": False, "best_proven": False,
        "execution_authorized": False, "authority": NOT_AUTHORIZED,
        "next_step": ("Use existing retained evidence and free primary-source retrieval first. "
                      "Do not re-fetch context-ready tasks merely to repeat work; independently review "
                      "scope, accuracy, counterevidence, freshness and actual permission. "
                      "Dependency progression is provisional research sequencing, not commercial approval. "
                      "Route difficult judgment only after matching competing evidence; preserve other unknowns. "
                      "No contact, purchase, execution, selection or qualification."),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        def no_duplicate_keys(pairs):
            output = {}
            for key, value in pairs:
                if key in output:
                    raise ValueError("duplicate JSON key")
                output[key] = value
            return output
        request = json.loads(args.request.read_text(), object_pairs_hook=no_duplicate_keys)
        report = build(request)
        with args.output.open("x", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2, ensure_ascii=False, allow_nan=False)
            handle.write("\n")
    except (ValueError, TypeError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
