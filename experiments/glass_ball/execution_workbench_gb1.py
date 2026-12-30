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

FIT = "gb1_objective_fit_review_v22"
TRANSLATION = "gb1_source_to_local_translation_review_v19"
RESPONSE = "gb1_plan_review_response_v15"
_V21_RESPONSE = "gb1_plan_review_response_v14"
_V20_RESPONSE = "gb1_plan_review_response_v13"
_V19_RESPONSE = "gb1_plan_review_response_v12"
_V17_RESPONSE = "gb1_plan_review_response_v10"
_V15_RESPONSE = "gb1_plan_review_response_v8"
_MODERN_RESPONSES = (RESPONSE,_V21_RESPONSE,_V20_RESPONSE,_V19_RESPONSE,_V17_RESPONSE,_V15_RESPONSE)
_PREVIOUS_ROLE_RESPONSE = "gb1_plan_review_response_v6"
_STARTUP_RESPONSES = (*_MODERN_RESPONSES,_PREVIOUS_ROLE_RESPONSE,"gb1_plan_review_response_v5")
_PHYSICAL_RESPONSES = (*_STARTUP_RESPONSES,"gb1_plan_review_response_v4")
# Historic shapes are retained strictly for labeled fixture replay. G2's
# current interface does not accept old response shapes for actual review.
_LEGACY_FIXTURE = {"gb1_objective_fit_review_v8":("FIT","gb1_plan_review_response_v1"),
                   "gb1_source_to_local_translation_review_v3":("TRANSLATION","gb1_plan_review_response_v1"),
                   "gb1_objective_fit_review_v11":("FIT","gb1_plan_review_response_v3"),
                   "gb1_source_to_local_translation_review_v6":("TRANSLATION","gb1_plan_review_response_v3"),
                   "gb1_objective_fit_review_v12":("FIT","gb1_plan_review_response_v4"),
                   "gb1_source_to_local_translation_review_v7":("TRANSLATION","gb1_plan_review_response_v4"),
                   "gb1_objective_fit_review_v13":("FIT","gb1_plan_review_response_v5"),
                   "gb1_source_to_local_translation_review_v8":("TRANSLATION","gb1_plan_review_response_v5"),
                   "gb1_objective_fit_review_v14":("FIT",_PREVIOUS_ROLE_RESPONSE),
                   "gb1_source_to_local_translation_review_v9":("TRANSLATION",_PREVIOUS_ROLE_RESPONSE),
                   "gb1_objective_fit_review_v15":("FIT",_V15_RESPONSE),
                   "gb1_source_to_local_translation_review_v12":("TRANSLATION",_V15_RESPONSE),
                   "gb1_objective_fit_review_v17":("FIT",_V17_RESPONSE),
                   "gb1_source_to_local_translation_review_v14":("TRANSLATION",_V17_RESPONSE),
                   "gb1_objective_fit_review_v19":("FIT",_V19_RESPONSE),
                   "gb1_source_to_local_translation_review_v16":("TRANSLATION",_V19_RESPONSE),
                   "gb1_objective_fit_review_v20":("FIT",_V20_RESPONSE),
                   "gb1_source_to_local_translation_review_v17":("TRANSLATION",_V20_RESPONSE),
                   "gb1_objective_fit_review_v21":("FIT",_V21_RESPONSE),
                   "gb1_source_to_local_translation_review_v18":("TRANSLATION",_V21_RESPONSE)}
# Exact G2 v4 contract identity (8d8fd613); route it as metadata rather
# than adding another physical-span/receipt or semantic verifier.
_RECEIPT_LOCATOR_DIGEST = "c5e3d8a07d78880da287143445f2850a0395cb96c32cc2b3b7f5f6d58aa70644"
_CURRENT_AND_FIXTURE = {FIT:("FIT",RESPONSE),TRANSLATION:("TRANSLATION",RESPONSE)}
SHA = re.compile("[0-9a-f]{64}")


def _gb1_digest(value):
    # Exact compact digest used by the current G2 plan_integration interface,
    # distinct from G1 candidate packet and G5 workbench fingerprints.
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                    allow_nan=False, separators=(",", ":")).encode("utf-8")).hexdigest()


