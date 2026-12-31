"""Shared local source snapshot work for explicitly supplied independent scopes.

Only physical page context is grouped, never a decision or source judgment.
There is no transport here. A separately authorized source owner can supply
exact captured bodies or unavailable dispositions to the pinned population.
"""
from copy import deepcopy

from execution_intelligence import NOT_AUTHORIZED,_fingerprint,_ids,_time
from execution_workbench import _fields
from execution_workbench_sources import prepare,_route,_page_digest

MAX_CASES=32
MAX_PROJECTED_BODY_BYTES=32*1024*1024
_COMMON_CAPTURE_PROTOCOL="goal5_explicit_source_population_common_capture_plan_v1"
_UNSET=object()


def _group_identity(packet,url,common_captured_at=None):
    # Exact origin and URL, never a semantic or alternative equivalence.
    if common_captured_at is None:
        return dict(origin=packet["origin"],as_of=packet["as_of"],url=url)
    return dict(origin=packet["origin"],common_captured_at=common_captured_at,url=url)


def prepare_source_population(cases,*,common_captured_at=_UNSET):
    """Plan exact URL snapshots; optionally commit one shared capture time.

    The legacy origin/cutoff/URL grouping is unchanged. The explicit common
    capture may be reused across different cutoffs only if it did not
    postdate any valid case cutoff. Every original scope stays distinct.
    """
    common=common_captured_at is not _UNSET
    captured=_time(common_captured_at) if common else None
    if not common:common_captured_at=None
    if not isinstance(cases,list) or not 1<=len(cases)<=MAX_CASES:
        raise ValueError("explicit source population of 1 to 32 cases required")
    if any(not isinstance(c,dict) or "case_id" not in c for c in cases):
        raise ValueError("each explicit source population case needs an opaque case ID")
    ids=_ids([c["case_id"] for c in cases])
    if len(set(ids))!=len(ids):
        raise ValueError("duplicate explicit source population case ID")
    rows=[];groups={};separate=0;requested=0
    for c in cases:
        try:
            _fields(c,("case_id","request","directives"))
            packet=prepare(c["request"],c["directives"])
        except (KeyError,TypeError):
            rows.append(dict(case_id=c["case_id"],status="INTAKE_ERROR",packet=None,
                             error="incomplete or malformed explicit source case"))
            continue
        except ValueError as exc:
            rows.append(dict(case_id=c["case_id"],status="INTAKE_ERROR",packet=None,error=str(exc)))
            continue
        if common and captured>_time(packet["as_of"]):
            raise ValueError("common source capture cannot postdate any valid case cutoff")
        rows.append(dict(case_id=c["case_id"],status="CONTEXT_ONLY",packet=packet,error=None))
        urls=set()
        for work in packet["work_items"]:
            for url in work["urls"]:
                urls.add(url)
                identity=_group_identity(packet,url,common_captured_at)
                key=_fingerprint(identity)
                if key not in groups:
                    groups[key]=dict(group_id=key,**identity,consumers=[])
                    if common:groups[key]["assessment_cutoffs"]=[]
                consumer=dict(case_id=c["case_id"],scope_fingerprint=packet["scope_fingerprint"],
                    work_fingerprint=packet["work_fingerprint"],work_id=work["work_id"],
                    task_id=work["task_id"],alternative=work["alternative"])
                if common:
                    consumer["as_of"]=packet["as_of"]
                    if packet["as_of"] not in groups[key]["assessment_cutoffs"]:
                        groups[key]["assessment_cutoffs"].append(packet["as_of"])
                groups[key]["consumers"].append(consumer)
                requested+=1
        separate+=len(urls)
    count=sum(r["status"]=="CONTEXT_ONLY" for r in rows)
    out=dict(protocol=_COMMON_CAPTURE_PROTOCOL if common else "goal5_explicit_source_population_plan_v1",case_count=len(rows),context_count=count,
        intake_error_count=len(rows)-count,status=("CONTEXT_ONLY" if count==len(rows) else
            "PARTIAL_INTAKE" if count else "NO_CASE_CONTEXT"),
        cases=deepcopy(rows),groups=deepcopy(list(groups.values())),requested_context_count=requested,
        separate_case_url_count=separate,shared_group_count=len(groups),
        avoided_duplicate_context_captures=separate-len(groups),selection=None,source_reads=0,
        source_context_authenticated=False,source_freshness_authenticated=False,execution_authorized=False,
        authority=NOT_AUTHORIZED,
        limitation="Grouping exact public URL, origin and assessment cutoff is for a single explicitly imported capture only; every case task needs independent scope review.")
    if common:
        out.update(common_captured_at=common_captured_at,
            limitation="Grouping exact public URL and origin at one caller-asserted capture time at or before all valid original cutoffs; every individual case/alternative still needs independent scope review.")
    return dict(out,plan_fingerprint=_fingerprint(out))


