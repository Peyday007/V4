"""Dry-run owner capture handoff, with prior exact minimized receipt reuse.

No reader or external action is called, no owner permission is inferred.
Canonical G3 request identities and historical requirements are reused;
the manifest is a private request-planning artifact, not execution authority.
"""
from execution_intelligence import _fingerprint,NOT_AUTHORIZED
from execution_workbench_g3 import (
    prepare_g3_cohort_review,G3_ASOF_CONTRACT_REVISIONS,REFERENCE_IDENTITY_PROJECTION,
    _review_money_exports,_review_journey_exports,_project_cost_owner_coverage,
    _review_project_cost_rows,_review_project_cost_total,_review_project_commitments,
)
from execution_workbench_g3_owner_intake import _receipt,_validate_journey_parent_history


def prepare_owner_capture_requests(packet,experiment,design,g3_scope,*,money_receipt=None,journey_receipt=None):
    """Route exact missing reads and supplied context without repeating them.

    All source requests are only conditional on independently verified source
    owner authorization. Supplied partial/early context requires reconciliation,
    not an automatic reread; complete assertions still need verification.
    """
    plan=prepare_g3_cohort_review(packet,experiment,design,g3_scope)
    if plan["g3_revision"] not in G3_ASOF_CONTRACT_REVISIONS or plan.get("reference_identity_projection")!=REFERENCE_IDENTITY_PROJECTION:
        raise ValueError("exact inspected normalized owner capture contract required")
    mb,mp=_receipt(money_receipt,"money");jb,jp=_receipt(journey_receipt,"journey")
    money=_review_money_exports(plan,design,g3_scope,mb.get("money_exports",[]),[],experiment)
    journey=_review_journey_exports(plan,design,experiment,jb.get("base_exports",[]),jb.get("event_exports",[]))
    _validate_journey_parent_history(jb,journey["dependent_event_requests"])
    statuses={s["request_id"]:s for s in (*money["source_reviews"],*journey["source_reviews"])}
    requests=plan["source_requests"]+journey["dependent_event_requests"]
    scoped=[];missing=[];retained=[]
    for q in requests:
        rid=q["request_id"];source=statuses[rid];status=source["source_status"]
        if status=="EXPORT_MISSING":
            route="REQUEST_IF_SOURCE_OWNER_AUTHORIZES";missing.append(rid)
        else:
            retained.append(rid)
            route=("VERIFY_SUPPLIED_HISTORY_INDEPENDENTLY" if status=="COMPLETE_HISTORY_ASSERTED_UNAUTHENTICATED"
                   else "RECONCILE_SUPPLIED_HISTORY")
        scoped.append(dict(request=q,source=source,route=route,automatic_read_authorized=False))
    coverage=_project_cost_owner_coverage(plan)
    row_review=(_review_project_cost_rows(plan,coverage,money,mb["project_row_export"])
                if "project_row_export" in mb else None)
    total_review=(_review_project_cost_total(plan,coverage,money,mb["project_total_export"],project_rows=row_review)
                  if "project_total_export" in mb else None)
    commit_review=(_review_project_commitments(plan,coverage,journey,jb["project_commitment_export"])
                   if "project_commitment_export" in jb else None)
    aggregate=rows=commitments=None
    if (q:=coverage["project_total_request"]) is not None:
        aggregate=dict(request=q,route=("REQUEST_OWNER_PROJECT_AGGREGATE_IF_AUTHORIZED" if total_review is None
            else "RECONCILE_SUPPLIED_PROJECT_AGGREGATE"),automatic_read_authorized=False,
            source=None if total_review is None else {k:total_review[k] for k in (
                "export_fingerprint","captured_at","source_status","asserted_context_contradiction",
                "project_total_review_fingerprint")})
        if total_review is not None:
            aggregate["source"]["history_review_reasons"]=total_review.get("history_review_reasons",[])
            aggregate["source"]["missing_project_cost_kinds"]=total_review.get("missing_project_cost_kinds",[])
    if (q:=coverage["bounded_row_context"]) is not None:
        rows=dict(request=q,route=("OPTIONAL_EXPLICIT_BOUNDED_SELECTION_IF_DECISION_RELEVANT_AND_AUTHORIZED"
            if row_review is None else "RECONCILE_SUPPLIED_BOUNDED_ROWS"),automatic_read_authorized=False,
            source=None if row_review is None else dict(export_fingerprint=row_review["export_fingerprint"],
                row_review_fingerprint=row_review["project_row_review_fingerprint"],
                asserted_context_contradiction=row_review["asserted_context_contradiction"],
                row_count=len(row_review["row_reviews"]),captured_at=row_review["captured_at"]))
    if (projection:=coverage["commitment_owner_projection"]) is not None:
        scoped_status=statuses[projection["existing_request_id"]]
        route=("RECONCILE_SUPPLIED_PROJECT_COMMITMENTS" if commit_review is not None else
               "PROJECT_SELECTION_FROM_SAME_SCOPED_CAPTURE_IF_AUTHORIZED" if scoped_status["source_status"]=="EXPORT_MISSING" else
               "REUSE_RETAINED_OWNER_CAPTURE_IF_AUTHORIZED")
        commitments=dict(projection=projection,route=route,new_reader_invocations_requested=0,
            existing_scoped_export_fingerprint=scoped_status["export_fingerprint"],automatic_read_authorized=False,
            source=None if commit_review is None else dict(export_fingerprint=commit_review["export_fingerprint"],
                project_commitment_review_fingerprint=commit_review["project_commitment_review_fingerprint"],
                asserted_context_contradiction=commit_review["asserted_context_contradiction"],
                row_count=len(commit_review["row_reviews"]),captured_at=commit_review["captured_at"]))
    out=dict(protocol="goal5_owner_capture_request_manifest_v1",review_request_fingerprint=plan["review_request_fingerprint"],
        design_fingerprint=plan["design_fingerprint"],source_revision=plan["g3_revision"],project_id=plan["project_id"],
        currency=plan["currency"],cutoff=plan["cutoff"],scoped_requests=scoped,
        new_scoped_capture_request_ids=missing,retained_scoped_capture_request_ids=retained,
        project_context=dict(status=coverage["status"],aggregate=aggregate,bounded_rows=rows,commitments=commitments),
        unmapped_unit_ids=coverage["unmapped_unit_ids"],
        missing_binding_receipt_unit_ids=[u["unit_id"] for u in plan["units"] if u["binding_receipt_missing"]],
        owner_receipts=dict(money=mp,journey=jp),
        native_read_executed=False,actual_receipts_authenticated=False,execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Private dry-run request routing only. Missing requests are conditional on separately verified owner authority. "
        "Retained complete, partial and early assertions are not authenticated. Reconcile original history and all eligible units; "
        "no allocation, actual cost completeness, or superiority inferred. A bounded sample or separate project selection "
        "does not trigger an automatic reader or prove absent costs.")
    return dict(out,manifest_fingerprint=_fingerprint(out))
