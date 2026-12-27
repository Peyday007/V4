"""Route exact G2-supplied held event claim addresses, never validate receipt truth.

The retained parent contract contains the full claim assertions and requirement
semantics. G2 owns reconciliation and regenerates them before accepting bytes.
This adapter checks address consistency and preserves every unresolved claim.
"""
from execution_intelligence import NOT_AUTHORIZED
from execution_workbench import _fields
from execution_workbench_gb1 import _gb1_digest, SHA

EVENT_FIELDS=("work_event_receipt_contract","work_event_receipt_claim_audit")
ANCHORS=("candidate_packet_fingerprint","ledger_sha256","objective_proposal_fingerprint",
         "dated_audit_sha256","conditional_operating_plan_sha256")
FLAGS=("actual_observations","receipt_lines_verified","evidence_verified","independent_lineage_verified","execution_authorized")
RECOVERABLE={"CLAIM_RECONCILIATION_ONLY","INCOMPLETE_CLAIM_SET","EVENT_SCOPE_UNRESOLVED"}
CLAIM_HOLDS={"NO_EVENT_RECEIPT_CLAIMS_SUBMITTED","INVALID_EVENT_RECEIPT_CONTRACT",
             "INVALID_EVENT_RECEIPT_CLAIMS","EVENT_BASIS_UNRESOLVED"}
SUBMISSION_FIELDS=("contract_fingerprint","origin_date","rows")
ROW_FIELDS=("requirement_id","event_scope","event_date","closure_not_before_date","occurrence_id",
            "receipt","line_locator","amount","owner_minutes")
AUDIT_AUTHORITY="CLAIM ADDRESSES/ARITHMETIC ONLY; NO RECEIPT RETRIEVAL, ACTUAL COHORT OR SEMANTIC VERIFICATION"

def require(ok,message):
    if not ok:raise ValueError(message)

def digest(value):
    return isinstance(value,str) and SHA.fullmatch(value) is not None

def exact_id(value):
    return isinstance(value,str) and bool(value.strip()) and value==value.strip() and len(value)<=256

