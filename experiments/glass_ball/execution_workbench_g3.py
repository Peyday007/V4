"""Read-only evidence routing to inspected G3 owners, not a new authority.

Requests describe exact existing repository readers, but do not call them.
Bindings, references and any future imported projections are unverified.
G3/V5 currently has no independently authenticated matched-unit export.
"""
from collections import defaultdict
from datetime import datetime, timezone
from hashlib import sha256
import re
from execution_intelligence import NOT_AUTHORIZED,_fingerprint,_ids
from execution_workbench import _fields
from execution_workbench_cohort import validate_design

# Keep exact legacy request IDs replayable; callers explicitly select a newer
# inspected owner revision. Never silently relabel an old export.
G3_REVISION="a004158d7d89fe751d052f36431b9e87d49eb1b7"
G3_CURRENT_REVISION="ffc8ded8945512af6bf9a142a9d4a3363d160edf"
G3_CURRENT_LEDGER_BLOB="5f1af0fef7ab3faed80de97c0dd622ecf37e1fbf"
# Exact source pins of the witnessed hosted release and inspected production
# successors. The latest production revision is inspected source only; this
# does not establish serving/deployment or owner authorization. All share the
# same reader blobs and lack the proposal's asOf aggregate. Keep identities separate.
G3_HOSTED_REVISION="166055c10a7cc00b0dd85d27bd006e26f7eb5d4a"
G3_CANONICAL_REVISION="01d67c1a466e4ee8a27a843ecaaf4c71e3d3f08c"
G3_PRODUCTION_2075_REVISION="0c902a05d1070aa0a0303f077faac36d2cbff28d"
G3_DEPLOYED_CONTRACT_REVISIONS=(G3_HOSTED_REVISION,G3_CANONICAL_REVISION,G3_PRODUCTION_2075_REVISION)
# Individually inspected isolated G3 owner revision; source only, not a
# deployed or authenticated reader. Existing request identities remain intact.
G3_ISOLATED_03AF_REVISION="7a00ef0589cb271ce1a5e78d0ad851514b5a616c"
G3_ISOLATED_03AF_BLOB_OVERRIDES={
    "entriesOfKinds":"4e49eef13f0ad2b85ed9a2dc245b6696eb4e3cdd",
    "listInvoices":"303552cf7063d678915bfdebf118dadff5b31b8c",
    "listCommitments":"738b89983666beace6fa31ac85ac0c96bc312967",
}
G3_ASOF_CONTRACT_REVISIONS=(G3_CURRENT_REVISION,G3_ISOLATED_03AF_REVISION)
G3_REVISIONS=(G3_REVISION,G3_CURRENT_REVISION,*G3_DEPLOYED_CONTRACT_REVISIONS,G3_ISOLATED_03AF_REVISION)
G3_DEPLOYED_BLOB_OVERRIDES={
    "entriesOfKinds":"36aa17ed9f29e4427236f8ac9e4a37a94a5d5f58",
    "actionsFor":"f0fea21b9991bf72aff188afb40c9c326f581b49",
    "listCommitments":"14a44bc5ab4503177776a1df87d7b2c0757458e3",
}
SOURCES={
    "entriesOfKinds":("server/repos/cashLedger.ts","d3ff178080c5853150d7c2f731a017070cd89966",
        "id projectId opportunityId commitmentId idempotencyKey payloadFingerprint kind amountCents currency verifiedReference fundsAvailableAt occurredAt createdAt recordedBy"),
    "actionsFor":("server/repos/cashActions.ts","1f29b76ec63ee8e193de04a2361e778e08a8047c",
        "id projectId opportunityId authorityId action performedBy requestKey createdAt"),
    "observationsFor":("server/repos/cashJourney.ts","da25caf3c28411138619257bfedc644d1203893e",
        "id projectId opportunityId kind source amountCents currency observedAt requestKey createdAt"),
    "agreementsFor":("server/repos/cashJourney.ts","da25caf3c28411138619257bfedc644d1203893e",
        "id projectId opportunityId amountCents currency evidenceKind observationId state createdAt updatedAt releasedAt"),
    "listInvoices":("server/repos/cashInvoices.ts","81d8e68ba4ff2a2f7c80f50cc55ee0708673b783",
        "id projectId opportunityId pipelineEntryId amountCents currency state paymentEntryId settlementEntryId issuedAt paidAt settledAt createdAt updatedAt"),
    "fulfillmentsForOpportunity":("server/repos/cashFulfillment.ts","9dedd549230443e894baa569b801f89ada33d438",
        "id projectId opportunityId agreementId kind createdAt updatedAt"),
    "fulfillmentEvents":("server/repos/cashFulfillment.ts","9dedd549230443e894baa569b801f89ada33d438",
        "id projectId opportunityId fulfillmentId kind amountCents refundKey recordedBy requestKey createdAt"),
    "listCommitments":("server/repos/cashAuthority.ts","434a822428d28ac58b268381331508ebc672f309",
        "id projectId opportunityId amountCents currency state spentCents settledAt releasedAt createdAt updatedAt idempotencyKey"),
}
KINDS=("CUSTOMER_PAYMENT","SETTLEMENT","REFUND","COST","UNPAID_COMMITMENT","COMMITMENT_PAID",
       "COMMITMENT_RELEASED","RESERVE","RESERVE_RELEASE")
# Positive receipts, unlike costs/refunds/commitments, require exact
# experiment-period attribution. A historical receipt may be relevant, but
# cannot silently substantiate the declared gross or cleared cohort receipt.
_RECEIPT_KINDS={"CUSTOMER_PAYMENT","SETTLEMENT"}
_RECEIPT_WINDOW_FLAGS={"RECEIPT_EVENT_BEFORE_EXPERIMENT_START","CLEARANCE_BEFORE_EXPERIMENT_START",
    "CLEARANCE_TIME_MISSING","CLEARANCE_TIME_INVALID","EVENT_AFTER_CUTOFF","EVENT_AFTER_CAPTURE",
    "LATE_RECORDED_CORRECTION_REVIEW","CLEARANCE_AFTER_CUTOFF","CLEARANCE_AFTER_CAPTURE"}
# Exact native identity collisions are not proof of duplicates or split receipts.
_RECEIPT_IDENTITY_FLAGS={"DUPLICATE_IDEMPOTENCY_KEY","DUPLICATE_CUSTOMER_PAYMENT_REFERENCE",
    "SHARED_SETTLEMENT_REFERENCE_RECONCILIATION_REQUIRED"}
# The raw owner digest of an empty string is known exactly. Other opaque
# digests cannot reveal whitespace or provider-specific normalization.
_EMPTY_NATIVE_REFERENCE_SHA256=sha256(b"").hexdigest()
_MISSING_NATIVE_REFERENCE_FLAGS={"VERIFIED_REFERENCE_MISSING","VERIFIED_REFERENCE_EMPTY","VERIFIED_REFERENCE_NORMALIZED_EMPTY"}
REFERENCE_IDENTITY_PROJECTION="ECMASCRIPT_TRIM_SHA256_NULL_IF_EMPTY_V1"
_REFERENCE_IDENTITY_FIELD="verifiedReferenceIdentitySha256"
# ECMAScript WhiteSpace + LineTerminator, deliberately not Python str.strip's
# larger set (for example U+0085 is not trimmed by native String.trim()).
_ECMASCRIPT_TRIM="\u0009\u000a\u000b\u000c\u000d\u0020\u00a0\u1680"+''.join(chr(i) for i in range(0x2000,0x200b))+"\u2028\u2029\u202f\u205f\u3000\ufeff"


def _receipt_reference_identity(value,revision):
    return None if revision in G3_ASOF_CONTRACT_REVISIONS and value==_EMPTY_NATIVE_REFERENCE_SHA256 else value


def _projected_reference_identity(row,revision):
    raw=row["verifiedReferenceSha256"]
    if _REFERENCE_IDENTITY_FIELD not in row:return _receipt_reference_identity(raw,revision)
    identity=row[_REFERENCE_IDENTITY_FIELD]
    _sha256(identity,nullable=True)
    if (revision not in G3_ASOF_CONTRACT_REVISIONS or identity==_EMPTY_NATIVE_REFERENCE_SHA256
        or (raw is None or raw==_EMPTY_NATIVE_REFERENCE_SHA256) and identity is not None):
        raise ValueError("inconsistent owner reference identity projection")
    # Exact original raw digest stays in the source row. A supplied normalized
    # digest is an owner assertion, never authentication of original receipts.
    return identity


def _identity_projection_context(row):
    if _REFERENCE_IDENTITY_FIELD not in row:return {}
    return dict(raw_reference_sha256=row["verifiedReferenceSha256"],reference_identity_sha256=row[_REFERENCE_IDENTITY_FIELD])


def _validate_reference_identity_consistency(rows):
    # A deterministic trim cannot map the same exact raw hash to two
    # identities, or map its already-trimmed output to a different value.
    # Reject inconsistent owner projection before arithmetic; don't silently
    # erase a known raw collision. Original raw-only scope remains replayable.
    mapping={}
    for row in rows:
        if "raw_reference_sha256" not in row:continue
        raw=row["raw_reference_sha256"];identity=row["reference_identity_sha256"]
        if raw in mapping and mapping[raw]!=identity:
            raise ValueError("conflicting owner reference identity for exact raw digest")
        mapping[raw]=identity
    for identity in mapping.values():
        if identity is not None and identity in mapping and mapping[identity]!=identity:
            raise ValueError("conflicting owner reference identity for already-normalized digest")


def project_g3_owner_money_row(request,native_row):
    """Owner-local minimal projection of a supplied exact native money row.

    No reading, sending, access, or verification of a real receipt occurs.
    Retain raw hash and compute a separate trimmed identity hash, null if
    empty. The caller keeps all original private values with the owner.
    """
    revision=request.get("revision")
    if (revision not in G3_ASOF_CONTRACT_REVISIONS or request.get("function") not in ("entriesOfKinds","listMoneyEntries")
        or request.get("owner_side_reference_identity_projection")!=REFERENCE_IDENTITY_PROJECTION):
        raise ValueError("exact inspected opt-in owner money projection required")
    expected=_source_spec("entriesOfKinds",[],request.get("project_id"),request.get("currency"),
        request.get("cutoff"),None,None,revision=revision)
    fields=expected["minimum_projection_fields"]+[_REFERENCE_IDENTITY_FIELD]
    if (request.get("repository")!=expected["repository"] or request.get("path")!=expected["path"]
        or request.get("blob")!=expected["blob"] or request.get("minimum_projection_fields")!=fields
        or request.get("owner_side_sha256_fields")!=expected["owner_side_sha256_fields"]):
        raise ValueError("exact owner money source contract required")
    function=request["function"]
    args=request.get("args")
    if not isinstance(args,list) or len(args)!=1 or not isinstance(args[0],dict):
        raise ValueError("exact owner money reader arguments required")
    args=args[0]
    keys=("projectId","currency","opportunityId","kinds") if function=="entriesOfKinds" else ("projectId","currency","limit")
    _fields(args,keys)
    if (args["projectId"]!=request.get("project_id") or args["currency"]!=request.get("currency")
        or function=="entriesOfKinds" and args["kinds"]!=list(KINDS)
        or function=="listMoneyEntries" and (type(args["limit"]) is not int or args["limit"]!=2000)):
        raise ValueError("exact owner money reader scope required")
    if function=="entriesOfKinds":_ids([args["opportunityId"]])
    if (not isinstance(native_row,dict) or native_row.get("projectId")!=args["projectId"]
        or native_row.get("currency")!=args["currency"]
        or function=="entriesOfKinds" and
            (native_row.get("opportunityId")!=args["opportunityId"] or native_row.get("kind") not in args["kinds"])
        or function=="listMoneyEntries" and native_row.get("kind") not in _PROJECT_COST_KINDS):
        raise ValueError("owner money projection outside exact requested scope")
    hashed=expected["owner_side_sha256_fields"]
    try:
        result={field:native_row[field] for field in fields if field not in hashed.values() and field!=_REFERENCE_IDENTITY_FIELD}
        for raw,digest in hashed.items():
            value=native_row[raw]
            if value is not None and not isinstance(value,str):raise ValueError("native private reference must be text or null")
            result[digest]=None if value is None else sha256(value.encode("utf-8")).hexdigest()
        reference=native_row["verifiedReference"]
        trimmed=None if reference is None else reference.strip(_ECMASCRIPT_TRIM)
        result[_REFERENCE_IDENTITY_FIELD]=None if not trimmed else sha256(trimmed.encode("utf-8")).hexdigest()
    except (KeyError,TypeError):raise ValueError("exact native money projection fields required") from None
    return result

# Each requirement has actual source readers where available, plus the
# necessary evidence that those readers alone cannot establish.
REQUIREMENTS={
    "PREASSIGNMENT_ELIGIBILITY":((),"Exact pre-outcome eligibility, assignment, match and scope receipt; independent completeness."),
    "UNIT_TO_SOURCE_BINDING":(("actionsFor","observationsFor","agreementsFor","listInvoices"),
        "Exact unit/contact/offer/transaction binding, not opportunity identity alone; reconcile duplicates and contradictory events with G3."),
    "OBSERVATION_COMPLETENESS":(("actionsFor","observationsFor"),
        "Every preassigned eligible unit, including unsent, non-sales and failures, observed at common cutoff. Silence, missing rows and aggregate sends are not complete observations."),
    "GROSS_CUSTOMER_PAYMENT":(("entriesOfKinds","listInvoices"),
        "Payment ledger CUSTOMER_PAYMENT with independently verified provider/reference and exact unit allocation. Not agreement, reply or settlement."),
    "CLEARED_SETTLEMENT":(("entriesOfKinds","listInvoices"),
        "SETTLEMENT with verified bank/provider reference and funds available by cutoff; disjoint link to actual payment. No double count of payments."),
    "PAID_REFUNDS":(("entriesOfKinds","fulfillmentsForOpportunity"),
        "REFUND rows confirmed, allocated to exact eligible unit; distinguish pending, failed and confirmed refund."),
    "ALL_INCURRED_COSTS":(("entriesOfKinds","listCommitments"),
        "COST entries plus exact shared-cost allocation (including failed and no-sale units); project-wide/unattributed expenses separately reconciled."),
    "UNPAID_COMMITMENTS":(("entriesOfKinds","listCommitments"),
        "Actual outstanding UNPAID_COMMITMENT net matched closure/release and separately reconciled held obligations; do not double count paid COST or promote an authorization to incurred cash."),
    "OUTSTANDING_REFUND_OBLIGATIONS":(("fulfillmentsForOpportunity","listInvoices","entriesOfKinds"),
        "Existing journey/fulfillment.ts readObligation and position.ts owedBackReading with exact fulfillmentEvents, paid/refund links and historical cutoff. No invented refund reserve."),
    "SALE_AND_DELIVERY":(("agreementsFor","listInvoices","fulfillmentsForOpportunity","entriesOfKinds"),
        "Actual sale/no-sale/unpaid and delivery/acceptance/nondelivery event receipts through cutoff, no agreement or payment treated as delivery."),
    "CUSTOMER_OUTCOME":(("fulfillmentsForOpportunity",),
        "Independent promised outcome/acceptance and customer outcome receipt; fulfillment alone does not prove outcome."),
    "RELIABILITY":(("actionsFor","fulfillmentsForOpportunity"),
        "All attempted and failed effects, retries, timeouts, handoffs and recovery outcomes; actual reliable performance not inferred from success rows."),
    "COMPLIANCE":(("actionsFor",),
        "Actual lawful, permitted, compliant execution and opt-out/exception receipts for all assigned units, not just authorization or absence of recorded breach."),
    "COMPLAINTS":(("observationsFor",),
        "Measured complaints and observation completeness per unit; unknown is not zero, aggregate experiment complaints are not unit evidence."),
    "HUMAN_MINUTES":((),"Actual time log for all assigned units, including no-sales, failures and exceptions; fulfillment duration is not human minutes."),
}


def _source_spec(function,args,project,currency,cutoff,owner_filter,temporal,*,revision=G3_REVISION):
    if revision not in G3_REVISIONS:raise ValueError("inspected G3 source revision required")
    file,blob,fields=SOURCES[function]
    if revision==G3_CURRENT_REVISION and function=="entriesOfKinds":
        blob=G3_CURRENT_LEDGER_BLOB
    elif revision in G3_DEPLOYED_CONTRACT_REVISIONS:
        blob=G3_DEPLOYED_BLOB_OVERRIDES.get(function,blob)
    elif revision==G3_ISOLATED_03AF_REVISION:
        blob=G3_ISOLATED_03AF_BLOB_OVERRIDES.get(function,blob)
    fields=fields.split()
    sensitive={f:f+"Sha256" for f in fields if f in ("verifiedReference","idempotencyKey","requestKey","recordedBy","refundKey")}
    return dict(repository="Peyday007/V5",revision=revision,path=file,blob=blob,function=function,args=args,
        cutoff=cutoff,project_id=project,currency=currency,minimum_projection_fields=[sensitive.get(f,f) for f in fields],
        owner_side_sha256_fields=sensitive,owner_side_filter=owner_filter,temporal_requirement=temporal)


def prepare_g3_cohort_review(packet,experiment,cohort,g3_scope):
    validate_design(packet,experiment,cohort)
    if cohort.get("conversion_basis")!="GROSS_CUSTOMER_PAYMENT":
        raise ValueError("actual review requires predeclared gross-paid conversion; legacy proxy is diagnostic only")
    optional=tuple(k for k in ("source_revision","reference_identity_projection") if isinstance(g3_scope,dict) and k in g3_scope)
    _fields(g3_scope,("project_id","bindings")+optional)
    revision=g3_scope.get("source_revision",G3_REVISION)
    if revision not in G3_REVISIONS:raise ValueError("inspected G3 source revision required")
    normalized="reference_identity_projection" in g3_scope
    if normalized and (revision not in G3_ASOF_CONTRACT_REVISIONS or
                       g3_scope["reference_identity_projection"]!=REFERENCE_IDENTITY_PROJECTION):
        raise ValueError("exact inspected opt-in owner reference identity projection required")
    project=_ids([g3_scope["project_id"]])[0]
    bindings=g3_scope["bindings"]
    expected={a["unit_id"]:a for a in cohort["assignments"]}
    if not isinstance(bindings,list) or len(bindings)>len(expected):
        raise ValueError("bounded explicit G3 unit bindings required")
    seen={}; contacts=set(); refs={cohort["assignment_receipt_id"],*(i for a in cohort["assignments"] for i in a["eligibility_receipt_ids"])}
    by_opp=defaultdict(list)
    for b in bindings:
        _fields(b,("unit_id","opportunity_id","binding_receipt_id","contact_action_ids"))
        uid=_ids([b["unit_id"]])[0]
        if uid not in expected or uid in seen:raise ValueError("unique assigned-unit binding required")
        opp=b["opportunity_id"];receipt=b["binding_receipt_id"]
        aids=_ids(b["contact_action_ids"])
        if len(aids)>100 or len(set(aids))!=len(aids) or contacts.intersection(aids):
            raise ValueError("unique scoped contact action IDs required")
        if opp is None and (aids or receipt is not None):raise ValueError("source identity needed for G3 binding")
        if opp is not None:
            _ids([opp]);by_opp[opp].append(uid)
        if receipt is not None:
            _ids([receipt])
            if receipt in refs:raise ValueError("distinct source binding receipt required")
            refs.add(receipt)
        contacts.update(aids);seen[uid]=b
    requests=[];links=defaultdict(dict)
    cutoff=experiment["closes_at"]
    def request(function,args,units,*,owner_filter=None,temporal="APPEND_HISTORY_AND_CUTOFF_REVIEW"):
        spec=_source_spec(function,args,project,cohort["currency"],cutoff,owner_filter,temporal,revision=revision)
        if normalized and function=="entriesOfKinds":
            spec["minimum_projection_fields"].append(_REFERENCE_IDENTITY_FIELD)
            spec["owner_side_reference_identity_projection"]=REFERENCE_IDENTITY_PROJECTION
        q=dict(spec,request_id=_fingerprint({"design":cohort["design_fingerprint"],"source_request":spec}),
               consumer_unit_ids=units,execution="READ_ONLY_EXPORT_REQUEST_NOT_EXECUTED")
        requests.append(q)
        for u in units:links[u][function]=q["request_id"]
    for opp,units in by_opp.items():
        args=dict(projectId=project,opportunityId=opp,currency=cohort["currency"],kinds=list(KINDS))
        request("entriesOfKinds",[args],units)
        request("actionsFor",[opp],units)
        request("observationsFor",[opp],units)
        request("agreementsFor",[opp,project],units,temporal="EXACT_AS_OF_ARCHIVE_OR_HISTORY_RECONSTRUCTION_REQUIRED")
        request("listInvoices",[dict(projectId=project,opportunityId=opp)],units,temporal="EXACT_AS_OF_ARCHIVE_OR_HISTORY_RECONSTRUCTION_REQUIRED")
        request("fulfillmentsForOpportunity",[project,opp],units,temporal="FOLLOW_EXACT_FULFILLMENT_IDS_TO_OWNED_EVENTS_AND_CUTOFF")
    if by_opp:
        request("listCommitments",[project],[u for units in by_opp.values() for u in units],
            owner_filter=dict(opportunityIds=list(by_opp),currency=cohort["currency"]),
            temporal="EXACT_AS_OF_ARCHIVE_OR_HISTORY_RECONSTRUCTION_REQUIRED")
    units=[]
    for uid,a in expected.items():
        b=seen.get(uid);opp=b["opportunity_id"] if b else None
        status=("G3_IDENTITY_MISSING" if opp is None else
                "SHARED_OPPORTUNITY_ALLOCATION_REQUIRED" if len(by_opp[opp])>1 else
                "UNVERIFIED_BINDING_RECEIPT_MISSING" if b["binding_receipt_id"] is None else
                "EXACT_BINDING_ASSERTED_NOT_AUTHENTICATED")
        checks=[dict(requirement=key,status="REQUIRED_UNVERIFIED",required_evidence=reason,
                     source_request_ids=[links[uid][f] for f in readers if f in links[uid]])
                for key,(readers,reason) in REQUIREMENTS.items()]
        units.append(dict(unit_id=uid,arm=a["arm"],match_id=a["match_id"],binding=b,binding_status=status,
                          binding_receipt_missing=b is None or b["binding_receipt_id"] is None,requirements=checks))
    out=dict(protocol="goal5_g3_cohort_review_request_v1",design_fingerprint=cohort["design_fingerprint"],
        experiment_fingerprint=experiment["experiment_fingerprint"],g3_revision=revision,project_id=project,
        currency=cohort["currency"],cutoff=cutoff,units=units,source_requests=requests,
        source_request_links=sum(len(q["consumer_unit_ids"]) for q in requests),unique_source_requests=len(requests),
        shared_project_cost_allocation_required=True,context_only_existing_sources=[
            "offerExperiment.ts observeExperiment: aggregate sends/paid/complaints/accepted/commitment counts",
            "cash/journey/learning.ts recordOutcomes: versioned contact signal, agreement and opportunity-level learned amounts"],
        privacy="Owner-side minimum projection only; no messages, notes, customer names, addresses or credentials. Sensitive references remain with source owner; no reader called.",
        actual_receipts_authenticated=False,assignment_authenticated=False,best_proven=False,
        commercial_failure_attributed=False,execution_authorized=False,authority=NOT_AUTHORIZED)
    if normalized:out["reference_identity_projection"]=REFERENCE_IDENTITY_PROJECTION
    return dict(out,review_request_fingerprint=_fingerprint(out))