def import_source_population_snapshots(cases,plan,snapshots,*,expected_plan_fingerprint,captured_at):
    """Rebuild the plan, validate all original group results, route locally.

    Capture time and body digest are caller assertions, not authenticated
    capture or independent proof. One shared capture timestamp is required;
    callers with different capture intervals must provide separate plans.
    """
    common=isinstance(plan,dict) and plan.get("protocol")==_COMMON_CAPTURE_PROTOCOL
    rebuilt=(prepare_source_population(cases,common_captured_at=plan.get("common_captured_at"))
             if common else prepare_source_population(cases))
    if (plan!=rebuilt or expected_plan_fingerprint!=rebuilt["plan_fingerprint"]
            or common and _fingerprint(plan)!=_fingerprint(rebuilt)):
        raise ValueError("changed or out-of-scope source population plan")
    captured=_time(captured_at)
    common_at=rebuilt["common_captured_at"] if common else None
    if common and captured_at!=common_at:
        raise ValueError("snapshot timestamp must equal exact planned common capture")
    groups={g["group_id"]:g for g in rebuilt["groups"]}
    if any(captured>_time(cutoff) for g in groups.values()
           for cutoff in (g["assessment_cutoffs"] if common else [g["as_of"]])):
        raise ValueError("snapshot capture cannot postdate a scoped assessment cutoff")
    if not isinstance(snapshots,list) or len(snapshots)!=len(groups):
        raise ValueError("every planned source group requires one exact snapshot or unavailable disposition")
    by_id={};projected=0
    for row in snapshots:
        _fields(row,("group_id","text","text_sha256","error"))
        key=row["group_id"]
        if not isinstance(key,str) or key not in groups or key in by_id:
            raise ValueError("unknown or duplicate exact source snapshot group")
        text=row["text"];err=row["error"]
        if text is None:
            if row["text_sha256"] is not None or not isinstance(err,str) or not err.strip() or len(err)>180:
                raise ValueError("explicit bounded unavailable source disposition required")
        else:
            if not isinstance(text,str) or not text.strip() or err is not None or _page_digest(text)!=row["text_sha256"]:
                raise ValueError("exact source snapshot text digest required")
            # The returned canonical collections contain one copy per case,
            # not one per question. Reject oversized inputs instead of truncating.
            projected+=len(text.encode("utf-8"))*len({x["case_id"] for x in groups[key]["consumers"]})
            if projected>MAX_PROJECTED_BODY_BYTES:
                raise ValueError("projected source snapshot bodies exceed bounded population size")
        by_id[key]=deepcopy(row)
    # Each exact group is covered once. Construct ordinary validated
    # collections without a reader, leaving every task/alternative separate.
    rows=[]
    for case in rebuilt["cases"]:
        if case["status"]!="CONTEXT_ONLY":
            rows.append(dict(case_id=case["case_id"],status="INTAKE_ERROR",collection=None,error=case["error"]))
            continue
        packet=case["packet"]
        urls=list(dict.fromkeys(u for w in packet["work_items"] for u in w["urls"]))
        pages=[];errors=[]
        for url in urls:
            key=_fingerprint(_group_identity(packet,url,common_at))
            snapshot=by_id[key]
            if snapshot["text"] is None:
                errors.append(dict(url=url,error=snapshot["error"]))
            else:
                pages.append(dict(url=url,text=snapshot["text"],text_sha256=snapshot["text_sha256"]))
        items,missing=_route(packet,pages)
        requested=sum(len(w["urls"]) for w in packet["work_items"])
        result=dict(deepcopy(packet),protocol="goal5_untrusted_source_collection_v1",
            captured_at=captured_at,source_freshness_authenticated=False,capture_origin="IMPORTED_EXPLICIT_SNAPSHOT",
            pages=pages,review_items=items,missing_reads=missing,retrieval_errors=errors,
            metrics=dict(requested_reads=requested,unique_reads=len(urls),retrieved_pages=len(pages),
                         avoided_duplicate_reads=requested-len(urls)),source_context_authenticated=False,best_proven=False)
        result["collection_fingerprint"]=_fingerprint(result)
        rows.append(dict(case_id=case["case_id"],status="CONTEXT_ONLY",collection=result,error=None))
    missing_groups=sum(r["text"] is None for r in by_id.values())
    status=rebuilt["status"] if rebuilt["intake_error_count"] else ("PARTIAL_SOURCE_CONTEXT" if missing_groups else "CONTEXT_ONLY")
    out=dict(protocol="goal5_imported_source_population_v1",plan_fingerprint=expected_plan_fingerprint,
             capture_origin="IMPORTED_EXPLICIT_SNAPSHOT",captured_at=captured_at,
             case_count=rebuilt["case_count"],context_count=rebuilt["context_count"],
             intake_error_count=rebuilt["intake_error_count"],status=status,cases=rows,
             group_count=len(groups),snapshot_results=[by_id[g["group_id"]] for g in rebuilt["groups"]],
             missing_group_count=missing_groups,source_reads=0,selection=None,
             source_context_authenticated=False,source_freshness_authenticated=False,
             execution_authorized=False,authority=NOT_AUTHORIZED)
    return dict(out,population_fingerprint=_fingerprint(out))