def event_recovery_inventory(hold):
    """Read the nested, still-held G2 projection, not an independent event audit."""
    m,a=(hold[k] for k in EVENT_FIELDS)
    _fields(m,ANCHORS+FLAGS+("protocol","status","scope_status","dated_status","unmodeled_proposal_terms",
         "requirements","retained_context_not_receipt_digests","open_intakes_at_final",
         "retained_expense_commitments_at_final","retained_refund_cash_reserve_at_final",
         "receipt_line_locator_contract","submission_fields","row_fields","rules","fingerprint"))
    require(m["protocol"]=="gb1_held_work_event_receipt_contract_v1" and
            m["fingerprint"]==_gb1_digest({k:v for k,v in m.items() if k!="fingerprint"}) and
            all(m[k]==hold[k] for k in ANCHORS) and
            all(m[k] is False for k in FLAGS) and
            m["submission_fields"]==list(SUBMISSION_FIELDS) and m["row_fields"]==list(ROW_FIELDS),
            "current held work event contract identity or authority mismatch")
    require(m["status"] in ("NO_AUDITED_EVENT_BASIS","NO_DECLARED_EVENTS","UNSCOPED_EVENT_REQUIREMENTS_ONLY","DECLARED_EVENT_REQUIREMENTS_ONLY"),
            "unrecognized held work event basis")
    req={};rows=m["requirements"]
    require(isinstance(rows,list) and len(rows)<=16384,"bounded held event requirements required")
    for row in rows:
        _fields(row,("id","role","receipt_requirement","event_scope","amount","owner_minutes"))
        require(exact_id(row["id"]) and row["id"] not in req and isinstance(row["event_scope"],dict),
                "duplicate or invalid held event requirement")
        req[row["id"]]=row
    retained=m["retained_context_not_receipt_digests"]
    require(isinstance(retained,list) and all(digest(x) for x in retained),"invalid retained public source digest")
    public=set(retained)|{v["admission_manifest"]["sha256"] for v in hold["retained_source_context"].values()}
    require(isinstance(a,dict) and a.get("authority")==AUDIT_AUTHORITY and
            all(a.get(k) is False for k in FLAGS),"held claim audit authority mismatch")
    status=a.get("status");base=FLAGS+("status","authority")
    grouped={};claim_rows=[]
    if status in RECOVERABLE:
        _fields(a,base+("unresolved_requirements","reconciled_requirement_count","submitted_claims_sha256",
                       "claimed_origin_date","external_receipt_addresses","claimed_rows"))
        require(m["status"] in ("UNSCOPED_EVENT_REQUIREMENTS_ONLY","DECLARED_EVENT_REQUIREMENTS_ONLY"),
                "claimed row set has no declared event basis")
        claim_rows=a["claimed_rows"]
        require(isinstance(claim_rows,list) and len(claim_rows)<=16384 and
                a["submitted_claims_sha256"]==_gb1_digest(dict(contract_fingerprint=m["fingerprint"],
                    origin_date=a["claimed_origin_date"],rows=claim_rows)),"exact submitted claim set identity mismatch")
        ids={};occurrences=set()
        for i,row in enumerate(claim_rows):
            _fields(row,ROW_FIELDS)
            ident=row["requirement_id"];ref=row["receipt"]
            require(isinstance(ident,str) and ident in req and
                    _gb1_digest(row["event_scope"])==_gb1_digest(req[ident]["event_scope"]),
                    "claim is not bound to this held requirement scope")
            _fields(ref,("kind","id","sha256"))
            require(ref["kind"]=="external_receipt" and exact_id(ref["id"]) and digest(ref["sha256"])
                    and ref["sha256"] not in public and ids.get(ref["id"],ref["sha256"])==ref["sha256"],
                    "invalid or retained-public original receipt address")
            ids[ref["id"]]=ref["sha256"]
            require(exact_id(row["occurrence_id"]) and row["occurrence_id"].casefold() not in occurrences,
                    "duplicate or invalid occurrence address")
            occurrences.add(row["occurrence_id"].casefold())
            grouped.setdefault((ref["id"],ref["sha256"]),[]).append(dict(row_index=i,requirement_id=ident,
                            occurrence_id=row["occurrence_id"],line_locator=row["line_locator"]))
        require(a["external_receipt_addresses"]==[dict(id=k,sha256=v) for k,v in sorted(ids.items())],
                "claimed original address set mismatch")
    else:
        require(status in CLAIM_HOLDS,"unknown held claim audit status")
        extra=() if status=="INVALID_EVENT_RECEIPT_CONTRACT" else ("unresolved_requirements",)
        if status=="INVALID_EVENT_RECEIPT_CLAIMS":extra+=("submitted_claims_sha256","reason")
        _fields(a,base+extra)
    missing=a.get("unresolved_requirements",list(req))
    require(isinstance(missing,list) and all(isinstance(k,str) and k in req for k in missing) and
            len(missing)==len(set(missing)),"invalid unresolved held event requirement set")
    if status in RECOVERABLE:
        require(type(a["reconciled_requirement_count"]) is int and a["reconciled_requirement_count"]==len(req)-len(missing)
                and (status=="EVENT_SCOPE_UNRESOLVED")== (m["status"]=="UNSCOPED_EVENT_REQUIREMENTS_ONLY")
                and (status=="EVENT_SCOPE_UNRESOLVED" or bool(missing)==(status=="INCOMPLETE_CLAIM_SET")),
                "inconsistent held claim audit disposition")
    else:
        require(set(missing)==set(req),"unresolved claim audit may not discard any event proof")
    return dict(protocol="goal5_gb1_work_event_recovery_inventory_v1",
        work_event_contract_fingerprint=m["fingerprint"],submitted_claims_sha256=a.get("submitted_claims_sha256"),
        status="ORIGINAL_ADDRESSES_ONLY" if grouped else "HOLD_NO_RECOVERABLE_ORIGINAL_ADDRESSES",
        claim_status=status,requirement_count=len(req),claimed_row_count=len(claim_rows),
        receipt_addresses=[dict(id=k[0],sha256=k[1],claims=v) for k,v in sorted(grouped.items())],
        unresolved_requirements=missing,receipt_authenticated=False,receipt_lines_verified=False,
        actual_observations=False,evidence_verified=False,independent_lineage_verified=False,execution_authorized=False,
        authority=NOT_AUTHORIZED)
