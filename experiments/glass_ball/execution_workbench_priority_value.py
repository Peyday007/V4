"""Decision-value routing under explicitly supplied conjunctive constraints.

A quote is not an authenticated observation; a threshold is not permission.
A conditionally breached necessary constraint can temporarily defer other
numeric research for that alternative, but cannot reject it or suppress
unconstrained questions. Recompute on any evidence or objective change.
"""
from copy import deepcopy
from execution_intelligence import _text, NOT_AUTHORIZED, _fingerprint, _ids
from execution_workbench import _fields
from execution_workbench_numeric import compare, _amount, _basis

OPERATORS = {"AT_MOST", "AT_LEAST"}
ORDER = {"PREREQUISITE_FIRST": 0, "MAP_RETAINED_CRITERION_CONTEXT": 1, "MAP_RETAINED_PARENT_COUNTEREVIDENCE": 1, "REVIEW_COMPETING_PARENT_NUMERIC_CONTEXT": 1, "RECOVER_PENDING_SOURCE_CONTEXT": 1, "RETRIEVE_DECISIVE_CONTEXT": 1, "RETRIEVE_REMAINING_DECISIVE_BOUND": 1,
         "EXTRACT_DECISIVE_NUMERIC_CONTEXT": 2, "VERIFY_CONDITIONAL_BLOCKER": 3, "VERIFY_CONDITIONAL_BOUND_BREACH": 3,
         "RESOLVE_DECISIVE_EVIDENCE": 4, "RETRIEVE_UNSPECIFIED_CONTEXT": 5,
         "EXTRACT_UNSPECIFIED_NUMERIC_CONTEXT": 6, "REVIEW_UNSPECIFIED_CONTEXT": 7,
         "REVIEW_CONDITIONAL_SATISFACTION": 8, "REVIEW_CONDITIONAL_BOUND_SATISFACTION": 8, "DEFER_PENDING_BLOCKER_REVIEW": 9}


def prioritize(request, waves, task_id, criteria, mappings, measures, observations, policy,*,parent_candidate_reviews=None,
               include_bound_priority=False):
    if type(include_bound_priority) is not bool:
        raise ValueError("explicit boolean bound priority option required")
    if not include_bound_priority:
        return _prioritize(compare(request,waves,task_id,criteria,mappings,measures,observations,parent_candidate_reviews=parent_candidate_reviews),policy)
    from execution_workbench_bound_constraints import _priority_with_checked_bounds
    from execution_workbench_retention import _validate_history
    from execution_workbench_decisions import _challenge
    from execution_workbench_numeric import _compare,_source_bodies
    validated=_validate_history(waves)
    decision=_challenge(request,validated,task_id,criteria,mappings)
    bodies=_source_bodies(validated)
    numeric=_compare(decision,measures,observations,source_bodies=bodies,parent_candidate_reviews=parent_candidate_reviews)
    return _priority_with_checked_bounds(numeric,policy,bodies,parent_candidate_reviews)


def _policy_constraints(decision,definitions,policy):
    if not isinstance(policy,dict) or not {"objective","constraints"}<=set(policy)<={"objective","constraints","nondeferrable_criteria"}:
        raise ValueError("explicit objective, constraints and optional nondeferrable criteria required")
    if _text(policy["objective"]) != decision["scope"]["objective"] or policy["objective"] != decision["scope"]["objective"]:
        raise ValueError("policy must bind exact supplied objective")
    protected=_ids(policy.get("nondeferrable_criteria",[]))
    keys={c["criterion"]["key"] for c in decision["cells"]}
    if len(set(protected))!=len(protected) or not set(protected)<=keys:
        raise ValueError("unique nondeferrable criteria must match current exact decision")
    constraints = policy["constraints"]
    if not isinstance(constraints, list) or not 1 <= len(constraints) <= 2*len(definitions):
        raise ValueError("explicit bounded conjunctive numeric threshold constraints required")
    by_key = {}
    for constraint in constraints:
        _fields(constraint, ("criterion", "basis", "operator", "threshold"))
        key = constraint["criterion"]
        op = constraint["operator"]
        if key not in definitions or op not in OPERATORS or _basis(constraint["basis"]) != definitions[key]["basis"]:
            raise ValueError("threshold must match exact measured criterion and basis")
        amount = _amount(constraint["threshold"])
        bounds = by_key.setdefault(key,{})
        if op in bounds:
            raise ValueError("duplicate threshold")
        bounds[op]=(constraint,amount)
        if "AT_LEAST" in bounds and "AT_MOST" in bounds and bounds["AT_LEAST"][1] > bounds["AT_MOST"][1]:
            raise ValueError("contradictory objective thresholds")

    return protected,by_key