def _allocation_requirements(r,checks,kind,response_protocol):
    """Route exact G2 claims by check; do not implement a parallel validator.

    Check identities and mandatory sections, preserve upstream contracts
    verbatim, and keep all receipt verification with the existing G2 owner.
    """
    schema=r["review_response_schema"]
    contract=schema["cash_allocation_contract"]
    mandatory="scalar_source" if kind=="FIT" else "complex_local"
    allowed={mandatory,"opening_funding"}
    if response_protocol in _PHYSICAL_RESPONSES:
        allowed.add("receipt_line_locator_contract")
        if (not isinstance(contract,dict) or
                _gb1_digest(contract.get("receipt_line_locator_contract"))!=_RECEIPT_LOCATOR_DIGEST):
            raise ValueError("exact current GB1 physical receipt-line contract required")
    startup_expected=(response_protocol in _MODERN_RESPONSES and kind=="TRANSLATION" and
                      bool(r["source_term_manifest"]["source_startup_declarations"]))
    if startup_expected:allowed.add("startup_source")
    if (not isinstance(contract,dict) or startup_expected!=("startup_source" in contract) or mandatory not in contract or
            not set(contract)<=allowed or
            "cash_allocations" not in schema["check_fields"]):
        raise ValueError("exact current GB1 cash allocation contract required")
    audit=r["review_dossier"]["objective_plan_audit"] if kind=="FIT" else r["local_plan_audit"]
    needs_opening=(audit.get("objective_funding_basis") or {}).get("status")=="ASSERTED_INCREMENTAL_FUNDING_NOT_VERIFIED"
    if needs_opening!=("opening_funding" in contract):
        raise ValueError("opening funding contract must match exact asserted objective scope")
    by_check={k:[] for k in checks}
    def associate(cid,section):
        if cid not in by_check:raise ValueError("cash contract references unknown GB1 check")
        if section not in by_check[cid]:by_check[cid].append(section)
    for section,row in contract.items():
        if not isinstance(row,dict):raise ValueError("invalid exact GB1 cash contract section")
        if section=="receipt_line_locator_contract":
            # Global contract applies to the allocation rows, not a new
            # check, public source association or claim of recovered bytes.
            continue
        if section=="scalar_source":
            amounts=row["source_amounts"];local=row["local_unit_amounts"]
            if not isinstance(amounts,dict) or not amounts or not isinstance(local,dict) or not local:
                raise ValueError("scalar source/local cash basis must remain explicit")
            for term in amounts:associate("source:"+term,section)
            for term in local:associate("local:"+term,section)
        elif section=="complex_local":
            if row.get("check_id")!="translation:costs" or not isinstance(row.get("events"),dict) or not row["events"]:
                raise ValueError("complex local cash-event contract check required")
            associate(row["check_id"],section)
            for event in row["events"].values():associate("local:"+event["local_term"],section)
        elif section=="startup_source":
            local_events=contract["complex_local"]["events"]
            expected_ids=sorted(k for k,v in local_events.items() if v["local_term"] in
                                {"setup_cost","acquisition_cost_per_contact","standing_cost_contract"})
            if (set(row)!={"event_ids","row_fields","authority","rule"} or
                    row["event_ids"]!=expected_ids or row["row_fields"]!=contract["complex_local"]["row_fields"] or
                    row["authority"]!="CLAIMED STARTUP SUBALLOCATIONS OF EXISTING EXACT LOCAL EXPENSE EVENTS; NO NEW SOURCE PRICE OR PAYMENT AUTHORITY" or
                    row["rule"]!="Supported source startup checks allocate disjoint receipt lines and amounts to existing local events; aggregate claims never exceed modeled event amounts. If translation:costs is supported, each startup row must be an exact constituent of that local reconciliation, not a new charge."):
                raise ValueError("exact G2 startup suballocation event catalog required")
            for cid,c in checks.items():
                if c.get("item_kind")=="source_startup":associate(cid,section)
        elif section=="opening_funding":
            if row.get("check_id")!=("proof:opening_funding" if kind=="FIT" else "translation:cash"):
                raise ValueError("opening funding contract check mismatch")
            associate(row["check_id"],section)
    return contract,by_check


_STARTUP_HOLD_BASES={"STARTUP_CAPITAL_OR_COLLATERAL_NOT_EXPENSE",
                     "CAPITAL_BALANCE_NOT_INCOME_OR_EXPENSE","STARTUP_RATE_NOT_INCURRED_EXPENSE",
                     "STARTUP_BOND_AMOUNT_NOT_PREMIUM","STARTUP_DEPOSIT_OR_MIXED_CASH_REQUIRES_DECOMPOSITION"}

def _check_startup_catalog(r,packet,checks,kind,response_protocol):
    """Preserve upstream declaration-to-pending-check identity, not proof.

    G2 owns adjudication of the actual obligation, its disjoint cost or
    financing mapping, receipt recovery/lineage, and independent review.
    """
    manifest=r["review_dossier"]["source_term_manifest"] if kind=="FIT" else r["source_term_manifest"]
    raw=manifest["source_startup_declarations"]
    if raw!=packet["model"].get("startup",[]):
        raise ValueError("GB1 startup declarations must match exact candidate source model")
    declarations=raw if isinstance(raw,list) else [raw] if raw else []
    expected={"startup:"+str(i):row for i,row in enumerate(declarations)}
    actual={cid:c for cid,c in checks.items() if cid.startswith("startup:") or c.get("item_kind")=="source_startup"}
    if set(expected)!=set(actual) or (kind=="FIT" and expected):
        raise ValueError("exact current startup declaration/check catalog required")
    if not expected:return
    # Check the identity links to the exact supplied cash event catalog and
    # candidate findings. Do not calculate or adjudicate startup economics.
    events=r["review_response_schema"]["cash_allocation_contract"]["complex_local"]["events"]
    expense_terms=sorted({row["local_term"] for row in events.values()}
                         &{"setup_cost","standing_cost_contract","acquisition_cost_per_contact"})
    holding={f["id"] for f in packet["findings"]}
    for cid,row in expected.items():
        c=actual[cid]
        refs=row.get("finding_ids",[]) if isinstance(row,dict) else []
        refs={ref for ref in refs if isinstance(ref,str)} if isinstance(refs,list) else set()
        basis=c.get("source_mapping_basis")
        if response_protocol in _MODERN_RESPONSES and basis is not None and basis not in _STARTUP_HOLD_BASES:
            raise ValueError("unknown current startup declaration scope")
        allowed=[] if response_protocol in _MODERN_RESPONSES and basis in _STARTUP_HOLD_BASES else expense_terms
        if (c.get("item_kind")!="source_startup" or c["source_declaration"]!=row
                or c["source_declaration_sha256"]!=_gb1_digest(row)
                or c.get("require_all_candidate_findings_addressed") is not True
                or c.get("allowed_local_terms")!=allowed
                or c.get("candidate_finding_ids")!=sorted(refs&holding)
                or c.get("missing_candidate_finding_ids")!=sorted(refs-holding)
                or any(("local:"+term) not in checks for term in expense_terms)):
            raise ValueError("exact pending GB1 startup declaration, evidence and expense check scope required")
        _text(c["required_treatment"])


