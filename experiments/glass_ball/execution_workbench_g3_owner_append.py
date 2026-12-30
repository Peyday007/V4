"""Private owner-local append of new dependent events or missing money scopes.

Old raw parents are never requested or projected again. Existing capture
receipts and parent projections remain byte-equivalent; new events have the
original exact canonical dependent request identity. No native reader is run.
"""
from execution_intelligence import _fingerprint,_ids
from execution_workbench import _fields
from execution_workbench_g3 import G3_ASOF_CONTRACT_REVISIONS,prepare_g3_cohort_review,_review_journey_exports,_project_cost_owner_coverage,_review_project_commitments
from execution_workbench_g3_owner_exports import _project_capture,_NOT_SUPPLIED
from execution_workbench_g3_owner_intake import _receipt,MAX_APPEND_STAGES,MAX_CAPTURE_ROWS


def append_owner_journey_events(packet,experiment,design,g3_scope,prior_receipt,dependent_captures):
    """Append only new exact dependent captures; never replace a prior capture."""
    if prior_receipt is None or not isinstance(dependent_captures,list) or not 1<=len(dependent_captures)<=MAX_CAPTURE_ROWS:
        raise ValueError("explicit prior owner receipt and bounded new dependent captures required")
    batch,meta=_receipt(prior_receipt,"journey")
    history=list(batch.get("append_history",[]))
    if len(history)>=MAX_APPEND_STAGES:
        raise ValueError("owner event append stage bound reached; preserve receipt for reconciliation")
    plan=prepare_g3_cohort_review(packet,experiment,design,g3_scope)
    if plan["g3_revision"] not in G3_ASOF_CONTRACT_REVISIONS:
        raise ValueError("exact inspected native owner projection revision required")
    base=batch["base_exports"];events=list(batch["event_exports"]);summary=list(batch["capture_receipts"])
    prior=_review_journey_exports(plan,design,experiment,base,events)
    pending={q["args"][0]:q for q in prior["dependent_event_requests"]}
    seen={e["request_id"] for e in events}
    if len(summary)+len(dependent_captures)>MAX_CAPTURE_ROWS:
        raise ValueError("bounded total owner capture count required")
    raw_total=batch["native_rows_supplied"]
    for capture in dependent_captures:
        _fields(capture,("fulfillment_id","native_rows","captured_at","claimed_complete_history"))
        fid=_ids([capture["fulfillment_id"]])[0];q=pending.get(fid)
        raw=capture["native_rows"]
        if q is None or q["request_id"] in seen or not isinstance(raw,list):
            raise ValueError("unique missing exact dependent owner request required")
        seen.add(q["request_id"]);raw_total+=len(raw)
        if raw_total>MAX_CAPTURE_ROWS:raise ValueError("bounded combined owner native rows required")
        out=_project_capture(plan,q,raw,capture["captured_at"],capture["claimed_complete_history"],_NOT_SUPPLIED)
        events.append(out["export"])
        summary.append(dict(request_id=q["request_id"],export_fingerprint=out["export"]["export_fingerprint"],
            **{k:out[k] for k in ("native_rows_supplied","distinct_rows_projected","scope_excluded_rows",
                                  "other_currency_rows","projection_fingerprint")}))
    journey=_review_journey_exports(plan,design,experiment,base,events)
    if "project_commitment_export" in batch:
        _review_project_commitments(plan,_project_cost_owner_coverage(plan),journey,batch["project_commitment_export"])
    history.append(dict(prior_file_sha256=meta["file_sha256"],prior_input_sha256=meta["asserted_original_input_sha256"],
        prior_batch_projection_fingerprint=meta["batch_projection_fingerprint"],prior_event_count=len(batch["event_exports"])))
    result={k:v for k,v in batch.items() if k!="batch_projection_fingerprint"}
    result.update(event_exports=events,capture_receipts=summary,native_rows_supplied=raw_total,
        distinct_rows_projected=sum(r["distinct_rows_projected"] for r in summary),append_history=history)
    return dict(result,batch_projection_fingerprint=_fingerprint(result))


def append_owner_money_captures(packet,experiment,design,g3_scope,prior_receipt,captures,*,project_cost_capture=None,project_total_capture=None):
    """Append missing exact scoped or project money context; never overwrite prior captures."""
    from execution_workbench_g3 import REFERENCE_IDENTITY_PROJECTION,_review_money_exports
    from execution_workbench_g3_owner_exports import _project_scoped_money_captures,_project_money_project_context
    if (prior_receipt is None or not isinstance(captures,list) or len(captures)>MAX_CAPTURE_ROWS
            or not (captures or project_cost_capture is not None or project_total_capture is not None)):
        raise ValueError("explicit prior owner receipt and bounded new scoped captures required")
    batch,meta=_receipt(prior_receipt,"money")
    history=list(batch.get("append_history",[]))
    if len(history)>=MAX_APPEND_STAGES:
        raise ValueError("owner money append stage bound reached; retain receipt for reconciliation")
    plan=prepare_g3_cohort_review(packet,experiment,design,g3_scope)
    if (plan["g3_revision"] not in G3_ASOF_CONTRACT_REVISIONS
            or plan.get("reference_identity_projection")!=REFERENCE_IDENTITY_PROJECTION):
        raise ValueError("exact inspected normalized native money projection required")
    old=batch["money_exports"];seen={e["request_id"] for e in old}
    if len(old)+len(captures)>MAX_CAPTURE_ROWS:raise ValueError("bounded total owner money capture count required")
    new,new_summary,raw_total=_project_scoped_money_captures(plan,captures,seen=seen,raw_total=batch["native_rows_supplied"])
    exports=old+new;summary=batch["capture_receipts"]+new_summary
    money=_review_money_exports(plan,design,g3_scope,exports,[],experiment)
    result={k:v for k,v in batch.items() if k!="batch_projection_fingerprint"}
    raw_total=_project_money_project_context(plan,money,result,raw_total,
        project_cost_capture=project_cost_capture,project_total_capture=project_total_capture)
    stage=dict(prior_file_sha256=meta["file_sha256"],prior_input_sha256=meta["asserted_original_input_sha256"],
        prior_batch_projection_fingerprint=meta["batch_projection_fingerprint"],prior_money_count=len(old))
    if project_cost_capture is not None or project_total_capture is not None or (history and "prior_project_row_present" in history[-1]):
        stage.update(prior_project_row_present="project_row_export" in batch,
                     prior_project_total_present="project_total_export" in batch)
    history.append(stage)
    result.update(money_exports=exports,capture_receipts=summary,native_rows_supplied=raw_total,append_history=history)
    return dict(result,batch_projection_fingerprint=_fingerprint(result))
