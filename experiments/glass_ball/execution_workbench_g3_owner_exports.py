"""Owner-local batch projection of explicitly supplied native journey rows.

This module never calls an owner reader, accesses a database or authenticates a
receipt. Run inside the source owner's authorized environment; only the minimum
projection may leave that environment. All emitted source packets use the
existing canonical G5 request, cutoff, and intake contracts.
"""
from hashlib import sha256
import re
from execution_intelligence import _fingerprint, _ids, _time, NOT_AUTHORIZED
from execution_workbench import _fields
from execution_workbench_g3 import (
    G3_ASOF_CONTRACT_REVISIONS, prepare_g3_cohort_review,
    _review_journey_exports, _project_cost_owner_coverage, _review_project_commitments,
)

_NOT_SUPPLIED=object()


def _minimum_projection(q,row):
    hashed=q["owner_side_sha256_fields"]
    try:
        out={field:row[field] for field in q["minimum_projection_fields"] if field not in hashed.values()}
        for raw,field in hashed.items():
            value=row[raw]
            if value is not None and not isinstance(value,str):
                raise ValueError("native private reference must be text or null")
            out[field]=None if value is None else sha256(value.encode("utf-8")).hexdigest()
    except (KeyError,TypeError):
        raise ValueError("missing native owner projection field") from None
    return out


def _export(q,rows,captured_at,claimed_complete,*,project=False):
    out=dict(request_id=q["existing_request_id"] if project else q["request_id"],
             source_revision=q["revision"],source_blob=q["blob"],captured_at=captured_at,
             cutoff=q["cutoff"],claimed_complete_history=claimed_complete,rows=rows)
    if project:out["owner_projection_id"]=q["owner_projection_id"]
    return dict(out,export_fingerprint=_fingerprint(out))


def _project_capture(plan,q,native_rows,captured_at,claimed_complete_history,project_commitment_ids):
    if type(claimed_complete_history) is not bool or not isinstance(native_rows,list) or len(native_rows)>20000:
        raise ValueError("bounded native rows and explicit completeness assertion required")
    _time(captured_at)
    function=q["function"]
    project=q["project_id"];currency=q["currency"]
    units={u["unit_id"]:u["binding"] for u in plan["units"]}
    opportunities={units[uid]["opportunity_id"] for uid in q["consumer_unit_ids"]}
    selected=None;coverage=None
    if project_commitment_ids is not _NOT_SUPPLIED:
        if function!="listCommitments":raise ValueError("project commitment selection requires native commitment reader")
        coverage=_project_cost_owner_coverage(plan)
        selected_ids=_ids(project_commitment_ids)
        if len(selected_ids)!=len(set(selected_ids)) or len(selected_ids)>coverage["commitment_owner_projection"]["maximum_projected_rows"]:
            raise ValueError("unique bounded project commitment selection required")
        selected=set(selected_ids)
    seen=set();scoped=[];project_rows=[];found=set();excluded=0;other_currency=0;distinct=0
    for row in native_rows:
        if not isinstance(row,dict) or row.get("projectId")!=project:
            raise ValueError("native row outside exact owner project")
        rid=_ids([row.get("id")])[0]
        if rid in seen:raise ValueError("duplicate native row in owner capture")
        seen.add(rid)
        if "opportunityId" not in row:raise ValueError("explicit native opportunity scope required")
        opp=row["opportunityId"]
        if opp is not None:_ids([opp])
        if function=="listCommitments":
            row_currency=row.get("currency")
            if not isinstance(row_currency,str) or not re.fullmatch(r"[A-Z]{3}",row_currency):
                raise ValueError("explicit valid native commitment currency required before exclusion")
            same=row_currency==currency
            included=same and opp in opportunities
            chosen=selected is not None and rid in selected
            if chosen and not same:raise ValueError("selected project commitment outside exact currency")
            if chosen:found.add(rid)
            if not included:excluded+=1
            if not same:other_currency+=1
            if not included and not chosen:continue
            projection=_minimum_projection(q,row);distinct+=1
            if included:scoped.append(projection)
            if chosen:project_rows.append(dict(projection))
            continue
        if opp not in opportunities or function=="fulfillmentEvents" and row.get("fulfillmentId")!=q["args"][0]:
            raise ValueError("native row outside exact owner opportunity or parent")
        if "currency" in q["minimum_projection_fields"] and row.get("currency")!=currency:
            if not (function=="observationsFor" and row.get("currency") is None and row.get("amountCents") is None):
                raise ValueError("native row outside exact owner currency")
        scoped.append(_minimum_projection(q,row));distinct+=1
    if selected is not None and selected!=found:raise ValueError("selected project commitment not present in owner capture")
    ex=_export(q,scoped,captured_at,claimed_complete_history)
    out=dict(protocol="goal5_owner_journey_projection_v1",export=ex,
             native_rows_supplied=len(native_rows),distinct_rows_projected=distinct,
             scope_excluded_rows=excluded,other_currency_rows=other_currency,
             actual_receipts_authenticated=False,execution_authorized=False,authority=NOT_AUTHORIZED,
             limitation="Only owner-supplied context; excluded or missing rows are not proof of zero costs, receipt authentication, or completeness.")
    if selected is not None:
        project_export=_export(coverage["commitment_owner_projection"],project_rows,captured_at,False,project=True)
        out["project_commitment_export"]=project_export
    return dict(out,projection_fingerprint=_fingerprint(out))


