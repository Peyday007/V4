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
    # Exact source-bound worklist: one indexed join, not a second
    # calculation of event allocations or new economic assumptions.
    related={}
    for i,row in enumerate(claim_rows):
        related.setdefault(row["requirement_id"],[]).append(dict(row_index=i,occurrence_id=row["occurrence_id"],
              receipt=row["receipt"],line_locator=row["line_locator"],amount=row["amount"],owner_minutes=row["owner_minutes"]))
    worklist=[]
    for ident in missing:
        prior=related.get(ident,[])
        route=("REPAIR_CURRENT_INVALID_CLAIM_SET" if status in ("INVALID_EVENT_RECEIPT_CLAIMS","INVALID_EVENT_RECEIPT_CONTRACT") else
               "RECONCILE_INCOMPLETE_DECLARED_ALLOCATION" if prior else "SUPPLY_MISSING_EXACT_EVENT_CLAIM")
        worklist.append(dict(requirement=req[ident],route=route,claimed_rows=prior,
                             evidence_verified=False,receipt_authenticated=False,execution_authorized=False))
    actions=[]
    if m["status"]=="UNSCOPED_EVENT_REQUIREMENTS_ONLY":actions.append("CONFIRM_DECLARED_EVENT_SCOPE")
    if m["status"]=="NO_AUDITED_EVENT_BASIS":actions.append("RESOLVE_NO_AUDITED_EVENT_BASIS")
    if m["status"]=="NO_DECLARED_EVENTS":actions.append("REVIEW_NO_DECLARED_EVENTS")
    if status in ("INVALID_EVENT_RECEIPT_CLAIMS","INVALID_EVENT_RECEIPT_CONTRACT"):
        actions.append("REPAIR_CURRENT_INVALID_CLAIM_SET")
    for row in worklist:
        if row["route"] not in actions:actions.append(row["route"])
    if grouped:actions.append("RECOVER_EXPLICIT_ORIGINAL_BYTE_ADDRESSES")
    if not actions:actions.append("HOLD_NO_RECOVERABLE_CLAIMS")
    return dict(protocol="goal5_gb1_work_event_recovery_inventory_v1",
        work_event_contract_fingerprint=m["fingerprint"],submitted_claims_sha256=a.get("submitted_claims_sha256"),
        status="ORIGINAL_ADDRESSES_ONLY" if grouped else "HOLD_NO_RECOVERABLE_ORIGINAL_ADDRESSES",
        claim_status=status,requirement_count=len(req),claimed_row_count=len(claim_rows),
        receipt_addresses=[dict(id=k[0],sha256=k[1],claims=v) for k,v in sorted(grouped.items())],
        unresolved_requirements=missing,unresolved_claim_worklist=worklist,pending_claim_actions=actions,
        event_scope_status=m["scope_status"],event_basis_status=m["status"],claim_audit_reason=a.get("reason"),
        receipt_authenticated=False,receipt_lines_verified=False,
        actual_observations=False,evidence_verified=False,independent_lineage_verified=False,execution_authorized=False,
        authority=NOT_AUTHORIZED)


def prepare_work_event_recovery_manifest(routes,originals,*,origin,as_of):
    """Prepare a single current G2 invocation's caller-supplied local manifest.

    Claims and original byte integrity are separate from actual receipt scope,
    semantics, independent authentication and execution. G2 regenerates the
    current declarations and claim reconciliation before validating spans.
    """
    from execution_workbench_gb1_recovery import _prepare_original_pool
    require(isinstance(originals,list) and len(originals)<=4096,
            "bounded explicit current GB1 held originals required")
    scoped,required=_scope_work_event_routes(routes,origin=origin,as_of=as_of)
    supplied,size,pool_bytes=_prepare_original_pool(required,originals)
    return _render_work_event_manifest(scoped,supplied,size,pool_bytes)