_COLLECTION_BASIS="CUSTOMER_COLLECTION_DURATION"
_NON_CASH_BASES={"CAPITAL_BALANCE_NOT_INCOME_OR_EXPENSE","SUPPLIER_PAYMENT_DURATION_NOT_MODELED_AS_COLLECTION",
                 "CASH_CONVERSION_GAP_NOT_MODELED_AS_COLLECTION"}
_DERIVED_BASIS="RATE_OR_QUANTITY_REQUIRES_EXPLICIT_DERIVED_CONTRIBUTION"
_ACQUISITION_BASIS="ACQUISITION_STAGE_OR_HORIZON_REQUIRES_EXACT_EQUIVALENCE"
_ACQUISITION_TERMS=["reply_rate","close_rate","sales_days","contacts_per_day","market_sales"]
_ACQUISITION_EXPORT_CONTRACT_SHA="d17616c3c23c9e9d8a3c6e643028268095db274ca2b1847b2ee15e49ed437f5a"
# Current owner added joint-batch roster/commitment, refund/rejection and
# payout record contracts without changing the enclosing v22/v19/v15 names.
_CURRENT_EXPORT_CONTRACT_SHA="5cf7c7fcbbb03c0ba94158a27d15abf08e309038d3900fd30a2ec5bd6d457a55"
_V22_EXPORT_CONTRACT_SHA="cbb60807784b6166eee160e20a1cc4f6416e0d4812bb055a1e59169fc09aa091"
_V22_REQUIREMENT_SHA="a84b6adbe247f035702e26baf8ec3d1b6eb4195623ca5e64822adfb10e6a9176"
_V21_EXPORT_CONTRACT_SHA="04c0dea0e66fb68422f4971014faa674106ea30ee5b8ae9bdb4f43e866eeeb75"
_V21_REQUIREMENT_SHA="f963af355c3aa832dd88c10aa9322c8d1a888aa6e101ff03fe434aa3c17de359"
_V20_EXPORT_CONTRACT_SHA="5b89b26b8d8758f037ca0827b2e1af05acb9ab56b74e43c9583dea030e7a47e3"
_V20_REQUIREMENT_SHA="3b56a819228f8b8126ba2b80281dda81cb526e807dba4fa9a51693a085c2c6fb"
_ACQUISITION_REQUIREMENT_SHA="ee6ceccb9fa08e6d8e06bc82c27ba421e2926c16c0b56543d5dd6774221de28d"


def _source_role_contract(check):
    """Validate only the supplied descriptor protocol, never reclassify economics.

    G2 generates these restrictions and owns their semantic verification. A
    caller-created matching digest cannot authenticate an omitted or false claim.
    """
    basis=check.get("source_mapping_basis")
    if basis is None:
        if "source_mapping_basis" in check or "forbidden_local_terms" in check:
            raise ValueError("complete current GB1 source role descriptor required")
        return
    if check.get("item_kind")=="source_startup":
        if basis not in _STARTUP_HOLD_BASES or check.get("allowed_local_terms")!=[] or "forbidden_local_terms" in check:
            raise ValueError("exact startup capital/expense scope required")
        return
    if check.get("item_kind")!="source_term" or check.get("require_all_candidate_findings_addressed") is not True:
        raise ValueError("source role constraints belong to exact source-term scope")
    if basis==_COLLECTION_BASIS or basis in _NON_CASH_BASES:
        if check.get("allowed_local_terms")!=(["collection_days"] if basis==_COLLECTION_BASIS else []) or "forbidden_local_terms" in check:
            raise ValueError("exact current GB1 non-cash/collection mapping contract required")
    elif basis==_ACQUISITION_BASIS:
        allowed=_ids(check.get("allowed_local_terms"))
        if allowed!=sorted(set(allowed)) or "forbidden_local_terms" in check:
            raise ValueError("exact acquisition source dimension mapping required")
    elif basis==_DERIVED_BASIS:
        forbidden=_ids(check.get("forbidden_local_terms"))
        if not forbidden or forbidden!=sorted(set(forbidden)):
            raise ValueError("exact current GB1 derived source restrictions required")
        if "allowed_local_terms" in check:
            allowed=_ids(check["allowed_local_terms"])
            if len(set(allowed))!=len(allowed):
                raise ValueError("duplicate current GB1 source mapping term")
    else:raise ValueError("unsupported current GB1 source mapping basis")


