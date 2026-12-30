"""Incremental joint recovery, only over explicitly supplied caller-local bytes.

A caller must retain the checkpoint and separately pin its exact fingerprint.
A fingerprint authenticates no person or source and is not proof of history,
freshness today, or permission to retrieve originals. Preserve the original
input identities/date; use a fresh preflight for any newly scoped inputs.
Never publish an actual checkpoint, which can contain confidential receipts.
"""
from copy import deepcopy
import hashlib
import re

from execution_workbench import _fields
import execution_workbench_gb1_recovery as plan
from execution_workbench_gb1_work_events import _scope_work_event_routes
from execution_workbench_gb1_joint_receipts import _render_joint_from_scoped
from execution_intelligence import NOT_AUTHORIZED

PROTOCOL="goal5_gb1_joint_receipt_checkpoint_v1"
LIMITATION=("Caller-local exact-input recovery state only; keep original bytes private. "
            "The input date and scope are fixed; changing them requires a new preflight. "
            "Replayed hashes and the parent pin do not authenticate receipt truth, history, "
            "independent review or execution; both native G2 gates still apply.")
_KEYS=("protocol","origin","as_of","plan_routes","work_event_routes","originals",
       "sequence","parent_checkpoint_fingerprint","preflight_fingerprint","summary",
       "receipt_authenticated","execution_authorized","authority","limitation","checkpoint_fingerprint")


def _pin(value,*,bounded=False):
    raw=plan._canonical(value)
    if bounded:plan._require(len(raw)<=plan.MAX_MANIFEST_BYTES,"joint local checkpoint exceeds byte bound")
    return hashlib.sha256(raw).hexdigest()


def _sha(value):
    return isinstance(value,str) and re.fullmatch("[0-9a-f]{64}",value) is not None


def _summary(preflight):
    return {**{key:preflight[key] for key in ("status","unique_required_count","unique_supplied_count",
                "unique_supplied_bytes","unique_missing_count")},
            "address_version_hold_count":len(preflight["address_version_holds"]),
            "plan_status":preflight["plan_preflight"]["status"],
            "work_event_status":preflight["work_event_preflight"]["status"]}


def _scope(p,e,origin,as_of):
    ps,pr=plan._scope_recovery_routes(p,origin=origin,as_of=as_of)
    es,er=_scope_work_event_routes(e,origin=origin,as_of=as_of)
    return ps,pr,es,er


def _pool(required,originals):
    plan._require(isinstance(originals,list) and len(originals)<=4096,
                  "bounded explicit caller-local original pool required")
    return plan._prepare_original_pool(required,originals)


def _checkpoint(p,e,origin,as_of,supplied,preflight,seq,parent):
    value=dict(protocol=PROTOCOL,origin=origin,as_of=as_of,plan_routes=deepcopy(p),work_event_routes=deepcopy(e),
        originals=[dict(v) for v in supplied.values()],sequence=seq,parent_checkpoint_fingerprint=parent,
        preflight_fingerprint=_pin(preflight),summary=_summary(preflight),
        receipt_authenticated=False,execution_authorized=False,authority=NOT_AUTHORIZED,limitation=LIMITATION)
    value["checkpoint_fingerprint"]=_pin(value,bounded=True)
    return value


def start_joint_receipt_checkpoint(plan_routes,work_event_routes,originals,*,origin,as_of):
    """Create a bounded exact local snapshot with both separate native preflights."""
    scope=_scope(plan_routes,work_event_routes,origin,as_of)
    supplied,size,n=_pool(scope[1]|scope[3],originals)
    preflight=_render_joint_from_scoped(*scope,supplied,size,n)
    return dict(checkpoint=_checkpoint(plan_routes,work_event_routes,origin,as_of,supplied,preflight,0,None),
                preflight=preflight)


def _replay_joint_checkpoint(checkpoint,checkpoint_fingerprint):
    """Exact scoped prior replay shared by append and native export."""
    _fields(checkpoint,_KEYS)
    _require=plan._require
    _require(_sha(checkpoint_fingerprint) and checkpoint["checkpoint_fingerprint"]==checkpoint_fingerprint,
             "exact separately pinned prior checkpoint required")
    seq=checkpoint["sequence"];parent=checkpoint["parent_checkpoint_fingerprint"]
    _require(checkpoint["protocol"]==PROTOCOL and type(seq) is int and 0<=seq<=4096 and
             ((seq==0 and parent is None) or (seq>0 and _sha(parent))) and
             checkpoint["receipt_authenticated"] is False and checkpoint["execution_authorized"] is False and
             checkpoint["authority"]==NOT_AUTHORIZED and checkpoint["limitation"]==LIMITATION,
             "invalid local checkpoint scope, sequence or authority")
    _require(isinstance(checkpoint["originals"],list) and seq<=len(checkpoint["originals"])<=4096,
             "bounded exact retained originals required")
    _require(_pin({k:v for k,v in checkpoint.items() if k!="checkpoint_fingerprint"},bounded=True)==checkpoint_fingerprint,
             "prior checkpoint fingerprint mismatch")
    p,e=checkpoint["plan_routes"],checkpoint["work_event_routes"]
    origin,as_of=checkpoint["origin"],checkpoint["as_of"]
    scope=_scope(p,e,origin,as_of);required=scope[1]|scope[3]
    supplied,size,n=_pool(required,checkpoint["originals"])
    prior=_render_joint_from_scoped(*scope,supplied,size,n)
    _require(_pin(prior)==checkpoint["preflight_fingerprint"] and plan._canonical(_summary(prior))==plan._canonical(checkpoint["summary"]),
             "prior checkpoint preflight replay mismatch")
    return scope,supplied,size,n,prior


