"""Read-only routing into actual G2 pending review check IDs.

Consumes exact pending request bytes, never submits or constructs a protected
review response. G2 still owns current request/receipt validation, G1 candidate
qualification, and G3 authenticated outcomes. Caller-controlled bytes and scope
do not prove provenance, permission, commercial feasibility, or reviewer identity.
"""
import hashlib
import json
import re

from execution_intelligence import _exact_json, _fingerprint, _text, _ids, NOT_AUTHORIZED
from execution_workbench import build, _fields
from execution_workbench_decisions import challenge

FIT = "gb1_objective_fit_review_v8"
TRANSLATION = "gb1_source_to_local_translation_review_v3"
SHA = re.compile("[0-9a-f]{64}")


def _gb1_digest(value):
    # Exact compact digest used by the current G2 plan_integration interface,
    # distinct from G1 candidate packet and G5 workbench fingerprints.
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                    allow_nan=False, separators=(",", ":")).encode("utf-8")).hexdigest()


def _read(raw, digest):
    r = _exact_json(raw, digest)
    if not isinstance(r, dict):
        raise ValueError("expected pending GB1 request")
    if (r.get("fingerprint") != _gb1_digest({k:v for k,v in r.items() if k != "fingerprint"})
            or r.get("independently_verified") is not False or r.get("execution_authorized") is not False):
        raise ValueError("exact unapproved GB1 request fingerprint required")
    try:
        if r["protocol"] == FIT and r["stage"] == "WAITING_FOR_AUTHENTICATED_CANDIDATE_REVIEW":
            packet = r["review_dossier"]["candidate_packet"]
        elif (r["protocol"] == TRANSLATION
              and r["status"] == "WAITING_FOR_AUTHENTICATED_CANDIDATE_REVIEW_AND_TRANSLATION"
              and r["translation_verified"] is False and r["objective_fit_verified"] is False):
            packet = r["candidate_packet"]
        else:
            raise ValueError("unsupported pending GB1 review interface")
        for k in ("ledger_sha256", "candidate_packet_fingerprint", "objective_proposal_fingerprint"):
            if not isinstance(r[k], str) or not SHA.fullmatch(r[k]):
                raise ValueError("exact GB1 identity required")
        if (packet["fingerprint"] != r["candidate_packet_fingerprint"]
                or packet["fingerprint"] != _fingerprint({k:v for k,v in packet.items() if k!="fingerprint"})
                or r["candidate"] != packet["candidate"]):
            raise ValueError("candidate packet inconsistency")
        proposal = r["proposed_local_inputs"]
        if not isinstance(proposal, dict) or "gb2_binding" in proposal or not isinstance(r["objective"], dict):
            raise ValueError("exact proposed local inputs and objective required")
        schema = r["review_response_schema"]
        checks = schema["checks"]
        if (schema["response_protocol"] != "gb1_plan_review_response_v1" or not isinstance(checks, dict)
                or not 1 <= len(checks) <= 512):
            raise ValueError("unsupported GB1 check catalog")
        for key, check in checks.items():
            _ids([key])
            if (not isinstance(check, dict) or check.get("external_receipt_required_for_resolved_status") is not True
                    or key.split(":", 1)[-1] != check.get("term")):
                raise ValueError("expected exact unresolved external-receipt check")
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError("incomplete GB1 pending review request") from exc
    return r, checks


def _scope(r):
    p = r["proposed_local_inputs"]
    local = p.get("local_scope")
    return {
        "plan_id": r["objective_proposal_fingerprint"],
        "business": _text(p["mechanism"]), "buyer": _text(p["buyer"]), "offer": _text(p["offer"]),
        "channel": _text(p["acquisition"]), "fulfillment": _text(p["fulfillment"]),
        "geography": ("GB1 proposed local scope: " + json.dumps(local, sort_keys=True, ensure_ascii=False)
                      if local is not None else "Not established in GB1 proposed local inputs"),
        "payment": "GB1 proposed terms only: " + json.dumps(
            {k:p[k] for k in ("customer_prepay", "collection_days", "fee_rate") if k in p}, sort_keys=True),
        "objective": "GB1 objective (proposed): " + json.dumps(r["objective"], sort_keys=True, ensure_ascii=False)
                     + "; exact pending review " + r["fingerprint"],
    }


