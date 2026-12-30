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


def _journey_projection_receipt(export,raw_count,distinct,excluded,other_currency,project_export=_NOT_SUPPLIED):
    """Canonical exact single-capture receipt, also replayable from minimized rows."""
    out=dict(protocol="goal5_owner_journey_projection_v1",export=export,
             native_rows_supplied=raw_count,distinct_rows_projected=distinct,
             scope_excluded_rows=excluded,other_currency_rows=other_currency,
             actual_receipts_authenticated=False,execution_authorized=False,authority=NOT_AUTHORIZED,
             limitation="Only owner-supplied context; excluded or missing rows are not proof of zero costs, receipt authentication, or completeness.")
    if project_export is not _NOT_SUPPLIED:out["project_commitment_export"]=project_export
    return dict(out,projection_fingerprint=_fingerprint(out))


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
    project_export=_NOT_SUPPLIED if selected is None else _export(
        coverage["commitment_owner_projection"],project_rows,captured_at,False,project=True)
    return _journey_projection_receipt(ex,len(native_rows),distinct,excluded,other_currency,project_export)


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


def _project_scoped_money_captures(plan,captures,*,seen=(),raw_total=0):
    """One exact scoped native projection pass, reused for new missing scopes."""
    from execution_workbench_g3 import project_g3_owner_money_row
    requests={q["request_id"]:q for q in plan["source_requests"] if q["function"]=="entriesOfKinds"}
    if not isinstance(captures,list) or len(captures)+len(seen)>len(requests):
        raise ValueError("bounded exact owner money captures required")
    seen=set(seen);exports=[];summary=[]
    for capture in captures:
        _fields(capture,("request_id","native_rows","captured_at","claimed_complete_history"))
        rid=_ids([capture["request_id"]])[0];q=requests.get(rid);rows=capture["native_rows"]
        if q is None or rid in seen or not isinstance(rows,list) or type(capture["claimed_complete_history"]) is not bool:
            raise ValueError("unique exact scoped money capture required")
        seen.add(rid);_time(capture["captured_at"]);raw_total+=len(rows)
        if raw_total>20000:raise ValueError("bounded combined native money rows required")
        projected=[project_g3_owner_money_row(q,row) for row in rows]
        export=_export(q,projected,capture["captured_at"],capture["claimed_complete_history"])
        exports.append(export)
        summary.append(dict(request_id=rid,export_fingerprint=export["export_fingerprint"],native_rows_supplied=len(rows),
                            projected_rows=len(projected)))
    return exports,summary,raw_total