def _scope_work_event_routes(routes,*,origin,as_of):
    """Private exact current held G2 route preflight; no receipt byte access."""
    from execution_workbench_gb1_held_work import prepare_held_work
    require(origin in ("FIXTURE","GB1_SUPPLIED") and isinstance(routes,list) and 1<=len(routes)<=36,
            "bounded explicit current GB1 held routes required")
    scoped=[];seen=set();required=set();invocation=None
    for route in routes:
        _fields(route,("contract_json","contract_sha256","candidate_packet_json","candidate_packet_sha256"))
        require(isinstance(route["contract_json"],str) and isinstance(route["candidate_packet_json"],str),
                "exact current held contract and candidate packet text required")
        p=prepare_held_work(route["contract_json"].encode(),route["contract_sha256"],
              route["candidate_packet_json"].encode(),route["candidate_packet_sha256"],
              origin=origin,as_of=as_of,check_ids=[])
        c=p["contract"];w=p.get("work_event_recovery")
        require(w is not None,"current G2 event claim audit required")
        key=(c["ledger_sha256"],_gb1_digest(c["objective"]))
        require(invocation is None or key==invocation,"separate objective or ledger needs separate current GB1 invocation")
        invocation=key
        ident=(w["work_event_contract_fingerprint"],w["submitted_claims_sha256"])
        require(ident not in seen,"duplicate current work event recovery route")
        seen.add(ident)
        addresses={(x["id"],x["sha256"]):x for x in w["receipt_addresses"]}
        required.update(addresses)
        scoped.append((c["fingerprint"],w,addresses))
    return scoped,required


def _render_work_event_manifest(scoped,supplied,size,pool_bytes):
    """Private: use only newly scoped held routes and verified byte pool."""
    from execution_workbench_gb1_recovery import _missing_original_worklist,MAX_TOTAL_BYTES,MAX_MANIFEST_BYTES
    from execution_workbench_gb1_resolution import _canonical
    entries=[];diagnostics=[];routed_count=missing_count=routed_bytes=unresolved=0
    held_claim_set=False
    for hold_fp,w,addresses in scoped:
        key={k:w[k] for k in ("work_event_contract_fingerprint","submitted_claims_sha256")}
        docs=[supplied[addr] for addr in addresses if addr in supplied]
        missing=[value for addr,value in addresses.items() if addr not in supplied]
        count=len(w["unresolved_requirements"]);unresolved+=count
        held_claim_set=held_claim_set or w["claim_status"]!="CLAIM_RECONCILIATION_ONLY"
        if addresses:
            routed_bytes+=sum(size[addr] for addr in addresses if addr in supplied)
            require(routed_bytes<=MAX_TOTAL_BYTES,"routed recovery manifest exceeds G2 aggregate byte bound")
            entries.append(dict(key,receipts=docs))
            routed_count+=len(docs);missing_count+=len(missing)
        diagnostics.append(dict(key,hold_fingerprint=hold_fp,claim_status=w["claim_status"],
                           requirement_count=w["requirement_count"],claimed_row_count=w["claimed_row_count"],
                           unresolved_requirements=w["unresolved_requirements"],
                           unresolved_claim_worklist=w["unresolved_claim_worklist"],pending_claim_actions=w["pending_claim_actions"],
                           claim_audit_reason=w["claim_audit_reason"],event_scope_status=w["event_scope_status"],
                           event_basis_status=w["event_basis_status"],
                           required_count=len(addresses),supplied_count=len(docs),missing=missing,
                           receipt_addresses=w["receipt_addresses"],receipt_authenticated=False,
                           evidence_verified=False,execution_authorized=False))
    manifest=dict(protocol="gb1_held_work_receipt_recovery_v1",routes=entries) if entries else None
    require(manifest is None or len(_canonical(manifest))<=MAX_MANIFEST_BYTES,"canonical work event recovery manifest exceeds G2 file byte bound")
    worklist=_missing_original_worklist(diagnostics)
    return dict(protocol="goal5_gb1_work_event_recovery_manifest_preflight_v1",manifest=manifest,
        status=("HOLD_NO_RECOVERABLE_ORIGINAL_ADDRESSES" if manifest is None else
                "HOLD_MISSING_ORIGINAL_BYTES" if missing_count else
                "HOLD_UNRESOLVED_EVENT_CLAIMS" if held_claim_set or unresolved else "ADDRESS_AND_DIGEST_MATCH_ONLY"),
        route_diagnostics=diagnostics,missing_original_worklist=worklist,unique_missing_count=len(worklist),
        unique_supplied_count=len(supplied),routed_receipt_count=routed_count,
        unique_supplied_bytes=pool_bytes,routed_bytes=routed_bytes,missing_count=missing_count,
        unresolved_requirement_count=unresolved,actual_observations=False,receipt_lines_verified=False,
        receipt_authenticated=False,evidence_verified=False,independent_lineage_verified=False,
        execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Local manifest contains explicitly supplied bytes. G2 must regenerate current routes and validate spans; even matching bytes cannot prove occurrence, settlement, scope, complete cohort or independent review. No receipt fetch or action.")