def _sha256(value,*,nullable=False):
    if value is None and nullable:return
    if not isinstance(value,str) or len(value)!=64 or any(c not in "0123456789abcdef" for c in value):
        raise ValueError("expected exact lowercase SHA256 reference or declared null")


def _native_ledger_time(value,revision):
    """Exact legacy raw instants under the inspected newer G3 owner contract.

    Compare UTC instants but retain original row bytes for provenance. Unknown,
    impossible or excess-precision dates fail closed; no invented dates or
    dropped liable rows. Legacy request replay keeps its original parser.
    """
    from execution_intelligence import _time
    if revision==G3_REVISION:return _time(value)
    if revision not in G3_REVISIONS:raise ValueError("inspected G3 source revision required")
    if not isinstance(value,str) or not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,3})?(?:Z|[+-][0-9]{2}:[0-9]{2})",value):
        raise ValueError("unambiguous native money instant required")
    if not value.endswith("Z") and (int(value[-5:-3])>23 or int(value[-2:])>59):
        raise ValueError("invalid native money offset")
    try:return datetime.fromisoformat(value.replace("Z","+00:00")).astimezone(timezone.utc)
    except (ValueError,OverflowError):raise ValueError("invalid native money instant") from None


def _native_clearance_time(value,revision,kind):
    """Return a parsed instant or exact bounded unusable native clearance.

    The two inspected as-of writers persist the optional settlement clearance
    string without canonicalizing it. Retain a timestamp-shaped malformed
    string only for those exact native settlement rows, never as an instant.
    All other types, clocks, kinds and historical contracts remain strict.
    """
    if value is None:return None,False
    try:return _native_ledger_time(value,revision),False
    except ValueError:
        if (revision in G3_ASOF_CONTRACT_REVISIONS and kind=="SETTLEMENT" and isinstance(value,str)
            and len(value)<=64 and (value=="" or re.fullmatch(
                r"[0-9]{4}-[0-9]{2}-[0-9]{2}[Tt ][0-9]{2}:[0-9]{2}(?::[0-9]{2})?(?:\.[0-9]{1,20})?(?:[Zz]|[+-][0-9]{2}:[0-9]{2})?",value))):
            return None,True
        raise


def _native_journey_time(value,revision):
    """Preserve exact native projection strings; compare inspected UTC instants.

    Older replay contracts keep their previous strict journey parser. Only
    the explicitly inspected compatible owner revisions admit native offset instants.
    Experiment and capture metadata never use this parser.
    """
    from execution_intelligence import _time
    if revision in (*G3_DEPLOYED_CONTRACT_REVISIONS,G3_ISOLATED_03AF_REVISION):return _native_ledger_time(value,revision)
    return _time(value)


def _cents(value):
    if type(value) is not int or not 0<value<=2**53-1:
        raise ValueError("positive exact safe integer G3 cents required")
    return value


def _native_row_cents(value,revision):
    # Both inspected as-of native writers clamp their append amount to a
    # nonnegative integer, and their raw readers preserve a zero row. Accept
    # the exact zero observation only for those contracts; allocations and
    # all other positive-amount validations still use _cents.
    if revision in G3_ASOF_CONTRACT_REVISIONS and type(value) is int and value==0:return 0
    return _cents(value)


_ZERO_NATIVE_AMOUNT_FLAG="ZERO_NATIVE_AMOUNT_REVIEW_REQUIRED"


def _exact_amount_cents(value):
    """No Decimal-context rounding of an amount to a native cent value."""
    from execution_intelligence import _amount
    numerator,denominator=_amount(value).as_integer_ratio()
    amount,remainder=divmod(numerator*100,denominator)
    return None if remainder else amount


def _export_summary(ex,requests,seen,row_count,cutoff):
    from execution_intelligence import _time
    _fields(ex,("request_id","source_revision","source_blob","captured_at","cutoff","claimed_complete_history","rows","export_fingerprint"))
    q=requests.get(ex["request_id"])
    if (q is None or q["request_id"] in seen or ex["source_revision"]!=q["revision"] or ex["source_blob"]!=q["blob"]
        or ex["cutoff"]!=q["cutoff"] or ex["export_fingerprint"]!=_fingerprint({k:v for k,v in ex.items() if k!="export_fingerprint"})
        or type(ex["claimed_complete_history"]) is not bool or not isinstance(ex["rows"],list)
        or len(ex["rows"])+row_count>20000):
        raise ValueError("exact bounded source request and export fingerprint required")
    captured=_time(ex["captured_at"])
    status=("CAPTURE_BEFORE_CUTOFF" if captured<cutoff else "PARTIAL_HISTORY_DECLARED" if not ex["claimed_complete_history"]
            else "COMPLETE_HISTORY_ASSERTED_UNAUTHENTICATED")
    summary=dict(request_id=q["request_id"],export_fingerprint=ex["export_fingerprint"],source_status=status,
                 captured_at=ex["captured_at"],row_count=len(ex["rows"]),consumer_unit_ids=q["consumer_unit_ids"])
    # An early capture and a declared partial history are independent
    # prerequisites. Keep the primary status for existing admission logic,
    # but don't lose the partial-history assertion behind the timing hold.
    if status!="COMPLETE_HISTORY_ASSERTED_UNAUTHENTICATED":
        summary.update(claimed_complete_history=ex["claimed_complete_history"],
            history_review_reasons=(["CAPTURE_BEFORE_CUTOFF"] if captured<cutoff else [])
                +([] if ex["claimed_complete_history"] else ["PARTIAL_HISTORY_DECLARED"]))
    return q,captured,summary


def review_g3_money_exports(packet,experiment,cohort,g3_scope,exports,allocations):
    """Index exact supplied ledger projections and attributed portions only.

    Never synthesize missing amounts, cost closure, full refunds or actual
    results. All values are untrusted export context. The existing G3 owner
    must independently verify full histories, references, allocation and time.
    """
    plan=prepare_g3_cohort_review(packet,experiment,cohort,g3_scope)
    return _review_money_exports(plan,cohort,g3_scope,exports,allocations,experiment)