def _prioritize(packet,policy,*,bound_cells=None,_omit_fingerprint=False):
    decision=packet["decision_challenge"]
    task_id=decision["task_id"]
    definitions={c["criterion"]:c for c in packet["comparisons"]}
    protected,by_key=_policy_constraints(decision,definitions,policy)

    cells = {c["cell_id"]: c for c in decision["cells"]}
    numerical = {r["cell_id"]: r for c in packet["comparisons"] for r in c["cells"]}
    evaluations = {}
    bounds={} if bound_cells is None else {r["cell_id"]:r for r in bound_cells}
    # Private bound rows are generated in this invocation by the existing
    # exact checked source/criterion/basis helper, never caller-supplied.
    bound_breaches={cid for cid,b in bounds.items() if b["quoted_bounds_admitted_for_conditional_triage"]
                    and any(t["status"]=="CONDITIONAL_BOUND_BREACH" for t in b["constraint_tests"])}
    bound_satisfactions={cid for cid,b in bounds.items() if b["quoted_bounds_admitted_for_conditional_triage"]
                         and b["constraint_tests"] and all(t["status"]=="CONDITIONAL_BOUND_SATISFACTION" for t in b["constraint_tests"])}
    blockers = {a:[] for a in decision["alternatives"]}
    for cid, cell in cells.items():
        key=cell["criterion"]["key"]
        row=numerical.get(cid,{})
        value=row.get("local_quote_value_for_triage")
        tests=[]
        for op,(constraint,bound) in by_key.get(key,{}).items():
            if value is None:
                status="UNKNOWN"
            else:
                q=_amount(value)
                status="CONDITIONAL_BREACH" if (q>bound if op=="AT_MOST" else q<bound) else "CONDITIONAL_SATISFACTION"
            tests.append({"constraint":constraint,"quoted_value":value,"status":status})
        evaluations[cid]=tests
        if cid in bound_breaches or any(t["status"]=="CONDITIONAL_BREACH" for t in tests):
            blockers[cell["alternative"]].append(cid)

    queue=[]
    for cid,cell in cells.items():
        tests=evaluations[cid]
        local=numerical.get(cid,{})
        reasons=local.get("local_reasons",[])
        related=[i for i in blockers[cell["alternative"]] if i != cid]
        decisive_breach=cid in bound_breaches or any(t["status"]=="CONDITIONAL_BREACH" for t in tests)
        # Only formally declared necessary constraints can be conditionally
        # non-decisive under another breach. Unspecified scope/quality/legal
        # criteria are not demoted by numeric assumptions.
        nondeferrable=cell["criterion"]["key"] in protected
        unmapped=bool(set(cell["available_child_review_ids"])-set(cell["review_ids"]))
        contradiction=(unmapped or bool(cell.get("unmapped_parent_counterevidence_ids")) or bool(cell.get("pending_source_context")) or cell["status"] in ("CONTRARY_CONTEXT","SCOPE_RECHECK_REQUIRED","INCOMPLETE_CONTEXT")
                       or bool(set(reasons)&{"CONFLICTING_VALUES","BASIS_MISMATCH","TASK_CONTEXT_CONFLICT_OR_PREREQUISITE","UNMAPPED_COMPETING_NUMERIC_CONTEXT","AMBIGUOUS_NUMERIC_LITERAL"}))
        bound=bounds.get(cid)
        if bound is not None:
            contradiction=contradiction or any(isinstance(h,str) and h in
                ("UNMAPPED_COMPETING_PARENT_BOUND_CONTEXT","CONFLICTING_QUOTED_BOUNDS") for h in bound["holds"])
        # Only an admitted one-sided bound can identify a missing
        # decision-changing complementary endpoint. A known straddling
        # interval is a scope/application question, not a missing endpoint.
        remaining_bounds=[]
        if (bound is not None and bound["quoted_bounds_admitted_for_conditional_triage"]
                and bound["route"]=="ACQUIRE_REMAINING_DECISIVE_BOUND"):
            for t in bound["constraint_tests"]:
                if t["status"]!="UNKNOWN":continue
                relation=("UPPER_INCLUSIVE" if t["constraint"]["operator"]=="AT_MOST" and t["upper_inclusive"] is None
                          else "LOWER_INCLUSIVE" if t["constraint"]["operator"]=="AT_LEAST" and t["lower_inclusive"] is None
                          else None)
                if relation:
                    remaining_bounds.append(dict(constraint=deepcopy(t["constraint"]),required_relation=relation,
                        known_lower_inclusive=t["lower_inclusive"],known_upper_inclusive=t["upper_inclusive"]))
        # The already active exact child is retained rather than silently
        # used to authorize a repeated search; an explicit recheck is needed.
        can_retrieve_bound=bool(remaining_bounds and not cell["available_child_review_ids"]
                                and (not related or nondeferrable))
        defer=bool(tests and related and not decisive_breach and not decision["blocked_by"]
                   and not nondeferrable and not contradiction)
        if decision["blocked_by"]:
            route="PREREQUISITE_FIRST"
        elif decisive_breach:
            route="VERIFY_CONDITIONAL_BOUND_BREACH" if cid in bound_breaches else "VERIFY_CONDITIONAL_BLOCKER"
        elif defer:
            route="DEFER_PENDING_BLOCKER_REVIEW"
        elif cell.get("pending_source_context"):
            route="RECOVER_PENDING_SOURCE_CONTEXT"
        elif unmapped:
            route="MAP_RETAINED_CRITERION_CONTEXT"
        elif cell.get("unmapped_parent_counterevidence_ids"):
            route="MAP_RETAINED_PARENT_COUNTEREVIDENCE"
        elif "UNMAPPED_COMPETING_NUMERIC_CONTEXT" in reasons:
            route="REVIEW_COMPETING_PARENT_NUMERIC_CONTEXT"
        elif cid in bound_satisfactions:
            route="REVIEW_CONDITIONAL_BOUND_SATISFACTION"
        elif can_retrieve_bound:
            route="RETRIEVE_REMAINING_DECISIVE_BOUND"
        elif cell["status"]=="MISSING_ACTIVE_CONTEXT":
            route="RETRIEVE_DECISIVE_CONTEXT" if tests else "RETRIEVE_UNSPECIFIED_CONTEXT"
        elif cell["status"]!="CONTEXT_FOR_INDEPENDENT_REVIEW" or bool(set(reasons)&{"BASIS_MISMATCH","CONFLICTING_VALUES","AMBIGUOUS_NUMERIC_LITERAL"}):
            route="RESOLVE_DECISIVE_EVIDENCE" if tests else "REVIEW_UNSPECIFIED_CONTEXT"
        elif local and local.get("local_quote_value_for_triage") is None and "MISSING_ACTIVE_NUMERIC_CONTEXT" in reasons:
            route="EXTRACT_DECISIVE_NUMERIC_CONTEXT" if tests else "EXTRACT_UNSPECIFIED_NUMERIC_CONTEXT"
        elif tests and all(t["status"]=="CONDITIONAL_SATISFACTION" for t in tests):
            route="REVIEW_CONDITIONAL_SATISFACTION"
        else:
            route="RESOLVE_DECISIVE_EVIDENCE" if tests else "REVIEW_UNSPECIFIED_CONTEXT"
        queue.append({"cell_id":cid,"task_id":task_id,"criterion":cell["criterion"],"alternative":cell["alternative"],
                      "route":route,"constraint_tests":tests,"source_status":cell["status"],"numeric_reasons":reasons,
                      "source_review_ids":cell["review_ids"],"available_child_review_ids":cell["available_child_review_ids"],"prerequisites":decision["blocked_by"],
                      "conditional_blocker_cell_ids":related if defer else [],"conditionally_nondecisive":defer,
                      "nondeferrable":nondeferrable,
                      "independent_review_required":True,"resolved":False,
                      "reopen_on":"Any change, expiry, contradiction or independent rejection of a blocking quote or objective constraint." if defer else None})
        if bound is not None:
            queue[-1]["quoted_bound_context"]=deepcopy(bound)
        if remaining_bounds:
            queue[-1]["remaining_decisive_bounds"]=remaining_bounds
            queue[-1]["remaining_bound_retrieval_status"]=(
                "SCOPED_RETRIEVAL_REQUIRED" if route=="RETRIEVE_REMAINING_DECISIVE_BOUND" else
                "EXPLICIT_RECHECK_REQUIRED" if cell["available_child_review_ids"] else
                "HELD_FOR_EXISTING_PRIORITY_OR_PREREQUISITE")
        if bound_cells is not None and defer:
            queue[-1]["conditional_bound_blocker_cell_ids"]=[i for i in related if i in bound_breaches]
        if local.get("ambiguous_literal_fragments"):
            queue[-1]["ambiguous_literal_fragments"]=local["ambiguous_literal_fragments"]
        if local.get("competing_parent_candidates"):
            queue[-1]["competing_parent_candidates"]=local["competing_parent_candidates"]
        if cell.get("unmapped_parent_counterevidence_ids"):
            queue[-1]["unmapped_parent_counterevidence_ids"]=cell["unmapped_parent_counterevidence_ids"]
    queue.sort(key=lambda r:ORDER[r["route"]])
    result={"protocol":"goal5_untrusted_decision_value_queue_v1","objective":policy["objective"],
            "constraint_logic":"ALL_DECLARED_CONSTRAINTS_NECESSARY_ONLY_NOT_SUFFICIENT",
            "scope_fingerprint":decision["scope_fingerprint"],"nondeferrable_criteria":protected,
            "queue":queue,"numeric_comparison":packet,
            "all_execution_tasks":decision["all_execution_tasks"],"selected_alternative":None,
            "opportunity_rejected":False,"best_proven":False,"independent_review_authenticated":False,
            "execution_authorized":False,"authority":NOT_AUTHORIZED,
            "limitation":"Research order only; conditional quote breach is not verified ineligibility. All unknowns remain; no scope, permission, real cash, sufficiency or commercial superiority established."}
    if bound_cells is not None:
        result["bound_priority_policy"]="EXACT_REVIEWED_BOUNDS_CONDITIONAL_NECESSARY_CONSTRAINTS_ONLY"
    return result if _omit_fingerprint else dict(result,priority_fingerprint=_fingerprint(result))
