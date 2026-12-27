"""Exact granular scope dispositions, separate from legacy decision gates.

Use original retained quoted review versions and explicit caller assessments.
The worksheet distinguishes evidence retrieval from independent scope or
counterevidence adjudication; it does not authenticate a scope exclusion,
change a legacy mapping, admit economics, select an alternative, or authorize
anything. Past assessments remain verbatim and are not reattached to changed
criteria or review versions.
"""
from collections import defaultdict
from execution_intelligence import NOT_AUTHORIZED,_fingerprint,_text
from execution_workbench import _fields
from execution_workbench_decisions import challenge,criterion_task,SCOPE_MATCH

MAX_SCOPE_RECORDS=16384

def prepare_scope_adjudication(request,waves,task_id,criteria,mappings,assessments):
    decision=challenge(request,waves,task_id,criteria,mappings)
    if not isinstance(assessments,list) or len(assessments)>MAX_SCOPE_RECORDS:
        raise ValueError("bounded explicit per-review scope assessments required")
    by_assessment=defaultdict(list)
    for a in assessments:
        _fields(a,("assessment_id","scope_match","reason"))
        aid=_text(a["assessment_id"])
        if len(aid)!=64 or any(c not in "0123456789abcdef" for c in aid):
            raise ValueError("exact scope-assessment digest required")
        if not isinstance(a["scope_match"],str) or a["scope_match"] not in SCOPE_MATCH:
            raise ValueError("explicit supported scope disposition required")
        _text(a["reason"])
        if a not in by_assessment[aid]:by_assessment[aid].append(a)
    # Index active exact review versions once. A review ID may recur with a
    # changed quote or interpretation, so bind each scope assessment to its
    # entire reviewed note, not merely its collection-level identifier.
    active=defaultdict(dict)
    for history in decision["retained_wave_history"]:
        if history["status"]!="ACTIVE":continue
        for note in history["review"]["reviewed"]:
            active[note["review_id"]][_fingerprint(note)]=note
    cells=[];current_ids=set()
    for cell in decision["cells"]:
        relevant=set(cell["review_ids"])|set(cell["available_child_review_ids"])|set(cell.get("unmapped_parent_counterevidence_ids",[]))
        records=[];unassessed=[];matched=[];excluded=[];adverse=[];incomplete=[]
        for rid in sorted(relevant):
            for digest,note in sorted(active[rid].items()):
                aid=_fingerprint(dict(scope=decision["scope_fingerprint"],task_id=task_id,
                    criterion=cell["criterion"],alternative=cell["alternative"],
                    review_id=rid,note_fingerprint=digest))
                if aid in current_ids:raise ValueError("ambiguous exact scope review association")
                current_ids.add(aid)
                if len(current_ids)>MAX_SCOPE_RECORDS:raise ValueError("bounded exact scope review worksheet required")
                supplied=by_assessment[aid]
                states={a["scope_match"] for a in supplied}
                status=("UNASSESSED" if not states else "CONFLICT" if len(states)>1 else next(iter(states)))
                record=dict(assessment_id=aid,note_fingerprint=digest,review_id=rid,note=note,
                    assessment_status=status,assessments=list(supplied))
                records.append(record)
                if status=="MISMATCH":excluded.append(aid)
                elif status!="MATCHED_CONTEXT":unassessed.append(aid)
                elif note["classification"]=="CONTRADICTS":adverse.append(aid)
                elif note["classification"]=="SUPPORTS_CONTEXT":matched.append(aid)
                else:incomplete.append(aid)
        if cell.get("pending_source_context"):
            route="PENDING_RETAINED_SOURCE_REVIEW"
        elif unassessed:
            route="EXACT_SCOPE_ASSESSMENT_REQUIRED"
        elif adverse:
            route="MATCHED_COUNTEREVIDENCE_REVIEW"
        elif incomplete:
            route="MATCHED_CONTEXT_INCOMPLETE"
        elif cell["inactive_review_ids"]:
            route="REFRESH_INACTIVE_MAPPED_CONTEXT"
        elif not matched:
            route="MISSING_MATCHED_CONTEXT"
        elif decision["blocked_by"]:
            route="PREREQUISITES_UNRESOLVED"
        elif excluded:
            route="INDEPENDENT_SCOPE_EXCLUSION_REVIEW"
        else:
            route="CONTEXT_FOR_INDEPENDENT_REVIEW"
        cells.append(dict(cell_id=cell["cell_id"],criterion=cell["criterion"],
            alternative=cell["alternative"],legacy_status=cell["status"],route=route,
            scope_records=records,scope_assessment_required=unassessed,
            scope_exclusions=excluded,matched_support=matched,matched_counterevidence=adverse,
            matched_incomplete=incomplete,inactive_mapped_review_ids=cell["inactive_review_ids"],
            pending_source_context=cell.get("pending_source_context",[]),
            independent_review_required=True,decision_gate_unchanged=True))
    # Return all historical assessments even when scope/expiry changes. Never
    # promote an inactive or foreign exact assessment to usable context.
    unmatched=[a for a in assessments if a["assessment_id"] not in current_ids]
    work=[]
    for c in cells:
        for e in c["scope_records"]:
            if e["assessment_id"] in c["scope_assessment_required"]:
                work.append(dict(assessment_id=e["assessment_id"],cell_id=c["cell_id"],
                    alternative=c["alternative"],criterion=c["criterion"],review_id=e["review_id"],
                    note_fingerprint=e["note_fingerprint"],quote=e["note"]["quote"],
                    url=e["note"]["url"],action="ASSESS_EXACT_QUOTE_AGAINST_MATCHED_BASIS"))
    # Give callers an actionable, disjoint next-work queue. Research uses
    # the existing stable criterion refinement identity; review-only work
    # must not be mistaken for an automatic new source fetch. No executor
    # or approval is dispatched by this worksheet.
    parent=next(t for t in decision["all_execution_tasks"] if t["task_id"]==task_id)
    research_routes={"MISSING_MATCHED_CONTEXT","MATCHED_CONTEXT_INCOMPLETE","REFRESH_INACTIVE_MAPPED_CONTEXT"}
    actions=[]
    for c in cells:
        route=c["route"]
        row=dict(cell_id=c["cell_id"],criterion=c["criterion"],alternative=c["alternative"],
            action=route,assessment_ids=[e["assessment_id"] for e in c["scope_records"]],
            independent_review_required=True)
        if route in research_routes:
            spec=criterion_task(parent,c["criterion"])
            row.update(work_type="EXACT_MATCHED_CONTEXT_RESEARCH",criterion_refinement=spec,
                       required_association=dict(task_key=spec["key"],alternative=c["alternative"]))
        elif route=="PENDING_RETAINED_SOURCE_REVIEW":
            row.update(work_type="RETAINED_SOURCE_RECOVERY",recovery_cell_id=c["cell_id"])
        elif route=="EXACT_SCOPE_ASSESSMENT_REQUIRED":
            row.update(work_type="EXISTING_QUOTE_SCOPE_ASSESSMENT",required_assessment_ids=c["scope_assessment_required"])
        elif route=="PREREQUISITES_UNRESOLVED":
            row.update(work_type="PREREQUISITE_RESEARCH",prerequisites=decision["blocked_by"])
        else:
            row.update(work_type="INDEPENDENT_ADJUDICATION")
        actions.append(row)
    out=dict(protocol="goal5_exact_scope_adjudication_worksheet_v1",
        decision_challenge=decision,cells=cells,scope_worklist=work,next_actions=actions,
        assessment_history=assessments,inactive_or_unmatched_assessments=unmatched,
        matched_scope_authenticated=False,source_context_authenticated=False,
        independent_review_authenticated=False,selected_alternative=None,best_proven=False,
        execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Scope dispositions are explicit caller assertions for routing only. Review exclusions and all actual counterevidence independently; legacy commercial, numeric, qualification and execution gates remain unchanged. No search exhaustiveness or commercial performance established.")
    return dict(out,scope_adjudication_fingerprint=_fingerprint(out))
