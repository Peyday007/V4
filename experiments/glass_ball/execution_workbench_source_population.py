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


def prepare_source_population(cases):
    """Plan exact URL snapshot groups; keep each caller-defined work item."""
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
        rows.append(dict(case_id=c["case_id"],status="CONTEXT_ONLY",packet=packet,error=None))
        urls=set()
        for work in packet["work_items"]:
            for url in work["urls"]:
                urls.add(url)
                identity=dict(origin=packet["origin"],as_of=packet["as_of"],url=url)
                key=_fingerprint(identity)
                if key not in groups:
                    groups[key]=dict(group_id=key,**identity,consumers=[])
                groups[key]["consumers"].append(dict(case_id=c["case_id"],
                    scope_fingerprint=packet["scope_fingerprint"],work_fingerprint=packet["work_fingerprint"],
                    work_id=work["work_id"],task_id=work["task_id"],alternative=work["alternative"]))
                requested+=1
        separate+=len(urls)
    count=sum(r["status"]=="CONTEXT_ONLY" for r in rows)
    out=dict(protocol="goal5_explicit_source_population_plan_v1",case_count=len(rows),context_count=count,
        intake_error_count=len(rows)-count,status=("CONTEXT_ONLY" if count==len(rows) else
            "PARTIAL_INTAKE" if count else "NO_CASE_CONTEXT"),
        cases=deepcopy(rows),groups=deepcopy(list(groups.values())),requested_context_count=requested,
        separate_case_url_count=separate,shared_group_count=len(groups),
        avoided_duplicate_context_captures=separate-len(groups),selection=None,source_reads=0,
        source_context_authenticated=False,source_freshness_authenticated=False,execution_authorized=False,
        authority=NOT_AUTHORIZED,
        limitation="Grouping exact public URL, origin and assessment cutoff is for a single explicitly imported capture only; every case task needs independent scope review.")
    return dict(out,plan_fingerprint=_fingerprint(out))


def import_source_population_snapshots(cases,plan,snapshots,*,expected_plan_fingerprint,captured_at):
    """Rebuild the plan, validate all original group results, route locally.

    Capture time and body digest are caller assertions, not authenticated
    capture or independent proof. One shared capture timestamp is required;
    callers with different capture intervals must provide separate plans.
    """
    rebuilt=prepare_source_population(cases)
    if plan!=rebuilt or expected_plan_fingerprint!=rebuilt["plan_fingerprint"]:
        raise ValueError("changed or out-of-scope source population plan")
    captured=_time(captured_at)
    groups={g["group_id"]:g for g in rebuilt["groups"]}
    if any(captured>_time(g["as_of"]) for g in groups.values()):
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
            key=_fingerprint(dict(origin=packet["origin"],as_of=packet["as_of"],url=url))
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