def _audited_cohort_declarations(audit,kind):
    """Mechanical projection of the current G2 audited term locations.

    Only these declared inputs are routed; this does not recompute the
    owner's economic audit, authenticate receipt rows, or grant approval.
    """
    if kind=="FIT":
        return audit["supplied_terms"]
    if "conditional_payer_route_audit" in audit:
        row=audit["conditional_payer_route_audit"]
        terms=dict(row["supplied_terms"])
        terms.update({"payer_route_contract."+k:v for k,v in row["contract"].items()})
        if row.get("fixed_pilot_design_audit"):
            terms["pilot_design_contract"]=row["fixed_pilot_design_audit"]["contract"]
        return terms
    if "conditional_recurring_audit" in audit:
        row=audit["conditional_recurring_audit"]
        terms=dict(row["supplied_unit_terms"])
        terms.update({"recurring_contract."+k:v for k,v in row["supplied_recurring_terms"].items()})
        if "conditional_recurring_pilot_audit" in audit:
            terms["pilot_design_contract"]=audit["conditional_recurring_pilot_audit"]["contract"]
        return terms
    if "conditional_batch_audit" in audit:
        row=audit["conditional_batch_audit"]
        terms=dict(row["supplied_unit_terms"])
        for k,value in row["supplied_batch_terms"].items():
            if isinstance(value,dict):
                terms.update({"batch_contract."+k+"."+sub:v for sub,v in value.items()})
            else:
                terms["batch_contract."+k]=value
        if "conditional_batch_pilot_audit" in audit:
            terms["pilot_design_contract"]=audit["conditional_batch_pilot_audit"]["contract"]
        return terms
    return audit["supplied_terms"]