def project_owner_money_exports(packet,experiment,cohort,g3_scope,captures,*,project_cost_capture=None,project_total_capture=None):
    """Build normalized exact native money exports from supplied owner captures.

    Scoped captures correspond to entriesOfKinds, without filtering malformed
    or foreign rows. A separate project-wide listMoneyEntries sample may
    supply explicitly selected cost/commitment IDs, never complete history.
    Separate captures remain distinct even when row IDs overlap; the existing
    intake reconciles contradictions rather than silently replacing history.
    Optional native totalsByKind(asOf) capture is exact sparse aggregate context;
    it does not fill absent kinds or prove cost completeness.
    This function asserts no allocations, payment authentication or outcomes.
    """
    from execution_workbench_g3 import REFERENCE_IDENTITY_PROJECTION,_review_money_exports
    plan=prepare_g3_cohort_review(packet,experiment,cohort,g3_scope)
    if plan["g3_revision"] not in G3_ASOF_CONTRACT_REVISIONS or plan.get("reference_identity_projection")!=REFERENCE_IDENTITY_PROJECTION:
        raise ValueError("exact inspected opt-in native money projection required")
    exports,summary,raw_total=_project_scoped_money_captures(plan,captures)
    money=_review_money_exports(plan,cohort,g3_scope,exports,[],experiment)
    out=dict(protocol="goal5_owner_money_projection_batch_v1",money_exports=exports,capture_receipts=summary,
        actual_receipts_authenticated=False,execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Owner-supplied evidence only. Bounded samples, missing rows, and completeness assertions do not prove actual costs, allocation, or receipts.")
    raw_total=_project_money_project_context(plan,money,out,raw_total,
        project_cost_capture=project_cost_capture,project_total_capture=project_total_capture)
    out["native_rows_supplied"]=raw_total
    return dict(out,batch_projection_fingerprint=_fingerprint(out))


def _project_money_project_context(plan,money,out,raw_total,*,project_cost_capture=None,project_total_capture=None):
    """Reconcile exact retained project context and only project newly supplied context."""
    from execution_workbench_g3 import (project_g3_owner_money_row,_review_project_cost_rows,
        _review_project_cost_total,_PROJECT_COST_KINDS,_PROJECT_TOTAL_KINDS)
    coverage=_project_cost_owner_coverage(plan)
    if project_cost_capture is not None and "project_row_export" in out:
        raise ValueError("prior owner project row context cannot be replaced")
    if project_total_capture is not None and "project_total_export" in out:
        raise ValueError("prior owner project total context cannot be replaced")
    project_rows=(_review_project_cost_rows(plan,coverage,money,out["project_row_export"])
                  if "project_row_export" in out else None)
    if project_cost_capture is not None:
        _fields(project_cost_capture,("request_id","native_rows","captured_at","selected_cost_ids"))
        q=coverage["bounded_row_context"]
        rows=project_cost_capture["native_rows"];selected_ids=_ids(project_cost_capture["selected_cost_ids"])
        if (q is None or project_cost_capture["request_id"]!=q["request_id"] or not isinstance(rows,list)
            or len(rows)>q["args"][0]["limit"] or len(selected_ids)>len(rows) or len(selected_ids)!=len(set(selected_ids))):
            raise ValueError("exact bounded native project cost selection required")
        raw_total+=len(rows)
        if raw_total>20000:raise ValueError("bounded combined native money rows required")
        _time(project_cost_capture["captured_at"])
        selected=set(selected_ids);found=set();row_ids=set();projected=[]
        for row in rows:
            if (not isinstance(row,dict) or row.get("projectId")!=plan["project_id"] or row.get("currency")!=plan["currency"]
                or "opportunityId" not in row or row.get("kind") not in _PROJECT_TOTAL_KINDS):
                raise ValueError("exact native project, currency, opportunity discriminator and kind required before selection")
            rid=_ids([row.get("id")])[0]
            if row["opportunityId"] is not None:_ids([row["opportunityId"]])
            if rid in row_ids:raise ValueError("duplicate native project sample row")
            row_ids.add(rid)
            if rid in selected:
                if row["kind"] not in _PROJECT_COST_KINDS:raise ValueError("selected project row is not a cost/commitment")
                projected.append(project_g3_owner_money_row(q,row));found.add(rid)
        if found!=selected:raise ValueError("selected cost row absent from exact native capture")
        export=_export(q,projected,project_cost_capture["captured_at"],False)
        project_rows=_review_project_cost_rows(plan,coverage,money,export)
        out.update(project_row_export=export,project_unselected_rows=len(rows)-len(projected),
                   project_native_rows_supplied=len(rows))
    if project_total_capture is not None:
        _fields(project_total_capture,("request_id","captured_at","claimed_complete_as_of","native_totals_by_kind"))
        q=coverage["project_total_request"]
        if q is None or project_total_capture["request_id"]!=q["request_id"]:
            raise ValueError("exact inspected native project total request required")
        totals=project_total_capture["native_totals_by_kind"]
        if not isinstance(totals,dict) or any(k not in _PROJECT_TOTAL_KINDS or type(v) is not int or not 0<=v<=2**53-1 for k,v in totals.items()):
            raise ValueError("exact sparse native project totals and safe cents required")
        total=dict(request_id=q["request_id"],source_revision=q["revision"],source_blob=q["blob"],
                   project_id=q["project_id"],currency=q["currency"],cutoff=q["cutoff"],
                   captured_at=project_total_capture["captured_at"],
                   claimed_complete_as_of=project_total_capture["claimed_complete_as_of"],
                   totals_by_kind=dict(totals))
        total=dict(total,export_fingerprint=_fingerprint(total))
        _review_project_cost_total(plan,coverage,money,total,project_rows=project_rows)
        out["project_total_export"]=total
    elif "project_total_export" in out:
        _review_project_cost_total(plan,coverage,money,out["project_total_export"],project_rows=project_rows)
    return raw_total
