"""Read-only recovery routing for G2's exact held work-at-risk contract.

A digest binds supplied bytes, not the issuer nor the truth of an assertion.
A hold is not a protected-review request, a qualified plan, or permission to act.
Only explicitly selected, scoped public-context questions become G5 tasks.
"""
from datetime import date
import hashlib
import re
from urllib.parse import urlsplit

from execution_intelligence import _exact_json, _fingerprint, _text, _time, NOT_AUTHORIZED
from execution_workbench import _fields, build
from execution_workbench_gb1 import _gb1_digest, SHA

PROTOCOL="gb1_held_work_at_risk_evidence_v1"
AUTHORITY="HELD RECOVERY CONTEXT ONLY; NO REVIEW REQUEST, RECEIPT SEMANTICS, COMMERCIAL APPROVAL OR AUTHORIZATION"
CASH_STATUS="WORK_EVENT_RECEIPT_SEMANTICS_UNPROVEN; NO SCALAR EQUIVALENCE"
REQUIREMENTS={
    "local_scope":"SCOPE_CONFIRMATION_AND_ORIGINAL_RECEIPTS_REQUIRED",
    "funding_and_authority":"CURRENT_FUNDING_AND_PERMISSION_REQUIRED",
    "bounded_contract":"ORIGINAL_BOUNDED_CONTRACT_REQUIRED",
    "eligible_cohort":"ACTUAL_ELIGIBLE_COHORT_AND_PAID_DEMAND_REQUIRED",
    "work_and_acceptance":"ORIGINAL_ALL_ATTEMPT_WORK_RECORDS_REQUIRED",
    "capture_and_payout":"ORIGINAL_SETTLEMENT_RECEIPTS_REQUIRED",
    "refund_and_closure":"ORIGINAL_CLOSURE_AND_LIABILITY_RECORDS_REQUIRED",
    "capacity":"ACTUAL_CAPACITY_AND_ALL_ATTEMPT_LABOR_RECORDS_REQUIRED",
    "joint_economics":"G2_DATED_RECONCILIATION_REQUIRED",
    "independent_challenge":"INDEPENDENT_G1_G2_REVIEW_AND_AUTHORIZATION_REQUIRED",
}
# Public context can sharpen these questions, but never prove the G2 gate.
PUBLIC_CONTEXT={
    "bounded_contract":("fulfillment","Locate current primary published terms for finite intake, revision, cancellation and actual cost/fee obligations. Separate published bounds from local signed obligations."),
    "eligible_cohort":("buyer","Locate primary evidence of eligible buyer access and permitted acquisition channel, with scope-matched eligibility and denominators. Do not contact prospects or infer paid demand from listings or replies."),
    "capacity":("fulfillment","Locate primary published provider capacity, service limits, lead times and dependencies. Do not infer actual available owner/provider capacity or measured work."),
}
_FIELDS=("protocol","candidate","candidate_packet_fingerprint","ledger_sha256","objective",
         "declared_local_scope","objective_proposal_fingerprint","preproof_envelope_sha256",
         "dated_audit_sha256","conditional_operating_plan_sha256","source_term_manifest",
         "local_modeled_terms","local_reference_binding","local_evidence_links","local_reference_errors",
         "retained_source_context","reference_status","unmodeled_proposal_terms","evidence_requirements",
         "cash_allocation_status","authority","evidence_verified","independent_lineage_verified",
         "execution_authorized","fingerprint")
_FALSE=("execution_authorized","evidence_verified","independent_lineage_verified")


def _require(ok, message):
    if not ok:raise ValueError(message)


def _digest(value):
    return isinstance(value,str) and SHA.fullmatch(value) is not None