def _current_joint_proof_contracts(r,packet,checks,kind,local,response_protocol,origin):
    """Exact current G2 declared scope only; no cohort or receipt adjudication."""
    prefix="proof:" if kind=="FIT" else "translation:"
    audit=r["review_dossier"]["objective_plan_audit"] if kind=="FIT" else r["local_plan_audit"]
    manifest=r["review_dossier"]["source_term_manifest"] if kind=="FIT" else r["source_term_manifest"]
    cohort=checks[prefix+"acquisition"];coherence=checks[prefix+"source_contract_coherence"]
    values={k:row["proposed_value"] for k,row in local.items()}
    mode=("payer_route_one_off" if "conditional_payer_route_audit" in audit else
          "joint_batch" if "conditional_batch_audit" in audit else
          "recurring_initial_cohort" if "conditional_recurring_audit" in audit else "one_off")
    export_digest=_gb1_digest(cohort.get("cohort_export_contract"))
    current_export=response_protocol==RESPONSE and export_digest==_CURRENT_EXPORT_CONTRACT_SHA
    if response_protocol==RESPONSE and not current_export:
        if origin!="FIXTURE" or export_digest!=_V22_EXPORT_CONTRACT_SHA:
            raise ValueError("exact current acquisition occurrence-lineage export contract required")
    window_keys=("recurring_contract.acquisition_days","batch_contract.booking_cutoff_day","pilot_design_contract")
    stage_keys=(
        "customer_prepay","delivery_contract","payer_route_contract.scope","payer_route_contract.route",
        "payer_route_contract.reimbursement_lag_days","payer_adverse_contract",
        "recurring_contract.periods","batch_contract.booking_cutoff_day","batch_contract.fulfillment_days",
        "batch_contract.refund_days","batch_contract.partial_refund_contract.partial_refund_days",
        "batch_contract.payout_contract.post_acceptance_payout_days")
    declared=values
    if current_export:
        stage_keys+=("payer_route_contract.vendor_amount_per_sale",
                     "batch_contract.minimum_paid_units","batch_contract.maximum_paid_units",
                     "batch_contract.delivery_capacity_units","batch_contract.shared_fulfillment_cost",
                     "batch_contract.partial_refund_contract.cancelled_paid_units_at_cutoff",
                     "batch_contract.partial_refund_contract.scope",
                     "batch_contract.partial_refund_contract.refund_fee_per_unit","batch_contract.payout_contract.scope")
        # Use the owner's audit declarations, including explicit nulls, not
        # a self-consistent but independently editable local check catalog.
        declared=_audited_cohort_declarations(audit,kind)
        asserted=(r["supplied_terms"] if kind=="FIT" else
                  {k:row["proposed_value"] for k,row in local.items()
                   if row["status"]!="LOCAL_TERM_NOT_SUPPLIED"})
        if not isinstance(declared,dict) or not isinstance(asserted,dict):
            raise ValueError("exact current GB1 declared term mapping required")
        required={"buyer","offer","price","acquisition","setup_days","collection_days",*_ACQUISITION_TERMS}
        relevant=required|{"local_scope",*window_keys,*stage_keys}
        if not required<=declared.keys():
            raise ValueError("exact current GB1 audited cohort terms required")
        for key in relevant:
            if ((key in declared)!=(key in asserted) or
                 (key in declared and (key not in values or
                  _gb1_digest(declared[key])!=_gb1_digest(asserted[key]) or
                  _gb1_digest(declared[key])!=_gb1_digest(values[key]))) or
                 (key not in declared and values.get(key) is not None)):
                raise ValueError("exact current GB1 audited declaration conflicts with supplied or local term")
    windows={k:declared[k] for k in window_keys if k in declared}
    expected={"buyer":values["buyer"],"offer":values["offer"],"price":values["price"],"channel":values["acquisition"],
              "transaction_unit":packet["model"]["unit"],"declared_local_scope":values.get("local_scope"),
              "objective_scope":r["objective"].get("objective_scope"),"deadline_days":r["objective"]["deadline_days"],
              "setup_days":values["setup_days"],"collection_days":values["collection_days"],"model_mode":mode,
              "acquisition_window_terms":windows,"values":{k:values[k] for k in _ACQUISITION_TERMS}}
    if response_protocol in (RESPONSE,_V21_RESPONSE):
        if current_export:
            expected["stage_timing_terms"]={k:declared[k] for k in stage_keys if k in declared}
        else:
            expected["stage_timing_terms"]={k:values[k] for k in stage_keys if k in values and values[k] is not None}
            if response_protocol==RESPONSE and values.get("payer_route_contract.vendor_amount_per_sale") is not None:
                expected["stage_timing_terms"]["payer_route_contract.vendor_amount_per_sale"]=values["payer_route_contract.vendor_amount_per_sale"]
    if response_protocol in (RESPONSE,_V21_RESPONSE,_V20_RESPONSE,_V19_RESPONSE):
        stages={v["id"]:v for v in audit.get("conditional_operating_plan",{}).get("stages",[])}
        acq=stages.get("acquisition",{});scale=stages.get("scale",{})
        expected["remaining_contact_requirement"]={
            "minimum_required_contacts_at_assumed_conversion":acq.get("required_contacts_at_assumed_conversion"),
            "fixed_pilot_contact_schedule":acq.get("fixed_pilot_contact_schedule"),
            "conditional_post_review_contact_schedule":scale.get("conditional_post_review_schedule"),
            "assumed_booking_window_days":acq.get("assumed_booking_window_days"),
            "modeled_contact_purchase_window":acq.get("modeled_contact_purchase_window"),
            "conditional_acquisition_window_days":acq.get("conditional_window_days")}
        # Exact owner v2/v3 export contract: the G5 route only carries the descriptor.
        # G2 owns receipt recovery and arithmetic; no aggregate-to-occurrence coercion.
        if export_digest!=({RESPONSE:(_CURRENT_EXPORT_CONTRACT_SHA if current_export else _V22_EXPORT_CONTRACT_SHA),
                            _V21_RESPONSE:_V21_EXPORT_CONTRACT_SHA,_V20_RESPONSE:_V20_EXPORT_CONTRACT_SHA}.get(response_protocol,_ACQUISITION_EXPORT_CONTRACT_SHA)):
            raise ValueError("exact current acquisition occurrence-lineage export contract required")
    elif "cohort_export_contract" in cohort:
        raise ValueError("unexpected current export contract on historical fixture")
    if (cohort.get("cohort_term_names")!=_ACQUISITION_TERMS
            or _gb1_digest(cohort.get("cohort_scope"))!=_gb1_digest(expected)
            or _gb1_digest(cohort.get("required_treatment"))!=({RESPONSE:_V22_REQUIREMENT_SHA,_V21_RESPONSE:_V21_REQUIREMENT_SHA,_V20_RESPONSE:_V20_REQUIREMENT_SHA}.get(response_protocol,_ACQUISITION_REQUIREMENT_SHA))
            or cohort.get("allow_not_applicable") is not False):
        raise ValueError("exact current joint acquisition cohort and horizon required")
    refs={i for term in manifest["terms"].values() if "revenue" in term["expression_roles"] for i in term["finding_ids"]}
    refs.update(i for group in manifest["source_support"].values() for i in group["finding_ids"])
    for group in packet.get("support",{}).values():
        if isinstance(group,dict):
            refs.update(i for i in group.get("finding_ids",[]) if isinstance(i,str))
    if (coherence.get("coherence_check") is not True or coherence.get("allow_not_applicable") is not False
            or coherence.get("require_all_candidate_findings_addressed") is not True
            or coherence.get("candidate_finding_ids")!=sorted(refs)):
        raise ValueError("exact coherent source-contract claim catalog required")
    for c in checks.values():
        if c.get("source_mapping_basis")==_ACQUISITION_BASIS:
            if any("local:"+k not in checks for k in c["allowed_local_terms"]):
                raise ValueError("acquisition source mapping references unknown local term")