def project_owner_journey_export(packet,experiment,cohort,g3_scope,request_id,native_rows,captured_at,
                                 *,claimed_complete_history=False,prior_journey_exports=_NOT_SUPPLIED,
                                 project_commitment_ids=_NOT_SUPPLIED):
    """Build one scoped export and optional bounded commitment projection.

    Native rows are only supplied by the owner. For the existing project-wide
    listCommitments reader, only mapped same-currency rows enter the scoped
    export; an explicit selected ID list may additionally project relevant
    same-currency project commitments from that same capture without rehashing
    shared rows. Other project/currency or dependent-parent mismatches cannot
    be relabeled as eligible-unit evidence. Completeness is an assertion only.
    """
    plan=prepare_g3_cohort_review(packet,experiment,cohort,g3_scope)
    if plan["g3_revision"] not in G3_ASOF_CONTRACT_REVISIONS:
        raise ValueError("inspected native owner projection revision required")
    request_id=_ids([request_id])[0]
    q=next((r for r in plan["source_requests"] if r["request_id"]==request_id and r["function"]!="entriesOfKinds"),None)
    if q is None:
        if prior_journey_exports is _NOT_SUPPLIED or not isinstance(prior_journey_exports,list):
            raise ValueError("exact dependent request and prior parent exports required")
        prior=_review_journey_exports(plan,cohort,experiment,prior_journey_exports,[])
        q=next((r for r in prior["dependent_event_requests"] if r["request_id"]==request_id),None)
        if q is None:raise ValueError("unknown exact dependent owner request")
    elif prior_journey_exports is not _NOT_SUPPLIED:
        raise ValueError("prior parent exports allowed only for dependent owner request")
    out=_project_capture(plan,q,native_rows,captured_at,claimed_complete_history,project_commitment_ids)
    if q["function"]=="fulfillmentEvents":
        _review_journey_exports(plan,cohort,experiment,prior_journey_exports,[out["export"]])
    else:
        journey=_review_journey_exports(plan,cohort,experiment,[out["export"]],[])
        if "project_commitment_export" in out:
            _review_project_commitments(plan,_project_cost_owner_coverage(plan),journey,out["project_commitment_export"])
    return out


def project_owner_journey_exports(packet,experiment,cohort,g3_scope,captures,*,dependent_captures=()):
    """Project a supplied set of owner captures in one canonical review.

    Each base capture uses the exact request_id; each dependent capture uses
    the exact fulfillment_id obtained from the supplied parent capture. No
    captured row is fetched by this function. One project commitment capture
    may supply an explicit bounded extra selection from the same raw rows.
    """
    if not isinstance(captures,list) or not isinstance(dependent_captures,(list,tuple)):
        raise ValueError("explicit bounded owner capture lists required")
    if len(captures)+len(dependent_captures)>20000:
        raise ValueError("bounded owner capture lists required")
    plan=prepare_g3_cohort_review(packet,experiment,cohort,g3_scope)
    if plan["g3_revision"] not in G3_ASOF_CONTRACT_REVISIONS:
        raise ValueError("inspected native owner projection revision required")
    requests={r["request_id"]:r for r in plan["source_requests"] if r["function"]!="entriesOfKinds"}
    seen=set();base=[];events=[];summary=[];project_export=None;raw_total=0
    def project(q,capture,selected):
        nonlocal raw_total,project_export
        raw=capture["native_rows"]
        if not isinstance(raw,list):raise ValueError("explicit native owner row list required")
        raw_total+=len(raw)
        if raw_total>20000:raise ValueError("bounded total owner rows required")
        out=_project_capture(plan,q,raw,capture["captured_at"],capture["claimed_complete_history"],selected)
        if "project_commitment_export" in out:
            if project_export is not None:raise ValueError("duplicate project commitment owner capture")
            project_export=out["project_commitment_export"]
        summary.append(dict(request_id=q["request_id"],export_fingerprint=out["export"]["export_fingerprint"],
            **{k:out[k] for k in ("native_rows_supplied","distinct_rows_projected","scope_excluded_rows",
                                  "other_currency_rows","projection_fingerprint")}))
        return out["export"]
    for capture in captures:
        required=("request_id","native_rows","captured_at","claimed_complete_history")
        optional=("project_commitment_ids",) if isinstance(capture,dict) and "project_commitment_ids" in capture else ()
        _fields(capture,required+optional)
        rid=_ids([capture["request_id"]])[0]
        if rid not in requests or rid in seen:raise ValueError("unique exact base owner request required")
        seen.add(rid)
        base.append(project(requests[rid],capture,capture.get("project_commitment_ids",_NOT_SUPPLIED)))
    prior=_review_journey_exports(plan,cohort,experiment,base,[])
    dependent={q["args"][0]:q for q in prior["dependent_event_requests"]}
    for capture in dependent_captures:
        _fields(capture,("fulfillment_id","native_rows","captured_at","claimed_complete_history"))
        fid=_ids([capture["fulfillment_id"]])[0];q=dependent.get(fid)
        if q is None or q["request_id"] in seen:raise ValueError("unique exact dependent fulfillment owner capture required")
        seen.add(q["request_id"])
        events.append(project(q,capture,_NOT_SUPPLIED))
    journey=_review_journey_exports(plan,cohort,experiment,base,events) if events else prior
    if project_export is not None:
        _review_project_commitments(plan,_project_cost_owner_coverage(plan),journey,project_export)
    out=dict(protocol="goal5_owner_journey_projection_batch_v1",base_exports=base,event_exports=events,
        capture_receipts=summary,native_rows_supplied=raw_total,distinct_rows_projected=sum(r["distinct_rows_projected"] for r in summary),
        actual_receipts_authenticated=False,execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Owner-supplied context only; no sources read, no authentication or completeness inferred.")
    if project_export is not None:out["project_commitment_export"]=project_export
    return dict(out,batch_projection_fingerprint=_fingerprint(out))
