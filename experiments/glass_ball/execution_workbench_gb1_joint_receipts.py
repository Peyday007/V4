"""One caller-provided byte pool, two unchanged scoped G2 recovery protocols.

No receipt path open, network retrieval, receipt truth, semantic equivalence or
independent review. Cross-family exact byte equality saves intake work only.
The separate local manifests must still go through their respective G2 gates.
"""
from collections import defaultdict

from execution_intelligence import NOT_AUTHORIZED
import execution_workbench_gb1_recovery as plan
from execution_workbench_gb1_work_events import _scope_work_event_routes,_render_work_event_manifest


def _partition(required,supplied,size):
    # Preserve original pool iteration order for the plan protocol, and
    # detach both output families even when byte addresses are shared.
    docs={k:dict(v) for k,v in supplied.items() if k in required}
    sizes={k:size[k] for k in docs}
    return docs,sizes,sum(sizes.values())


def _required_routes(plan_scoped,event_scoped):
    refs=defaultdict(list)
    for family,scoped in (("PLAN_REVIEW",plan_scoped),("WORK_EVENT",event_scoped)):
        for i,entry in enumerate(scoped):
            for key in entry[-1]:
                refs[key].append(dict(family=family,route_index=i))
    return refs


def prepare_joint_receipt_recovery_preflight(plan_routes,work_event_routes,originals,*,origin,as_of):
    """Scope each native input first; validate every unique supplied byte once.

    Both route collections are explicit, independently validated and bounded.
    Reuse requires exact ID AND SHA256. A shared ID with different SHA256s is
    kept as distinct address versions with a review hold, never silently
    substituted; it does not assert a commercial contradiction. Both native
    output schemas and individual event/plan unresolved facts remain unchanged.
    """
    plan._require(isinstance(originals,list) and len(originals)<=4096,
                  "bounded explicit original byte pool required")
    p_scope,p_req=plan._scope_recovery_routes(plan_routes,origin=origin,as_of=as_of)
    e_scope,e_req=_scope_work_event_routes(work_event_routes,origin=origin,as_of=as_of)
    required=p_req|e_req
    supplied,size,pool_bytes=plan._prepare_original_pool(required,originals)
    return _render_joint_from_scoped(p_scope,p_req,e_scope,e_req,supplied,size,pool_bytes)


def _render_joint_from_scoped(p_scope,p_req,e_scope,e_req,supplied,size,pool_bytes):
    """Render independently scoped native families from a validated local pool."""
    required=p_req|e_req
    p_docs,p_size,p_bytes=_partition(p_req,supplied,size)
    e_docs,e_size,e_bytes=_partition(e_req,supplied,size)
    p=plan._render_recovery_manifest(p_scope,p_req,p_docs,p_size)
    e=_render_work_event_manifest(e_scope,e_docs,e_size,e_bytes)

    groups=defaultdict(list)
    for family,preflight in (("PLAN_REVIEW",p),("WORK_EVENT",e)):
        for row in preflight["missing_original_worklist"]:
            groups[row["id"],row["sha256"]].extend(dict(family=family,**ref) for ref in row["references"])
    worklist=[dict(id=k[0],sha256=k[1],references=refs,route="SUPPLY_CALLER_HELD_ORIGINAL_BYTES",
                  receipt_authenticated=False,execution_authorized=False)
              for k,refs in sorted(groups.items())]
    refs=_required_routes(p_scope,e_scope)
    versions=defaultdict(list)
    for k,links in sorted(refs.items()):
        versions[k[0]].append(dict(sha256=k[1],references=links,original_bytes_supplied=k in supplied))
    holds=[dict(id=ident,versions=rows,route="REVIEW_DISTINCT_ADDRESS_VERSIONS_BEFORE_REUSE",
                receipt_authenticated=False,execution_authorized=False)
           for ident,rows in sorted(versions.items()) if len(rows)>1]
    status=("HOLD_DISTINCT_ADDRESS_VERSIONS" if holds else
            "HOLD_MISSING_ORIGINAL_BYTES" if worklist else
            "ADDRESS_AND_DIGEST_MATCH_ONLY" if
                p["status"]==e["status"]=="ADDRESS_AND_DIGEST_MATCH_ONLY" else
            "HOLD_NATIVE_PREREQUISITES")
    return dict(protocol="goal5_gb1_joint_receipt_recovery_preflight_v1",
        status=status,plan_preflight=p,work_event_preflight=e,
        missing_original_worklist=worklist,address_version_holds=holds,
        unique_required_count=len(required),unique_supplied_count=len(supplied),
        unique_supplied_bytes=pool_bytes,unique_missing_count=len(worklist),
        metrics=dict(separate_unique_required_count=len(p_req)+len(e_req),
            cross_family_shared_addresses=len(p_req&e_req),
            separate_unique_supplied_count=len(p_docs)+len(e_docs),
            separate_unique_supplied_bytes=p_bytes+e_bytes,
            separate_unique_missing_count=p["unique_missing_count"]+e["unique_missing_count"],
            routed_receipt_count=p["routed_receipt_count"]+e["routed_receipt_count"],
            routed_bytes=p["routed_bytes"]+e["routed_bytes"]),
        receipt_authenticated=False,receipt_lines_verified=False,actual_observations=False,
        evidence_verified=False,independent_lineage_verified=False,independent_review_authenticated=False,
        execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Byte-pool preflight only: keep both native manifests separate, preserve every "
                   "native unresolved claim and address-version hold, and submit only through the "
                   "separately authorized local G2 coordinator. Identical bytes do not establish "
                   "equivalent scope, event, economics, independent evidence or execution authority.")