def prepare(raw, digest, *, origin, as_of, focus, supplemental=None):
    r, checks = _read(raw, digest)
    if origin not in ("GB1_SUPPLIED", "FIXTURE"):
        raise ValueError("explicit GB1-provided request or labeled fixture required")
    request = {"origin": origin, "scope": _scope(r), "as_of": as_of, "focus": focus, "findings": []}
    if supplemental is not None:
        request["supplemental"] = supplemental
    return {"protocol": "goal5_gb1_pending_review_context_v1", "gb1_request_sha256": digest,
            "gb1_request_fingerprint": r["fingerprint"], "original_gb1_request": r,
            "workbench_request": request, "workbench": build(request), "check_catalog": checks,
            "plan_approved": False, "source_context_authenticated": False,
            "independent_review_authenticated": False, "execution_authorized": False, "authority": NOT_AUTHORIZED}


def route(raw, digest, request, waves, task_id, criteria, mappings, links):
    r, checks = _read(raw, digest)
    if request.get("origin") not in ("GB1_SUPPLIED", "FIXTURE") or request.get("scope") != _scope(r):
        raise ValueError("workbench must match exact current GB1 request scope")
    packet = challenge(request, waves, task_id, criteria, mappings)
    cells = {c["cell_id"]: c for c in packet["cells"]}
    if not isinstance(links, list) or len(links) > len(checks):
        raise ValueError("bounded explicit GB1 check mappings required")
    assigned = {}
    for link in links:
        _fields(link, ("check_id", "cell_ids"))
        key = _ids([link["check_id"]])[0]
        ids = _ids(link["cell_ids"])
        if (key not in checks or key in assigned or not ids or len(set(ids)) != len(ids)
                or any(i not in cells for i in ids)):
            raise ValueError("unknown or duplicate GB1 check or replayed cell")
        assigned[key] = ids
    return {"protocol": "goal5_gb1_untrusted_check_routing_v1", "gb1_request_sha256": digest,
            "gb1_request_fingerprint": r["fingerprint"], "original_gb1_request": r,
            "checks": {key: {"original_check": check, "context_cells": [cells[i] for i in assigned.get(key, [])],
                             "status": "UNTRUSTED_CONTEXT_FOR_REVIEW" if key in assigned else "NO_CONTEXT_ASSIGNED",
                             "external_receipt_required": True, "resolved": False}
                       for key,check in checks.items()},
            "decision_challenge": packet, "plan_approved": False, "independent_review_authenticated": False,
            "execution_authorized": False, "source_context_authenticated": False, "authority": NOT_AUTHORIZED,
            "limitation": "No protected response or external receipt produced. G2 must independently validate the original current task, semantic relevance, actual receipt and review provenance."}


# Exact G2 term mappings describe where public context may help, not what
# constitutes external proof. Unknown or outcome-only checks never silently
# become public search jobs.
PUBLIC_CONTEXT={
    "local:price":"price","source:price":"price","local:cost_per_sale":"fulfillment",
    "source:fulfillment":"fulfillment","local:fee_rate":"payment","local:payment":"payment",
    "source:payment":"payment","local:collection_days":"payment","local:customer_prepay":"payment",
    "local:inventory_required":"fulfillment","source:obligations":"permissions",
    "proof:permissions_and_risk":"permissions","local:local_scope":"permissions",
    "local:acquisition":"channel","source:acquisition":"channel","local:acquisition_cost_per_contact":"channel",
    "local:acquisition_cost_scope":"channel","local:setup_cost":"tooling","source:overhead":"tooling",
    "local:standing_cost_contract":"tooling","local:delivery_contract":"fulfillment",
    "local:offer":"offer","local:mechanism":"offer","local:buyer":"buyer",
}
INDEPENDENT={"proof:adversarial_review"}