def _retained_context(c):
    links=c["local_evidence_links"];retained=c["retained_source_context"]
    errors=c["local_reference_errors"]
    _require(isinstance(links,dict) and isinstance(retained,dict) and
             isinstance(errors,list) and all(isinstance(e,str) and e.strip() for e in errors),
             "exact held reference context required")
    used=set()
    for term,rows in links.items():
        _require(isinstance(rows,list) and ((term in c["local_modeled_terms"] and bool(rows)) or bool(errors)),
                 "held reference must identify a modeled term")
        for row in rows:
            _fields(row,("source_id","source_sha256","asserted_scope","asserted_objective_scope_match",
                         "local_scope_verified","unit_relation","literal_numeric_match","authority"))
            _require(isinstance(row["source_id"],str) and _digest(row["source_sha256"]) and
                     row["local_scope_verified"] is False,"held source link cannot be verified proof")
            sid=row["source_id"];used.add(sid)
            if sid not in retained:
                _require(bool(errors),"missing original retained context")
            else:
                _require(retained[sid]["admission_manifest"]["sha256"]==row["source_sha256"],
                         "retained link/source digest mismatch")
    _require(set(retained)<=used,"unbound retained context")
    for sid,row in retained.items():
        _fields(row,("excerpt","admission_manifest"))
        m=row["admission_manifest"]
        _fields(m,("scope","source_id","source_url","sha256","verification","numeric_input_ready","brain_delivery_verified"))
        u=urlsplit(m["source_url"])
        _require(m["scope"]=="PROJECT_SOURCE" and m["source_id"]==sid and
                 m["verification"]=="source_only_not_independently_verified" and
                 m["numeric_input_ready"] is False and m["brain_delivery_verified"] is False and
                 u.scheme=="https" and bool(u.hostname) and not u.username and not u.password and
                 isinstance(row["excerpt"],str) and
                 hashlib.sha256(row["excerpt"].encode()).hexdigest()==m["sha256"],
                 "retained context bytes or authority mismatch")
    status=("INVALID_LOCAL_TERM_REFERENCES" if errors else
            "RETAINED_CONTEXT_ONLY" if links else "NO_REFERENCES_SUBMITTED")
    _require(c["reference_status"]==status,"held reference status inconsistent")


def _scope_blockers(c,frame,as_of):
    local=c["declared_local_scope"];objective=c["objective"].get("objective_scope")
    blockers=[]
    if local is None or objective is None:
        blockers.append("DECLARED_LOCAL_AND_OBJECTIVE_SCOPE_REQUIRED")
    else:
        _fields(local,("currency","geography","as_of"))
        _fields(objective,("currency","geography","as_of","evidence_not_before"))
        for s in (local,objective):
            _require(isinstance(s["currency"],str) and re.fullmatch("[A-Z]{3}",s["currency"]) and
                     isinstance(s["geography"],str) and 0<len(s["geography"].strip())<=240 and
                     date.fromisoformat(s["as_of"]).isoformat()==s["as_of"],"invalid declared scope")
        earliest=date.fromisoformat(objective["evidence_not_before"])
        _require(earliest.isoformat()==objective["evidence_not_before"] and
                 earliest<=date.fromisoformat(objective["as_of"]),"invalid objective evidence window")
        if any(local[k]!=objective[k] for k in ("currency","geography","as_of")):
            blockers.append("EXACT_SCOPE_MATCH_REQUIRED")
        if date.fromisoformat(local["as_of"])>_time(as_of).date():
            blockers.append("DECLARED_SCOPE_AFTER_RESEARCH_DATE")
        if c["local_modeled_terms"].get("local_scope")!=local:
            blockers.append("LOCAL_SCOPE_NOT_BOUND_TO_MODELED_TERMS")
    if c["local_reference_binding"]["transaction_unit"]!=frame["job"]:
        blockers.append("BOUND_OFFER_UNIT_MATCH_REQUIRED")
    if c["reference_status"]=="INVALID_LOCAL_TERM_REFERENCES":
        blockers.append("INVALID_LOCAL_TERM_REFERENCES")
    return blockers


