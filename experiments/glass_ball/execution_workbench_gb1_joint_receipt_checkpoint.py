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


def append_joint_receipt_checkpoint(checkpoint,checkpoint_fingerprint,originals):
    """Revalidate retained scope and bytes; add only novel exact required originals.

    Repeating a retained identical document or empty batch is a no-op. A
    duplicate within the new batch, conflicting address bytes, unrequested
    address, exceeded limit or mismatched prior pin fails the whole append.
    All prior missing pointers, current holds and native requirements are
    deterministically re-rendered; never silently upgrade a G2 decision.
    """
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
    _require(isinstance(checkpoint["originals"],list) and seq<=len(checkpoint["originals"])<=4096 and
             isinstance(originals,list) and len(originals)<=4096,
             "bounded exact retained and new originals required")
    _require(_pin({k:v for k,v in checkpoint.items() if k!="checkpoint_fingerprint"},bounded=True)==checkpoint_fingerprint,
             "prior checkpoint fingerprint mismatch")
    p,e=checkpoint["plan_routes"],checkpoint["work_event_routes"]
    origin,as_of=checkpoint["origin"],checkpoint["as_of"]
    scope=_scope(p,e,origin,as_of);required=scope[1]|scope[3]
    supplied,size,n=_pool(required,checkpoint["originals"])
    prior=_render_joint_from_scoped(*scope,supplied,size,n)
    _require(_pin(prior)==checkpoint["preflight_fingerprint"] and plan._canonical(_summary(prior))==plan._canonical(checkpoint["summary"]),
             "prior checkpoint preflight replay mismatch")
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