def _rebuild_population_review(cases,plan,population,expected_population_fingerprint):
    """Private current exact replay; caller cannot substitute cached routing."""
    if not isinstance(population,dict):
        raise ValueError("exact original source population receipt required")
    try:
        verified=import_source_population_snapshots(cases,plan,population["snapshot_results"],
            expected_plan_fingerprint=population["plan_fingerprint"],captured_at=population["captured_at"])
    except KeyError as exc:
        raise ValueError("incomplete original source population receipt") from exc
    if verified!=population or verified["population_fingerprint"]!=expected_population_fingerprint:
        raise ValueError("changed or out-of-scope source population receipt")
    return verified,_worksheet_from_verified_population(plan,verified)


def _worksheet_from_verified_population(plan,verified):
    """Only an internally constructed or independently rebuilt exact population."""
    expected_population_fingerprint=verified["population_fingerprint"]
    common=plan["protocol"]==_COMMON_CAPTURE_PROTOCOL
    common_at=plan["common_captured_at"] if common else None
    snapshots={r["group_id"]:r for r in verified["snapshot_results"]}
    groups={}
    for g in plan["groups"]:
        shot=snapshots[g["group_id"]]
        identity=_group_identity(g,g["url"],common_at)
        groups[g["group_id"]]=dict(group_id=g["group_id"],**identity,
            text=shot["text"],text_sha256=shot["text_sha256"],error=shot["error"],obligations=[])
        if common:groups[g["group_id"]]["assessment_cutoffs"]=deepcopy(g["assessment_cutoffs"])
    rows=[];reviewed_slots=0;missing_slots=0;unassigned=0;case_pages=0;case_body_bytes=0
    for row in verified["cases"]:
        if row["status"]!="CONTEXT_ONLY":
            rows.append(dict(case_id=row["case_id"],status="INTAKE_ERROR",error=row["error"],
                             collection_fingerprint=None,scope_fingerprint=None,review_obligation_count=0,
                             missing_obligation_count=0,unassigned_pending_tasks=[]))
            continue
        c=row["collection"]
        jobs={w["work_id"]:w for w in c["work_items"]}
        for field,status in (("review_items","UNREVIEWED"),("missing_reads","MISSING_SOURCE")):
            for item in c[field]:
                key=_fingerprint(_group_identity(c,item["url"],common_at))
                work=jobs[item["work_id"]]
                obligation=dict(case_id=row["case_id"],status=status,
                    scope_fingerprint=c["scope_fingerprint"],collection_fingerprint=c["collection_fingerprint"],
                    **deepcopy(item),**{k:work[k] for k in ("question","decision","evidence_needed")})
                if common:obligation["as_of"]=c["as_of"]
                groups[key]["obligations"].append(obligation)
        nr=len(c["review_items"]);nm=len(c["missing_reads"])
        reviewed_slots+=nr;missing_slots+=nm;unassigned+=len(c["unassigned_pending_tasks"])
        case_pages+=len(c["pages"]);case_body_bytes+=sum(len(x["text"].encode("utf-8")) for x in c["pages"])
        rows.append(dict(case_id=row["case_id"],status="CONTEXT_ONLY",error=None,
            collection_fingerprint=c["collection_fingerprint"],scope_fingerprint=c["scope_fingerprint"],
            review_obligation_count=nr,missing_obligation_count=nm,
            unassigned_pending_tasks=deepcopy(c["unassigned_pending_tasks"])))
    body_count=sum(g["text"] is not None for g in groups.values())
    body_bytes=sum(len(g["text"].encode("utf-8")) for g in groups.values() if g["text"] is not None)
    worksheet=dict(protocol="goal5_source_population_common_capture_review_worksheet_v1" if common else "goal5_source_population_review_worksheet_v1",
        population_fingerprint=expected_population_fingerprint,case_count=len(rows),cases=rows,
        groups=list(groups.values()),shared_page_count=body_count,separate_case_page_count=case_pages,
        shared_page_body_bytes=body_bytes,separate_case_page_body_bytes=case_body_bytes,
        review_obligation_count=reviewed_slots,missing_obligation_count=missing_slots,
        unassigned_pending_task_count=unassigned,intake_error_count=verified["intake_error_count"],
        missing_group_count=verified["missing_group_count"],source_reads=0,selection=None,
        independent_review_authenticated=False,source_context_authenticated=False,
        source_freshness_authenticated=False,execution_authorized=False,authority=NOT_AUTHORIZED)
    return dict(worksheet,worksheet_fingerprint=_fingerprint(worksheet))