def prepare_checks(raw,digest,request,waves,check_ids):
    """Materialize explicitly selected G2 checks, preserving every other check.

    A public-context task may retrieve exact applicable terms; no actual
    outcome, protected external receipt or independent approval is inferred.
    """
    from execution_workbench_archive import normalize
    from execution_workbench_retention import merge_context
    r,checks=_read(raw,digest)
    if request.get("origin") not in ("GB1_SUPPLIED","FIXTURE") or request.get("scope")!=_scope(r):
        raise ValueError("workbench must match exact current GB1 request scope")
    build(request)
    selected=_ids(check_ids)
    if len(selected)!=len(set(selected)) or not set(selected)<=set(checks):
        raise ValueError("explicit unique current GB1 check IDs required")
    # Deselecting a prior scoped check stops its automatic retrieval while
    # retaining old wave receipts/findings for later exact reselection.
    def generated_key(cid,descriptor):
        return "g5gb1_"+_fingerprint({"request":r["fingerprint"],"check":cid,"descriptor":descriptor})[:32]
    selected_keys={generated_key(cid,checks[cid]) for cid in selected}
    specs=[s for s in request.get("supplemental",[]) if not s["key"].startswith("g5gb1_") or s["key"] in selected_keys]
    known={s["key"]:s for s in specs}
    expected_kind={"local":"local_term","source":"source_term","proof":"objective_proof","translation":"translation_proof"}
    routes={};links={}
    for cid,descriptor in checks.items():
        route="NOT_SELECTED_RETAINED"
        if cid in selected:
            if expected_kind.get(cid.split(":",1)[0])!=descriptor.get("item_kind"):
                route="ACTUAL_RECEIPT_OR_SCOPE_REVIEW_REQUIRED"
            elif cid in INDEPENDENT:route="INDEPENDENT_AUTHORITY_REQUIRED"
            elif cid not in PUBLIC_CONTEXT:route="ACTUAL_RECEIPT_OR_SCOPE_REVIEW_REQUIRED"
            else:
                key=generated_key(cid,descriptor)
                term=descriptor["term"]
                requirement=r.get("required_term_evidence",{}).get(term) if descriptor.get("item_kind")=="local_term" else r.get("required_proofs",{}).get(term)
                if descriptor.get("item_kind")=="source_term":
                    requirement=r.get("source_terms",{}).get(term,{}).get("required_mapping")
                if not isinstance(requirement,str) or not requirement.strip():
                    requirement="Inspect exact original G2 descriptor and proposed terms for this check; source and external receipt semantic review required."
                spec=dict(key=key,lever=PUBLIC_CONTEXT[cid],priority="BLOCKING",depends_on=[],
                          question=f"Verify {term.replace('_',' ')}",alternatives=[],
                          decision=f"Resolve exact pending GB1 check {cid} independently; do not grant approval.",
                          evidence_needed=requirement)
                if key in known:
                    if known[key]!=spec:raise ValueError("changed generated GB1 check task")
                elif len(specs)>=32:
                    routes[cid]="SUPPLEMENTAL_CAPACITY_DEFERRED";continue
                else:specs.append(spec);known[key]=spec
                links[cid]=key;route="RETRIEVE_EXACT_PUBLIC_CONTEXT"
        routes[cid]=route
    expanded={**request,"supplemental":specs}
    waves=normalize(waves)
    merged=merge_context(expanded,waves) if waves else None
    current=merged["next_request"] if merged else expanded
    work=build(current);by_key={t.get("key"):t for t in work["tasks"]}
    results={}
    for cid,descriptor in checks.items():
        task=by_key[links[cid]] if cid in links else None
        rows=[];inactive=[]
        if task and merged:
            for h in merged["history"]:
                for n in h["review"]["reviewed"]:
                    if n["task_id"]==task["task_id"]:
                        (rows if h["status"]=="ACTIVE" else inactive).append(n)
        route=routes[cid]
        if task and rows:
            route=("UNTRUSTED_CONTEXT_FOR_REVIEW" if task["route"]=="INDEPENDENT_SCOPE_AND_EVIDENCE_REVIEW"
                   else "UNRESOLVED_CONTEXT_REVIEW_OR_RETRIEVAL")
        results[cid]=dict(original_check=descriptor,route=route,task_id=task["task_id"] if task else None,
                          active_context=rows,inactive_context=inactive,external_receipt_required=True,resolved=False)
    return dict(protocol="goal5_gb1_selected_check_tasks_v1",gb1_request_sha256=digest,
                gb1_request_fingerprint=r["fingerprint"],original_gb1_request=r,request=current,workbench=work,
                checks=results,retained_wave_history=merged["history"] if merged else [],
                plan_approved=False,source_context_authenticated=False,
                independent_review_authenticated=False,execution_authorized=False,authority=NOT_AUTHORIZED)