def _review_money_exports(plan,cohort,g3_scope,exports,allocations,experiment):
    from execution_intelligence import _time
    requests={q["request_id"]:q for q in plan["source_requests"] if q["function"]=="entriesOfKinds"}
    cutoff=_time(plan["cutoff"]);start=_time(experiment["starts_at"])
    if not isinstance(exports,list) or len(exports)>len(requests):
        raise ValueError("bounded exact G3 money exports required")
    seen={};rows={};by_key=defaultdict(list);by_payment=defaultdict(list);by_settlement=defaultdict(list)
    source_reviews=[];identity_groups=[]
    for ex in exports:
        q,captured,summary=_export_summary(ex,requests,seen,len(rows),cutoff)
        source_reviews.append(summary);seen[q["request_id"]]=summary
        for row in ex["rows"]:
            _fields(row,q["minimum_projection_fields"])
            rid=_ids([row["id"]])[0]
            if (rid in rows or row["projectId"]!=plan["project_id"] or row["opportunityId"]!=q["args"][0]["opportunityId"]
                or row["currency"]!=plan["currency"] or row["kind"] not in KINDS):
                raise ValueError("unique exact project/opportunity/currency/kind ledger row required")
            if row["commitmentId"] is not None:_ids([row["commitmentId"]])
            for field in ("idempotencyKeySha256","payloadFingerprint","verifiedReferenceSha256"):
                _sha256(row[field],nullable=True)
            _sha256(row["recordedBySha256"])
            amount=_native_row_cents(row["amountCents"],q["revision"])
            occurred=_native_ledger_time(row["occurredAt"],q["revision"]);created=_native_ledger_time(row["createdAt"],q["revision"])
            if created>captured:raise ValueError("row could not have been present at supplied capture time")
            available,invalid_clearance=_native_clearance_time(row["fundsAvailableAt"],q["revision"],row["kind"])
            flags=[_ZERO_NATIVE_AMOUNT_FLAG] if amount==0 else []
            if occurred>cutoff:flags.append("EVENT_AFTER_CUTOFF")
            elif created>cutoff:flags.append("LATE_RECORDED_CORRECTION_REVIEW")
            if occurred>captured:flags.append("EVENT_AFTER_CAPTURE")
            if row["kind"] in _RECEIPT_KINDS and occurred<start:
                flags.append("RECEIPT_EVENT_BEFORE_EXPERIMENT_START")
            if row["kind"]=="SETTLEMENT":
                if invalid_clearance:flags.append("CLEARANCE_TIME_INVALID")
                elif available is None:flags.append("CLEARANCE_TIME_MISSING")
                elif available<start:flags.append("CLEARANCE_BEFORE_EXPERIMENT_START")
                elif available>cutoff:flags.append("CLEARANCE_AFTER_CUTOFF")
                if available is not None and available>captured:flags.append("CLEARANCE_AFTER_CAPTURE")
            raw_reference=row["verifiedReferenceSha256"];key=row["idempotencyKeySha256"]
            reference=_projected_reference_identity(row,q["revision"])
            if row["kind"] in _RECEIPT_KINDS and reference is None:
                flag=("VERIFIED_REFERENCE_MISSING" if raw_reference is None else
                      "VERIFIED_REFERENCE_EMPTY" if raw_reference==_EMPTY_NATIVE_REFERENCE_SHA256 else
                      "VERIFIED_REFERENCE_NORMALIZED_EMPTY")
                flags.append(flag)
                # No identity exists to group two such source rows. For the
                # inspected writer, retain one exact owner task per positive
                # row instead of treating a blank digest as a shared receipt.
                if amount>0 and q["revision"] in G3_ASOF_CONTRACT_REVISIONS:
                    identity_groups.append(dict(flag=flag,identity_sha256=raw_reference,row_ids=[rid],
                        consumer_unit_ids=sorted(q["consumer_unit_ids"])))
            if key is None or row["payloadFingerprint"] is None:flags.append("LEGACY_IDEMPOTENCY_REVIEW_REQUIRED")
            if key is not None:by_key[key].append(rid)
            if reference is not None and row["kind"]=="CUSTOMER_PAYMENT":by_payment[reference].append(rid)
            if reference is not None and row["kind"]=="SETTLEMENT":by_settlement[reference].append(rid)
            rows[rid]=dict(row_id=rid,row_fingerprint=_fingerprint(row),request_id=q["request_id"],
                export_fingerprint=ex["export_fingerprint"],opportunity_id=row["opportunityId"],kind=row["kind"],amount_cents=amount,
                occurred_at=row["occurredAt"],created_at=row["createdAt"],funds_available_at=row["fundsAvailableAt"],
                candidate_unit_ids=q["consumer_unit_ids"],flags=flags,allocations=[],allocated_cents=0,unallocated_cents=amount,
                **_identity_projection_context(row))
    if "reference_identity_projection" in plan:_validate_reference_identity_consistency(rows.values())
    for groups,flag in ((by_key,"DUPLICATE_IDEMPOTENCY_KEY"),(by_payment,"DUPLICATE_CUSTOMER_PAYMENT_REFERENCE"),
                        (by_settlement,"SHARED_SETTLEMENT_REFERENCE_RECONCILIATION_REQUIRED")):
        for digest,ids in sorted(groups.items()):
            if len(ids)>1:
                for rid in ids:rows[rid]["flags"].append(flag)
                identity_groups.append(dict(flag=flag,identity_sha256=digest,row_ids=sorted(ids),
                    consumer_unit_ids=sorted({uid for rid in ids for uid in rows[rid]["candidate_unit_ids"]})))
    for q in requests.values():
        if q["request_id"] not in seen:
            summary=dict(request_id=q["request_id"],export_fingerprint=None,source_status="EXPORT_MISSING",
                         captured_at=None,row_count=None,consumer_unit_ids=q["consumer_unit_ids"])
            seen[q["request_id"]]=summary;source_reviews.append(summary)
    units={u["unit_id"]:dict(unit_id=u["unit_id"],arm=u["arm"],binding_status=u["binding_status"],
              source_status="G3_IDENTITY_MISSING",context_allocated_cents={k:None for k in KINDS},
              held_allocated_cents={k:None for k in KINDS},allocated_row_ids=[],unallocated_related_row_ids=[],
              requirements=u["requirements"]) for u in plan["units"]}
    for q in requests.values():
        for uid in q["consumer_unit_ids"]:units[uid]["source_status"]=seen[q["request_id"]]["source_status"]
    if not isinstance(allocations,list) or len(allocations)>50000:
        raise ValueError("bounded explicit disjoint row allocations required")
    used=set();refs={cohort["assignment_receipt_id"],*(i for a in cohort["assignments"] for i in a["eligibility_receipt_ids"])}
    refs.update(b["binding_receipt_id"] for b in g3_scope["bindings"] if b["binding_receipt_id"] is not None)
    for allocation in allocations:
        _fields(allocation,("row_id","unit_id","amount_cents","allocation_receipt_id"))
        rid=_ids([allocation["row_id"]])[0];uid=_ids([allocation["unit_id"]])[0]
        receipt=_ids([allocation["allocation_receipt_id"]])[0];amount=_cents(allocation["amount_cents"])
        r=rows.get(rid)
        if (r is None or uid not in r["candidate_unit_ids"] or (rid,uid) in used or receipt in refs
            or amount>r["unallocated_cents"]):
            raise ValueError("unique exact unit allocation, receipt and remaining row amount required")
        refs.add(receipt);used.add((rid,uid));r["allocations"].append(allocation)
        r["allocated_cents"]+=amount;r["unallocated_cents"]-=amount
        u=units[uid];u["allocated_row_ids"].append(rid)
        target=u["held_allocated_cents"] if r["flags"] else u["context_allocated_cents"]
        kind=r["kind"];target[kind]=(target[kind] or 0)+amount
    for r in rows.values():
        r["allocation_status"]=("ZERO_AMOUNT_SOURCE_CONTEXT_REVIEW" if _ZERO_NATIVE_AMOUNT_FLAG in r["flags"] else
            "UNALLOCATED" if not r["allocated_cents"] else
            "PARTIAL" if r["unallocated_cents"] else "FULL_ROW_AMOUNT_ALLOCATED_ASSERTED")
        if r["unallocated_cents"] or _ZERO_NATIVE_AMOUNT_FLAG in r["flags"]:
            for uid in r["candidate_unit_ids"]:units[uid]["unallocated_related_row_ids"].append(r["row_id"])
    out=dict(protocol="goal5_g3_money_export_review_v1",review_request_fingerprint=plan["review_request_fingerprint"],
        design_fingerprint=cohort["design_fingerprint"],g3_revision=plan["g3_revision"],project_id=plan["project_id"],
        currency=plan["currency"],cutoff=plan["cutoff"],source_reviews=source_reviews,row_reviews=list(rows.values()),
        units=list(units.values()),export_count=len(exports),row_count=len(rows),allocated_portion_count=len(allocations),
        shared_project_cost_allocation_required=True,cohort_records_ready=False,
        actual_receipts_authenticated=False,assignment_authenticated=False,best_proven=False,
        commercial_failure_attributed=False,execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Raw allocated cents by kind are incomplete context, not cost closure, settlement proof, a zero for missing rows, or actual per-unit records. G3 must independently authenticate underlying receipts, cutoff, all costs/refunds, allocation and full observation.")
    if identity_groups:
        if "reference_identity_projection" in plan:
            for group in identity_groups:
                if group["flag"]!="DUPLICATE_IDEMPOTENCY_KEY":
                    group["reference_identity_projection"]=REFERENCE_IDENTITY_PROJECTION
        out["receipt_identity_review_groups"]=identity_groups
    return dict(out,money_review_fingerprint=_fingerprint(out))


def review_g3_cohort_records(packet,experiment,cohort,g3_scope,exports,allocations,records,*,include_paired_diagnostics=False,
                             include_unresolved_outcome_recovery=False):
    """Reconcile proposed unit records against supplied ledger context, never proof."""
    if type(include_paired_diagnostics) is not bool:
        raise ValueError("explicit boolean paired diagnostics option required")
    if type(include_unresolved_outcome_recovery) is not bool:
        raise ValueError("explicit boolean unresolved outcome recovery option required")
    money=review_g3_money_exports(packet,experiment,cohort,g3_scope,exports,allocations)
    return _review_cohort_records(packet,experiment,cohort,money,records,g3_scope,
                                  include_paired_diagnostics=include_paired_diagnostics,
                                  include_unresolved_outcome_recovery=include_unresolved_outcome_recovery)


def _review_cohort_records(packet,experiment,cohort,money,records,g3_scope,*,include_paired_diagnostics=False,
                           include_unresolved_outcome_recovery=False):
    from execution_workbench_cohort import _validate_record,compare,_unresolved_outcome_recovery
    if cohort.get("conversion_basis")!="GROSS_CUSTOMER_PAYMENT":
        raise ValueError("G3 review requires explicit gross-payment v3 design")
    expected={a["unit_id"]:a for a in cohort["assignments"]}
    if not isinstance(records,list) or len(records)>len(expected):
        raise ValueError("bounded proposed eligible-unit records required")
    seen={};initial={cohort["assignment_receipt_id"],*(i for a in cohort["assignments"] for i in a["eligibility_receipt_ids"])}
    used=set(initial)
    fields={"customer_payments":"CUSTOMER_PAYMENT","settled_receipts":"SETTLEMENT","paid_costs":"COST","paid_refunds":"REFUND"}
    def cents(value):
        n=_exact_amount_cents(value)
        if n is None:raise ValueError("G3 context uses exact cents, not rounded amounts")
        return n
    for row in records:
        _,_,ids=_validate_record(row,True,initial)
        uid=_ids([row["unit_id"]])[0]
        if uid not in expected or uid in seen or row["arm"]!=expected[uid]["arm"] or used.intersection(ids):
            raise ValueError("distinct eligible unit, preassigned arm and outcome references required")
        seen[uid]=row;used.update(ids)
        for field in (*fields,"unpaid_cost_commitments","outstanding_refund_obligations"):cents(row[field])
    indexed={r["row_id"]:r for r in money["row_reviews"]}
    # Allocation receipts bind an exact asserted portion to one eligible
    # unit, even if the source opportunity/row is shared or temporally held.
    # A different record's assertion of that unique receipt must be resolved
    # before comparison. Binding receipts can be contextual evidence, so
    # cross-unit binding references receive review without an amount hold.
    allocation_receipt_owner={a["allocation_receipt_id"]:(r,a)
        for r in money["row_reviews"] for a in r["allocations"]}
    binding_receipt_owner={b["binding_receipt_id"]:b for b in g3_scope["bindings"]
        if b["binding_receipt_id"] is not None}
    record_fingerprints={uid:_fingerprint(row) for uid,row in seen.items()}
    receipt_reference_reviews=[];foreign_allocation_hold=False
    source_status={s["request_id"]:s["source_status"] for s in money["source_reviews"]}
    for uid,row in seen.items():
        for receipt in row["receipt_ids"]:
            allocation_context=allocation_receipt_owner.get(receipt)
            binding_context=binding_receipt_owner.get(receipt)
            if allocation_context is not None and allocation_context[1]["unit_id"]!=uid:
                source,allocation=allocation_context
                foreign_allocation_hold=True
                receipt_reference_reviews.append(dict(status="FOREIGN_UNIT_ALLOCATION_RECEIPT_REFERENCE",
                    receipt_id=receipt,record_unit_id=uid,record_fingerprint=record_fingerprints[uid],
                    owner_unit_id=allocation["unit_id"],owner_record_fingerprint=record_fingerprints.get(allocation["unit_id"]),
                    allocation=allocation,row_id=source["row_id"],row_fingerprint=source["row_fingerprint"],
                    request_id=source["request_id"],export_fingerprint=source["export_fingerprint"],
                    source_status=source_status[source["request_id"]],opportunity_id=source["opportunity_id"],
                    kind=source["kind"],flags=source["flags"],receipt_authenticated=False))
            elif binding_context is not None and binding_context["unit_id"]!=uid:
                receipt_reference_reviews.append(dict(status="FOREIGN_UNIT_BINDING_RECEIPT_CONTEXT_REVIEW",
                    receipt_id=receipt,record_unit_id=uid,record_fingerprint=record_fingerprints[uid],
                    owner_unit_id=binding_context["unit_id"],owner_record_fingerprint=record_fingerprints.get(binding_context["unit_id"]),
                    owner_binding=binding_context,receipt_authenticated=False))
    missing=[];reviews=[];mismatch=False;receipt_window_hold=False;receipt_identity_hold=False
    for unit in money["units"]:
        uid=unit["unit_id"];row=seen.get(uid);checks={}
        if row is None:missing.append(uid)
        else:
            for field,kind in fields.items():
                declared=cents(row[field]);context=unit["context_allocated_cents"][kind]
                held=unit["held_allocated_cents"][kind]
                related=[rid for rid in unit["unallocated_related_row_ids"] if indexed[rid]["kind"]==kind]
                refs=[a["allocation_receipt_id"] for rid in unit["allocated_row_ids"] if indexed[rid]["kind"]==kind
                      and not indexed[rid]["flags"] for a in indexed[rid]["allocations"] if a["unit_id"]==uid]
                missing_refs=sorted(set(refs)-set(row["receipt_ids"]))
                timing_ids=[]
                if kind in _RECEIPT_KINDS:
                    timing_ids=[rid for rid in dict.fromkeys(unit["allocated_row_ids"]+related)
                        if indexed[rid]["kind"]==kind and _RECEIPT_WINDOW_FLAGS.intersection(indexed[rid]["flags"])]
                identity_ids=[rid for rid in dict.fromkeys(unit["allocated_row_ids"]+related)
                    if indexed[rid]["kind"]==kind and (_RECEIPT_IDENTITY_FLAGS.intersection(indexed[rid]["flags"])
                        or (money["g3_revision"] in G3_ASOF_CONTRACT_REVISIONS and indexed[rid]["amount_cents"]>0
                            and _MISSING_NATIVE_REFERENCE_FLAGS.intersection(indexed[rid]["flags"])))]
                if context is not None and context>declared:
                    status="CONTEXT_EXCEEDS_DECLARATION";mismatch=True
                elif timing_ids and declared>(context or 0):
                    # A positive uncovered declaration with known exact
                    # temporally held receipt context must be reconciled,
                    # not treated as in-window cash or conversion.
                    status="RECEIPT_WINDOW_ATTRIBUTION_REVIEW_REQUIRED";receipt_window_hold=True
                elif identity_ids and declared>(context or 0):
                    # An exact held idempotency/reference collision is not
                    # evidence that every asserted amount belongs to this unit.
                    status="MONEY_RECEIPT_IDENTITY_REVIEW_REQUIRED";receipt_identity_hold=True
                elif held is not None or related:status="HELD_SOURCE_CONTEXT_REVIEW"
                elif missing_refs:status="ALLOCATION_REFERENCE_NOT_IN_RECORD"
                elif context is None and declared==0:status="ZERO_NEEDS_INDEPENDENT_COMPLETENESS"
                elif context is None or context<declared:status="DECLARED_AMOUNT_NOT_COVERED"
                elif unit["source_status"]!="COMPLETE_HISTORY_ASSERTED_UNAUTHENTICATED":status="PARTIAL_MATCH_REVIEW_REQUIRED"
                else:status="MATCHES_ASSERTED_CONTEXT_REVIEW_REQUIRED"
                checks[field]=dict(status=status,declared_cents=declared,context_cents=context,held_cents=held,
                                   unallocated_related_row_ids=related,missing_allocation_receipt_ids=missing_refs)
                if timing_ids:checks[field]["receipt_window_review_row_ids"]=timing_ids
                if identity_ids:checks[field]["receipt_identity_review_row_ids"]=identity_ids
            for field in ("unpaid_cost_commitments","outstanding_refund_obligations"):
                checks[field]=dict(status="G3_OBLIGATION_REVIEW_REQUIRED",declared_cents=cents(row[field]),context_cents=None)
        reviews.append(dict(unit_id=uid,arm=unit["arm"],record_present=row is not None,
            record_fingerprint=record_fingerprints.get(uid),field_reviews=checks,
            source_status=unit["source_status"],requirements=unit["requirements"]))
    zero_native_hold=any(_ZERO_NATIVE_AMOUNT_FLAG in r["flags"] for r in money["row_reviews"])
    route=("RECONCILE_SOURCE_CONTEXT_MISMATCH" if mismatch else "COMPLETE_ALL_ELIGIBLE_UNIT_RECORDS" if missing
           else "RECONCILE_RECEIPT_WINDOW_ATTRIBUTION" if receipt_window_hold
           else "RECONCILE_MONEY_RECEIPT_IDENTITY" if receipt_identity_hold
           else "RECONCILE_RECORD_ALLOCATION_RECEIPT_SCOPE" if foreign_allocation_hold
           else "RECONCILE_G3_ZERO_AMOUNT_ROW" if zero_native_hold
           else "INDEPENDENT_COMPLETE_OUTCOME_REVIEW_REQUIRED")
    out=dict(protocol="goal5_g3_cohort_record_review_v1",design_fingerprint=cohort["design_fingerprint"],
        money_review_fingerprint=money["money_review_fingerprint"],unit_reviews=reviews,missing_record_unit_ids=missing,
        review_route=route,conditional_comparison=None if mismatch or missing or receipt_window_hold or receipt_identity_hold or foreign_allocation_hold or zero_native_hold else compare(packet,experiment,cohort,records,observed_through=experiment["closes_at"],
            include_paired_diagnostics=include_paired_diagnostics),
        actual_receipts_authenticated=False,assignment_authenticated=False,best_proven=False,commercial_failure_attributed=False,
        execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Matches, amounts and completeness are asserted context only. No actual outcome or obligation closure is inferred from imported rows.")
    if receipt_reference_reviews:out["receipt_reference_reviews"]=receipt_reference_reviews
    if include_unresolved_outcome_recovery:
        # This projection is independent of whether money or record coverage
        # permits comparison. It neither consumes held cash nor turns missing
        # records into observations. Keep the original hold and generic tasks.
        out["unresolved_outcome_recovery"]=_unresolved_outcome_recovery(
            cohort,records,experiment["closes_at"],record_fingerprints=record_fingerprints,
            records_fingerprint=out["conditional_comparison"]["records_fingerprint"]
                if out["conditional_comparison"] is not None else None)
    return dict(out,record_review_fingerprint=_fingerprint(out))


# Closed native vocabularies from the inspected G3 domain types; actions are
# open strings in G3, so only the exact contact action is interpreted here.
_JOURNEY_ENUMS={
    "actionsFor":{"performedBy":("BRAIN","PERSON")},
    "observationsFor":{"kind":("BUYER_REPLIED","BUYER_ACCEPTED","BUYER_COUNTERED","BUYER_DECLINED","BUYER_SILENT","CONTACT_UNDELIVERABLE"),
                       "source":("PROVIDER","PERSON","BRAIN")},
    "agreementsFor":{"state":("AGREED","RELEASED"),"evidenceKind":("SIGNED_AGREEMENT","WRITTEN_ACCEPTANCE","PURCHASE_ORDER","PROVIDER_RECORD")},
    "listInvoices":{"state":("DRAFTED","ISSUED","UNCERTAIN","FAILED","PAID","SETTLED","VOID")},
    "fulfillmentsForOpportunity":{"kind":("SOFTWARE","RESEARCH","PERSON","SUPPLIER")},
    "listCommitments":{"state":("HELD","SETTLED","RELEASED")},
    "fulfillmentEvents":{"kind":("WORK_COMPLETE","DELIVERED","PARTIALLY_DELIVERED","ACCEPTED","REJECTED","FAILED","SUPPLIER_FAILED","ABANDONED",
                                "REFUND_AUTHORIZED","REFUND_CONFIRMED","REFUND_UNKNOWN","REFUND_FAILED")},
}


def review_g3_journey_exports(packet,experiment,cohort,g3_scope,exports,event_exports):
    """Replay minimum G3 projections; request exact dependent fulfillment history.

    No G3 observation resolver, mutable obligation calculation, or unit outcome
    classification is duplicated. Exact contact IDs are assertions for review.
    """
    plan=prepare_g3_cohort_review(packet,experiment,cohort,g3_scope)
    return _review_journey_exports(plan,cohort,experiment,exports,event_exports)


def _review_journey_exports(plan,cohort,experiment,exports,event_exports):
    from execution_intelligence import _time
    cutoff=_time(plan["cutoff"]);start=_time(experiment["starts_at"])
    requests={q["request_id"]:q for q in plan["source_requests"] if q["function"] in _JOURNEY_ENUMS}
    unit_by_contact={cid:u["unit_id"] for u in plan["units"] if u["binding"] is not None for cid in u["binding"]["contact_action_ids"]}
    unit_opp={u["unit_id"]:u["binding"]["opportunity_id"] for u in plan["units"] if u["binding"] is not None}
    seen={};all_rows={};ordered=[];events=[];dependent={}
    rows_by_unit=defaultdict(list);contacts_by_unit=defaultdict(list)
    def ingest(items,expected,target):
        if not isinstance(items,list) or len(items)>len(expected):raise ValueError("bounded exact G3 journey exports required")
        for ex in items:
            q,captured,summary=_export_summary(ex,expected,seen,len(all_rows),cutoff)
            function=q["function"];seen[q["request_id"]]=dict(summary,function=function)
            for row in ex["rows"]:
                _fields(row,q["minimum_projection_fields"])
                rid=_ids([row["id"]])[0];opp=_ids([row["opportunityId"]])[0]
                candidates=[uid for uid in q["consumer_unit_ids"] if unit_opp.get(uid)==opp]
                if row["projectId"]!=plan["project_id"] or not candidates or (function,rid) in all_rows:
                    raise ValueError("unique exact projected project/opportunity row required")
                if function=="fulfillmentEvents" and row["fulfillmentId"]!=q["args"][0]:
                    raise ValueError("exact dependent fulfillment ID required")
                for field,values in _JOURNEY_ENUMS[function].items():
                    if row[field] not in values:raise ValueError("closed G3 source vocabulary required")
                if "currency" in row and row["currency"]!=plan["currency"] and not (function=="observationsFor" and row["currency"] is None and row["amountCents"] is None):
                    raise ValueError("exact scoped currency required")
                for field in ("authorityId","action","observationId","pipelineEntryId","paymentEntryId","settlementEntryId","agreementId","fulfillmentId"):
                    if field in row and row[field] is not None:_ids([row[field]])
                    elif field in ("authorityId","action","pipelineEntryId","agreementId","fulfillmentId") and field in row:
                        raise ValueError("required native source reference missing")
                for field in ("amountCents","spentCents"):
                    if field in row:
                        val=row[field]
                        if val is None and (function in ("observationsFor","fulfillmentEvents") or field=="spentCents"):continue
                        if type(val) is not int or not 0<=val<=2**53-1:raise ValueError("exact native cents required")
                for field in q["owner_side_sha256_fields"].values():_sha256(row[field],nullable=field=="refundKeySha256")
                created=_native_journey_time(row["createdAt"],q["revision"]);flags=[]
                if created>captured:raise ValueError("row not present at supplied capture")
                if created>cutoff:flags.append("EVENT_AFTER_CUTOFF")
                elif created<start:flags.append("ROW_BEFORE_EXPERIMENT_START")
                if "updatedAt" in row:
                    updated=_native_journey_time(row["updatedAt"],q["revision"])
                    if updated<created or updated>captured:raise ValueError("invalid mutable source timing")
                    if updated>cutoff:flags.append("MUTABLE_STATE_AFTER_CUTOFF")
                    flags.append("AS_OF_STATE_REQUIRES_OWNER_RECONSTRUCTION")
                for field in ("observedAt","issuedAt","paidAt","settledAt","releasedAt"):
                    if field in row and row[field] is not None:
                        at=_native_journey_time(row[field],q["revision"])
                        if at>captured:raise ValueError("source timestamp exceeds capture")
                        if at>cutoff:flags.append(field.upper()+"_AFTER_CUTOFF")
                if function=="observationsFor":
                    flags.append("G3_OWNER_CONTACT_RESOLUTION_REQUIRED")
                    if row["source"]=="PROVIDER" and row["kind"] in ("BUYER_ACCEPTED","BUYER_DECLINED"):
                        flags.append("PROVIDER_LABEL_REQUIRES_G3_ACCEPTANCE_REVIEW")
                    if row["kind"]=="BUYER_SILENT":flags.append("SILENCE_NOT_OBSERVATION_COMPLETENESS")
                linked=[]
                if function=="actionsFor" and rid in unit_by_contact:
                    uid=unit_by_contact[rid]
                    if uid not in candidates:flags.append("DECLARED_CONTACT_SCOPE_MISMATCH")
                    elif row["action"]!="CONTACT_BUYER":flags.append("DECLARED_CONTACT_ID_NONCONTACT_ACTION")
                    elif start<=created<=cutoff:linked=[uid]
                if function=="agreementsFor":flags.append("G3_OWNER_OBSERVATION_LINK_REVIEW_REQUIRED")
                if function=="listInvoices":flags.append("G3_OWNER_PAYMENT_AND_SETTLEMENT_LINK_REVIEW_REQUIRED")
                if function=="fulfillmentEvents":flags.append("G3_OWNER_OBLIGATION_AND_CUSTOMER_OUTCOME_REVIEW_REQUIRED")
                item=dict(function=function,row_id=rid,request_id=q["request_id"],export_fingerprint=ex["export_fingerprint"],
                    row_fingerprint=_fingerprint(row),opportunity_id=opp,projection=row,candidate_unit_ids=candidates,
                    explicit_contact_unit_ids=linked,flags=flags,source_status=summary["source_status"])
                all_rows[(function,rid)]=item;target.append(item)
                for uid in candidates:rows_by_unit[uid].append(dict(function=function,row_id=rid))
                for uid in linked:contacts_by_unit[uid].append(rid)
    ingest(exports,requests,ordered)
    # Actions and observations each enforce one native request identity per
    # project, independently of opportunity or event kind. Do not treat a
    # cross-table matching digest as a collision. Preserve raw projections
    # and asserted IDs but hold the disputed contact links.
    request_rows=defaultdict(list)
    for item in ordered:
        if item["function"] in ("actionsFor","observationsFor"):
            request_rows[(item["function"],item["projection"]["requestKeySha256"])].append(item)
    request_identity_groups=[];disputed_contacts=set()
    for (function,digest),items in request_rows.items():
        if len(items)<2:continue
        for item in items:
            item["flags"].append("DUPLICATE_PROJECT_JOURNEY_REQUEST_KEY")
            if function=="actionsFor":disputed_contacts.add(item["row_id"])
        group=dict(project_id=plan["project_id"],function=function,request_key_sha256=digest,
            cutoff=plan["cutoff"],source_revision=plan["g3_revision"],
            consumer_unit_ids=sorted({uid for item in items for uid in item["candidate_unit_ids"]}),
            rows=[{k:item[k] for k in ("row_id","row_fingerprint","request_id","export_fingerprint","source_status",
                "opportunity_id","projection","flags","candidate_unit_ids","explicit_contact_unit_ids")} for item in items])
        request_identity_groups.append(dict(group,group_id=_fingerprint({"design":cohort["design_fingerprint"],"group":group})))
    # References expose exact joins or missing source rows, not inferred outcomes.
    for item in ordered:
        function=item["function"];row=item["projection"];relation=None
        if function=="agreementsFor" and row["observationId"] is not None:relation=("observationsFor",row["observationId"])
        elif function=="fulfillmentsForOpportunity":relation=("agreementsFor",row["agreementId"])
        if relation:
            linked=all_rows.get(relation)
            item["relation_review"]=dict(function=relation[0],row_id=relation[1],
                status="SOURCE_ROW_MISSING" if linked is None else "SOURCE_SCOPE_MISMATCH" if linked["opportunity_id"]!=item["opportunity_id"]
                else "SOURCE_REQUEST_IDENTITY_DISPUTED" if "DUPLICATE_PROJECT_JOURNEY_REQUEST_KEY" in linked["flags"]
                else "EXACT_REFERENCE_CONTEXT_UNAUTHENTICATED")
        if function=="fulfillmentsForOpportunity" and "EVENT_AFTER_CUTOFF" not in item["flags"]:
            spec=_source_spec("fulfillmentEvents",[row["id"]],plan["project_id"],plan["currency"],plan["cutoff"],None,
                "OWNER_ORDERED_APPEND_HISTORY_AND_CUTOFF_REVIEW",revision=plan["g3_revision"])
            spec["parent_projection"]={k:item[k] for k in ("request_id","export_fingerprint","row_fingerprint")}
            q=dict(spec,request_id=_fingerprint({"design":cohort["design_fingerprint"],"source_request":spec}),
                consumer_unit_ids=item["candidate_unit_ids"],execution="READ_ONLY_EXPORT_REQUEST_NOT_EXECUTED")
            dependent[q["request_id"]]=q
    ingest(event_exports,dependent,events)
    source_reviews=[]
    for q in (*requests.values(),*dependent.values()):
        source_reviews.append(seen.get(q["request_id"],dict(request_id=q["request_id"],function=q["function"],
            export_fingerprint=None,source_status="EXPORT_MISSING",captured_at=None,row_count=None,consumer_unit_ids=q["consumer_unit_ids"])))
    missing_by_unit=defaultdict(list)
    for source in source_reviews:
        if source["source_status"]=="EXPORT_MISSING":
            for uid in source["consumer_unit_ids"]:missing_by_unit[uid].append(source["request_id"])
    unit_reviews=[]
    for u in plan["units"]:
        uid=u["unit_id"];contact_ids=[] if u["binding"] is None else u["binding"]["contact_action_ids"]
        direct=[cid for cid in contacts_by_unit[uid] if cid not in disputed_contacts]
        unit_reviews.append(dict(unit_id=uid,arm=u["arm"],binding_status=u["binding_status"],
            asserted_in_window_contact_ids=direct,unresolved_declared_contact_ids=[cid for cid in contact_ids if cid not in direct],
            candidate_source_rows=rows_by_unit[uid],missing_source_request_ids=missing_by_unit[uid],
            requirements=u["requirements"]))
    out=dict(protocol="goal5_g3_journey_export_review_v1",review_request_fingerprint=plan["review_request_fingerprint"],
        design_fingerprint=cohort["design_fingerprint"],g3_revision=plan["g3_revision"],cutoff=plan["cutoff"],
        source_reviews=source_reviews,row_reviews=ordered,event_reviews=events,dependent_event_requests=list(dependent.values()),
        unit_reviews=unit_reviews,actual_receipts_authenticated=False,assignment_authenticated=False,best_proven=False,
        commercial_failure_attributed=False,execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Minimum source projections and exact reference candidates only. No contact response, paid conversion, delivery, refund obligation, completion, or customer outcome inferred. G3 must resolve native receipt/history and independently authenticate all-unit bindings and outcomes.")
    if request_identity_groups:out["request_identity_review_groups"]=request_identity_groups
    return dict(out,journey_review_fingerprint=_fingerprint(out))


def _project_cost_owner_coverage(plan):
    """Exact owner-side coverage route, never an export or allocation claim.

    Existing opportunity readers cannot enumerate project-wide/unattributed
    cash. The current native aggregate is untruncated but has no unit
    identity; row listing is capped, and the original commitment request is
    already a project reader with a narrower owner projection. Do not launch
    a project-wide request when no eligible-unit opportunity was supplied.
    """
    mapped=[u for u in plan["units"] if u["binding"] is not None and u["binding"]["opportunity_id"] is not None]
    mapped_ids=[u["unit_id"] for u in mapped];mapped_set=set(mapped_ids)
    mapped_opps=list(dict.fromkeys(u["binding"]["opportunity_id"] for u in mapped))
    result=dict(mapped_unit_ids=mapped_ids,unmapped_unit_ids=[u["unit_id"] for u in plan["units"] if u["unit_id"] not in mapped_set],
        project_total_request=None,bounded_row_context=None,commitment_owner_projection=None,
        unit_cost_completeness_proven=False,unit_allocations_proven=False,execution_authorized=False)
    if not mapped:
        return dict(result,status="UNIT_IDENTITY_REQUIRED_BEFORE_PROJECT_SCOPE_REQUESTS")
    rev=plan["g3_revision"];project=plan["project_id"];currency=plan["currency"];cutoff=plan["cutoff"]
    moneyq=next(q for q in plan["source_requests"] if q["function"]=="entriesOfKinds")
    commitq=next(q for q in plan["source_requests"] if q["function"]=="listCommitments")
    def request(function,args,**details):
        spec=dict(repository=moneyq["repository"],revision=rev,path=moneyq["path"],blob=moneyq["blob"],
            function=function,args=args,project_id=project,currency=currency,cutoff=cutoff,
            execution="READ_ONLY_OWNER_EXPORT_REQUEST_NOT_EXECUTED",
            intake="OWNER_RECONCILIATION_TASK_ONLY_NOT_UNIT_EXPORT",**details)
        return dict(spec,request_id=_fingerprint({"design":plan["design_fingerprint"],"source_request":spec}))
    # The inspected legacy totalsByKind signature has NO asOf parameter;
    # never relabel a present total as an historical observation.
    if rev in G3_ASOF_CONTRACT_REVISIONS:
        result["project_total_request"]=request("totalsByKind",[dict(projectId=project,currency=currency,asOf=cutoff)],
            output_shape="PROJECT_ALL_SCOPES_TOTALS_BY_KIND",unit_allocation_proven=False,
            missing_kind_is_not_authenticated_zero=True,include_pre_cutoff_obligations=True)
        status="OWNER_PROJECT_SCOPE_RECONCILIATION_REQUIRED"
    elif rev in G3_DEPLOYED_CONTRACT_REVISIONS:
        status="NATIVE_AS_OF_UNAVAILABLE_OWNER_ARCHIVE_REQUIRED"
    else:
        status="LEGACY_NATIVE_AS_OF_UNAVAILABLE_OWNER_ARCHIVE_REQUIRED"
    # The native row listing is bounded even when queried at project scope;
    # it can be useful after aggregate/context review, but is never proof of
    # exhaustive historical costs. Preserve the exact owner's hash fields.
    result["bounded_row_context"]=request("listMoneyEntries",[dict(projectId=project,currency=currency,limit=2000)],
        minimum_projection_fields=moneyq["minimum_projection_fields"],owner_side_sha256_fields=moneyq["owner_side_sha256_fields"],
        execute_by_default=False,complete_history_proven=False,historical_owner_archive_required=True,
        owner_projection_requirement="ONLY_DECISION_RELEVANT_OR_UNRESOLVED_COST_SCOPE_NO_UNNECESSARY_PRIVATE_DATA",
        **({"owner_side_reference_identity_projection":REFERENCE_IDENTITY_PROJECTION} if
            "owner_side_reference_identity_projection" in moneyq else {}))
    result["commitment_owner_projection"]=dict(existing_request_id=commitq["request_id"],
        repository=commitq["repository"],revision=commitq["revision"],path=commitq["path"],blob=commitq["blob"],
        function=commitq["function"],args=commitq["args"],minimum_projection_fields=commitq["minimum_projection_fields"],
        owner_side_sha256_fields=commitq["owner_side_sha256_fields"],reuse_existing_reader_invocation=True,
        owner_capture_reuse_if_available=True,prior_scoped_projection_not_project_complete=True,
        mapped_opportunity_ids=mapped_opps,
        unattributed_or_shared_scope_reconciliation_required=True,historical_owner_archive_required=True,
        project_id=project,currency=currency,cutoff=cutoff,maximum_projected_rows=2000,
        owner_projection_scope="DECISION_RELEVANT_PROJECT_COMMITMENTS_INCLUDING_UNATTRIBUTED",
        complete_history_proven=False)
    projection=result["commitment_owner_projection"]
    projection["owner_projection_id"]=_fingerprint(dict(design=plan["design_fingerprint"],owner_projection=projection))
    return dict(result,status=status)

def _review_project_commitments(plan,coverage,journey,export):
    """Reuse a decision-relevant projection of the same native owner capture.

    A project commitment can have null opportunity identity. Mutable snapshots
    at different capture times can legitimately differ; never replace history
    or count the same commitment twice. No authority/held-balance read here.
    """
    from execution_intelligence import _time
    q=coverage["commitment_owner_projection"]
    _fields(export,("request_id","owner_projection_id","source_revision","source_blob","cutoff","captured_at",
        "claimed_complete_history","rows","export_fingerprint"))
    if (q is None or export["request_id"]!=q["existing_request_id"] or export["owner_projection_id"]!=q["owner_projection_id"]
        or export["source_revision"]!=q["revision"] or export["source_blob"]!=q["blob"] or export["cutoff"]!=q["cutoff"]
        or export["export_fingerprint"]!=_fingerprint({k:v for k,v in export.items() if k!="export_fingerprint"})
        or export["claimed_complete_history"] is not False or not isinstance(export["rows"],list)
        or len(export["rows"])>q["maximum_projected_rows"]):
        raise ValueError("exact bounded owner commitment projection, not complete history, required")
    captured=_time(export["captured_at"]);cutoff=_time(plan["cutoff"])
    indexed={r["row_id"]:r for r in journey["row_reviews"] if r["function"]=="listCommitments"}
    scoped_source=next(r for r in journey["source_reviews"] if r["request_id"]==q["existing_request_id"])
    mapped=set(q["mapped_opportunity_ids"]);eligible=[u["unit_id"] for u in plan["units"]]
    seen=set();reviews=[];duplicates=[];contradiction=False
    immutable=("projectId","opportunityId","amountCents","currency","createdAt","idempotencyKeySha256")
    for row in export["rows"]:
        _fields(row,q["minimum_projection_fields"])
        rid=_ids([row["id"]])[0];opp=row["opportunityId"]
        if opp is not None:_ids([opp])
        if (rid in seen or row["projectId"]!=plan["project_id"] or row["currency"]!=plan["currency"]
            or row["state"] not in _JOURNEY_ENUMS["listCommitments"]["state"]):
            raise ValueError("unique exact project/currency native commitment required")
        seen.add(rid);_sha256(row["idempotencyKeySha256"])
        for field in ("amountCents","spentCents"):
            val=row[field]
            if field=="spentCents" and val is None:continue
            if type(val) is not int or not 0<=val<=2**53-1:raise ValueError("exact native commitment cents required")
        created=_native_journey_time(row["createdAt"],q["revision"]);updated=_native_journey_time(row["updatedAt"],q["revision"])
        if updated<created or updated>captured:raise ValueError("invalid mutable commitment timing")
        flags=["AS_OF_STATE_REQUIRES_OWNER_RECONSTRUCTION"]
        if created>cutoff:flags.append("EVENT_AFTER_CUTOFF")
        if updated>cutoff:flags.append("MUTABLE_STATE_AFTER_CUTOFF")
        for field in ("settledAt","releasedAt"):
            if row[field] is not None:
                at=_native_journey_time(row[field],q["revision"])
                if at>captured:raise ValueError("commitment state timestamp exceeds capture")
                if at>cutoff:flags.append(field.upper()+"_AFTER_CUTOFF")
        digest=_fingerprint(row);prior=indexed.get(rid)
        if prior is not None:
            if prior["row_fingerprint"]==digest:
                status="DUPLICATE_SCOPED_COMMITMENT";duplicates.append(rid)
            elif any(row[k]!=prior["projection"][k] for k in immutable) or captured==_time(scoped_source["captured_at"]):
                status="CONFLICTING_COMMITMENT_IDENTITY_OR_SAME_CAPTURE";contradiction=True
            else:status="MUTABLE_SNAPSHOT_HISTORY_RECONCILIATION_REQUIRED"
        else:
            status=("UNATTRIBUTED_PROJECT_COMMITMENT_SCOPE_REVIEW" if opp is None else
                "OTHER_OPPORTUNITY_COMMITMENT_SCOPE_REVIEW" if opp not in mapped else
                "MAPPED_COMMITMENT_NOT_IN_SCOPED_PROJECTION")
            if (opp in mapped and created<=cutoff and scoped_source["source_status"]=="COMPLETE_HISTORY_ASSERTED_UNAUTHENTICATED"
                and created<=_time(scoped_source["captured_at"])):
                status="MISSING_FROM_ASSERTED_COMPLETE_SCOPED_COMMITMENT_PROJECTION";contradiction=True
        reviews.append(dict(function="listCommitments",row_id=rid,opportunity_id=opp,projection=row,
            row_fingerprint=digest,request_id=q["existing_request_id"],export_fingerprint=export["export_fingerprint"],
            source_status="BOUNDED_OWNER_PROJECT_COMMITMENT_CONTEXT_UNAUTHENTICATED",candidate_unit_ids=eligible,
            flags=flags,status=status,prior_scoped_row_fingerprint=None if prior is None else prior["row_fingerprint"],
            prior_scoped_export_fingerprint=None if prior is None else prior["export_fingerprint"]))
    out=dict(protocol="goal5_g3_project_commitment_context_review_v1",design_fingerprint=plan["design_fingerprint"],
        source_request_id=q["existing_request_id"],owner_projection_id=q["owner_projection_id"],
        source_revision=q["revision"],source_blob=q["blob"],export_fingerprint=export["export_fingerprint"],
        project_id=plan["project_id"],currency=plan["currency"],cutoff=plan["cutoff"],captured_at=export["captured_at"],
        row_reviews=reviews,duplicate_scoped_commitment_ids=duplicates,asserted_context_contradiction=contradiction,
        existing_reader_request_id_reused=True,reader_invocation_reuse_proven=False,native_reader_executed=False,bounded_projection_only=True,historical_obligations_closed=False,
        unit_allocations_proven=False,actual_receipts_authenticated=False,execution_authorized=False,
        limitation="Supplied project commitment snapshots only. No grant, incurred cost, historical outstanding liability, "
        "unit attribution, completeness or authorization established by state or row absence; G3 owner must reconcile.")
    return dict(out,project_commitment_review_fingerprint=_fingerprint(out))


_PROJECT_COST_KINDS=("COST","UNPAID_COMMITMENT","COMMITMENT_PAID","COMMITMENT_RELEASED")
# The exact inspected as-of reader returns all native ledger kinds, including
# financing and pipeline markers. These four are aggregate context only;
# never extend the scoped unit reader or cost/cash calculations with them.
_PROJECT_NON_COHORT_KINDS=("CAPITAL_IN","CAPITAL_OUT","PIPELINE_AGREED","PIPELINE_RELEASED")
_PROJECT_TOTAL_KINDS=(*KINDS,*_PROJECT_NON_COHORT_KINDS)


def _review_project_cost_rows(plan,coverage,money,export):
    """Review the existing owner-only bounded cost-row projection.

    Project rows may have no opportunity or belong to another opportunity.
    They never become eligible-unit allocations here. Exact identical IDs
    already in the scoped exports count once; conflicting identities hold.
    """
    from execution_intelligence import _time
    q=coverage["bounded_row_context"]
    _fields(export,("request_id","source_revision","source_blob","captured_at","cutoff",
        "claimed_complete_history","rows","export_fingerprint"))
    if (q is None or export["request_id"]!=q["request_id"] or export["source_revision"]!=q["revision"]
        or export["source_blob"]!=q["blob"] or export["cutoff"]!=q["cutoff"]
        or export["export_fingerprint"]!=_fingerprint({k:v for k,v in export.items() if k!="export_fingerprint"})
        or export["claimed_complete_history"] is not False or not isinstance(export["rows"],list)
        or len(export["rows"])>q["args"][0]["limit"]):
        raise ValueError("exact bounded owner cost-row projection, not complete history, required")
    captured=_time(export["captured_at"]);cutoff=_time(plan["cutoff"])
    indexed={r["row_id"]:r for r in money["row_reviews"]}
    scoped={q["args"][0]["opportunityId"]:q for q in plan["source_requests"] if q["function"]=="entriesOfKinds"}
    source_reviews={r["request_id"]:r for r in money["source_reviews"]}
    reviews=[];seen=set();duplicates=[];extra=defaultdict(int);contradictions=False
    for row in export["rows"]:
        _fields(row,q["minimum_projection_fields"])
        rid=_ids([row["id"]])[0];opp=row["opportunityId"]
        if opp is not None:_ids([opp])
        if (rid in seen or row["projectId"]!=plan["project_id"] or row["currency"]!=plan["currency"]
            or row["kind"] not in _PROJECT_COST_KINDS):
            raise ValueError("unique exact project/currency cost or commitment row required")
        seen.add(rid)
        if row["commitmentId"] is not None:_ids([row["commitmentId"]])
        for field in ("idempotencyKeySha256","payloadFingerprint","verifiedReferenceSha256"):
            _sha256(row[field],nullable=True)
        _sha256(row["recordedBySha256"])
        _projected_reference_identity(row,q["revision"])
        amount=_native_row_cents(row["amountCents"],q["revision"]);occurred=_native_ledger_time(row["occurredAt"],q["revision"])
        created=_native_ledger_time(row["createdAt"],q["revision"])
        if row["fundsAvailableAt"] is not None:_native_ledger_time(row["fundsAvailableAt"],q["revision"])
        if created>captured:raise ValueError("project row could not have been present at supplied capture time")
        at_cutoff=occurred<=cutoff and created<=cutoff
        flags=[_ZERO_NATIVE_AMOUNT_FLAG] if amount==0 else []
        if occurred>cutoff:flags.append("EVENT_AFTER_CUTOFF")
        elif created>cutoff:flags.append("LATE_RECORDED_CORRECTION_REVIEW")
        if occurred>captured:flags.append("EVENT_AFTER_CAPTURE")
        if row["idempotencyKeySha256"] is None or row["payloadFingerprint"] is None:
            flags.append("LEGACY_IDEMPOTENCY_REVIEW_REQUIRED")
        digest=_fingerprint(row);prior=indexed.get(rid)
        if prior is not None:
            if prior["row_fingerprint"]==digest:
                status="DUPLICATE_SCOPED_ROW";duplicates.append(rid)
            else:
                status="CONFLICTING_SCOPED_ROW_IDENTITY";contradictions=True
        else:
            status=("UNATTRIBUTED_PROJECT_COST_SCOPE_REVIEW" if opp is None else
                "OTHER_OPPORTUNITY_COST_SCOPE_REVIEW" if opp not in scoped else
                "MAPPED_OPPORTUNITY_ROW_NOT_IN_SCOPED_EXPORT")
            if opp in scoped:
                source=source_reviews[scoped[opp]["request_id"]]
                if (at_cutoff and source["source_status"]=="COMPLETE_HISTORY_ASSERTED_UNAUTHENTICATED"
                    and created<=_time(source["captured_at"])):
                    status="ROW_MISSING_FROM_ASSERTED_COMPLETE_SCOPED_EXPORT";contradictions=True
            if at_cutoff:extra[row["kind"]]+=amount
        reviews.append(dict(row_id=rid,row_fingerprint=digest,opportunity_id=opp,kind=row["kind"],
            amount_cents=amount,commitment_id=row["commitmentId"],occurred_at=row["occurredAt"],
            created_at=row["createdAt"],included_at_cutoff=at_cutoff,flags=flags,status=status,
            prior_scoped_row_fingerprint=None if prior is None else prior["row_fingerprint"],
            candidate_mapped_unit_ids=[] if opp not in scoped else scoped[opp]["consumer_unit_ids"],
            **_identity_projection_context(row)))
    if "reference_identity_projection" in plan:
        from itertools import chain
        _validate_reference_identity_consistency(chain(money["row_reviews"],reviews))
    out=dict(protocol="goal5_g3_project_cost_rows_review_v1",design_fingerprint=plan["design_fingerprint"],
        source_request_id=q["request_id"],source_revision=q["revision"],source_blob=q["blob"],
        export_fingerprint=export["export_fingerprint"],project_id=plan["project_id"],currency=plan["currency"],
        cutoff=plan["cutoff"],captured_at=export["captured_at"],row_reviews=reviews,
        duplicate_scoped_row_ids=duplicates,additional_at_cutoff_raw_cents_by_kind=dict(extra),
        unsafe_additional_raw_sum_kinds=[kind for kind in _PROJECT_COST_KINDS if extra.get(kind,0)>2**53-1],
        asserted_context_contradiction=contradictions,bounded_projection_only=True,
        unit_allocations_proven=False,unit_cost_completeness_proven=False,actual_receipts_authenticated=False,
        execution_authorized=False,limitation="Bounded owner-projected raw costs and commitment rows only. "
        "No unit costs allocated, unrelated scope not excluded, no historical completeness from a sample; "
        "all preassigned units require independent reconciliation, including no-sales and failures.")
    return dict(out,project_row_review_fingerprint=_fingerprint(out))


def _review_project_cost_total(plan,coverage,money,export,project_rows=None):
    """Reconcile the exact supplied native project aggregate as raw context.

    No original receipt is authenticated. The project total includes other
    opportunities and unattributed rows; differences are scope questions,
    never automatically attributable costs or released obligations.
    """
    from execution_intelligence import _time
    q=coverage["project_total_request"]
    _fields(export,("request_id","source_revision","source_blob","project_id","currency","cutoff","captured_at",
        "claimed_complete_as_of","totals_by_kind","export_fingerprint"))
    totals=export["totals_by_kind"]
    if (q is None or export["request_id"]!=q["request_id"] or export["source_revision"]!=q["revision"]
        or export["source_blob"]!=q["blob"] or export["project_id"]!=q["project_id"]
        or export["currency"]!=q["currency"] or export["cutoff"]!=q["cutoff"]
        or export["export_fingerprint"]!=_fingerprint({k:v for k,v in export.items() if k!="export_fingerprint"})
        or type(export["claimed_complete_as_of"]) is not bool or not isinstance(totals,dict)
        or any(k not in _PROJECT_TOTAL_KINDS or type(v) is not int or not 0<=v<=2**53-1 for k,v in totals.items())):
        raise ValueError("exact inspected project aggregate request and safe cents required")
    captured=_time(export["captured_at"]);cutoff=_time(plan["cutoff"])
    complete=export["claimed_complete_as_of"] and captured>=cutoff
    raw_kinds=_PROJECT_COST_KINDS
    included=defaultdict(list);excluded=defaultdict(list)
    # Native project totalsByKind(asOf) selects by occurrence AND recording,
    # not source admission or unit allocation. Compare raw rows by the same
    # time criterion; preserve late/held context without backfilling cutoff.
    # EVENT_AFTER_CAPTURE alone is not a native as-of exclusion: a row
    # recorded before its occurrence still appears in a later raw cutoff
    # total if both timestamps are <= cutoff. Preserve that row flag for
    # independent review without silently changing the native comparison.
    late_flags={"EVENT_AFTER_CUTOFF","LATE_RECORDED_CORRECTION_REVIEW"}
    for r in money["row_reviews"]:
        if r["kind"] in raw_kinds:
            (excluded if late_flags.intersection(r["flags"]) else included)[r["kind"]].append(r)
    checks={};contradiction=False
    for kind in raw_kinds:
        visible=included[kind];raw=sum(r["amount_cents"] for r in visible)
        total=totals.get(kind);difference=None
        if total is None:status="PROJECT_KIND_NOT_SUPPLIED_OWNER_REVIEW_REQUIRED"
        elif not complete:status="PARTIAL_OR_EARLY_PROJECT_TOTAL_CONTEXT"
        elif raw>2**53-1:status="SCOPED_RAW_SUM_OUTSIDE_NATIVE_SAFE_RANGE"
        else:
            difference=total-raw
            if difference<0:status="PROJECT_TOTAL_BELOW_SCOPED_RAW_CONTEXT";contradiction=True
            elif difference>0:status="PROJECT_RESIDUAL_SCOPE_RECONCILIATION_REQUIRED"
            else:status="RAW_TOTALS_MATCH_NOT_COST_COMPLETENESS"
        checks[kind]=dict(status=status,project_total_cents=total,scoped_at_cutoff_raw_cents=raw,
            scoped_at_cutoff_row_ids=[r["row_id"] for r in visible],
            excluded_late_row_ids=[r["row_id"] for r in excluded[kind]],
            unreconciled_project_minus_scoped_cents=difference)
        if project_rows is not None:
            additional=project_rows["additional_at_cutoff_raw_cents_by_kind"].get(kind,0)
            union=raw+additional
            residual=None
            if project_rows["asserted_context_contradiction"]:
                union_status="DISPUTED_PROJECT_ROW_CONTEXT"
            elif not complete or total is None:
                union_status="PARTIAL_OR_MISSING_PROJECT_TOTAL_CONTEXT"
            elif union>2**53-1:
                union_status="VISIBLE_RAW_SUM_OUTSIDE_NATIVE_SAFE_RANGE"
            else:
                residual=total-union
                if residual<0:union_status="PROJECT_TOTAL_BELOW_DISTINCT_VISIBLE_RAW_CONTEXT";contradiction=True
                elif residual>0:union_status="PROJECT_RESIDUAL_SCOPE_RECONCILIATION_REQUIRED"
                else:union_status="VISIBLE_RAW_TOTALS_MATCH_NOT_COST_COMPLETENESS"
            checks[kind].update(additional_project_row_raw_cents=additional,
                distinct_visible_at_cutoff_raw_cents=union,visible_context_status=union_status,
                unreconciled_project_minus_visible_cents=residual)
    out=dict(protocol="goal5_g3_project_cost_total_review_v1",design_fingerprint=plan["design_fingerprint"],
        source_request_id=q["request_id"],source_revision=q["revision"],export_fingerprint=export["export_fingerprint"],
        project_id=plan["project_id"],currency=plan["currency"],cutoff=plan["cutoff"],captured_at=export["captured_at"],
        source_status="COMPLETE_PROJECT_AS_OF_ASSERTED_UNAUTHENTICATED" if complete else "PARTIAL_OR_EARLY_PROJECT_TOTAL_CONTEXT",
        supplied_totals_by_kind=totals,kind_reviews=checks,asserted_context_contradiction=contradiction,
        mapped_unit_ids=coverage["mapped_unit_ids"],unmapped_unit_ids=coverage["unmapped_unit_ids"],
        unit_allocations_proven=False,unit_cost_completeness_proven=False,actual_receipts_authenticated=False,
        execution_authorized=False,limitation="Raw scoped rows and project aggregate are supplied context only. "
        "A residual may be unrelated or unallocated; missing kinds are unknown, equal totals do not close costs, "
        "and raw commitment kinds are not incurred/net cash. G3 owner must verify history and allocate once.")
    non_cohort={kind:totals[kind] for kind in _PROJECT_NON_COHORT_KINDS if kind in totals}
    if non_cohort:out["non_cohort_cash_context_by_kind"]=non_cohort
    if project_rows is not None:out["project_row_review_fingerprint"]=project_rows["project_row_review_fingerprint"]
    omitted=[kind for kind in raw_kinds if kind not in totals]
    history_reasons=(["CAPTURE_BEFORE_CUTOFF"] if captured<cutoff else [])
    if not export["claimed_complete_as_of"]:history_reasons.append("PARTIAL_PROJECT_AS_OF_DECLARED")
    if omitted:history_reasons.append("PROJECT_COST_KINDS_OMITTED")
    if history_reasons:
        out.update(claimed_complete_as_of=export["claimed_complete_as_of"],history_review_reasons=history_reasons,
            supplied_project_cost_kinds=[kind for kind in raw_kinds if kind in totals],missing_project_cost_kinds=omitted)
    return dict(out,project_total_review_fingerprint=_fingerprint(out))


_EXPOSURE_NOT_SUPPLIED=object()
_ALLOCATION_NOT_SUPPLIED=object()
_PARTIAL_OUTCOMES_NOT_SUPPLIED=object()
_PRIOR_OUTCOME_NOT_SUPPLIED=object()
_OUTCOME_HISTORY_NOT_SUPPLIED=object()


def _g3_unit_receipt_contexts(money,records,g3_scope):
    from copy import deepcopy
    index=defaultdict(list)
    for row in records:
        context=dict(kind="OUTCOME_RECORD",unit_id=row["unit_id"],record_fingerprint=_fingerprint(row))
        for ref in row["receipt_ids"]:
            index[ref].append(context)
    for row in money["row_reviews"]:
        for alloc in row["allocations"]:
            index[alloc["allocation_receipt_id"]].append(dict(kind="G3_ALLOCATION",unit_id=alloc["unit_id"],
                allocation=deepcopy(alloc),row_id=row["row_id"],row_fingerprint=row["row_fingerprint"],
                request_id=row["request_id"],export_fingerprint=row["export_fingerprint"],flags=list(row["flags"])))
    for binding in g3_scope["bindings"]:
        if binding["binding_receipt_id"] is not None:
            index[binding["binding_receipt_id"]].append(dict(kind="G3_BINDING",unit_id=binding["unit_id"],
                                                           binding=deepcopy(binding)))
    return index


def _review_g3_exposure_references(exposure,money,records,g3_scope):
    """Retain exact cross-role reference context, not receipt authentication.

    Per-unit outcome and allocated cost references are asserted distinct;
    an exposure assertion for another unit citing one needs reconciliation.
    Shared same-unit context is not independent corroboration. Binding
    references may be contextual, consistent with the existing G3 rule.
    """
    from copy import deepcopy
    index=_g3_unit_receipt_contexts(money,records,g3_scope)
    reviews=[]
    for unit in exposure["units"]:
        uid=unit["unit_id"]
        references=[(ref,"HISTORY",unit["record_fingerprint"]) for ref in unit["history_receipt_ids"]]
        references.extend((ref,"EVENT",event["event_fingerprint"]) for event in unit["events"]
                          for ref in event["event"]["receipt_ids"])
        for ref,role,fp in references:
            contexts=index.get(ref,[])
            if not contexts:continue
            foreign=[c for c in contexts if c["unit_id"]!=uid]
            status=("FOREIGN_UNIT_EXPOSURE_OUTCOME_OR_ALLOCATION_REFERENCE"
                    if any(c["kind"]!="G3_BINDING" for c in foreign)
                    else "FOREIGN_UNIT_BINDING_CONTEXT_REVIEW" if foreign
                    else "SAME_UNIT_SHARED_CONTEXT_REVIEW")
            reviews.append(dict(status=status,receipt_id=ref,unit_id=uid,assigned_arm=unit["assigned_arm"],
                exposure_role=role,exposure_assertion_fingerprint=fp,exposure_record_fingerprint=unit["record_fingerprint"],
                linked_contexts=deepcopy(contexts),receipt_authenticated=False,independent_corroboration_proven=False))
    return reviews


def _partial_g3_reference_index(money,g3_scope,exposure):
    # Private invocation-local index shared across historical snapshots.
    index=_g3_unit_receipt_contexts(money,[],g3_scope)
    if exposure is not None:
        for unit in exposure["units"]:
            for ref in unit["history_receipt_ids"]:
                index[ref].append(dict(kind="EXPOSURE_HISTORY",unit_id=unit["unit_id"],
                                       record_fingerprint=unit["record_fingerprint"]))
            for item in unit["events"]:
                for ref in item["event"]["receipt_ids"]:
                    index[ref].append(dict(kind="EXPOSURE_EVENT",unit_id=unit["unit_id"],
                        record_fingerprint=unit["record_fingerprint"],event_fingerprint=item["event_fingerprint"]))
    return index


def _partial_g3_reference_reviews(partial,money,g3_scope,exposure,*,prior_complete_records=(),current_complete_records=(),
                                  context_index=None):
    """Link supplied partial assertion references, never admit new evidence."""
    from copy import deepcopy
    # Outcome/assignment scope is reviewed in the standalone packet. Extend
    # only to distinct native/exposure owners using exact invocation context.
    index=_partial_g3_reference_index(money,g3_scope,exposure) if context_index is None else context_index
    result=[]
    for row in partial["receipt_reference_reviews"]:
        ref=row["receipt_id"];contexts=index.get(ref,[])
        if not contexts:continue
        by_unit=defaultdict(list)
        for context in row["contexts"]:
            if context["kind"]=="PARTIAL_OUTCOME":by_unit[context["unit_id"]].append(context)
        for uid,assertions in by_unit.items():
            foreign=[c for c in contexts if c["unit_id"]!=uid]
            status=("FOREIGN_UNIT_PARTIAL_ALLOCATION_OR_EXPOSURE_REFERENCE"
                    if any(c["kind"]!="G3_BINDING" for c in foreign) else
                    "FOREIGN_UNIT_PARTIAL_BINDING_CONTEXT_REVIEW" if foreign else
                    "SAME_UNIT_SHARED_PARTIAL_CONTEXT_REVIEW")
            result.append(dict(receipt_id=ref,unit_id=uid,status=status,partial_assertion_contexts=deepcopy(assertions),
                               linked_contexts=deepcopy(contexts),receipt_authenticated=False,independent_corroboration_proven=False))
    # Earlier complete assertions can also own references no longer present
    # on current rows. Current same-unit references are already reviewed by
    # the ordinary complete-record path; keep historical-only ones here.
    current={(r["unit_id"],ref) for r in current_complete_records for ref in r["receipt_ids"]}
    for row in prior_complete_records:
        uid=row["unit_id"];fp=_fingerprint(row)
        for ref in row["receipt_ids"]:
            if (uid,ref) in current:continue
            contexts=index.get(ref,[])
            if not contexts:continue
            foreign=[c for c in contexts if c["unit_id"]!=uid]
            status=("FOREIGN_UNIT_RETAINED_COMPLETE_ALLOCATION_OR_EXPOSURE_REFERENCE"
                    if any(c["kind"]!="G3_BINDING" for c in foreign) else
                    "FOREIGN_UNIT_RETAINED_COMPLETE_BINDING_CONTEXT_REVIEW" if foreign else
                    "SAME_UNIT_SHARED_RETAINED_COMPLETE_CONTEXT_REVIEW")
            result.append(dict(receipt_id=ref,unit_id=uid,status=status,
                prior_complete_record_fingerprint=fp,linked_contexts=deepcopy(contexts),
                receipt_authenticated=False,independent_corroboration_proven=False))
    return result


def _partial_g3_money_fields(partial,money):
    """Exact asserted cutoff totals against existing incomplete native context.

    Never construct a complete record or combine conflicting assertions.
    Sub-cent amounts remain visible and unresolved rather than rounded.
    """
    kinds={"customer_payments":"CUSTOMER_PAYMENT","settled_receipts":"SETTLEMENT","paid_costs":"COST","paid_refunds":"REFUND",
           "unpaid_cost_commitments":None,"outstanding_refund_obligations":None}
    units={u["unit_id"]:u for u in money["units"]}
    indexed={r["row_id"]:r for r in money["row_reviews"]}
    review=[]
    for unit in partial["units"]:
        if unit["status"]!="PARTIAL_ASSERTIONS_SUPPLIED":continue
        uid=unit["unit_id"];money_unit=units[uid]
        for field,group in unit["fields"].items():
            if field not in kinds:continue
            kind=kinds[field]
            assessed=[]
            context=None if kind is None else money_unit["context_allocated_cents"][kind]
            held=None if kind is None else money_unit["held_allocated_cents"][kind]
            related=[rid for rid in money_unit["unallocated_related_row_ids"] if indexed[rid]["kind"]==kind]
            linked=[rid for rid in money_unit["allocated_row_ids"] if indexed[rid]["kind"]==kind]
            refs=sorted({a["allocation_receipt_id"] for rid in linked if not indexed[rid]["flags"]
                         for a in indexed[rid]["allocations"] if a["unit_id"]==uid})
            for item in group["assertions"]:
                if item["window_status"]!="AT_CUTOFF":continue
                a=item["assertion"];cents=None if item["value_explicit_unknown"] else _exact_amount_cents(a["value"])
                missing_refs=sorted(set(refs)-set(a["receipt_ids"]))
                if item["value_explicit_unknown"]:status="EXPLICIT_AMOUNT_UNKNOWN"
                elif cents is None:status="NOT_EXACT_CENTS_FOR_G3_CONTEXT"
                elif kind is None:status="G3_OBLIGATION_REVIEW_REQUIRED"
                elif context is not None and context>cents:status="CONTEXT_EXCEEDS_PARTIAL_DECLARATION"
                elif held is not None or related:status="HELD_SOURCE_CONTEXT_REVIEW"
                elif missing_refs:status="ALLOCATION_REFERENCE_NOT_IN_PARTIAL_ASSERTION"
                elif context is None and cents==0:status="ZERO_NEEDS_INDEPENDENT_COMPLETENESS"
                elif context is None or context<cents:status="PARTIAL_DECLARATION_NOT_COVERED"
                elif money_unit["source_status"]!="COMPLETE_HISTORY_ASSERTED_UNAUTHENTICATED":status="PARTIAL_MATCH_REVIEW_REQUIRED"
                else:status="MATCHES_ASSERTED_CONTEXT_REVIEW_REQUIRED"
                assessed.append(dict(assertion_id=item["assertion_id"],asserted_value=a["value"],declared_cents=cents,
                    status=status,missing_allocation_receipt_ids=missing_refs,receipt_authenticated=False))
            if assessed:
                review.append(dict(unit_id=uid,field=field,kind=kind,partial_record_fingerprint=unit["partial_record_fingerprint"],
                    money_review_fingerprint=money["money_review_fingerprint"],source_status=money_unit["source_status"],
                    context_cents=context,held_cents=held,unallocated_related_row_ids=related,allocated_row_ids=linked,
                    assertions=assessed,receipt_authenticated=False))
    return review


def review_g3_cohort_evidence(packet,experiment,cohort,g3_scope,money_exports,allocations,journey_exports,event_exports,records,
                              *,project_total_export=None,project_row_export=None,project_commitment_export=None,
                              include_paired_diagnostics=False,include_unresolved_outcome_recovery=False,
                              exposure_records=_EXPOSURE_NOT_SUPPLIED,
                              allocation_context=_ALLOCATION_NOT_SUPPLIED,partial_outcome_records=_PARTIAL_OUTCOMES_NOT_SUPPLIED,
                              prior_outcome_context=_PRIOR_OUTCOME_NOT_SUPPLIED,outcome_history_context=_OUTCOME_HISTORY_NOT_SUPPLIED,
                              include_practical_margin_diagnostic=False,include_guardrail_sensitivity=False):
    """One replayable review packet for G3; no real authority or new reader."""
    if type(include_guardrail_sensitivity) is not bool:
        raise ValueError("explicit boolean guardrail sensitivity option required")
    if type(include_practical_margin_diagnostic) is not bool:
        raise ValueError("explicit boolean practical margin diagnostic option required")
    if type(include_paired_diagnostics) is not bool:
        raise ValueError("explicit boolean paired diagnostics option required")
    if type(include_unresolved_outcome_recovery) is not bool:
        raise ValueError("explicit boolean unresolved outcome recovery option required")
    if prior_outcome_context is not _PRIOR_OUTCOME_NOT_SUPPLIED and outcome_history_context is not _OUTCOME_HISTORY_NOT_SUPPLIED:
        raise ValueError("supply exact pair or history outcome context, not both")
    if exposure_records is not _EXPOSURE_NOT_SUPPLIED and not isinstance(exposure_records,list):
        raise ValueError("explicit exposure records list required when supplied")
    allocation_review=None
    if allocation_context is not _ALLOCATION_NOT_SUPPLIED:
        _fields(allocation_context,("commitment","seed_hex","expected_commitment_fingerprint"))
        from execution_workbench_allocation import review_recorded_assignment
        allocation_review=review_recorded_assignment(packet,allocation_context["commitment"],
            allocation_context["seed_hex"],allocation_context["expected_commitment_fingerprint"],experiment,cohort)
    from execution_intelligence import _time
    plan=prepare_g3_cohort_review(packet,experiment,cohort,g3_scope)
    money=_review_money_exports(plan,cohort,g3_scope,money_exports,allocations,experiment)
    journey=_review_journey_exports(plan,cohort,experiment,journey_exports,event_exports)
    # The opted-in margin requires the same paired rows from the original
    # checked comparison, not a new standalone allocation/outcome replay.
    needs_margin_pairs=(include_practical_margin_diagnostic and allocation_review is not None
                        and allocation_review["recorded_design_exact"])
    proposed=_review_cohort_records(packet,experiment,cohort,money,records,g3_scope,
                                    include_paired_diagnostics=include_paired_diagnostics or needs_margin_pairs,
                                    include_unresolved_outcome_recovery=include_unresolved_outcome_recovery)
    partial_review=None;partial_units={};partial_completion={};partial_money=[];outcome_transition=None;outcome_history=None
    if prior_outcome_context is not _PRIOR_OUTCOME_NOT_SUPPLIED:
        _fields(prior_outcome_context,("prior_complete_records","prior_partial_records","expected_prior_review_fingerprint"))
        from execution_workbench_partial_outcomes import review_completion_transition
        outcome_transition=review_completion_transition(packet,experiment,cohort,
            prior_outcome_context["prior_complete_records"],prior_outcome_context["prior_partial_records"],
            prior_outcome_context["expected_prior_review_fingerprint"],records,
            [] if partial_outcome_records is _PARTIAL_OUTCOMES_NOT_SUPPLIED else partial_outcome_records,
            observed_through=experiment["closes_at"])
    if outcome_history_context is not _OUTCOME_HISTORY_NOT_SUPPLIED:
        optional=("include_stable_work_index",) if isinstance(outcome_history_context,dict) and "include_stable_work_index" in outcome_history_context else ()
        _fields(outcome_history_context,("prior_snapshots","expected_prior_history_fingerprint",*optional))
        prior=outcome_history_context["prior_snapshots"]
        if not isinstance(prior,list) or not prior:
            raise ValueError("nonempty exact retained prior outcome snapshots required")
        from execution_workbench_partial_outcomes import review_outcome_history
        current=dict(complete_records=records,partial_records=[] if partial_outcome_records is _PARTIAL_OUTCOMES_NOT_SUPPLIED else partial_outcome_records)
        outcome_history=review_outcome_history(packet,experiment,cohort,[*prior,current],
            observed_through=experiment["closes_at"],expected_prior_history_fingerprint=outcome_history_context["expected_prior_history_fingerprint"],
            include_stable_work_index=outcome_history_context.get("include_stable_work_index",False))
    if partial_outcome_records is not _PARTIAL_OUTCOMES_NOT_SUPPLIED:
        if outcome_history is not None:
            partial_review=outcome_history["snapshot_records"][outcome_history["snapshot_order"][-1]]["review"]
        elif outcome_transition is None:
            from execution_workbench_partial_outcomes import review as review_partial_outcomes
            partial_review=review_partial_outcomes(packet,experiment,cohort,records,partial_outcome_records,
                                                   observed_through=experiment["closes_at"])
        else:partial_review=outcome_transition["current_review"]
        partial_units={u["unit_id"]:u for u in partial_review["units"] if u["status"]=="PARTIAL_ASSERTIONS_SUPPLIED"}
        partial_completion={t["consumer_unit_ids"][0]:t for t in partial_review["review_tasks"]
                            if t["action"]=="VERIFY_WHOLE_RECORD_COMPLETENESS" and t["consumer_unit_ids"][0] in partial_units}
        partial_money=_partial_g3_money_fields(partial_review,money)
    mrows={r["row_id"]:r for r in money["row_reviews"]}
    jrows={(r["function"],r["row_id"]):r for r in journey["row_reviews"]}
    coverage=_project_cost_owner_coverage(plan)
    row_review=(_review_project_cost_rows(plan,coverage,money,project_row_export)
                if project_row_export is not None else None)
    project_commitments=(_review_project_commitments(plan,coverage,journey,project_commitment_export)
                         if project_commitment_export is not None else None)
    references=[];tasks=[];contradictions=bool(row_review and row_review["asserted_context_contradiction"]
        or project_commitments and project_commitments["asserted_context_contradiction"]);invoice_targets=defaultdict(list)
    def task(action,scope,units,reason):
        spec=dict(action=action,scope=scope,consumer_unit_ids=units,reason=reason)
        tasks.append(dict(spec,task_id=_fingerprint({"design":cohort["design_fingerprint"],"task":spec})))
    for group in journey.get("request_identity_review_groups",[]):
        task("RECONCILE_G3_JOURNEY_REQUEST_IDENTITY",dict(
            group_id=group["group_id"],project_id=group["project_id"],function=group["function"],
            request_key_sha256=group["request_key_sha256"],row_count=len(group["rows"]),
            cutoff=group["cutoff"],source_revision=group["source_revision"],contact_or_outcome_proven=False),
            group["consumer_unit_ids"],"G3 owner reconcile exact original project-scoped request identities; "
            "preserve each asserted action/observation and link, never infer contact, response, or outcome "
            "or automatically choose or deduplicate conflicting rows.")
    # The native invoice index permits one non-VOID/FAILED row per project
    # pipeline entry. Mutable projections captured at different times may
    # reflect a legitimate replacement, so route history review separately
    # from same-asserted-capture collisions. Neither proves actual cash.
    invoice_pipeline_rows=defaultdict(list)
    invoice_identity_tasks={}
    captures={source["request_id"]:source["captured_at"] for source in journey["source_reviews"]}
    for item in journey["row_reviews"]:
        if item["function"]=="listInvoices":
            invoice_pipeline_rows[item["projection"]["pipelineEntryId"]].append(item)
    for pipeline,items in invoice_pipeline_rows.items():
        active=[item for item in items if item["projection"]["state"] not in ("VOID","FAILED")]
        if len(active)<2:continue
        active_captures=defaultdict(list)
        for item in active:
            active_captures[_time(captures[item["request_id"]])].append(item["row_id"])
        same_capture_groups=[dict(captured_at=at.isoformat(),active_invoice_row_ids=ids)
            for at,ids in active_captures.items() if len(ids)>1]
        capture_status=("SAME_ASSERTED_CAPTURE_ACTIVE_IDENTITY_CONFLICT" if len(active_captures)==1
            else "MIXED_CAPTURE_ACTIVE_IDENTITY_AND_LIFECYCLE_REVIEW_REQUIRED" if same_capture_groups
            else "DIFFERENT_CAPTURES_LIFECYCLE_REVIEW_REQUIRED")
        rows=[dict({k:item[k] for k in ("row_id","row_fingerprint","request_id","export_fingerprint",
            "source_status","opportunity_id","projection","flags","candidate_unit_ids")},
            captured_at=captures[item["request_id"]]) for item in items]
        task("RECONCILE_G3_INVOICE_PIPELINE_IDENTITY",dict(project_id=plan["project_id"],
            pipeline_entry_id=pipeline,active_invoice_row_ids=[item["row_id"] for item in active],
            capture_status=capture_status,same_capture_active_groups=same_capture_groups,rows=rows,cutoff=plan["cutoff"],source_revision=plan["g3_revision"],
            historical_reconstruction_required=True,cleared_net_cash_proven=False),
            sorted({uid for item in items for uid in item["candidate_unit_ids"]}),
            "G3 owner reconcile exact native invoice lifecycle and pipeline scope; one active row per pipeline "
            "at a single native state, but mutable projections are not atomic history. Preserve failed/void "
            "and potentially replaced rows; do not pick a winner, discard receipts, infer cleared cash or collapse invoices.")
        for item in active:invoice_identity_tasks[item["row_id"]]=tasks[-1]["task_id"]
    for r in money["row_reviews"]:
        if _ZERO_NATIVE_AMOUNT_FLAG in r["flags"]:
            task("RECONCILE_G3_ZERO_AMOUNT_ROW",dict(row_id=r["row_id"],kind=r["kind"],
                row_fingerprint=r["row_fingerprint"],request_id=r["request_id"],export_fingerprint=r["export_fingerprint"],
                opportunity_id=r["opportunity_id"],amount_cents=0,occurred_at=r["occurred_at"],
                created_at=r["created_at"],flags=r["flags"],cutoff=plan["cutoff"],source_revision=plan["g3_revision"]),
                r["candidate_unit_ids"],"G3 owner reconcile the exact zero-amount native row and its original meaning. "
                "Never treat it as positive cash, a valid allocation, or proof of zero costs or a completed outcome.")
        if r["kind"] in _RECEIPT_KINDS and _RECEIPT_WINDOW_FLAGS.intersection(r["flags"]):
            task("RECONCILE_RECEIPT_WINDOW_ATTRIBUTION",dict(row_id=r["row_id"],kind=r["kind"],
                row_fingerprint=r["row_fingerprint"],request_id=r["request_id"],export_fingerprint=r["export_fingerprint"],
                opportunity_id=r["opportunity_id"],amount_cents=r["amount_cents"],occurred_at=r["occurred_at"],
                created_at=r["created_at"],funds_available_at=r["funds_available_at"],flags=r["flags"],
                assignment_locked_at=cohort["locked_at"],experiment_starts_at=experiment["starts_at"],cutoff=plan["cutoff"],
                allocations=r["allocations"],unallocated_cents=r["unallocated_cents"]),
                r["candidate_unit_ids"],"G3 owner reconcile exact payment/clearance timing and attribution to preassigned units. "
                "Retain historical or later-cleared receipts for review; never count prior or unknown clearance as matched outcome without evidence.")
    for group in money.get("receipt_identity_review_groups",[]):
        # Keep every source row, amount and proposed allocation. A shared
        # settlement reference may be valid split context, not a duplicate.
        original=[{k:mrows[rid][k] for k in ("row_id","row_fingerprint","request_id","export_fingerprint",
                    "opportunity_id","kind","amount_cents","occurred_at","created_at","funds_available_at",
                    "flags","candidate_unit_ids","allocations","unallocated_cents","raw_reference_sha256",
                    "reference_identity_sha256") if k in mrows[rid]} for rid in group["row_ids"]]
        task("RECONCILE_MONEY_RECEIPT_IDENTITY",dict(flag=group["flag"],identity_sha256=group["identity_sha256"],
            row_ids=group["row_ids"],rows=original,
            **({"reference_identity_projection":group["reference_identity_projection"]} if
                "reference_identity_projection" in group else {})),group["consumer_unit_ids"],
            ("G3 owner recover the original provider receipt identity and exact unit attribution for this row. "
             "A missing or empty reference is not a receipt or evidence of a shared identity; retain the amount held."
             if group["flag"] in _MISSING_NATIVE_REFERENCE_FLAGS else
             "G3 owner reconcile exact original identities, any legitimate split amounts and per-unit allocations; "
             "do not deduplicate, discard or count held money without independent evidence."))
    def reference(source_function,source,target_function,target_id,target,expected_kind=None):
        nonlocal contradictions
        if target is None:status="TARGET_SOURCE_ROW_MISSING"
        elif target["opportunity_id"]!=source["opportunity_id"]:status="TARGET_SOURCE_SCOPE_MISMATCH"
        elif expected_kind is not None and target["kind"]!=expected_kind:status="WRONG_LEDGER_KIND"
        elif target["flags"]:status="TARGET_CONTEXT_HELD_FOR_REVIEW"
        else:status="EXACT_REFERENCE_CONTEXT_UNAUTHENTICATED"
        if status in ("TARGET_SOURCE_SCOPE_MISMATCH","WRONG_LEDGER_KIND"):contradictions=True
        link=dict(source_function=source_function,source_row_id=source["row_id"],source_row_fingerprint=source["row_fingerprint"],
            target_function=target_function,target_row_id=target_id,target_row_fingerprint=None if target is None else target["row_fingerprint"],
            expected_ledger_kind=expected_kind,status=status,consumer_unit_ids=source["candidate_unit_ids"])
        references.append(link)
        if status!="EXACT_REFERENCE_CONTEXT_UNAUTHENTICATED":
            task("RECONCILE_CROSS_SOURCE_LINK",link,source["candidate_unit_ids"],status)
        return link
    for row in journey["row_reviews"]:
        if row["function"]=="listInvoices":
            for field,kind in (("paymentEntryId","CUSTOMER_PAYMENT"),("settlementEntryId","SETTLEMENT")):
                target_id=row["projection"][field]
                if target_id is not None:
                    link=reference("listInvoices",row,"entriesOfKinds",target_id,mrows.get(target_id),kind)
                    invoice_targets[target_id].append(link)
        relation=row.get("relation_review")
        if relation:
            target=jrows.get((relation["function"],relation["row_id"]))
            reference(row["function"],row,relation["function"],relation["row_id"],target)
    for ex in money_exports:
        for projection in ex["rows"]:
            cid=projection["commitmentId"]
            if cid is not None:
                reference("entriesOfKinds",mrows[projection["id"]],"listCommitments",cid,jrows.get(("listCommitments",cid)))
    for rid,links in invoice_targets.items():
        if len(links)>1:
            task("REVIEW_SHARED_LEDGER_REFERENCE",dict(row_id=rid,source_row_ids=[l["source_row_id"] for l in links]),
                sorted({uid for l in links for uid in l["consumer_unit_ids"]}),
                "Same ledger reference is asserted by multiple invoice links; reconcile historical duplicates or sharing with G3, never count twice.")
    # Native G3 invoicing.ts records a gross available SETTLEMENT first,
    # then its COST fee (same provider balance reference), and only then
    # marks the invoice SETTLED. A fee write failure can leave a PAID invoice
    # with the settlement already recorded but no settlementEntryId. The
    # known native invoice-id keys can be hashed locally; private provider
    # references are never recovered. Exact links are review candidates,
    # never proof that a fee was zero, paid, or complete at cutoff.
    raw_money={p["id"]:p for ex in money_exports for p in ex["rows"]}
    settlements_by_key=defaultdict(list);fees_by_key=defaultdict(list);fees_by_ref=defaultdict(list)
    for rid,p in raw_money.items():
        opp=p["opportunityId"];key=p["idempotencyKeySha256"];ref=_projected_reference_identity(p,plan["g3_revision"])
        if p["kind"]=="SETTLEMENT" and key is not None:settlements_by_key[(opp,key)].append(rid)
        if p["kind"]=="COST":
            if key is not None:fees_by_key[(opp,key)].append(rid)
            if ref is not None:fees_by_ref[(opp,ref)].append(rid)
    money_source_status={s["request_id"]:s["source_status"] for s in money["source_reviews"]}
    def money_context(rid,association):
        r=mrows[rid];p=raw_money[rid]
        return dict(row_id=rid,row_fingerprint=r["row_fingerprint"],request_id=r["request_id"],
            export_fingerprint=r["export_fingerprint"],source_status=money_source_status[r["request_id"]],
            association=association,kind=r["kind"],amount_cents=r["amount_cents"],
            occurred_at=r["occurred_at"],created_at=r["created_at"],funds_available_at=r["funds_available_at"],
            balance_reference_sha256=p["verifiedReferenceSha256"],flags=r["flags"],
            allocation_status=r["allocation_status"],unallocated_cents=r["unallocated_cents"],**_identity_projection_context(p))
    cutoff_flags={"EVENT_AFTER_CUTOFF","EVENT_AFTER_CAPTURE","LATE_RECORDED_CORRECTION_REVIEW","CLEARANCE_AFTER_CUTOFF","CLEARANCE_TIME_INVALID"}
    # At both inspected revisions, native settleSpend writes a positive
    # spent amount as one COST with key settle:<commitment ID> within the
    # settlement transaction. Zero spend writes no such COST. Separate
    # ledger UNPAID_COMMITMENT / paid / released kinds are not these holds.
    # A supplied mutable label, key, amount or no row never authenticates
    # historical obligation closure or allocation.
    from execution_intelligence import _time
    by_native_key=defaultdict(list);cost_by_commitment=defaultdict(list)
    # Reuse already admitted distinct owner project rows without adding them
    # to scoped money exports or unit allocations. A conflicting ID is held
    # separately by row_review, never counted a second time.
    project_only={}
    if row_review is not None:
        projections={p["id"]:p for p in project_row_export["rows"]}
        project_only={r["row_id"]:(projections[r["row_id"]],r) for r in row_review["row_reviews"]
                      if r["row_id"] not in raw_money}
    for rid,p in raw_money.items():
        if p["idempotencyKeySha256"] is not None:by_native_key[p["idempotencyKeySha256"]].append(rid)
        if p["kind"]=="COST" and p["commitmentId"] is not None:cost_by_commitment[p["commitmentId"]].append(rid)
    for rid,(p,r) in project_only.items():
        if p["idempotencyKeySha256"] is not None:by_native_key[p["idempotencyKeySha256"]].append(rid)
        if p["kind"]=="COST" and p["commitmentId"] is not None:cost_by_commitment[p["commitmentId"]].append(rid)
    def commitment_cost_context(rid):
        if rid in raw_money:
            row=raw_money[rid]
            return dict(money_context(rid,"NATIVE_COMMITMENT_SETTLEMENT_KEY"),
                opportunity_id=row["opportunityId"],commitment_id=row["commitmentId"])
        row,r=project_only[rid]
        return dict(row_id=rid,row_fingerprint=r["row_fingerprint"],request_id=row_review["source_request_id"],
            export_fingerprint=row_review["export_fingerprint"],source_status="BOUNDED_OWNER_PROJECT_CONTEXT_UNAUTHENTICATED",
            association="NATIVE_COMMITMENT_SETTLEMENT_KEY_PROJECT_CONTEXT",kind=r["kind"],amount_cents=r["amount_cents"],
            occurred_at=r["occurred_at"],created_at=r["created_at"],funds_available_at=row["fundsAvailableAt"],
            balance_reference_sha256=row["verifiedReferenceSha256"],flags=r["flags"],
            allocation_status="PROJECT_SCOPE_NOT_ALLOCATED",unallocated_cents=r["amount_cents"],
            opportunity_id=row["opportunityId"],commitment_id=row["commitmentId"])
    cutoff=_time(plan["cutoff"])
    commitment_items=[r for r in journey["row_reviews"] if r["function"]=="listCommitments"]
    if project_commitments is not None:
        commitment_items.extend(r for r in project_commitments["row_reviews"] if r["prior_scoped_row_fingerprint"] is None)
    for item in commitment_items:
        p=item["projection"];cid=item["row_id"];opp=item["opportunity_id"]
        key=sha256(("settle:"+cid).encode()).hexdigest()
        ids=by_native_key[key];idset=set(ids)
        if p["state"]!="SETTLED" and not ids:continue
        native=[commitment_cost_context(rid) for rid in ids]
        other=[rid for rid in cost_by_commitment[cid] if rid not in idset]
        spent=p["spentCents"];held=p["amountCents"]
        historical=(_native_journey_time(p["updatedAt"],plan["g3_revision"])>cutoff
            or _native_journey_time(p["createdAt"],plan["g3_revision"])>cutoff
            or (p["settledAt"] is not None and _native_journey_time(p["settledAt"],plan["g3_revision"])>cutoff)
            or any(cutoff_flags.intersection(c["flags"]) for c in native))
        if historical:
            status="HISTORICAL_COMMITMENT_STATE_OR_COST_CUTOFF_REVIEW_REQUIRED"
        elif p["state"]!="SETTLED":
            status="NONSETTLED_STATE_NATIVE_COST_REVIEW_REQUIRED"
        elif p["settledAt"] is None or spent is None or spent>held or p["releasedAt"] is not None:
            status="INVALID_COMMITMENT_SETTLEMENT_STATE_REVIEW_REQUIRED"
        elif len(native)>1 or (spent==0 and native) or any(
            c["kind"]!="COST" or c["opportunity_id"]!=opp or c["commitment_id"]!=cid
            or c["amount_cents"]!=spent for c in native):
            status="NATIVE_SETTLEMENT_COST_CONTEXT_CONTRADICTION";contradictions=True
        elif spent==0:
            status="ZERO_SPEND_ASSERTED_NO_NATIVE_COST_EXPECTED_REVIEW"
        elif not native:
            status="NATIVE_COST_NOT_SUPPLIED_OWNER_REVIEW_REQUIRED"
        else:
            status="EXACT_NATIVE_SETTLEMENT_COST_CONTEXT_REVIEW_REQUIRED"
        task("REVIEW_G3_COMMITMENT_SETTLEMENT_COST",dict(project_id=plan["project_id"],
            opportunity_id=opp,currency=plan["currency"],cutoff=plan["cutoff"],source_revision=plan["g3_revision"],
            native_rule_path="server/services/cash/opportunities.ts",
            native_rule_blob="679085d848c66efa0eeb17e7918bea928fbb0154",native_key_sha256=key,
            commitment_row_id=cid,commitment_row_fingerprint=item["row_fingerprint"],
            commitment_request_id=item["request_id"],commitment_export_fingerprint=item["export_fingerprint"],
            commitment_source_status=item["source_status"],commitment_state=p["state"],
            commitment_flags=item["flags"],held_cents=held,spent_cents=spent,settled_at=p["settledAt"],
            released_at=p["releasedAt"],updated_at=p["updatedAt"],native_key_candidates=native,
            other_linked_cost_row_ids=other,status=status,historical_obligation_closed=False,
            unit_cost_completeness_proven=False),item["candidate_unit_ids"],
            "G3 owner reconcile historical native hold settlement with exact automatically written COST and actual "
            "spent amount (not full held amount); verify cutoff, original receipts and one eligible-unit allocation. "
            "No inferred closure, zero total cost or duplicate counting of a hold and its cost.")
    # A shared balance reference may touch many invoices. Materialize its
    # exact candidate COST rows once, then reference the fingerprinted group
    # rather than emitting the invoice x cost cartesian product.
    balance_fee_groups={}
    def fee_group(opp,ref):
        group_key=(opp,ref)
        if group_key not in balance_fee_groups:
            rows=[money_context(rid,"BALANCE_REFERENCE_CONTEXT_UNAUTHENTICATED") for rid in fees_by_ref[group_key]]
            spec=dict(project_id=plan["project_id"],opportunity_id=opp,currency=plan["currency"],
                cutoff=plan["cutoff"],balance_reference_sha256=ref,fee_rows=rows,
                cutoff_review_required=any(cutoff_flags.intersection(r["flags"]) for r in rows),
                **({"reference_identity_projection":REFERENCE_IDENTITY_PROJECTION} if
                    "reference_identity_projection" in plan else {}))
            balance_fee_groups[group_key]=dict(spec,group_id=_fingerprint(
                {"design":cohort["design_fingerprint"],"group":spec}))
        return balance_fee_groups[group_key]
    for invoice in journey["row_reviews"]:
        if invoice["function"]!="listInvoices":continue
        p=invoice["projection"];iid=invoice["row_id"];opp=invoice["opportunity_id"]
        skey=sha256(("invoice-settlement:"+iid).encode()).hexdigest()
        fkey=sha256(("invoice-fee:"+iid).encode()).hexdigest()
        native_ids=settlements_by_key[(opp,skey)];native_set=set(native_ids)
        link=p["settlementEntryId"];linked=raw_money.get(link)
        link_ok=linked is not None and linked["kind"]=="SETTLEMENT" and linked["opportunityId"]==opp
        settlement_ids=list(dict.fromkeys(([link] if link_ok else [])+native_ids))
        keyed_fees=fees_by_key[(opp,fkey)]
        if not settlement_ids and not keyed_fees:continue
        settlements=[money_context(rid,"INVOICE_LINK_AND_NATIVE_KEY" if rid==link and rid in native_set
            else "INVOICE_LINK_ONLY" if rid==link else "NATIVE_KEY_ONLY") for rid in settlement_ids]
        matching_refs=defaultdict(list)
        for rid in settlement_ids:
            ref=_projected_reference_identity(raw_money[rid],plan["g3_revision"])
            if ref is not None:matching_refs[ref].append(rid)
        fees=[];keyed_by_ref=defaultdict(int)
        for rid in keyed_fees:
            ref=_projected_reference_identity(raw_money[rid],plan["g3_revision"])
            matched=ref in matching_refs
            if matched:keyed_by_ref[ref]+=1
            fees.append(money_context(rid,"NATIVE_KEY_AND_BALANCE_REFERENCE" if matched else "NATIVE_KEY_ONLY"))
        group_refs=[];group_cutoff_review=False
        for ref,ids in matching_refs.items():
            group=fee_group(opp,ref)
            group_refs.append(dict(balance_reference_sha256=ref,settlement_row_ids=ids,
                fee_group_id=group["group_id"],fee_group_count=len(group["fee_rows"]),
                native_key_fee_count=keyed_by_ref[ref]))
            group_cutoff_review=group_cutoff_review or group["cutoff_review_required"]
        flags=[]
        if link is None:flags.append("SETTLEMENT_LINK_ABSENT")
        elif not link_ok:flags.append("SETTLEMENT_LINK_UNRESOLVED")
        elif native_ids and any(rid!=link for rid in native_ids):flags.append("SETTLEMENT_LINK_KEY_DISAGREE")
        if not settlements:flags.append("SETTLEMENT_CONTEXT_NOT_SUPPLIED_REQUIRES_OWNER_REVIEW")
        if not fees and not any(g["fee_group_count"] for g in group_refs):
            flags.append("FEE_CONTEXT_NOT_SUPPLIED_REQUIRES_OWNER_REVIEW")
        if any(f["association"]=="NATIVE_KEY_ONLY" for f in fees):
            flags.append("NATIVE_FEE_KEY_REFERENCE_MISMATCH" if settlements else "NATIVE_FEE_KEY_WITHOUT_SETTLEMENT_CONTEXT")
        if any(g["fee_group_count"]>g["native_key_fee_count"] for g in group_refs):
            flags.append("BALANCE_REFERENCE_ONLY_REQUIRES_OWNER_REVIEW")
        if group_cutoff_review or any(cutoff_flags.intersection(f["flags"]) for f in fees):
            flags.append("FEE_CUTOFF_REVIEW_REQUIRED")
        if any(cutoff_flags.intersection(x["flags"]) for x in settlements):flags.append("SETTLEMENT_CUTOFF_REVIEW_REQUIRED")
        identity_context={}
        if iid in invoice_identity_tasks:
            flags.append("ACTIVE_PIPELINE_IDENTITY_REVIEW_REQUIRED")
            identity_context["invoice_pipeline_identity_review_task_id"]=invoice_identity_tasks[iid]
        task("REVIEW_G3_INVOICE_SETTLEMENT_FEE",dict(
            project_id=plan["project_id"],opportunity_id=opp,currency=plan["currency"],cutoff=plan["cutoff"],
            source_revision=plan["g3_revision"],invoice_row_id=iid,invoice_row_fingerprint=invoice["row_fingerprint"],
            invoice_state=p["state"],invoice_flags=invoice["flags"],invoice_source_request_id=invoice["request_id"],
            settlement_candidates=settlements,fee_candidates=fees,
            balance_reference_groups=group_refs,history_flags=flags,
            owner_review="RECONCILE_NATIVE_AVAILABLE_BALANCE_GROSS_SETTLEMENT_AND_FEE",
            fee_completeness_proven=False,cleared_net_cash_proven=False,**identity_context),invoice["candidate_unit_ids"],
            "G3 owner must reconcile the provider balance, the gross settlement and exact fee (including a genuinely "
            "verified zero where applicable), historical recorded/available times and eligible-unit allocation. "
            "A PAID or SETTLED label, matching hashed context or missing fee row does not prove net cleared cash.")
    # Native fulfillment identity is globally unique per agreement, even
    # when the supplied projections span different opportunities or cutoffs.
    # Reconcile impossible identity assertions once; never pick a parent or
    # erase a history. Keep unrelated, independently usable histories.
    agreement_parents=defaultdict(list)
    for parent in journey["row_reviews"]:
        if parent["function"]=="fulfillmentsForOpportunity":
            agreement_parents[parent["projection"]["agreementId"]].append(parent)
    disputed_fulfillments={}
    for aid,parents in agreement_parents.items():
        if len(parents)<2:continue
        rows=[{k:p[k] for k in ("row_id","row_fingerprint","request_id","export_fingerprint",
            "source_status","opportunity_id","projection","flags","candidate_unit_ids")} for p in parents]
        task("RECONCILE_G3_FULFILLMENT_AGREEMENT_IDENTITY",dict(
            project_id=plan["project_id"],agreement_id=aid,rows=rows,cutoff=plan["cutoff"],
            source_revision=plan["g3_revision"],historical_reconstruction_required=True,
            customer_outcome_proven=False),sorted({uid for p in parents for uid in p["candidate_unit_ids"]}),
            "G3 owner reconcile exact original fulfillment identities and agreement scope. Native identity is unique; "
            "do not choose or deduplicate a parent, infer liability, delivery or acceptance from conflicting projections.")
        for parent in parents:disputed_fulfillments[parent["row_id"]]=tasks[-1]["task_id"]
    # An ordered native refund history is available but its hashed key cannot
    # be joined to the ledger idempotency key by G5. Route one exact owner
    # review per (fulfillment, refund key), not one generic review per unit.
    # Keep unknown/malformed keys separate (never merge them as one refund);
    # preserve the original export order and cutoff flags, not a guessed
    # terminal/refund-paid state. The owner reconstructs the historical
    # reading and performs the native ledger link and unit allocation.
    refund_groups={}
    # Native request idempotency is unique per fulfillment, across event kinds.
    # Distinct projected rows reusing that identity are malformed asserted
    # history, not two events on which to base a cash contradiction. Keep
    # the full collision (including nonrefund or later rows) for owner review.
    request_identity_rows=defaultdict(list)
    for event in journey["event_reviews"]:
        row=event["projection"]
        request_identity_rows[(row["fulfillmentId"],row["requestKeySha256"])].append(event)
    duplicate_request_identities={identity:rows for identity,rows in request_identity_rows.items() if len(rows)>1}
    refund_identity_review_groups={}
    nonrefund_identity_review_groups={}
    def refund_identity_group(fid,digest,groups=None):
        if groups is None:groups=refund_identity_review_groups
        identity=(fid,digest)
        if identity not in groups:
            rows=duplicate_request_identities[identity]
            scope=dict(project_id=plan["project_id"],opportunity_id=rows[0]["opportunity_id"],
                fulfillment_id=fid,request_key_sha256=digest,source_revision=plan["g3_revision"],
                cutoff=plan["cutoff"],rows=[dict(row_id=e["row_id"],row_fingerprint=e["row_fingerprint"],
                    request_id=e["request_id"],export_fingerprint=e["export_fingerprint"],source_status=e["source_status"],
                    kind=e["projection"]["kind"],refund_key_sha256=e["projection"]["refundKeySha256"],
                    amount_cents=e["projection"]["amountCents"],created_at=e["projection"]["createdAt"],flags=e["flags"])
                    for e in rows])
            groups[identity]=dict(scope,group_id=_fingerprint(
                {"design":cohort["design_fingerprint"],"group":scope}))
        return groups[identity]
    refund_kinds=("REFUND_AUTHORIZED","REFUND_CONFIRMED","REFUND_UNKNOWN","REFUND_FAILED")
    # Collisions without refund events need an exact owner task too, without
    # manufacturing a refund history or duplicating mixed-group review.
    for (fid,digest),rows in duplicate_request_identities.items():
        if any(e["projection"]["kind"] in refund_kinds for e in rows):continue
        group=refund_identity_group(fid,digest,nonrefund_identity_review_groups)
        parent=jrows[("fulfillmentsForOpportunity",fid)]
        task("RECONCILE_G3_FULFILLMENT_REQUEST_IDENTITY",dict(
            project_id=plan["project_id"],opportunity_id=parent["opportunity_id"],fulfillment_id=fid,
            fulfillment_row_fingerprint=parent["row_fingerprint"],group_id=group["group_id"],
            request_key_sha256=digest,row_count=len(rows),cutoff=plan["cutoff"],
            source_revision=plan["g3_revision"],historical_reconstruction_required=True,
            customer_outcome_proven=False),parent["candidate_unit_ids"],
            "Reconcile exact original event identities; do not infer delivery, acceptance, refund or paid outcome or automatically deduplicate.")
    for event in journey["event_reviews"]:
        row=event["projection"]
        if row["kind"] not in ("REFUND_AUTHORIZED","REFUND_CONFIRMED","REFUND_UNKNOWN","REFUND_FAILED"):
            continue
        fid=row["fulfillmentId"];key=row["refundKeySha256"]
        group=(fid,key,event["row_id"] if key is None else None)
        refund_groups.setdefault(group,[]).append(event)
    refund_record_reviews={u["unit_id"]:u for u in proposed["unit_reviews"]}
    unresolved_refund_scopes=defaultdict(list)
    for (fid,key,_),events in refund_groups.items():
        parent=jrows[("fulfillmentsForOpportunity",fid)]
        history=[];at_or_before_cutoff_authorizations=0
        for event in events:
            row=event["projection"]
            after="EVENT_AFTER_CUTOFF" in event["flags"]
            if not after and row["kind"]=="REFUND_AUTHORIZED":
                at_or_before_cutoff_authorizations+=1
            history.append(dict(row_id=event["row_id"],row_fingerprint=event["row_fingerprint"],
                request_id=event["request_id"],export_fingerprint=event["export_fingerprint"],
                source_status=event["source_status"],kind=row["kind"],amount_cents=row["amountCents"],
                created_at=row["createdAt"],timing="AFTER_CUTOFF" if after else "AT_OR_BEFORE_CUTOFF",
                flags=event["flags"]))
        flags=[]
        duplicate_keys=list(dict.fromkeys(event["projection"]["requestKeySha256"] for event in events
            if (fid,event["projection"]["requestKeySha256"]) in duplicate_request_identities))
        identity_context={}
        if fid in disputed_fulfillments:
            flags.append("DUPLICATE_FULFILLMENT_AGREEMENT_ID")
            identity_context["agreement_identity_review_task_id"]=disputed_fulfillments[fid]
        if duplicate_keys:
            flags.append("DUPLICATE_FULFILLMENT_REQUEST_KEY")
            # Materialize a malformed identity group once, even if many
            # distinct refund histories reference it; no quadratic copying.
            identity_context["request_identity_conflicts"]=[dict(request_key_sha256=digest,
                group_id=refund_identity_group(fid,digest)["group_id"],
                row_count=len(duplicate_request_identities[(fid,digest)])) for digest in duplicate_keys]
        if key is None:flags.append("MISSING_REFUND_KEY")
        if at_or_before_cutoff_authorizations==0:flags.append("NO_AUTHORIZATION_AT_OR_BEFORE_CUTOFF")
        elif at_or_before_cutoff_authorizations>1:flags.append("MULTIPLE_AUTHORIZATIONS_AT_OR_BEFORE_CUTOFF")
        if any(row["timing"]=="AFTER_CUTOFF" for row in history):
            flags.append("POST_CUTOFF_CONTEXT_REQUIRES_SEPARATE_REVIEW")
        task("REVIEW_G3_REFUND_EVENT_HISTORY",dict(
            project_id=plan["project_id"],opportunity_id=parent["opportunity_id"],currency=plan["currency"],
            cutoff=plan["cutoff"],source_revision=plan["g3_revision"],fulfillment_id=fid,
            fulfillment_row_fingerprint=parent["row_fingerprint"],agreement_id=parent["projection"]["agreementId"],
            refund_key_sha256=key,events=history,history_flags=flags,
            owner_review="READ_OBLIGATION_AND_OWED_BACK_AS_OF_CUTOFF",
            historical_reconstruction_required=True,obligation_closure_proven=False,**identity_context),
            parent["candidate_unit_ids"],
            "G3 owner must reconstruct exact refund history at cutoff and resolve the native refund ledger link and "
            "eligible-unit allocation; later or unknown events and hashed references do not prove payment, closure, "
            "or an obligation amount. No resend, new refund, or authoritative outcome inferred.")
        # The owner-native readRefunds treats a positive authorization as
        # pending, UNKNOWN as nonterminal, CONFIRMED/FAILED as terminal.
        # A later confirmation cannot retrospectively close that context.
        # Only a single well-ordered, non-null-key authorization in asserted
        # complete cutoff history is unambiguous enough for this narrow hold.
        # Collect distinct eligible keys, then compare once against ALL exact
        # candidate unit declarations within this fulfillment. Never allocate
        # the authorizations, sum unrelated histories, assert
        # an amount owed, or establish independent source completeness.
        in_window=[h for h in history if h["timing"]=="AT_OR_BEFORE_CUTOFF"]
        consumers=parent["candidate_unit_ids"]
        if (fid not in disputed_fulfillments and not duplicate_keys and key is not None and at_or_before_cutoff_authorizations==1
            and in_window and in_window[0]["kind"]=="REFUND_AUTHORIZED"
            and (in_window[0]["amount_cents"] or 0)>0
            and all(h["kind"]=="REFUND_UNKNOWN" for h in in_window[1:])
            and all(h["source_status"]=="COMPLETE_HISTORY_ASSERTED_UNAUTHENTICATED" for h in history)
            and parent["source_status"]=="COMPLETE_HISTORY_ASSERTED_UNAUTHENTICATED"
            and _native_journey_time(parent["projection"]["createdAt"],plan["g3_revision"])<=_native_journey_time(history[0]["created_at"],plan["g3_revision"])
            and all(_native_journey_time(left["created_at"],plan["g3_revision"])<=_native_journey_time(right["created_at"],plan["g3_revision"]) for left,right in zip(history,history[1:]))
            and all(refund_record_reviews[uid]["record_present"] for uid in consumers)):
            authorization=in_window[0]
            unresolved_refund_scopes[(fid,tuple(consumers))].append(dict(
                refund_key_sha256=key,authorization_row_id=authorization["row_id"],
                authorization_amount_cents=authorization["amount_cents"],events=history,
                refund_history_review_task_id=tasks[-1]["task_id"]))
    covered_fulfillment_scopes=defaultdict(list)
    for (fid,consumers),authorizations in unresolved_refund_scopes.items():
        parent=jrows[("fulfillmentsForOpportunity",fid)]
        declarations=[dict(unit_id=uid,
            record_fingerprint=refund_record_reviews[uid]["record_fingerprint"],
            paid_refunds_cents=refund_record_reviews[uid]["field_reviews"]["paid_refunds"]["declared_cents"],
            outstanding_refund_obligations_cents=refund_record_reviews[uid]["field_reviews"]["outstanding_refund_obligations"]["declared_cents"])
            for uid in consumers]
        declared_total=sum(d["paid_refunds_cents"]+d["outstanding_refund_obligations_cents"] for d in declarations)
        aggregate=sum(a["authorization_amount_cents"] for a in authorizations)
        if declared_total>=aggregate:
            covered_fulfillment_scopes[(parent["opportunity_id"],consumers)].append(dict(
                fulfillment_id=fid,fulfillment_row_fingerprint=parent["row_fingerprint"],
                agreement_id=parent["projection"]["agreementId"],
                aggregate_authorization_cents=aggregate,authorizations=authorizations,
                declared_paid_plus_outstanding_cents=declared_total,unit_declarations=declarations))
            continue
        contradictions=True
        common=dict(project_id=plan["project_id"],opportunity_id=parent["opportunity_id"],
            currency=plan["currency"],cutoff=plan["cutoff"],source_revision=plan["g3_revision"],
            fulfillment_id=fid,fulfillment_row_fingerprint=parent["row_fingerprint"],
            declared_paid_plus_outstanding_cents=declared_total,unit_declarations=declarations,
            obligation_closure_proven=False,allocation_proven=False)
        if len(authorizations)==1:
            task("RECONCILE_DECLARED_REFUND_SCOPE",dict(common,**authorizations[0]),
                list(consumers),"Exact asserted unresolved authorization exceeds all declared paid and outstanding refund "
                "context for candidate units. G3 must reconcile historical scope, native ledger link and allocation "
                "before a consolidated comparison; no inferred owed amount or automatic allocation.")
        else:
            # One aggregate task, with every original per-key owner review
            # preserved. The same declaration cannot cover each distinct key
            # independently. No aggregation across fulfillment parents.
            task("RECONCILE_DECLARED_AGGREGATE_REFUND_SCOPE",dict(common,
                aggregate_authorization_cents=aggregate,authorizations=authorizations),list(consumers),
                "Distinct exact asserted unresolved refund authorizations within one fulfillment exceed the "
                "same candidate-group declarations in aggregate. G3 must reconcile native ledger links and "
                "allocation before a consolidated comparison; no inferred owed amount or automatic allocation.")
    # Native unresolvedRefundCents keys by (fulfillment_id, refund_key)
    # across an exact opportunity. The same complete candidate declaration
    # cannot be reused across these separately covered parents either.
    for (opp,consumers),parents in covered_fulfillment_scopes.items():
        if (len(parents)<2 or any(not x["agreement_id"] for x in parents)
            or len({x["agreement_id"] for x in parents})!=len(parents)):
            continue
        aggregate=sum(x["aggregate_authorization_cents"] for x in parents)
        declared_total=parents[0]["declared_paid_plus_outstanding_cents"]
        if aggregate<=declared_total:
            continue
        contradictions=True
        task("RECONCILE_DECLARED_MULTI_FULFILLMENT_REFUND_SCOPE",dict(
            project_id=plan["project_id"],opportunity_id=opp,currency=plan["currency"],
            cutoff=plan["cutoff"],source_revision=plan["g3_revision"],
            aggregate_authorization_cents=aggregate,
            declared_paid_plus_outstanding_cents=declared_total,
            unit_declarations=parents[0]["unit_declarations"],fulfillments=parents,
            obligation_closure_proven=False,allocation_proven=False),list(consumers),
            "Distinct asserted unresolved fulfillment/refund keys within one exact opportunity and candidate "
            "scope exceed the same declarations in aggregate. G3 must reconcile all exact native ledger links "
            "and allocation; no inferred owed amount or automatic allocation.")
    source_requests={q["request_id"]:q for q in (*plan["source_requests"],*journey["dependent_event_requests"])}
    for review in (money,journey):
        for source in review["source_reviews"]:
            status=source["source_status"]
            if status!="COMPLETE_HISTORY_ASSERTED_UNAUTHENTICATED":
                scope=dict(request_id=source["request_id"],export_fingerprint=source["export_fingerprint"])
                if status!="EXPORT_MISSING":
                    q=source_requests[source["request_id"]]
                    scope.update(captured_at=source["captured_at"],cutoff=q["cutoff"],row_count=source["row_count"],
                        source_function=q["function"],source_revision=q["revision"],source_blob=q["blob"],
                        claimed_complete_history=source["claimed_complete_history"],
                        history_review_reasons=source["history_review_reasons"])
                task("REQUEST_SOURCE_EXPORT" if status=="EXPORT_MISSING" else "RECONCILE_SOURCE_HISTORY",
                    scope,source["consumer_unit_ids"],status)
    for ref in proposed.get("receipt_reference_reviews",[]):
        allocation=ref["status"]=="FOREIGN_UNIT_ALLOCATION_RECEIPT_REFERENCE"
        task("RECONCILE_G3_RECORD_ALLOCATION_RECEIPT_SCOPE" if allocation else "REVIEW_G3_RECORD_BINDING_RECEIPT_CONTEXT",
            ref,sorted((ref["owner_unit_id"],ref["record_unit_id"])),
            "G3 owner reconcile the exact allocation receipt and wrong-unit record reference before comparison; "
            "retain the original allocation and both unit records, never infer a different cash amount or move the receipt automatically."
            if allocation else "G3 owner determine whether this foreign binding receipt is legitimate shared context or a misattributed outcome reference; "
            "not a financial contradiction or evidence of either unit's outcome.")
    for unit in proposed["unit_reviews"]:
        uid=unit["unit_id"]
        if not unit["record_present"]:
            if uid in partial_units:
                entry=partial_completion[uid]
                task("COMPLETE_ELIGIBLE_UNIT_RECORD",dict(unit_id=uid,
                    partial_record_fingerprint=partial_units[uid]["partial_record_fingerprint"],
                    partial_outcome_review_fingerprint=partial_review["partial_outcome_review_fingerprint"],
                    original_partial_task_id=entry["task_id"],original_scope_fingerprint=_fingerprint(entry["scope"])),[uid],
                    "Partial source-bound observations supplied; independently complete every required outcome, "
                    "including unknown and contradictory fields. No partial observation is a complete, zero or no-sale row.")
            else:task("COMPLETE_ELIGIBLE_UNIT_RECORD",dict(unit_id=uid),[uid],"No observation supplied; not a zero or no-sale.")
        for field,check in unit["field_reviews"].items():
            if check["status"]!="MATCHES_ASSERTED_CONTEXT_REVIEW_REQUIRED":
                task("REVIEW_DECLARED_FIELD",dict(unit_id=uid,field=field,field_review=check),[uid],check["status"])
    # The summary binding status prioritizes shared opportunity allocation,
    # so receipt absence must be tested independently. A known opportunity
    # does not authenticate a unit binding; route receipt and any unresolved
    # contacts together instead of asking the owner to infer missing work.
    planned_units={u["unit_id"]:u for u in plan["units"]}
    shared_bindings=defaultdict(list)
    outcome_recovery=proposed.get("unresolved_outcome_recovery")
    recovery_tasks={t["scope"]["unit_id"]:t["task_id"] for t in outcome_recovery["tasks"]} if outcome_recovery else {}
    for unit in journey["unit_reviews"]:
        uid=unit["unit_id"];planned=planned_units[uid]
        binding=planned["binding"]
        known_missing_receipt=(planned["binding_receipt_missing"] and binding is not None
            and binding["opportunity_id"] is not None)
        if known_missing_receipt:
            task("RESOLVE_UNIT_SOURCE_IDENTITY",dict(unit_id=uid,opportunity_id=binding["opportunity_id"],
                binding_receipt_missing=True,unresolved_contact_ids=unit["unresolved_declared_contact_ids"],
                review_request_fingerprint=plan["review_request_fingerprint"],binding_authenticated=False),
                [uid],"G3 owner retrieve and independently verify the exact unit-to-opportunity binding receipt "
                "and reconcile any unresolved contact IDs; opportunity identity alone cannot establish attribution.")
        elif unit["binding_status"]=="G3_IDENTITY_MISSING" or unit["unresolved_declared_contact_ids"]:
            task("RESOLVE_UNIT_SOURCE_IDENTITY",dict(unit_id=uid,unresolved_contact_ids=unit["unresolved_declared_contact_ids"]),
                [uid],unit["binding_status"])
        if unit["binding_status"]=="SHARED_OPPORTUNITY_ALLOCATION_REQUIRED":
            shared_bindings[binding["opportunity_id"]].append(dict(unit_id=uid,arm=planned["arm"],
                match_id=planned["match_id"],binding_status=planned["binding_status"],
                binding_receipt_id=binding["binding_receipt_id"],binding_receipt_missing=planned["binding_receipt_missing"],
                contact_action_ids=binding["contact_action_ids"],
                unresolved_contact_ids=unit["unresolved_declared_contact_ids"]))
        scope=dict(unit_id=uid,requirements=[r["requirement"] for r in unit["requirements"]])
        if uid in recovery_tasks:
            # The exact per-unit task binds the design, assignment, record
            # and cutoff. Do not include the whole population's mutable
            # snapshot hash in this unit's task identity: an unrelated row
            # update must not force duplicate review.
            scope["unresolved_outcome_recovery_task_id"]=recovery_tasks[uid]
        task("INDEPENDENT_ALL_REQUIREMENTS_REVIEW",scope,[uid],
            "Authenticate every required outcome, identity and completeness separately; preserve unknowns.")
    # One owner allocation task per exact opportunity, distinct from the
    # wider project-cost review. Reference the full money/journey/record
    # packets once, not copied rows per unit. Keep preassigned non-sales and
    # missing records in the group, and no allocation inferred from sharing.
    shared_unit_opp={member["unit_id"]:opp for opp,members in shared_bindings.items() for member in members}
    shared_requests=defaultdict(list)
    for q in (*plan["source_requests"],*journey["dependent_event_requests"]):
        for opp in dict.fromkeys(shared_unit_opp[uid] for uid in q["consumer_unit_ids"] if uid in shared_unit_opp):
            shared_requests[opp].append(q["request_id"])
    for opp,members in shared_bindings.items():
        task("RECONCILE_G3_SHARED_OPPORTUNITY_ALLOCATION",dict(project_id=plan["project_id"],
            opportunity_id=opp,currency=plan["currency"],cutoff=plan["cutoff"],source_revision=plan["g3_revision"],
            binding_members=members,source_request_ids=shared_requests[opp],
            review_request_fingerprint=plan["review_request_fingerprint"],
            money_review_fingerprint=money["money_review_fingerprint"],
            journey_review_fingerprint=journey["journey_review_fingerprint"],
            record_review_fingerprint=proposed["record_review_fingerprint"],allocation_authenticated=False),
            [member["unit_id"] for member in members],
            "G3 owner independently reconcile exact source rows, bindings and allocations across every preassigned "
            "unit sharing this opportunity. Include non-sales, failures, missing records, held/unallocated amounts "
            "and all obligations; do not treat a shared opportunity or absent row as proof of any unit outcome "
            "or zero cost, and allocate each relevant amount only once.")
    total_review=None
    eligible=[u["unit_id"] for u in plan["units"]]
    if project_commitments is not None:
        for r in project_commitments["row_reviews"]:
            if r["status"]!="DUPLICATE_SCOPED_COMMITMENT":
                task("RECONCILE_PROJECT_COMMITMENT_SCOPE",dict(row_id=r["row_id"],row_fingerprint=r["row_fingerprint"],
                    status=r["status"],project_commitment_review_fingerprint=project_commitments["project_commitment_review_fingerprint"]),
                    eligible,"G3 owner reconcile exact project commitment scope and history including non-sales and failures. "
                    "A current HELD, SETTLED or RELEASED label is not historical liability or unit allocation.")
    project_zero_hold=False
    if row_review is not None:
        for r in row_review["row_reviews"]:
            if r["status"]=="DUPLICATE_SCOPED_ROW":continue
            if _ZERO_NATIVE_AMOUNT_FLAG in r["flags"]:
                project_zero_hold=True
                task("RECONCILE_G3_ZERO_AMOUNT_ROW",dict(row_id=r["row_id"],kind=r["kind"],
                    row_fingerprint=r["row_fingerprint"],request_id=row_review["source_request_id"],
                    export_fingerprint=row_review["export_fingerprint"],opportunity_id=r["opportunity_id"],
                    amount_cents=0,occurred_at=r["occurred_at"],created_at=r["created_at"],flags=r["flags"],
                    status=r["status"],cutoff=plan["cutoff"],source_revision=plan["g3_revision"],
                    project_row_review_fingerprint=row_review["project_row_review_fingerprint"]),
                    eligible,"G3 owner reconcile the exact zero-amount project row and original scope. "
                    "Do not allocate it or infer the absence of eligible costs, commitments or other outcomes.")
            else:
                task("RECONCILE_PROJECT_COST_ROW_SCOPE",dict(row_id=r["row_id"],kind=r["kind"],
                    row_fingerprint=r["row_fingerprint"],status=r["status"],
                    project_row_review_fingerprint=row_review["project_row_review_fingerprint"]),eligible,
                    "Independently reconcile this exact project row and scope; allocate any eligible portion once, "
                    "including no-sales and failures. No attribution or exclusion by opportunity identity alone.")
    project_total_history_task_id=None
    if project_total_export is not None:
        total_review=_review_project_cost_total(plan,coverage,money,project_total_export,row_review)
        contradictions=contradictions or total_review["asserted_context_contradiction"]
        if total_review.get("history_review_reasons"):
            # One exact native source prerequisite for all affected kinds.
            # Retain the independent kind questions, including absent kinds;
            # neither a claimed complete export nor absence establishes zero.
            q=coverage["project_total_request"]
            task("RECONCILE_G3_PROJECT_TOTAL_HISTORY",dict(
                source_request_id=q["request_id"],source_function=q["function"],source_revision=q["revision"],
                source_blob=q["blob"],export_fingerprint=total_review["export_fingerprint"],
                project_id=plan["project_id"],currency=plan["currency"],cutoff=plan["cutoff"],
                captured_at=total_review["captured_at"],claimed_complete_as_of=total_review["claimed_complete_as_of"],
                history_review_reasons=total_review["history_review_reasons"],
                supplied_project_cost_kinds=total_review["supplied_project_cost_kinds"],
                missing_project_cost_kinds=total_review["missing_project_cost_kinds"],
                project_total_review_fingerprint=total_review["project_total_review_fingerprint"]),
                eligible,"G3 owner reconcile the exact aggregate history through cutoff once for all affected kinds; "
                "independently establish completeness and resolve omitted categories rather than treating them as zero. "
                "No unit allocation, incurred amount or receipt is proven.")
            project_total_history_task_id=tasks[-1]["task_id"]
        for kind,check in total_review["kind_reviews"].items():
            status=check.get("visible_context_status",check["status"])
            if status not in ("RAW_TOTALS_MATCH_NOT_COST_COMPLETENESS","VISIBLE_RAW_TOTALS_MATCH_NOT_COST_COMPLETENESS"):
                scope=dict(kind=kind,status=status,project_total_review_fingerprint=total_review["project_total_review_fingerprint"])
                if project_total_history_task_id is not None:scope["source_history_task_id"]=project_total_history_task_id
                task("REVIEW_G3_PROJECT_TOTAL_SCOPE",scope,eligible,
                    "Review exact supplied aggregate and raw scoped row context with G3; differences are unresolved "
                    "project scope, never automatic incurred cost or cleared cash.")
    shared_scope=dict(project_id=plan["project_id"],currency=plan["currency"],cutoff=plan["cutoff"],owner_coverage=coverage)
    if project_total_history_task_id is not None:shared_scope["source_history_task_id"]=project_total_history_task_id
    task("RECONCILE_PROJECT_SHARED_COSTS",shared_scope,eligible,
        "Independently reconcile project-wide/unattributed cost and commitment scope, including non-sales and failures. "
        "Project totals are not eligible-unit allocations; a bounded row sample or scoped commitment projection "
        "cannot establish complete historical costs. Allocate each actual relevant amount once, preserve unknowns, "
        "and exclude unrelated costs only with evidence.")
    exposure=None;exposure_refs=[]
    if exposure_records is not _EXPOSURE_NOT_SUPPLIED:
        from execution_workbench_exposure import review as review_exposure
        exposure=review_exposure(packet,experiment,cohort,exposure_records,observed_through=experiment["closes_at"])
        exposure_refs=_review_g3_exposure_references(exposure,money,records,g3_scope)
        exposure_fp=exposure["exposure_review_fingerprint"]
        by_unit=defaultdict(list)
        for entry in exposure["review_tasks"]:by_unit[entry["unit_id"]].append(entry)
        for unit,entries in by_unit.items():
            task("RECONCILE_G3_EXPOSURE_CONTEXT",dict(exposure_review_fingerprint=exposure_fp,
                record_fingerprint=entries[0]["record_fingerprint"],original_exposure_task_ids=[x["task_id"] for x in entries],
                reasons=[x["reason"] for x in entries]),[unit],
                "Independently review original supplied exposure/absence/context for the exact assigned unit; "
                "never reassign units or infer actual exposure from attempts or missing history.")
        for ref in exposure_refs:
            if ref["status"]=="FOREIGN_UNIT_EXPOSURE_OUTCOME_OR_ALLOCATION_REFERENCE":contradictions=True
            consumers=list(dict.fromkeys([ref["unit_id"],*(x["unit_id"] for x in ref["linked_contexts"])]))
            task("RECONCILE_G3_EXPOSURE_REFERENCE_SCOPE",dict(exposure_review_fingerprint=exposure_fp,
                reference_review_fingerprint=_fingerprint(ref),status=ref["status"],receipt_id=ref["receipt_id"]),consumers,
                "Reconcile original shared or cross-unit receipt references; a reused assertion is not independent corroboration. "
                "Do not attribute a unique outcome or allocated-cost receipt to a different eligible unit.")
        task("INDEPENDENT_G3_EXPOSURE_REVIEW",dict(exposure_review_fingerprint=exposure_fp,
            assignment_authenticated=False,actual_exposure_authenticated=False),eligible,
            "Independently verify complete actual assignment, exposure, timing and provenance for every eligible unit. "
            "Cash arithmetic remains descriptive by original assignment and cannot prove causal superiority.")
    partial_hold=False;partial_refs=[]
    history_reference_index=_partial_g3_reference_index(money,g3_scope,exposure) if outcome_history is not None else None
    if partial_review is not None:
        partial_hold=partial_review["review_route"]=="RECONCILE_PARTIAL_OUTCOME_CONTEXT" or any(
            a["status"] in ("CONTEXT_EXCEEDS_PARTIAL_DECLARATION","NOT_EXACT_CENTS_FOR_G3_CONTEXT")
            for field in partial_money for a in field["assertions"])
        partial_refs=_partial_g3_reference_reviews(partial_review,money,g3_scope,exposure,
            context_index=history_reference_index) if partial_units else []
        partial_money_links={(f["unit_id"],f["field"]):_fingerprint(f) for f in partial_money}
        for entry in partial_review["review_tasks"]:
            consumers=entry["consumer_unit_ids"]
            if (entry["action"]=="VERIFY_WHOLE_RECORD_COMPLETENESS" or
                    not any(uid in partial_units for uid in consumers)):
                # Whole record completion uses the existing G3 task;
                # leave no-observation tasks for entirely absent units.
                continue
            selected=entry["scope"].get("fields",[])
            money_refs=[partial_money_links[(uid,field)] for uid in consumers for field in selected
                        if (uid,field) in partial_money_links]
            task("REVIEW_G3_PARTIAL_OUTCOME_CONTEXT",dict(
                partial_outcome_review_fingerprint=partial_review["partial_outcome_review_fingerprint"],
                original_partial_task_id=entry["task_id"],original_scope_fingerprint=_fingerprint(entry["scope"]),
                original_action=entry["action"],partial_money_field_review_fingerprints=money_refs),consumers,
                "Review exact original partial field assertions, unknowns, timing, and receipt scope with G3. "
                "Reconcile supplied native monetary context without converting partial assertions into complete records.")
        for ref in partial_refs:
            if ref["status"]=="FOREIGN_UNIT_PARTIAL_ALLOCATION_OR_EXPOSURE_REFERENCE":contradictions=True
            consumers=list(dict.fromkeys([ref["unit_id"],*(c["unit_id"] for c in ref["linked_contexts"])]))
            task("RECONCILE_G3_PARTIAL_REFERENCE_SCOPE",dict(
                partial_outcome_review_fingerprint=partial_review["partial_outcome_review_fingerprint"],
                reference_review_fingerprint=_fingerprint(ref),receipt_id=ref["receipt_id"],status=ref["status"]),consumers,
                "Independently reconcile exact allocation, exposure or binding context and partial assertion references. "
                "No attribution or independent corroboration is inferred from a shared reference.")
    transition_hold=False;prior_outcome_refs=[]
    if outcome_transition is not None:
        transition_hold=outcome_transition["retained_reconciliation_required"]
        transition_fp=outcome_transition["partial_outcome_transition_fingerprint"]
        for entry in outcome_transition["review_tasks"]:
            task("REVIEW_G3_RETAINED_OUTCOME_TRANSITION",dict(
                outcome_transition_fingerprint=transition_fp,original_transition_task_id=entry["task_id"],
                original_scope_fingerprint=_fingerprint(entry["scope"]),original_action=entry["action"]),
                entry["consumer_unit_ids"],
                "Independently reconcile exact retained prior and current outcome assertions and original receipt history; "
                "a later complete record cannot erase conflicting or missing previous evidence.")
        prior_partial=outcome_transition["prior_review"]
        if prior_partial["partial_record_count"] or prior_partial["complete_record_count"]:
            # New G3 allocation/exposure context may reference an earlier
            # partial assertion no longer in the current complete row. Keep
            # that historical ownership visible and never auto-reassign it.
            prior_outcome_refs=_partial_g3_reference_reviews(prior_partial,money,g3_scope,exposure,
                prior_complete_records=prior_outcome_context["prior_complete_records"],current_complete_records=records)
            current_ref_ids={_fingerprint(r) for r in partial_refs}
            for ref in prior_outcome_refs:
                ref_fp=_fingerprint(ref)
                if ref["status"] in ("FOREIGN_UNIT_PARTIAL_ALLOCATION_OR_EXPOSURE_REFERENCE",
                                     "FOREIGN_UNIT_RETAINED_COMPLETE_ALLOCATION_OR_EXPOSURE_REFERENCE"):contradictions=True
                if ref_fp in current_ref_ids:continue
                consumers=list(dict.fromkeys([ref["unit_id"],*(c["unit_id"] for c in ref["linked_contexts"])]))
                task("RECONCILE_G3_RETAINED_OUTCOME_REFERENCE_SCOPE",dict(outcome_transition_fingerprint=transition_fp,
                    reference_review_fingerprint=ref_fp,receipt_id=ref["receipt_id"],status=ref["status"]),consumers,
                    "Reconcile retained prior outcome receipt scope against current allocation, exposure or binding context. "
                    "No attribution or independent corroboration inferred from shared references.")
    history_hold=False;history_task_links=[];history_ref_groups={}
    if outcome_history is not None:
        history_hold=outcome_history["retained_reconciliation_required"]
        history_fp=outcome_history["history_review_fingerprint"]
        # Existing G3 tasks already cover current original partial review
        # tasks and missing complete row obligations. Link exact equivalents
        # instead of asking the reviewer to do the same work again.
        current_partial_tasks={t["scope"]["original_partial_task_id"]:t["task_id"] for t in tasks
                               if "original_partial_task_id" in t["scope"]}
        current_completion_tasks={t["scope"]["unit_id"]:t["task_id"] for t in tasks
                                  if t["action"]=="COMPLETE_ELIGIBLE_UNIT_RECORD"}
        current_position=len(outcome_history["snapshot_order"])-1
        stable_work_by_task={tid:w["stable_scope_work_id"] for w in outcome_history.get("stable_work_index",{}).get("work_items",[])
                             for tid in w["history_task_ids"]}
        for entry in outcome_history["review_tasks"]:
            scope=entry["scope"];reused=None
            if scope.get("source_kind")=="SNAPSHOT":
                reused=current_partial_tasks.get(scope["original_task_id"])
                if (reused is None and scope["original_action"] in
                        ("VERIFY_WHOLE_RECORD_COMPLETENESS","COMPLETE_MISSING_OR_UNRESOLVED_FIELDS")
                        and any(x["snapshot_position"]==current_position for x in scope["occurrences"])
                        and len(entry["consumer_unit_ids"])==1):
                    uid=entry["consumer_unit_ids"][0]
                    # An entirely absent row needs one whole-record task,
                    # which already covers every absent field. A genuine
                    # partial-row field task must preserve its exact mapping.
                    if scope["original_action"]=="VERIFY_WHOLE_RECORD_COMPLETENESS" or uid not in partial_units:
                        reused=current_completion_tasks.get(uid)
            if reused is None:
                task("REVIEW_G3_OUTCOME_HISTORY_TASK",dict(outcome_history_review_fingerprint=history_fp,
                    original_history_task_id=entry["task_id"],original_scope_fingerprint=_fingerprint(scope),
                    original_action=entry["action"]),entry["consumer_unit_ids"],
                    "Independently reconcile exact retained history and original scope; a later record cannot clear earlier unresolved evidence.")
                link=tasks[-1]["task_id"];disposition="ADDED_HISTORY_TASK"
            else:link=reused;disposition="REUSED_CURRENT_TASK"
            linked=dict(history_task_id=entry["task_id"],g3_task_id=link,disposition=disposition)
            if entry["task_id"] in stable_work_by_task:
                linked["stable_scope_work_id"]=stable_work_by_task[entry["task_id"]]
            history_task_links.append(linked)
        current_ref_tasks={t["scope"]["reference_review_fingerprint"]:t["task_id"] for t in tasks
                           if t["action"]=="RECONCILE_G3_PARTIAL_REFERENCE_SCOPE"}
        # Review each unique prior snapshot against ONE native context index.
        # Group variants of the same receipt/unit/scope together, retaining
        # exact per-snapshot contexts and reusing any identical current task.
        for sid in dict.fromkeys(outcome_history["snapshot_order"][:-1]):
            snapshot=outcome_history["snapshot_records"][sid]
            historical=_partial_g3_reference_reviews(snapshot["review"],money,g3_scope,exposure,
                prior_complete_records=snapshot["complete_records"],current_complete_records=records,
                context_index=history_reference_index)
            for ref in historical:
                key=(ref["receipt_id"],ref["unit_id"],ref["status"])
                group=history_ref_groups.setdefault(key,dict(receipt_id=key[0],unit_id=key[1],status=key[2],variants={}))
                fp=_fingerprint(ref)
                item=group["variants"].setdefault(fp,dict(reference_review_fingerprint=fp,reference_review=ref,
                    prior_snapshot_ids=[],reused_current_task_id=current_ref_tasks.get(fp)))
                item["prior_snapshot_ids"].append(sid)
                if ref["status"] in ("FOREIGN_UNIT_PARTIAL_ALLOCATION_OR_EXPOSURE_REFERENCE",
                                     "FOREIGN_UNIT_RETAINED_COMPLETE_ALLOCATION_OR_EXPOSURE_REFERENCE"):contradictions=True
        for group in history_ref_groups.values():
            group["variants"]=list(group["variants"].values())
            unresolved=[v for v in group["variants"] if v["reused_current_task_id"] is None]
            if not unresolved:continue
            consumers=list(dict.fromkeys([group["unit_id"],*(c["unit_id"] for v in unresolved
                              for c in v["reference_review"]["linked_contexts"])]))
            task("RECONCILE_G3_OUTCOME_HISTORY_REFERENCE_SCOPE",dict(outcome_history_review_fingerprint=history_fp,
                reference_group_fingerprint=_fingerprint(group),receipt_id=group["receipt_id"],status=group["status"],
                additional_reference_review_fingerprints=[v["reference_review_fingerprint"] for v in unresolved]),consumers,
                "Reconcile historical-only native reference context once for this exact receipt and unit; no receipt authentication inferred.")
    allocation_hold=False
    if allocation_review is not None:
        allocation_hold=not allocation_review["assignment_content_matches"]
        all_allocation_units=[u["unit_id"] for u in allocation_review["unit_reviews"]]
        for entry in allocation_review["review_tasks"]:
            unit=entry["scope"].get("unit_id")
            task("INDEPENDENT_G3_ASSIGNMENT_REVIEW" if entry["reason"]=="INDEPENDENT_ASSIGNMENT_REVIEW_REQUIRED"
                else "RECONCILE_G3_RECORDED_ASSIGNMENT_CONTEXT",
                dict(recorded_assignment_review_fingerprint=allocation_review["recorded_assignment_review_fingerprint"],
                     original_allocation_task_id=entry["task_id"],reason=entry["reason"],
                     original_scope_fingerprint=_fingerprint(entry["scope"])),
                [unit] if unit is not None else all_allocation_units,
                "Independently reconcile exact committed and recorded assertions, including missing committed and "
                "uncommitted recorded units. Do not relabel the recorded cohort, exclude any unit, or infer real assignment.")
    # Every original independent evidence requirement retained in proposed review;
    # a comparison is merely conditional diagnostics even if all supplied links match.
    route=("RECONCILE_CROSS_SOURCE_CONTRADICTIONS" if contradictions else
           "RECONCILE_RECORDED_ASSIGNMENT_DIFFERENCES" if allocation_hold else
           "RECONCILE_PARTIAL_OUTCOME_CONTEXT" if partial_hold and proposed["review_route"]=="COMPLETE_ALL_ELIGIBLE_UNIT_RECORDS" else
           "RECONCILE_RETAINED_OUTCOME_HISTORY" if history_hold and proposed["review_route"] in
               ("COMPLETE_ALL_ELIGIBLE_UNIT_RECORDS","INDEPENDENT_COMPLETE_OUTCOME_REVIEW_REQUIRED") else
           "RECONCILE_RETAINED_OUTCOME_DIFFERENCES" if transition_hold and proposed["review_route"] in
               ("COMPLETE_ALL_ELIGIBLE_UNIT_RECORDS","INDEPENDENT_COMPLETE_OUTCOME_REVIEW_REQUIRED")
           else "RECONCILE_G3_ZERO_AMOUNT_ROW" if project_zero_hold and
               proposed["review_route"]=="INDEPENDENT_COMPLETE_OUTCOME_REVIEW_REQUIRED"
           else proposed["review_route"])
    out=dict(protocol="goal5_g3_cohort_evidence_review_v1",design_fingerprint=cohort["design_fingerprint"],
        source_requests=plan["source_requests"]+journey["dependent_event_requests"],
        money_review=money,journey_review=journey,record_review=proposed,reference_reviews=references,review_tasks=tasks,
        review_route=route,conditional_comparison=None if contradictions or allocation_hold or partial_hold or transition_hold or history_hold or project_zero_hold else proposed["conditional_comparison"],
        actual_receipts_authenticated=False,assignment_authenticated=False,best_proven=False,commercial_failure_attributed=False,
        execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Combined data is supplied context; even exact G3 joins are not actual receipts or independent superiority. Top-level comparison is the consolidated hold decision; nested record-only arithmetic is diagnostic and cannot override it. No unauthorized reads, external actions or invented obligation closure.")
    if allocation_review is not None:out["allocation_review"]=allocation_review
    if outcome_transition is not None:
        out["outcome_transition_review"]=outcome_transition
        out["prior_outcome_reference_reviews"]=prior_outcome_refs
    if outcome_history is not None:
        out["outcome_history_review"]=outcome_history
        out["outcome_history_task_links"]=history_task_links
        out["outcome_history_reference_reviews"]=list(history_ref_groups.values())
    if partial_review is not None:
        # Current partial output is a convenient view, not a mutable alias to
        # the retained exact history review and its stored fingerprint.
        if outcome_history is not None:
            from copy import deepcopy
            out["partial_outcome_review"]=deepcopy(partial_review)
        else:out["partial_outcome_review"]=partial_review
        out["partial_money_field_reviews"]=partial_money
        out["partial_receipt_reference_reviews"]=partial_refs
    if exposure is not None:
        out["exposure_review"]=exposure
        out["exposure_receipt_reference_reviews"]=exposure_refs
        out["actual_exposure_authenticated"]=False
    if balance_fee_groups:out["invoice_balance_reference_fee_groups"]=list(balance_fee_groups.values())
    if refund_identity_review_groups:out["refund_request_identity_review_groups"]=list(refund_identity_review_groups.values())
    if nonrefund_identity_review_groups:out["fulfillment_request_identity_review_groups"]=list(nonrefund_identity_review_groups.values())
    if total_review is not None:out["project_cost_total_review"]=total_review
    if row_review is not None:out["project_cost_row_review"]=row_review
    if project_commitments is not None:out["project_commitment_review"]=project_commitments
    if include_guardrail_sensitivity:
        # Only the already checked *consolidated* full population can supply
        # arithmetic; nested record-only arithmetic never overrides a hold.
        comparison=out["conditional_comparison"]
        diagnostic=None;advisories=[]
        if comparison is not None:
            from execution_workbench_cohort import _guardrail_sensitivity_from_checked_comparison,_OUTCOME_RECOVERY_FIELDS
            diagnostic=_guardrail_sensitivity_from_checked_comparison(comparison,records)
            statuses={m["metric"]:m["status"] for m in diagnostic["metrics"]}
            independent={t["scope"]["unit_id"]:t for t in tasks
                         if t["action"]=="INDEPENDENT_ALL_REQUIREMENTS_REVIEW"}
            for row in records:
                fields=[]
                for field,unknown,affected,_ in _OUTCOME_RECOVERY_FIELDS:
                    if row[field]!=unknown:continue
                    fields.append(dict(field=field,declared_value=unknown,
                        affected_metric_statuses=[dict(metric=m,status=statuses[m]) for m in affected],
                        affects_compliance_gate=field=="compliance"))
                if fields:
                    original=independent[row["unit_id"]]
                    advisories.append(dict(task_id=original["task_id"],unit_id=row["unit_id"],
                        unresolved_fields=fields,all_original_review_required=True))
        out["guardrail_sensitivity_review"]=dict(protocol="goal5_g3_consolidated_guardrail_sensitivity_v1",
            status="HELD" if comparison is None else "CONDITIONAL_DIAGNOSTIC_ONLY",
            holds=["CONSOLIDATED_G3_COMPARISON_HELD"] if comparison is None else [],
            consolidated_review_route=route,design_fingerprint=cohort["design_fingerprint"],
            consolidated_comparison_fingerprint=None if comparison is None else _fingerprint(comparison),
            diagnostic=diagnostic,task_metric_advisories=advisories,
            actual_receipts_authenticated=False,assignment_authenticated=False,best_proven=False,
            execution_authorized=False,authority=NOT_AUTHORIZED,
            limitation="Global marginal metric status is context for the existing task, not the individual task's causal "
                       "decision value or permission to skip it. Compliance unknown has no metric tolerance. No task "
                       "identity, hold, outcome, source requirement or review order is changed; held consolidated "
                       "comparisons cannot emit diagnostic arithmetic. No independent evidence or superiority.")
    if include_practical_margin_diagnostic:
        # The consolidated comparison, never nested record-only arithmetic,
        # is the upstream gate. Order-only allocation drift also holds the
        # conditional randomization diagnostic (same as standalone).
        comparison=out["conditional_comparison"];holds=[]
        if comparison is None:holds.append("CONSOLIDATED_G3_COMPARISON_HELD")
        if allocation_review is None:holds.append("EXPLICIT_ALLOCATION_CONTEXT_REQUIRED")
        elif not allocation_review["recorded_design_exact"]:holds.append("RECORDED_ASSIGNMENT_REVIEW_REQUIRED")
        diagnostic=None
        if not holds:
            from execution_workbench_paired_inference import _margin_diagnostic,_paired_deltas_from_checked_comparison
            deltas=_paired_deltas_from_checked_comparison(comparison,cohort)
            diagnostic=_margin_diagnostic(deltas,cohort,allocation_review)
            if diagnostic["conditional_randomization_distribution"] is None:holds.append(diagnostic["status"])
        out["practical_margin_review"]=dict(protocol="goal5_g3_consolidated_practical_margin_review_v1",
            status="HELD" if holds else "CONDITIONAL_DIAGNOSTIC_ONLY",holds=holds,
            consolidated_review_route=route,design_fingerprint=cohort["design_fingerprint"],
            consolidated_comparison_fingerprint=None if comparison is None else _fingerprint(comparison),
            allocation_review_fingerprint=None if allocation_review is None else allocation_review["recorded_assignment_review_fingerprint"],
            diagnostic=diagnostic,actual_receipts_authenticated=False,assignment_authenticated=False,
            statistical_superiority_proven=False,commercial_superiority_proven=False,best_proven=False,
            execution_authorized=False,authority=NOT_AUTHORIZED,
            limitation="Conditional sharp constant additive declared-margin diagnostic only, using the existing consolidated "
            "comparison and exact recorded allocation. Nested record-only arithmetic cannot override a hold. "
            "Missing source context and independent assignment, expense, outcome and guardrail review remain required. "
            "No average-effect confidence bound, significance decision, commercial superiority or authority.")
    return dict(out,cohort_evidence_review_fingerprint=_fingerprint(out))