def _read(raw, digest, *, origin):
    if origin not in ("GB1_SUPPLIED","FIXTURE"):
        raise ValueError("explicit GB1-provided request or labeled fixture required")
    r = _exact_json(raw, digest)
    if not isinstance(r, dict):
        raise ValueError("expected pending GB1 request")
    if (r.get("fingerprint") != _gb1_digest({k:v for k,v in r.items() if k != "fingerprint"})
            or r.get("independently_verified") is not False or r.get("execution_authorized") is not False):
        raise ValueError("exact unapproved GB1 request fingerprint required")
    try:
        supported=dict(_CURRENT_AND_FIXTURE)
        if origin=="FIXTURE":supported.update(_LEGACY_FIXTURE)
        kind,response_protocol=supported.get(r["protocol"],(None,None))
        if kind == "FIT" and r["stage"] == "WAITING_FOR_AUTHENTICATED_CANDIDATE_REVIEW":
            packet = r["review_dossier"]["candidate_packet"]
        elif (kind == "TRANSLATION"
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
        if (schema["response_protocol"] != response_protocol or not isinstance(checks, dict)
                or not 1 <= len(checks) <= 512):
            raise ValueError("unsupported GB1 check catalog")
        for key, check in checks.items():
            _ids([key])
            if (not isinstance(check, dict) or check.get("external_receipt_required_for_resolved_status") is not True
                    or key.split(":", 1)[-1] != check.get("term")):
                raise ValueError("expected exact unresolved external-receipt check")
        if response_protocol in _STARTUP_RESPONSES:
            _check_startup_catalog(r,packet,checks,kind,response_protocol)
        if response_protocol in (*_MODERN_RESPONSES,_PREVIOUS_ROLE_RESPONSE):
            for check in checks.values():_source_role_contract(check)
        if response_protocol in _MODERN_RESPONSES:
            # Missing declared local terms are not permitted to be claimed supported.
            # Verify the owner-side mechanical descriptor binding, not evidence truth.
            local=(r["review_dossier"]["local_term_evidence"] if kind=="FIT" else r["local_terms"])
            if {cid for cid,c in checks.items() if c.get("item_kind")=="local_term"}!={"local:"+k for k in local}:
                raise ValueError("exact current local declaration catalog required")
            for term,row in local.items():
                can_support=(row["proposed_value"] is not None and
                             (kind=="FIT" or row["status"]!="LOCAL_TERM_NOT_SUPPLIED"))
                if checks["local:"+term].get("allow_supported") is not can_support:
                    raise ValueError("local supported-status permission must match declared value")
            if response_protocol in (RESPONSE,_V21_RESPONSE,_V20_RESPONSE,_V19_RESPONSE,_V17_RESPONSE):
                _current_joint_proof_contracts(r,packet,checks,kind,local,response_protocol,origin)
        allocations=(_allocation_requirements(r,checks,kind,response_protocol)
                     if response_protocol in (*_PHYSICAL_RESPONSES,"gb1_plan_review_response_v3") else None)
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError("incomplete GB1 pending review request") from exc
    return r, checks, allocations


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
    r, checks, allocations = _read(raw,digest,origin=origin)
    request = {"origin": origin, "scope": _scope(r), "as_of": as_of, "focus": focus, "findings": []}
    if supplemental is not None:
        request["supplemental"] = supplemental
    return {"protocol": "goal5_gb1_pending_review_context_v1", "gb1_request_sha256": digest,
            "gb1_request_fingerprint": r["fingerprint"], "original_gb1_request": r,
            "workbench_request": request, "workbench": build(request), "check_catalog": checks,
            "plan_approved": False, "source_context_authenticated": False,
            "independent_review_authenticated": False, "execution_authorized": False, "authority": NOT_AUTHORIZED,
            **({"cash_allocation_contract":allocations[0]} if allocations else {})}


def route(raw, digest, request, waves, task_id, criteria, mappings, links):
    r, checks, allocations = _read(raw,digest,origin=request.get("origin"))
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
                             "external_receipt_required": True, "resolved": False,
                             **({"cash_allocation_requirements":allocations[1][key]} if allocations else {})}
                       for key,check in checks.items()},
            "decision_challenge": packet, "plan_approved": False, "independent_review_authenticated": False,
            "execution_authorized": False, "source_context_authenticated": False, "authority": NOT_AUTHORIZED,
            "limitation": "No protected response or external receipt produced. G2 must independently validate the original current task, semantic relevance, actual receipt and review provenance.",
            **({"cash_allocation_contract":allocations[0]} if allocations else {})}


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


def _context_route(default,task,has_active_review):
    if task and has_active_review:
        return ("UNTRUSTED_CONTEXT_FOR_REVIEW" if task["route"]=="INDEPENDENT_SCOPE_AND_EVIDENCE_REVIEW"
                else "UNRESOLVED_CONTEXT_REVIEW_OR_RETRIEVAL")
    return default


def prepare_checks(raw,digest,request,waves,check_ids):
    """Materialize explicitly selected G2 checks, preserving every other check.

    A public-context task may retrieve exact applicable terms; no actual
    outcome, protected external receipt or independent approval is inferred.
    """
    return _prepare_checks(raw,digest,request,waves,check_ids)[0]