def prepare_held_work(contract_bytes,contract_sha256,packet_bytes,packet_sha256,*,origin,as_of,check_ids):
    """Preserve exact G2 hold and route all unknowns; never admit evidence."""
    _require(origin in ("GB1_SUPPLIED","FIXTURE"),"explicit GB1-supplied case or labeled fixture required")
    _time(as_of)
    _require(isinstance(check_ids,list) and all(isinstance(k,str) and k in REQUIREMENTS for k in check_ids)
             and len(set(check_ids))==len(check_ids),"unique explicit held check IDs required")
    c=_exact_json(contract_bytes,contract_sha256);p=_exact_json(packet_bytes,packet_sha256)
    try:
        _fields(c,_FIELDS)
        _require(c["protocol"]==PROTOCOL and c["authority"]==AUTHORITY and c["cash_allocation_status"]==CASH_STATUS
                 and all(c[k] is False for k in _FALSE),"exact unverified G2 hold required")
        _require(all(_digest(c[k]) for k in ("candidate_packet_fingerprint","ledger_sha256",
                 "objective_proposal_fingerprint","preproof_envelope_sha256","conditional_operating_plan_sha256","fingerprint"))
                 and (c["dated_audit_sha256"] is None or _digest(c["dated_audit_sha256"]))
                 and c["fingerprint"]==_gb1_digest({k:v for k,v in c.items() if k!="fingerprint"}),
                 "held contract identity mismatch")
        _require(p["fingerprint"]==c["candidate_packet_fingerprint"] and
                 p["fingerprint"]==_fingerprint({k:v for k,v in p.items() if k!="fingerprint"}) and
                 p["candidate"]==c["candidate"],"candidate packet identity mismatch")
        _require(all(isinstance(c[k],dict) for k in ("objective","source_term_manifest","local_modeled_terms",
                 "unmodeled_proposal_terms","local_reference_binding","evidence_requirements")),
                 "exact modeled terms and objective required")
        frame=p["frame"];_fields(frame,("business","customer","job","reached_by"))
        for v in frame.values():_text(v)
        _text(c["objective"]["objective"]);_text(c["candidate"])
        _fields(c["local_reference_binding"],("transaction_unit","local_term_refs"))
        _text(c["local_reference_binding"]["transaction_unit"])
        _fields(c["evidence_requirements"],REQUIREMENTS)
        for row in c["evidence_requirements"].values():
            _fields(row,("requirement","verified"));_text(row["requirement"])
            _require(row["verified"] is False,"required held proof cannot be marked verified")
        _retained_context(c)
        blockers=_scope_blockers(c,frame,as_of)
    except (KeyError,TypeError,AttributeError,OverflowError) as exc:
        raise ValueError("malformed held contract or packet") from exc

    routes={};supplemental=[]
    active=set(check_ids)
    for key,route in REQUIREMENTS.items():
        row={"requirement":c["evidence_requirements"][key]["requirement"],"route":route,
             "verified":False,"original_proof_required":True,"selected":key in active,
             "public_context_status":"NOT_APPLICABLE"}
        if key in PUBLIC_CONTEXT:
            row["public_context_status"]=("HELD_SCOPE_OR_REFERENCE_BLOCKER" if blockers else
                "PUBLIC_CONTEXT_ONLY_SELECTED" if key in active else "NOT_SELECTED")
            if not blockers and key in active:
                lever,question=PUBLIC_CONTEXT[key]
                scope=c["declared_local_scope"]
                question+=(f" Declared, unverified scope: {frame['business']}; buyer {frame['customer']}; unit {frame['job']}; channel {frame['reached_by']}; {scope['geography']}, {scope['currency']}, as of {scope['as_of']}.")
                supplemental.append({"key":"held-work-"+key,"lever":lever,"priority":"BLOCKING","depends_on":[],
                    "question":question,"alternatives":[],
                    "decision":"Recover source-bound context only; retain the original G2 proof requirement. No scalar equivalence or approval.",
                    "evidence_needed":row["requirement"]})
        routes[key]=row
    request=None;task_ids={}
    if supplemental:
        scope=c["declared_local_scope"]
        request={"origin":origin,"as_of":as_of,"focus":{},"findings":[],
                 "scope":{"plan_id":c["fingerprint"],"business":frame["business"],"buyer":frame["customer"],
                          "offer":frame["job"],"geography":scope["geography"],"channel":frame["reached_by"],
                          "fulfillment":"Exact local work obligations and capacity remain unverified.",
                          "payment":"Original work, capture, fee, bank payout and closure receipts remain unverified.",
                          "objective":c["objective"]["objective"]},
                 "supplemental":supplemental}
        projection=build(request)
        task_ids={row["key"].removeprefix("held-work-"):row["task_id"]
                  for row in projection["tasks"] if row.get("key","").startswith("held-work-")}
        _require(set(task_ids)=={item["key"].removeprefix("held-work-") for item in supplemental},
                 "held context task projection mismatch")
    result={"protocol":"goal5_gb1_held_work_recovery_v1","origin":origin,
            "contract_sha256":contract_sha256,"candidate_packet_sha256":packet_sha256,"as_of":as_of,
            "contract":c,"candidate_packet":p,"routes":routes,"scope_or_reference_blockers":blockers,
            "request":request,"selected_context_task_ids":task_ids,"review_request_created":False,
            "execution_authorized":False,"evidence_verified":False,"independent_lineage_verified":False,
            "authority":NOT_AUTHORIZED,
            "dispatch_instruction":"Only explicitly selected context IDs are eligible for a future scoped public read; no automatic dispatch, private receipts, or other actions."}
    result["fingerprint"]=_fingerprint(result)
    return result
