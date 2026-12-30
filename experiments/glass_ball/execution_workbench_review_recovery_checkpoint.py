"""Exact caller-retained append-only source-window recovery checkpoint.

No live I/O or authenticated chronology. Append revalidates the prior exact
receipt, then recomputes the same canonical review on the retained raw batches
and new delta. Only identical already-recorded batches are idempotent; all
failure and semantic uncertainty gates are inherited from the existing tools.
"""
from copy import deepcopy
import re

from execution_intelligence import NOT_AUTHORIZED, _fingerprint
from execution_workbench import _fields
from execution_workbench_sources import reconcile_review_windows
from execution_workbench_review_recovery import _recover_from_progress

_PROTOCOL = "goal5_untrusted_source_window_recovery_checkpoint_v1"
_REPAIR_PROTOCOL = "goal5_untrusted_source_window_recovery_checkpoint_v2"
_KEYS = ("results","failure_attempts","context_resolutions")
_OPTIONS = ("expected_fingerprint","max_chars","overlap_chars","max_next_windows",
            "max_transient_attempts")
_MAX = 8192


def _digest(value):
    return isinstance(value,str) and re.fullmatch(r"[0-9a-f]{64}",value) is not None


def _batch_entry(batch):
    keys=_KEYS+(("failure_repairs",) if isinstance(batch,dict) and "failure_repairs" in batch else ())
    _fields(batch,keys)
    if any(not isinstance(batch[k],list) or len(batch[k])>_MAX for k in keys):
        raise ValueError("bounded explicit result, invocation failure and context-resolution delta lists required")
    body=deepcopy(batch)
    try:
        digest=_fingerprint(body)
    except (TypeError,ValueError) as exc:
        raise ValueError("exact JSON delta required") from exc
    return dict(batch_fingerprint=digest,batch=body)


def _assemble(batches):
    if not isinstance(batches,list) or not 1<=len(batches)<=_MAX:
        raise ValueError("bounded retained recovery batch journal required")
    seen=set();full={k:[] for k in _KEYS};prior_failure_shas=set()
    for entry in batches:
        _fields(entry,("batch_fingerprint","batch"))
        checked=_batch_entry(entry["batch"])
        digest=checked["batch_fingerprint"]
        if entry["batch_fingerprint"]!=digest or digest in seen:
            raise ValueError("changed or duplicate retained exact batch")
        seen.add(digest)
        body=checked["batch"]
        if "failure_repairs" in body:
            full.setdefault("failure_repairs",[])
            for repair in body["failure_repairs"]:
                prior_sha=repair.get("failed_attempt_receipt_sha256") if isinstance(repair,dict) else None
                if not _digest(prior_sha) or prior_sha not in prior_failure_shas:
                    raise ValueError("repair must bind a failure retained in an earlier exact batch")
        for k in body:
            if len(full[k])+len(body[k])>_MAX:
                raise ValueError("retained recovery journal limit reached; preserve original checkpoint")
            full[k].extend(body[k])
        prior_failure_shas.update(f["attempt_receipt_sha256"] for f in body["failure_attempts"]
            if isinstance(f,dict) and _digest(f.get("attempt_receipt_sha256")))
    return full,seen


