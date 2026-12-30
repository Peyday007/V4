"""Package caller-supplied bytes for G2's protected-local recovery input.

This is a deterministic address/digest preflight, not the G2 binder. It never
opens a receipt path, queries a service, authenticates reviewer/receipt/source,
reconciles cash, or authorizes execution. Caller retains manifest locally.
"""
import base64
import binascii
import hashlib
from execution_intelligence import _exact_json, NOT_AUTHORIZED
from execution_workbench import _fields
from execution_workbench_gb1 import FIT, TRANSLATION, RESPONSE, prepare
from execution_workbench_gb1_resolution import _validate, _canonical, _require

MAX_DOCUMENT_BYTES=32*1024*1024
MAX_TOTAL_BYTES=64*1024*1024
MAX_MANIFEST_BYTES=90*1024*1024


def _prepare_original_pool(required,originals):
    """Common exact original address/digest and local byte limits."""
    supplied={};size={};pool_bytes=0
    for doc in originals:
        _fields(doc,("id","sha256","data_base64"))
        _require(all(isinstance(doc[k],str) for k in doc),"exact receipt address and base64 text required")
        key=(doc["id"],doc["sha256"]);encoded=doc["data_base64"]
        _require(key in required and key not in supplied and len(encoded)<=4*((MAX_DOCUMENT_BYTES+2)//3),
                 "unrequested, duplicate or oversized original receipt")
        try:raw=base64.b64decode(encoded,validate=True)
        except (ValueError,binascii.Error) as exc:raise ValueError("malformed supplied receipt bytes") from exc
        _require(0<len(raw)<=MAX_DOCUMENT_BYTES and hashlib.sha256(raw).hexdigest()==key[1],
                 "supplied original receipt digest or byte bound mismatch")
        _require(base64.b64encode(raw).decode()==encoded,"canonical supplied receipt base64 required")
        supplied[key]=dict(doc);size[key]=len(raw);pool_bytes+=len(raw)
        _require(pool_bytes<=MAX_TOTAL_BYTES,"supplied receipt pool exceeds byte bound")
    return supplied,size,pool_bytes


def _missing_original_worklist(diagnostics):
    """One exact original address per recovery task; retain all route pointers."""
    groups={}
    for i,route in enumerate(diagnostics):
        for j,row in enumerate(route["missing"]):
            groups.setdefault((row["id"],row["sha256"]),[]).append(dict(route_index=i,missing_index=j))
    return [dict(id=k[0],sha256=k[1],references=v,route="SUPPLY_CALLER_HELD_ORIGINAL_BYTES",
                 receipt_authenticated=False,execution_authorized=False) for k,v in sorted(groups.items())]


def prepare_recovery_manifest(routes, originals, *, origin, as_of):
    """Match explicit original-byte pool to exact current supplied route addresses.

    One input body may be used by distinct routes requiring the same exact ID
    and digest. The output routes duplicate bytes only as G2's protocol
    requires. All missing addresses remain explicit; no receipt semantics.
    """
    _require(isinstance(originals,list) and len(originals)<=4096,
             "bounded explicit supplied GB1 original bytes required")
    scoped,required=_scope_recovery_routes(routes,origin=origin,as_of=as_of)
    supplied,size,_=_prepare_original_pool(required,originals)
    return _render_recovery_manifest(scoped,required,supplied,size)


def _scope_recovery_routes(routes,*,origin,as_of):
    """Private exact current G2 route preflight, before any original byte work."""
    _require(origin in ("FIXTURE","GB1_SUPPLIED") and isinstance(routes,list) and 1<=len(routes)<=36,
             "bounded explicit supplied GB1 routes required")
    required=set();seen=set();scoped=[]
    for route in routes:
        _fields(route,("protected_request_json","protected_request_sha256","resolution_json","resolution_sha256"))
        _require(isinstance(route["protected_request_json"],str) and isinstance(route["resolution_json"],str),
                 "exact current request and resolution JSON text required")
        w=_exact_json(route["protected_request_json"].encode(),route["protected_request_sha256"])
        res=_exact_json(route["resolution_json"].encode(),route["resolution_sha256"])
        try:
            r=_validate(w,res,origin)
            _require(r["protocol"] in (FIT,TRANSLATION) and r["review_response_schema"]["response_protocol"]==RESPONSE,
                     "current G2 receipt recovery interface required")
            raw=_canonical(r)
            prepare(raw,hashlib.sha256(raw).hexdigest(),origin=origin,as_of=as_of,focus={})
            ident=w["fingerprint"]
            _require(ident not in seen,"duplicate protected recovery route")
            seen.add(ident)
            addresses={(x["id"],x["sha256"]):x for x in res["external_receipt_requirements"]}
            required.update(addresses)
            scoped.append((res,addresses))
        except (KeyError,TypeError,AttributeError,OverflowError) as exc:
            raise ValueError("malformed current protected recovery route") from exc
    return scoped,required


def _render_recovery_manifest(scoped,required,supplied,size):
    """Private: use only the newly scoped routes and verified byte pool."""
    entries=[];diagnostics=[];routed_count=missing_count=routed_bytes=0
    for res,addresses in scoped:
        id_fields={k:res[k] for k in ("protected_request_fingerprint","review_receipt_fingerprint","response_fingerprint")}
        docs=[d for key,d in supplied.items() if key in addresses]
        missing=[addresses[key] for key in addresses if key not in supplied]
        routed_bytes+=sum(size[key] for key in addresses if key in supplied)
        _require(routed_bytes<=MAX_TOTAL_BYTES,"routed recovery manifest exceeds G2 aggregate byte bound")
        entries.append(dict(id_fields,receipts=docs))
        diagnostics.append(dict(id_fields,required_count=len(addresses),supplied_count=len(docs),
                                missing=[dict(id=x["id"],sha256=x["sha256"],check_roles=x["check_roles"]) for x in missing]))
        routed_count+=len(docs);missing_count+=len(missing)
    manifest=dict(protocol="gb1_plan_receipt_recovery_v1",routes=entries)
    _require(len(_canonical(manifest))<=MAX_MANIFEST_BYTES,"canonical manifest exceeds G2 file byte bound")
    worklist=_missing_original_worklist(diagnostics)
    return dict(protocol="goal5_gb1_recovery_manifest_preflight_v1",manifest=manifest,
        status=("HOLD_NO_EXTERNAL_RECEIPTS_REQUESTED" if not required else
                "HOLD_MISSING_ORIGINAL_BYTES" if missing_count else "ADDRESS_AND_DIGEST_MATCH_ONLY"),
        route_diagnostics=diagnostics,missing_original_worklist=worklist,unique_missing_count=len(worklist),
        unique_supplied_count=len(supplied),routed_receipt_count=routed_count,
        routed_bytes=routed_bytes,missing_count=missing_count,receipt_authenticated=False,
        evidence_verified=False,independent_review_authenticated=False,execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Supply manifest to the separately authorized local G2 coordinator only; it must authenticate fresh review routes, original lineage, semantics, obligations and cash. No automatic execution.")
