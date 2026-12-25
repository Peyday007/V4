"""Read-only evidence routing to inspected G3 owners, not a new authority.

Requests describe exact existing repository readers, but do not call them.
Bindings, references and any future imported projections are unverified.
G3/V5 currently has no independently authenticated matched-unit export.
"""
from collections import defaultdict
from execution_intelligence import NOT_AUTHORIZED,_fingerprint,_ids
from execution_workbench import _fields
from execution_workbench_cohort import validate_design

G3_REVISION="a004158d7d89fe751d052f36431b9e87d49eb1b7"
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
    "listCommitments":("server/repos/cashAuthority.ts","434a822428d28ac58b268381331508ebc672f309",
        "id projectId opportunityId amountCents currency state spentCents settledAt releasedAt createdAt updatedAt idempotencyKey"),
}
KINDS=("CUSTOMER_PAYMENT","SETTLEMENT","REFUND","COST","UNPAID_COMMITMENT","COMMITMENT_PAID",
       "COMMITMENT_RELEASED","RESERVE","RESERVE_RELEASE")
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


def prepare_g3_cohort_review(packet,experiment,cohort,g3_scope):
    validate_design(packet,experiment,cohort)
    if cohort.get("conversion_basis")!="GROSS_CUSTOMER_PAYMENT":
        raise ValueError("actual review requires predeclared gross-paid conversion; legacy proxy is diagnostic only")
    _fields(g3_scope,("project_id","bindings"))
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
        file,blob,fields=SOURCES[function]
        fields=fields.split()
        sensitive={f:f+"Sha256" for f in fields if f in ("verifiedReference","idempotencyKey","requestKey","recordedBy")}
        spec=dict(repository="Peyday007/V5",revision=G3_REVISION,path=file,blob=blob,function=function,args=args,
            cutoff=cutoff,project_id=project,currency=cohort["currency"],minimum_projection_fields=[sensitive.get(f,f) for f in fields],
            owner_side_sha256_fields=sensitive,owner_side_filter=owner_filter,temporal_requirement=temporal)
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
        experiment_fingerprint=experiment["experiment_fingerprint"],g3_revision=G3_REVISION,project_id=project,
        currency=cohort["currency"],cutoff=cutoff,units=units,source_requests=requests,
        source_request_links=sum(len(q["consumer_unit_ids"]) for q in requests),unique_source_requests=len(requests),
        shared_project_cost_allocation_required=True,context_only_existing_sources=[
            "offerExperiment.ts observeExperiment: aggregate sends/paid/complaints/accepted/commitment counts",
            "cash/journey/learning.ts recordOutcomes: versioned contact signal, agreement and opportunity-level learned amounts"],
        privacy="Owner-side minimum projection only; no messages, notes, customer names, addresses or credentials. Sensitive references remain with source owner; no reader called.",
        actual_receipts_authenticated=False,assignment_authenticated=False,best_proven=False,
        commercial_failure_attributed=False,execution_authorized=False,authority=NOT_AUTHORIZED)
    return dict(out,review_request_fingerprint=_fingerprint(out))