def _checkpoint(request,directives,collection,options,batches,parent):
    if not isinstance(options,dict):
        raise ValueError("exact checkpoint options required")
    _fields(options,_OPTIONS+(("next_policy",) if "next_policy" in options else ()))
    if type(options["max_transient_attempts"]) is not int or not 1<=options["max_transient_attempts"]<=10:
        raise ValueError("bounded transient attempt ceiling required")
    full,_=_assemble(batches)
    if (len(batches)==1 and parent is not None or len(batches)>1 and not _digest(parent)):
        raise ValueError("exact prior checkpoint link required after first batch")
    canonical_options={k:options[k] for k in _OPTIONS if k!="max_transient_attempts"}
    next_policy=options.get("next_policy","ORDERED")
    progress=reconcile_review_windows(request,directives,collection,**canonical_options,
        next_policy=next_policy,results=full["results"],context_resolutions=full["context_resolutions"])
    recovery=_recover_from_progress(request,collection,progress,full["failure_attempts"],
        options["max_transient_attempts"],options["expected_fingerprint"],options["max_chars"],
        options["overlap_chars"],options["max_next_windows"],next_policy,
        failure_repairs=full.get("failure_repairs"))
    body=dict(protocol=_PROTOCOL,options=deepcopy(options),batches=deepcopy(batches),
        parent_checkpoint_fingerprint=parent,recovery=recovery,
        metrics=dict(batches=len(batches),submitted_results=len(full["results"]),
            submitted_failed_attempts=len(full["failure_attempts"]),
            submitted_context_resolutions=len(full["context_resolutions"])),
        independent_review_authenticated=False,source_context_authenticated=False,
        best_proven=False,execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Retain each exact checkpoint fingerprint separately and the last complete checkpoint. "
                   "The append-only raw batch journal reproduces caller-declared progress, not authentic "
                   "chronology, evidence, failure cause or approval. Stop on bounds/scope change; never "
                   "truncate old failures or semantic outcomes to make an append fit.")
    if "failure_repairs" in full:
        body["protocol"]=_REPAIR_PROTOCOL
        body["metrics"]["submitted_failure_repairs"]=len(full["failure_repairs"])
        body["limitation"] += " Explicit input repair binds an earlier failed invocation association; no repair or launch is authenticated."
    return dict(body,checkpoint_fingerprint=_fingerprint(body))


def start_window_recovery_checkpoint(request,directives,collection,*,options,batch):
    """Materialize the first exact retained batch; no source or provider calls."""
    return _checkpoint(request,directives,collection,options,[_batch_entry(batch)],None)


def _verify_checkpoint(request,directives,collection,checkpoint,expected_checkpoint_fingerprint):
    """Private exact prior replay; useful when completing as well as appending."""
    _fields(checkpoint,("protocol","options","batches","parent_checkpoint_fingerprint",
        "recovery","metrics","independent_review_authenticated","source_context_authenticated",
        "best_proven","execution_authorized","authority","limitation","checkpoint_fingerprint"))
    if (checkpoint["protocol"] not in (_PROTOCOL,_REPAIR_PROTOCOL) or not _digest(expected_checkpoint_fingerprint)
            or checkpoint["checkpoint_fingerprint"]!=expected_checkpoint_fingerprint
            or _fingerprint({k:v for k,v in checkpoint.items() if k!="checkpoint_fingerprint"})
               !=expected_checkpoint_fingerprint):
        raise ValueError("exact retained recovery checkpoint digest required")
    prior=_checkpoint(request,directives,collection,checkpoint["options"],checkpoint["batches"],
                      checkpoint["parent_checkpoint_fingerprint"])
    if prior!=checkpoint:
        raise ValueError("retained recovery checkpoint does not reproduce exact prior receipt")
    return prior


def append_window_recovery_checkpoint(request,directives,collection,*,checkpoint,
                                      expected_checkpoint_fingerprint,batch):
    """Resume from the pinned prior journal with only a new caller-supplied delta.

    Recompute the exact prior receipt before making any change, even for an
    idempotent replay. Do not accept a rehashed inconsistent derived view.
    This does not prove the caller retained a truthful prior receipt.
    """
    entry=_batch_entry(batch)
    prior=_verify_checkpoint(request,directives,collection,checkpoint,expected_checkpoint_fingerprint)
    for old in prior["batches"]:
        if old["batch_fingerprint"]==entry["batch_fingerprint"]:
            if old!=entry:
                raise ValueError("competing batch data for one digest")
            return prior
    return _checkpoint(request,directives,collection,prior["options"],[*prior["batches"],entry],
                      expected_checkpoint_fingerprint)