def prepare_source_population_review(cases,plan,population,*,expected_population_fingerprint):
    """One exact captured page body per group, every independent review obligation."""
    return _rebuild_population_review(cases,plan,population,expected_population_fingerprint)[1]


def apply_source_population_review(cases,plan,population,worksheet,submissions,*,
                                   expected_population_fingerprint,expected_worksheet_fingerprint):
    """Apply explicit per-case notes/deadlines through the existing ingest gate.

    A result is provisional context only. An omitted or invalid note set can
    never be inferred from another case sharing the same source group.
    """
    verified,rebuilt=_rebuild_population_review(cases,plan,population,expected_population_fingerprint)
    if worksheet!=rebuilt or expected_worksheet_fingerprint!=rebuilt["worksheet_fingerprint"]:
        raise ValueError("changed or out-of-scope source population review worksheet")
    return _apply_review_from_verified_population(cases,verified,rebuilt,submissions)


def _apply_review_from_verified_population(cases,verified,rebuilt,submissions):
    """Private exact replay intermediate, never a caller-provided receipt cache."""
    from execution_workbench_sources import ingest_context
    source_cases={r["case_id"]:r for r in verified["cases"]}
    input_cases={r["case_id"]:r for r in cases}
    if not isinstance(submissions,list) or len(submissions)>verified["context_count"]:
        raise ValueError("bounded explicit per-case review submissions required")
    by_id={}
    for row in submissions:
        if not isinstance(row,dict) or "case_id" not in row:
            raise ValueError("each explicit review submission requires its original case ID")
        cid=_ids([row["case_id"]])[0]
        if cid in by_id or cid not in source_cases or source_cases[cid]["status"]!="CONTEXT_ONLY":
            raise ValueError("unknown, duplicate or invalid original review case")
        by_id[cid]=row
    rows=[]
    for pending in rebuilt["cases"]:
        cid=pending["case_id"]
        row=dict(case_id=cid,prior_obligations=deepcopy(pending),pending=deepcopy(pending),
                 result=None,error=None)
        if pending["status"]!="CONTEXT_ONLY":
            row.update(status="INTAKE_ERROR",error=pending["error"])
        elif cid not in by_id:
            row["status"]="AWAITING_REVIEW"
        else:
            sub=by_id[cid];case=input_cases[cid];collection=source_cases[cid]["collection"]
            try:
                _fields(sub,("case_id","notes","recheck_by"))
                result=ingest_context(case["request"],case["directives"],collection,sub["notes"],
                    expected_fingerprint=collection["collection_fingerprint"],recheck_by=sub["recheck_by"])
            except (KeyError,TypeError):
                row.update(status="REVIEW_ERROR",error="incomplete or malformed explicit case review")
            except ValueError as exc:
                row.update(status="REVIEW_ERROR",error=str(exc))
            else:
                routed=result["source_review"]
                row.update(status="PROVISIONAL_CONTEXT",result=deepcopy(result),
                    pending=dict(deepcopy(pending),status="REMAINING_CONTEXT",
                        review_obligation_count=len(routed["unreviewed"]),
                        missing_obligation_count=len(routed["missing_reads"]),
                        unassigned_pending_tasks=deepcopy(routed["unassigned_pending_tasks"])))
        rows.append(row)
    return _intake_from_verified_rows(verified,rebuilt,rows)


def _intake_from_verified_rows(verified,rebuilt,rows):
    """Aggregate already canonically produced ordered per-case receipts."""
    count=lambda status:sum(r["status"]==status for r in rows)
    out=dict(protocol="goal5_source_population_provisional_intake_v1",
        population_fingerprint=verified["population_fingerprint"],worksheet_fingerprint=rebuilt["worksheet_fingerprint"],
        case_count=len(rows),provisional_case_count=count("PROVISIONAL_CONTEXT"),
        awaiting_case_count=count("AWAITING_REVIEW"),review_error_count=count("REVIEW_ERROR"),
        intake_error_count=count("INTAKE_ERROR"),missing_group_count=verified["missing_group_count"],
        cases=rows,selection=None,source_reads=0,independent_review_authenticated=False,
        source_context_authenticated=False,source_freshness_authenticated=False,best_proven=False,
        execution_authorized=False,authority=NOT_AUTHORIZED)
    return dict(out,intake_fingerprint=_fingerprint(out))
