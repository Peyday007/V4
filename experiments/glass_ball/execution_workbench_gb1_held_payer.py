"""Exact declared payer-role recovery routing. No receipt semantics or search."""
from execution_intelligence import _exact_json,_fingerprint,_text,NOT_AUTHORIZED
from execution_workbench import _fields
from execution_workbench_gb1 import _gb1_digest,_RECEIPT_LOCATOR_DIGEST
from execution_workbench_gb1_held_work import _digest,_require

PROTOCOL="gb1_held_payer_route_evidence_v1"
_AUTHORITY="HELD LOCAL EVIDENCE REQUIREMENTS ONLY; NO REVIEW REQUEST, RECEIPT SEMANTICS OR COMMERCIAL AUTHORIZATION"
_FIELDS=("protocol","candidate","candidate_packet_fingerprint","ledger_sha256","objective_proposal_fingerprint",
         "local_audit_sha256","source_term_manifest","local_reference_binding","local_evidence_links",
         "local_reference_errors","reference_status","cash_allocation_contract","evidence_requirements","authority",
         "evidence_verified","independent_lineage_verified","execution_authorized","fingerprint")
_REQUIRED={"payer_roles","earned_fee","vendor_payment","delivery_acceptance","other_costs","receipt_integrity"}
_OPTIONAL={"adverse_obligations","owner_work","principal_recovery"}
_EFFECTS={"OWN_EARNED_FEE":"ORIGINAL_ACCEPTED_OWN_FEE_AND_CLEARANCE",
          "OUTSIDE_OPERATOR_CASH":"ORIGINAL_OUTSIDE_OPERATOR_VENDOR_PAYMENT",
          "OPERATOR_EXPENSE":"ORIGINAL_DISJOINT_OPERATOR_EXPENSE",
          "OPERATOR_PRINCIPAL_DISBURSEMENT":"ORIGINAL_AUTHORIZED_ADVANCE",
          "PRINCIPAL_RECOVERY_NOT_EARNED_REVENUE":"ORIGINAL_MATCHED_PRINCIPAL_REPAYMENT"}


