"""Private owner-local append of new dependent events or missing money scopes.

Old raw parents are never requested or projected again. Existing capture
receipts and parent projections remain byte-equivalent; new events have the
original exact canonical dependent request identity. No native reader is run.
"""
from execution_intelligence import _fingerprint,_ids
from execution_workbench import _fields
from execution_workbench_g3 import G3_ASOF_CONTRACT_REVISIONS,prepare_g3_cohort_review,_review_journey_exports,_project_cost_owner_coverage,_review_project_commitments
from execution_workbench_g3_owner_exports import _project_capture,_NOT_SUPPLIED
from execution_workbench_g3_owner_intake import _receipt,_validate_journey_parent_history,MAX_APPEND_STAGES,MAX_CAPTURE_ROWS


def append_owner_journey_events(packet,experiment,design,g3_scope,prior_receipt,dependent_captures,*,base_captures=()):
    """Append exact missing base and/or dependent captures; preserve old projections."""
    if (prior_receipt is None or not isinstance(dependent_captures,list) or not isinstance(base_captures,(list,tuple))
        or not 1<=len(dependent_captures)+len(base_captures)<=MAX_CAPTURE_ROWS):
        raise ValueError("explicit prior owner receipt and bounded new journey captures required")
    batch,meta=_receipt(prior_receipt,"journey")
    history=list(batch.get("append_history",[]))
    if len(history)>=MAX_APPEND_STAGES:
        raise ValueError("owner event append stage bound reached; preserve receipt for reconciliation")
    plan=prepare_g3_cohort_review(packet,experiment,design,g3_scope)
    if plan["g3_revision"] not in G3_ASOF_CONTRACT_REVISIONS:
        raise ValueError("exact inspected native owner projection revision required")
    base=list(batch["base_exports"]);events=list(batch["event_exports"])
    base_summary=list(batch["capture_receipts"][:len(base)]);event_summary=list(batch["capture_receipts"][len(base):])
    project=batch.get("project_commitment_export")
    # Validate retained exact context against the same supplied design before
    # any new source claim can enter the batch.
    prior=_review_journey_exports(plan,design,experiment,base,events)
    _validate_journey_parent_history(batch,prior["dependent_event_requests"])
    seen={e["request_id"] for e in base+events}
    if len(base_summary)+len(event_summary)+len(dependent_captures)+len(base_captures)>MAX_CAPTURE_ROWS:
        raise ValueError("bounded total owner capture count required")
    raw_total=batch["native_rows_supplied"]
    def project_new(q,capture,selected,summary):
        nonlocal raw_total,project
        raw=capture["native_rows"]
        if q is None or q["request_id"] in seen or not isinstance(raw,list):
            raise ValueError("unique missing exact journey owner request required")
        seen.add(q["request_id"]);raw_total+=len(raw)
        if raw_total>MAX_CAPTURE_ROWS:raise ValueError("bounded combined owner native rows required")
        out=_project_capture(plan,q,raw,capture["captured_at"],capture["claimed_complete_history"],selected)
        if "project_commitment_export" in out:
            if project is not None:raise ValueError("prior project commitment context cannot be replaced")
            project=out["project_commitment_export"]
        summary.append(dict(request_id=q["request_id"],export_fingerprint=out["export"]["export_fingerprint"],
            **{k:out[k] for k in ("native_rows_supplied","distinct_rows_projected","scope_excluded_rows",
                                  "other_currency_rows","projection_fingerprint")}))
        return out["export"]
    requests={q["request_id"]:q for q in plan["source_requests"] if q["function"]!="entriesOfKinds"}
    for capture in base_captures:
        optional=("project_commitment_ids",) if isinstance(capture,dict) and "project_commitment_ids" in capture else ()
        _fields(capture,("request_id","native_rows","captured_at","claimed_complete_history")+optional)
        rid=_ids([capture["request_id"]])[0]
        base.append(project_new(requests.get(rid),capture,capture.get("project_commitment_ids",_NOT_SUPPLIED),base_summary))
    if base_captures:prior=_review_journey_exports(plan,design,experiment,base,events)
    pending={q["args"][0]:q for q in prior["dependent_event_requests"]}
    for capture in dependent_captures:
        _fields(capture,("fulfillment_id","native_rows","captured_at","claimed_complete_history"))
        fid=_ids([capture["fulfillment_id"]])[0]
        events.append(project_new(pending.get(fid),capture,_NOT_SUPPLIED,event_summary))
    journey=_review_journey_exports(plan,design,experiment,base,events) if dependent_captures else prior
    if project is not None:_review_project_commitments(plan,_project_cost_owner_coverage(plan),journey,project)
    stage=dict(prior_file_sha256=meta["file_sha256"],prior_input_sha256=meta["asserted_original_input_sha256"],
        prior_batch_projection_fingerprint=meta["batch_projection_fingerprint"],prior_event_count=len(batch["event_exports"]))
    if base_captures or (history and "prior_base_count" in history[-1]):
        stage.update(prior_base_count=len(batch["base_exports"]),prior_project_commitment_present="project_commitment_export" in batch)
    history.append(stage);summary=base_summary+event_summary
    result={k:v for k,v in batch.items() if k!="batch_projection_fingerprint"}
    result.update(base_exports=base,event_exports=events,capture_receipts=summary,native_rows_supplied=raw_total,
        distinct_rows_projected=sum(r["distinct_rows_projected"] for r in summary),append_history=history)
    if project is not None:result["project_commitment_export"]=project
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