def _prepare_checks(raw,digest,request,waves,check_ids):
    """Private invocation-local validated history and exact projection handoff."""
    from execution_workbench_retention import _validate_history,_project_history
    r,checks,allocations=_read(raw,digest,origin=request.get("origin"))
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
    expected_kind={"local":"local_term","source":"source_term","proof":"objective_proof","translation":"translation_proof",
                   "startup":"source_startup"}
    startup_terms={term for c in checks.values() if c.get("item_kind")=="source_startup"
                   for term in c["allowed_local_terms"]}
    routes={};links={}
    for cid,descriptor in checks.items():
        route="NOT_SELECTED_RETAINED"
        source_basis=descriptor.get("source_mapping_basis") if r["review_response_schema"]["response_protocol"] in (*_MODERN_RESPONSES,_PREVIOUS_ROLE_RESPONSE) else None
        public_lever="payment" if source_basis==_COLLECTION_BASIS else PUBLIC_CONTEXT.get(cid)
        if cid in selected:
            if expected_kind.get(cid.split(":",1)[0])!=descriptor.get("item_kind"):
                route="ACTUAL_RECEIPT_OR_SCOPE_REVIEW_REQUIRED"
            elif descriptor.get("item_kind")=="source_startup":
                route="ACTUAL_STARTUP_EXPENSE_AND_CAPITAL_REVIEW_REQUIRED"
            elif cid in INDEPENDENT:route="INDEPENDENT_AUTHORITY_REQUIRED"
            elif "cohort_scope" in descriptor:route="ACTUAL_MATCHED_ACQUISITION_COHORT_AND_RECEIPTS_REQUIRED"
            elif descriptor.get("coherence_check") is True:route="ACTUAL_COHERENT_SOURCE_CONTRACT_AND_RECEIPTS_REQUIRED"
            elif allocations and any(row.get("check_id")==cid for row in allocations[0].values()):
                # Exact opening and aggregate complex receipt-line obligations
                # are not satisfied by public prices or speculative research.
                route="ACTUAL_RECEIPT_LINE_AND_SCOPE_REVIEW_REQUIRED"
            elif source_basis and source_basis!=_COLLECTION_BASIS:
                route="ACTUAL_SOURCE_DIMENSION_AND_SCOPE_REVIEW_REQUIRED"
            elif public_lever is None:route="ACTUAL_RECEIPT_OR_SCOPE_REVIEW_REQUIRED"
            else:
                key=generated_key(cid,descriptor)
                term=descriptor["term"]
                requirement=r.get("required_term_evidence",{}).get(term) if descriptor.get("item_kind")=="local_term" else r.get("required_proofs",{}).get(term)
                if descriptor.get("item_kind")=="source_term":
                    requirement=r.get("source_terms",{}).get(term,{}).get("required_mapping")
                if allocations and allocations[1][cid]:
                    requirement=(requirement if isinstance(requirement,str) else "Inspect exact G2 descriptor and source scope.")+(
                        " Public context only; preserve exact current cash-allocation contract, payment units, amount, date and receipt-line scope. Independent actual receipt review required.")
                    if "receipt_line_locator_contract" in allocations[0]:
                        requirement+=(" Canonical physical lines:<first>-<last> claims require authorized original exact bytes "
                                      "and authenticated extraction lineage when applicable; public context cannot resolve receipt integrity or commercial scope.")
                if not isinstance(requirement,str) or not requirement.strip():
                    requirement="Inspect exact original G2 descriptor and proposed terms for this check; source and external receipt semantic review required."
                if cid.startswith("local:") and term in startup_terms:
                    requirement+=(" Public context only; separately resolve every bound startup declaration with actual "
                                  "expense event, timing, capital/collateral and receipt scope. Missing startup amounts are not zero.")
                if source_basis==_COLLECTION_BASIS:
                    requirement+=(" Verify the exact customer collection duration only, not supplier payment timing, "
                                  "net cash gap, principal or earned income. Public context cannot verify actual payment or permission.")
                spec=dict(key=key,lever=public_lever,priority="BLOCKING",depends_on=[],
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
    validated=_validate_history(waves)
    merged=_project_history(expanded,validated) if validated[0] else None
    current=merged["next_request"] if merged else expanded
    work=merged["workbench"] if merged else build(current);by_key={t.get("key"):t for t in work["tasks"]}
    results={}
    for cid,descriptor in checks.items():
        task=by_key[links[cid]] if cid in links else None
        rows=[];inactive=[]
        if task and merged:
            for h in merged["history"]:
                for n in h["review"]["reviewed"]:
                    if n["task_id"]==task["task_id"]:
                        (rows if h["status"]=="ACTIVE" else inactive).append(n)
        route=_context_route(routes[cid],task,bool(rows))
        results[cid]=dict(original_check=descriptor,route=route,task_id=task["task_id"] if task else None,
                          active_context=rows,inactive_context=inactive,external_receipt_required=True,resolved=False,
                          **({"cash_allocation_requirements":allocations[1][cid]} if allocations else {}))
    result=dict(protocol="goal5_gb1_selected_check_tasks_v1",gb1_request_sha256=digest,
                gb1_request_fingerprint=r["fingerprint"],original_gb1_request=r,request=current,workbench=work,
                checks=results,retained_wave_history=merged["history"] if merged else [],
                plan_approved=False,source_context_authenticated=False,
                independent_review_authenticated=False,execution_authorized=False,authority=NOT_AUTHORIZED,
                **({"cash_allocation_contract":allocations[0]} if allocations else {}))
    # Only an unchanged active request may consume the existing projection.
    # A new finding or changed hold needs the original second projection.
    return result,(validated,merged if current==expanded else None)


def start_gb1_checks(raw,digest,request,waves,check_ids,*,directives,options,
                     search_reader=None,source_reader=None,
                     search_capture_origin="CALLER_SUPPLIED_SEARCH_READER",
                     source_capture_origin="CALLER_SUPPLIED_READER",search_result=None,capture_search_only=False):
    """Collect only explicitly anchored or supplied unresolved G2 public checks.

    Reuse the bounded round and exact retained evidence history. By default
    accept existing workbench task IDs. With options.association_key set to
    GB1_CHECK_ID, accept explicit check_id/urls directives and
    check_id/scope_anchor/intent anchors and translate them using only the
    freshly prepared selected check catalog. No separate prepare call or
    caller-provided mapping is needed. No whole opportunity search,
    source-to-local cash interpretation, proof or action.
    """
    current,handoff=_prepare_checks(raw,digest,request,waves,check_ids)
    return _start_prepared_gb1_checks(current,waves,directives=directives,options=options,
        search_reader=search_reader,source_reader=source_reader,search_capture_origin=search_capture_origin,
        source_capture_origin=source_capture_origin,_handoff=handoff,search_result=search_result,capture_search_only=capture_search_only)


def _start_prepared_gb1_checks(current,waves,*,directives,options,search_reader,source_reader,
                              search_capture_origin,source_capture_origin,_handoff=None,search_result=None,capture_search_only=False):
    """Internal transport path using freshly prepared exact check associations."""
    from execution_workbench_archive import normalize
    from execution_workbench_round import start,_start,_start_with_projection
    if search_result is not None and search_reader is not None:
        raise ValueError("choose exact captured search receipt or search reader, not both")
    _fields(options,("max_queries","max_urls_per_association","max_unique_urls","anchors")+
            tuple(k for k in ("query_policy","lead_policy","max_fresh_reads","association_key") if k in options))
    options=dict(options)
    association_key=options.pop("association_key","WORKBENCH_TASK_ID")
    if association_key not in ("WORKBENCH_TASK_ID","GB1_CHECK_ID"):
        raise ValueError("explicit supported GB1 association key required")
    pending={t["task_id"] for t in current["workbench"]["next_tasks"]}
    allowed={(c["task_id"],None):cid for cid,c in current["checks"].items()
             if c["route"] in ("RETRIEVE_EXACT_PUBLIC_CONTEXT","UNRESOLVED_CONTEXT_REVIEW_OR_RETRIEVAL")
             and c["task_id"] in pending}
    if (not isinstance(directives,list) or len(directives)>36 or
            not isinstance(options["anchors"],list) or len(options["anchors"])>512):
        raise ValueError("bounded explicit GB1 public leads and anchors required")
    if association_key=="GB1_CHECK_ID":
        by_check={cid:tid for (tid,alternative),cid in allowed.items()}
        def translate(rows,fields):
            result=[]
            for row in rows:
                _fields(row,("check_id",)+fields)
                cid=_ids([row["check_id"]])[0]
                if cid not in by_check:
                    raise ValueError("exact pending selected public GB1 check ID required")
                normalized=dict(task_id=by_check[cid],alternative=None,**{k:row[k] for k in fields})
                if "scope_anchor" in fields:normalized["alternative_anchor"]=None
                result.append(normalized)
            return result
        directives=translate(directives,("urls",))
        options["anchors"]=translate(options["anchors"],("scope_anchor","intent"))
    supplied=set()
    for rows,fields in ((options["anchors"],("task_id","alternative","scope_anchor","alternative_anchor","intent")),
                        (directives,("task_id","alternative","urls"))):
        seen=set()
        for row in rows:
            _fields(row,fields)
            key=(row["task_id"],row["alternative"])
            if key not in allowed or key in seen:
                raise ValueError("unique lead or anchor must belong to an exact pending selected public GB1 check")
            if "urls" in row and (not isinstance(row["urls"],list) or not row["urls"]):
                raise ValueError("nonempty explicit public lead list required")
            seen.add(key);supplied.add(key)
    deferred=[dict(task_id=t["task_id"],alternative=a)
              for t in current["workbench"]["next_tasks"] for a in t["alternatives"] or [None]
              if (t["task_id"],a) not in supplied]
    dispatch_options=dict(options,defer_associations=deferred,search_reader=search_reader,source_reader=source_reader,
              search_capture_origin=search_capture_origin,source_capture_origin=source_capture_origin,
              search_result=search_result,capture_search_only=capture_search_only)
    if _handoff is None:
        rnd=start(current["request"],normalize(waves),directives,**dispatch_options)
    else:
        validated,exact=_handoff
        if exact is None:rnd=_start(current["request"],validated,directives,**dispatch_options)
        else:rnd=_start_with_projection(exact,current["request"],validated,directives,**dispatch_options)
    if capture_search_only:return rnd
    return {**current,"protocol":"goal5_scoped_gb1_check_round_v1","round":rnd,
            "unanchored_public_checks":[cid for key,cid in allowed.items() if key not in supplied],
            "execution_authorized":False,"authority":NOT_AUTHORIZED}