def prepare_held_payer(contract_bytes,contract_sha256,packet_bytes,packet_sha256,*,origin):
    """Preserve exact event roles and unknowns; no totals, permission, or proof."""
    _require(origin in ("FIXTURE","GB1_SUPPLIED"),"explicit supplied GB1 case or labeled fixture required")
    c=_exact_json(contract_bytes,contract_sha256);p=_exact_json(packet_bytes,packet_sha256)
    try:
        _fields(c,_FIELDS)
        _require(c["protocol"]==PROTOCOL and c["authority"]==_AUTHORITY and
                 all(c[k] is False for k in ("evidence_verified","independent_lineage_verified","execution_authorized")),
                 "exact held payer-role contract required")
        _require(all(_digest(c[k]) for k in ("candidate_packet_fingerprint","ledger_sha256","objective_proposal_fingerprint","local_audit_sha256","fingerprint")) and
                 c["fingerprint"]==_gb1_digest({k:v for k,v in c.items() if k!="fingerprint"}),"held payer contract identity mismatch")
        _require(p["candidate"]==c["candidate"] and p["fingerprint"]==c["candidate_packet_fingerprint"] and
                 p["fingerprint"]==_fingerprint({k:v for k,v in p.items() if k!="fingerprint"}),"candidate packet identity mismatch")
        requirements=c["evidence_requirements"]
        _require(isinstance(requirements,dict) and _REQUIRED<=set(requirements)<=(_REQUIRED|_OPTIONAL),"incomplete payer evidence requirements")
        for v in requirements.values():_text(v)
        errors=c["local_reference_errors"]
        _require(isinstance(errors,list) and all(isinstance(e,str) and e.strip() for e in errors) and
                 c["reference_status"]==("INVALID_LOCAL_TERM_REFERENCES" if errors else "RETAINED_CONTEXT_ONLY"),
                 "inconsistent held reference diagnostics")
        _require(isinstance(c["local_evidence_links"],dict),"exact held reference links required")
        for rows in c["local_evidence_links"].values():
            _require(isinstance(rows,list) and all(isinstance(row,dict) and row.get("local_scope_verified") is False for row in rows),
                     "reference context cannot be verified proof")
        allocation=c["cash_allocation_contract"]
        _require(_gb1_digest(allocation["receipt_line_locator_contract"])==_RECEIPT_LOCATOR_DIGEST,
                 "exact G2 physical receipt locator required")
        local=allocation["complex_local"]
        _require(local["check_id"]=="translation:costs" and isinstance(local["events"],dict) and
                 isinstance(local["unresolved_events"],list) and all(isinstance(k,str) and k.strip() for k in local["unresolved_events"]) and
                 len(set(local["unresolved_events"]))==len(local["unresolved_events"]),"malformed declared cash events")
        events={}
        for eid,event in local["events"].items():
            _text(eid);_fields(event,("local_term","amount","event_scope"));_text(event["local_term"])
            _require(isinstance(event["event_scope"],dict),"exact declared event scope required")
            effect=event["event_scope"].get("economic_effect")
            _require(effect is None or isinstance(effect,str),"invalid declared economic effect")
            events[eid]={"declared_event":event,"declared_economic_effect":effect,
                         "route":_EFFECTS.get(effect,"ORIGINAL_EVENT_SCOPE_AND_RECEIPT_LINES_REQUIRED"),"verified":False}
        declared_routes={v["declared_event"]["event_scope"].get("payer_route") for v in events.values()}
        route_effects={"BUYER_PAYS_VENDOR_DIRECT":("BUYER","OUTSIDE_OPERATOR_CASH"),
                       "COORDINATOR_BEAR_UNREIMBURSED":("COORDINATOR","OPERATOR_EXPENSE"),
                       "COORDINATOR_ADVANCES_REIMBURSED":("COORDINATOR","OPERATOR_PRINCIPAL_DISBURSEMENT")}
        _require(len(declared_routes)<=1 and declared_routes<=set(route_effects),"inconsistent declared payer route")
        route=next(iter(declared_routes),None)
        if "price" in events:
            scope=events["price"]["declared_event"]["event_scope"]
            _require((scope.get("payer_role"),scope.get("payee_role"),scope.get("economic_effect"))==
                     ("BUYER","COORDINATOR","OWN_EARNED_FEE"),"declared earned fee role mismatch")
        if "vendor_payment" in events:
            scope=events["vendor_payment"]["declared_event"]["event_scope"]
            _require((scope.get("payer_role"),scope.get("economic_effect"))==route_effects[route],
                     "declared vendor payment role mismatch")
        if "vendor_principal_clearance" in events:
            _require(route=="COORDINATOR_ADVANCES_REIMBURSED" and "principal_recovery" in requirements and
                     events["vendor_principal_clearance"]["declared_economic_effect"]=="PRINCIPAL_RECOVERY_NOT_EARNED_REVENUE",
                     "principal recovery cannot authorize earnings")
    except (KeyError,TypeError,AttributeError,OverflowError) as exc:
        raise ValueError("malformed held payer-route contract") from exc
    result={"protocol":"goal5_gb1_held_payer_recovery_v1","origin":origin,"contract_sha256":contract_sha256,
            "candidate_packet_sha256":packet_sha256,"candidate_packet":p,"contract":c,
            "requirements":{k:{"requirement":v,"verified":False,"original_proof_required":True} for k,v in requirements.items()},
            "events":events,"unresolved_events":local["unresolved_events"],
            "public_research_request":None,"scope_status":"EXACT_OBJECTIVE_AND_SCOPE_BODY_NOT_SUPPLIED_FOR_PUBLIC_RESEARCH",
            "execution_authorized":False,"evidence_verified":False,"independent_lineage_verified":False,
            "review_request_created":False,"authority":NOT_AUTHORIZED}
    return dict(result,fingerprint=_fingerprint(result))