def append_joint_receipt_checkpoint(checkpoint,checkpoint_fingerprint,originals):
    """Revalidate retained scope and bytes; add only novel exact required originals.

    Repeating a retained identical document or empty batch is a no-op. A
    duplicate within the new batch, conflicting address bytes, unrequested
    address, exceeded limit or mismatched prior pin fails the whole append.
    All prior missing pointers, current holds and native requirements are
    deterministically re-rendered; never silently upgrade a G2 decision.
    """
    _require=plan._require
    _require(isinstance(originals,list) and len(originals)<=4096,"bounded exact new originals required")
    scope,supplied,size,n,prior=_replay_joint_checkpoint(checkpoint,checkpoint_fingerprint)
    required=scope[1]|scope[3]
    seq=checkpoint["sequence"]
    p,e,origin,as_of=(checkpoint[k] for k in ("plan_routes","work_event_routes","origin","as_of"))
    seen=set();novel=[]
    for doc in originals:
        _fields(doc,("id","sha256","data_base64"))
        _require(all(isinstance(doc[k],str) for k in doc),"exact newly supplied receipt text required")
        key=doc["id"],doc["sha256"]
        _require(key not in seen,"duplicate original in new batch")
        seen.add(key)
        if key in supplied:
            _require(doc==supplied[key],"retained receipt address supplied with different bytes")
        else:novel.append(doc)
    if not novel:
        return dict(checkpoint=deepcopy(checkpoint),preflight=prior)
    _require(len(supplied)+len(novel)<=4096,"merged original count exceeds bound")
    added,added_size,added_n=_pool(required-set(supplied),novel)
    _require(n+added_n<=plan.MAX_TOTAL_BYTES,"merged original pool exceeds byte bound")
    supplied.update(added);size.update(added_size)
    preflight=_render_joint_from_scoped(*scope,supplied,size,n+added_n)
    return dict(checkpoint=_checkpoint(p,e,origin,as_of,supplied,preflight,seq+1,checkpoint_fingerprint),
                preflight=preflight)



def export_joint_receipt_checkpoint_manifest(checkpoint,checkpoint_fingerprint,*,family):
    """Re-render one exact native carrier plus both families' held diagnostics.

    This does not invoke G2, access receipts, authorize transfer or approve
    execution. The raw carrier is a local format only; a distinct-address
    version hold must not be erased by raw-only export. Diagnostic export
    preserves the selected manifest (if any), all joint missing/version
    pointers and both native diagnostic bodies, without the other byte pool.
    """
    plan._require(family in ("PLAN_REVIEW","WORK_EVENT"),"explicit single native recovery family required")
    _,_,_,_,prior=_replay_joint_checkpoint(checkpoint,checkpoint_fingerprint)
    selected,other=(("plan_preflight","work_event_preflight") if family=="PLAN_REVIEW"
                    else ("work_event_preflight","plan_preflight"))
    native,unselected=prior[selected],prior[other]
    manifest=native["manifest"]
    raw_exportable=(manifest is not None and native["status"] not in
        ("HOLD_NO_EXTERNAL_RECEIPTS_REQUESTED","HOLD_NO_RECOVERABLE_ORIGINAL_ADDRESSES")
        and not prior["address_version_holds"])
    return dict(protocol="goal5_gb1_joint_receipt_checkpoint_native_export_v1",
        family=family,checkpoint_fingerprint=checkpoint_fingerprint,
        preflight_fingerprint=checkpoint["preflight_fingerprint"],
        origin=checkpoint["origin"],as_of=checkpoint["as_of"],status=native["status"],
        joint_status=prior["status"],manifest=manifest,manifest_sha256=_pin(manifest) if manifest is not None else None,
        raw_manifest_allowed=raw_exportable,native_diagnostics={k:v for k,v in native.items() if k!="manifest"},
        other_native_diagnostics={k:v for k,v in unselected.items() if k!="manifest"},
        joint_missing_original_worklist=prior["missing_original_worklist"],
        joint_address_version_holds=prior["address_version_holds"],receipt_authenticated=False,
        evidence_verified=False,independent_review_authenticated=False,execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Local carrier exportability is not transfer or execution authorization. Keep the pinned "
                   "checkpoint and joint diagnostics privately; separate authorized G2 processing must recheck "
                   "fresh scope, original lineage, claims, obligations and cash. A missing or conflicting "
                   "address remains held; diagnostic export is not evidence or a commercial decision.")


def inspect_joint_receipt_checkpoint(checkpoint,checkpoint_fingerprint):
    """Revalidate exact state and return only local diagnostics, never either byte carrier."""
    _,_,_,_,prior=_replay_joint_checkpoint(checkpoint,checkpoint_fingerprint)
    return dict(protocol="goal5_gb1_joint_receipt_checkpoint_inspection_v1",
        checkpoint_fingerprint=checkpoint_fingerprint,preflight_fingerprint=checkpoint["preflight_fingerprint"],
        sequence=checkpoint["sequence"],parent_checkpoint_fingerprint=checkpoint["parent_checkpoint_fingerprint"],
        origin=checkpoint["origin"],as_of=checkpoint["as_of"],summary=_summary(prior),
        status=prior["status"],metrics=prior["metrics"],
        plan_diagnostics={k:v for k,v in prior["plan_preflight"].items() if k!="manifest"},
        work_event_diagnostics={k:v for k,v in prior["work_event_preflight"].items() if k!="manifest"},
        missing_original_worklist=prior["missing_original_worklist"],address_version_holds=prior["address_version_holds"],
        receipt_authenticated=False,evidence_verified=False,independent_review_authenticated=False,
        execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Caller-local metadata only, not receipt-byte export or evidence authentication. "
                   "Address and claim metadata can still be sensitive; keep this diagnostic private. "
                   "No retrieval or action; separately authorized G2 must recheck fresh native inputs.")
