"""Synthetic contract-bound G3 review inputs; no real event data or actions."""
import copy
import unittest
from test_execution_workbench_cohort import fixture, END
from execution_workbench_cohort import design


def setup():
    p,e,o,_=fixture()
    o["conversion_basis"]="GROSS_CUSTOMER_PAYMENT"
    d=design(p,e,**o)
    g3=dict(project_id="fixture-project",bindings=[
        dict(unit_id="c1",opportunity_id="opp-one",binding_receipt_id="bind-c1",contact_action_ids=["contact-c1"]),
        dict(unit_id="c2",opportunity_id="opp-one",binding_receipt_id="bind-c2",contact_action_ids=["contact-c2"]),
        dict(unit_id="v1",opportunity_id="opp-two",binding_receipt_id=None,contact_action_ids=[]),
    ])
    return p,e,o,d,g3


class G3ReviewTests(unittest.TestCase):
    def test_dedup_source_requests_without_assuming_unit_allocation(self):
        from execution_workbench_g3 import prepare_g3_cohort_review
        from execution_workbench_cli import dispatch
        p,e,o,d,g3=setup()
        r=prepare_g3_cohort_review(p,e,d,g3)
        units={u["unit_id"]:u for u in r["units"]}
        self.assertEqual(set(units),{"c1","c2","v1","v2"})
        self.assertEqual(units["c1"]["binding_status"],"SHARED_OPPORTUNITY_ALLOCATION_REQUIRED")
        self.assertEqual(units["c2"]["binding_status"],"SHARED_OPPORTUNITY_ALLOCATION_REQUIRED")
        self.assertEqual(units["v1"]["binding_status"],"UNVERIFIED_BINDING_RECEIPT_MISSING")
        self.assertEqual(units["v2"]["binding_status"],"G3_IDENTITY_MISSING")
        money=[q for q in r["source_requests"] if q["function"]=="entriesOfKinds"]
        self.assertEqual(len(money),2)
        shared=next(q for q in money if q["args"][0]["opportunityId"]=="opp-one")
        self.assertEqual(set(shared["consumer_unit_ids"]),{"c1","c2"})
        self.assertIn("SETTLEMENT",shared["args"][0]["kinds"])
        self.assertIn("CUSTOMER_PAYMENT",shared["args"][0]["kinds"])
        self.assertEqual(shared["args"][0]["currency"],"USD")
        self.assertEqual(shared["cutoff"],END)
        self.assertIn("verifiedReferenceSha256",shared["minimum_projection_fields"])
        self.assertNotIn("verifiedReference",shared["minimum_projection_fields"])
        self.assertEqual(shared["owner_side_sha256_fields"]["verifiedReference"],"verifiedReferenceSha256")
        self.assertTrue(all(x["status"]=="REQUIRED_UNVERIFIED" for u in units.values() for x in u["requirements"]))
        self.assertEqual(len([q for q in r["source_requests"] if q["function"]=="listCommitments"]),1)
        self.assertFalse(r["actual_receipts_authenticated"]);self.assertFalse(r["execution_authorized"])
        self.assertTrue(r["shared_project_cost_allocation_required"])
        self.assertEqual(dispatch(dict(operation="prepare_g3_cohort_review",packet=p,experiment=e,design=d,g3_scope=g3)),r)

    def test_wrong_scope_legacy_or_conflicting_action_bindings_rejected(self):
        from execution_workbench_g3 import prepare_g3_cohort_review
        p,e,o,d,g3=setup()
        for mutate in ("unknown_unit","duplicate_unit","duplicate_contact","duplicate_receipt","contact_without_opp"):
            s=copy.deepcopy(g3)
            if mutate=="unknown_unit":s["bindings"][0]["unit_id"]="outside"
            if mutate=="duplicate_unit":s["bindings"].append(s["bindings"][0])
            if mutate=="duplicate_contact":s["bindings"][1]["contact_action_ids"]=["contact-c1"]
            if mutate=="duplicate_receipt":s["bindings"][1]["binding_receipt_id"]="bind-c1"
            if mutate=="contact_without_opp":s["bindings"][0]["opportunity_id"]=None
            with self.subTest(mutate=mutate),self.assertRaises(ValueError):prepare_g3_cohort_review(p,e,d,s)
        old=design(p,e,**{k:v for k,v in o.items() if k!="conversion_basis"})
        with self.assertRaises(ValueError):prepare_g3_cohort_review(p,e,old,g3)
        changed=copy.deepcopy(d);changed["currency"]="EUR"
        with self.assertRaises(ValueError):prepare_g3_cohort_review(p,e,changed,g3)
        blank=prepare_g3_cohort_review(p,e,d,dict(project_id="fixture-project",bindings=[]))
        self.assertEqual(blank["source_requests"],[])
        self.assertEqual(len(blank["units"]),4)
        self.assertTrue(all(u["binding_status"]=="G3_IDENTITY_MISSING" for u in blank["units"]))


def money_row(row_id,kind,amount,*,opp="opp-one",ref=None,occurred="2026-12-26T12:00:00Z",
              created="2026-12-26T12:00:01Z",available=None,key=None):
    from execution_intelligence import _fingerprint
    return dict(id=row_id,projectId="fixture-project",opportunityId=opp,commitmentId=None,
        idempotencyKeySha256=_fingerprint(key or row_id),payloadFingerprint=_fingerprint([row_id,kind,amount]),
        kind=kind,amountCents=amount,currency="USD",verifiedReferenceSha256=_fingerprint(ref) if ref else None,
        fundsAvailableAt=available,occurredAt=occurred,createdAt=created,recordedBySha256=_fingerprint("fixture-actor"))


def money_export(request,rows,complete=True):
    from execution_intelligence import _fingerprint
    payload=dict(request_id=request["request_id"],source_revision=request["revision"],source_blob=request["blob"],
        captured_at="2027-01-02T12:00:00Z",cutoff=request["cutoff"],claimed_complete_history=complete,rows=rows)
    return dict(payload,export_fingerprint=_fingerprint(payload))


def alloc(row,unit,cents):
    return dict(row_id=row,unit_id=unit,amount_cents=cents,allocation_receipt_id="alloc-"+row+"-"+unit)


class G3MoneyReviewTests(unittest.TestCase):
    def test_cutoff_and_allocation_preserve_incomplete_duplicate_or_late_context(self):
        from execution_workbench_g3 import prepare_g3_cohort_review,review_g3_money_exports
        from execution_workbench_cli import dispatch
        p,e,o,d,g3=setup();req=prepare_g3_cohort_review(p,e,d,g3)
        q=next(q for q in req["source_requests"] if q["function"]=="entriesOfKinds" and q["args"][0]["opportunityId"]=="opp-one")
        rows=[money_row("paid","CUSTOMER_PAYMENT",10000,ref="same-payment"),
              money_row("duplicate","CUSTOMER_PAYMENT",10000,ref="same-payment"),
              money_row("settled","SETTLEMENT",8000,ref="settlement-1",available="2026-12-26T12:00:02Z"),
              money_row("future-clear","SETTLEMENT",2000,ref="settlement-2",available="2027-01-03T00:00:00Z"),
              money_row("cost","COST",2000),
              money_row("late-refund","REFUND",500,created="2027-01-02T10:00:00Z"),
              money_row("future-event","COST",100,occurred="2027-01-02T07:00:00Z",created="2027-01-02T07:00:00Z")]
        export=money_export(q,rows)
        allocations=[alloc("paid","c1",10000),alloc("duplicate","c2",10000),alloc("settled","c1",8000),
                     alloc("future-clear","c1",2000),alloc("cost","c1",500),alloc("cost","c2",1000),
                     alloc("late-refund","c1",500)]
        r=review_g3_money_exports(p,e,d,g3,[export],allocations)
        a={x["row_id"]:x for x in r["row_reviews"]}
        self.assertIn("DUPLICATE_CUSTOMER_PAYMENT_REFERENCE",a["paid"]["flags"])
        self.assertIn("DUPLICATE_CUSTOMER_PAYMENT_REFERENCE",a["duplicate"]["flags"])
        self.assertEqual(a["settled"]["flags"],[])
        self.assertIn("CLEARANCE_AFTER_CUTOFF",a["future-clear"]["flags"])
        self.assertIn("LATE_RECORDED_CORRECTION_REVIEW",a["late-refund"]["flags"])
        self.assertIn("EVENT_AFTER_CUTOFF",a["future-event"]["flags"])
        self.assertEqual(a["cost"]["unallocated_cents"],500)
        by={u["unit_id"]:u for u in r["units"]}
        self.assertEqual(by["c1"]["context_allocated_cents"]["SETTLEMENT"],8000)
        self.assertEqual(by["c1"]["held_allocated_cents"]["SETTLEMENT"],2000)
        self.assertIsNone(by["c1"]["context_allocated_cents"]["CUSTOMER_PAYMENT"])
        self.assertEqual(by["c1"]["held_allocated_cents"]["CUSTOMER_PAYMENT"],10000)
        self.assertEqual(by["c2"]["context_allocated_cents"]["COST"],1000)
        self.assertIsNone(by["v1"]["context_allocated_cents"]["COST"])
        self.assertEqual(by["v1"]["source_status"],"EXPORT_MISSING")
        self.assertEqual(by["v2"]["source_status"],"G3_IDENTITY_MISSING")
        self.assertFalse(r["actual_receipts_authenticated"])
        self.assertFalse(r["cohort_records_ready"])
        self.assertTrue(r["shared_project_cost_allocation_required"])
        env=dict(operation="review_g3_money_exports",packet=p,experiment=e,design=d,g3_scope=g3,exports=[export],allocations=allocations)
        self.assertEqual(dispatch(env),r)

    def test_settlement_without_clearance_remains_held(self):
        from execution_workbench_g3 import prepare_g3_cohort_review,review_g3_money_exports
        p,e,o,d,g3=setup();req=prepare_g3_cohort_review(p,e,d,g3)
        q=next(q for q in req["source_requests"] if q["function"]=="entriesOfKinds" and q["args"][0]["opportunityId"]=="opp-one")
        r=review_g3_money_exports(p,e,d,g3,[money_export(q,[money_row("settled","SETTLEMENT",8000,ref="settlement-1")])],[alloc("settled","c1",8000)])
        self.assertIn("CLEARANCE_TIME_MISSING",r["row_reviews"][0]["flags"])
        unit=next(u for u in r["units"] if u["unit_id"]=="c1")
        self.assertIsNone(unit["context_allocated_cents"]["SETTLEMENT"])
        self.assertEqual(unit["held_allocated_cents"]["SETTLEMENT"],8000)

    def test_snapshot_and_row_binding_reject_wrong_scope_overallocation_or_mutation(self):
        from execution_workbench_g3 import prepare_g3_cohort_review,review_g3_money_exports
        p,e,o,d,g3=setup();req=prepare_g3_cohort_review(p,e,d,g3)
        q=next(q for q in req["source_requests"] if q["function"]=="entriesOfKinds" and q["args"][0]["opportunityId"]=="opp-one")
        row=money_row("c","COST",500)
        good=money_export(q,[row],complete=False)
        r=review_g3_money_exports(p,e,d,g3,[good],[])
        self.assertEqual(r["row_reviews"][0]["unallocated_cents"],500)
        self.assertEqual(r["units"][0]["source_status"],"PARTIAL_HISTORY_DECLARED")
        for bad in ([alloc("c","c1",501)],[alloc("c","c1",300),alloc("c","c2",300)],[alloc("c","v1",100)],
                    [alloc("unknown","c1",100)],[alloc("c","c1",100),alloc("c","c1",100)]):
            with self.assertRaises(ValueError):review_g3_money_exports(p,e,d,g3,[good],bad)
        for bad in (dict(good,claimed_complete_history=True),
                    money_export(q,[dict(row,opportunityId="opp-two")]),
                    money_export(q,[dict(row,currency="EUR")]),
                    money_export(q,[dict(row,verifiedReference="raw-private-id")]),
                    money_export(q,[dict(row,amountCents=-1)]),
                    money_export(q,[row,row])):
            with self.assertRaises(ValueError):review_g3_money_exports(p,e,d,g3,[bad],[])

    def test_cohort_record_review_holds_mismatch_and_never_promotes_matching_context(self):
        from execution_workbench_g3 import prepare_g3_cohort_review,review_g3_cohort_records
        from execution_workbench_cli import dispatch
        p,e,o,d,g3=setup();req=prepare_g3_cohort_review(p,e,d,g3)
        q=next(q for q in req["source_requests"] if q["function"]=="entriesOfKinds" and q["args"][0]["opportunityId"]=="opp-one")
        export=money_export(q,[money_row("c","COST",200)])
        allocations=[alloc("c","c1",200)]
        _,_,_,rows=fixture()
        rows=[dict(r,customer_payments=r["settled_receipts"]) for r in rows]
        partial=review_g3_cohort_records(p,e,d,g3,[export],allocations,rows[:1])
        c1=partial["unit_reviews"][0]
        self.assertEqual(c1["field_reviews"]["paid_costs"]["status"],"ALLOCATION_REFERENCE_NOT_IN_RECORD")
        self.assertEqual(c1["field_reviews"]["customer_payments"]["status"],"ZERO_NEEDS_INDEPENDENT_COMPLETENESS")
        self.assertEqual(partial["missing_record_unit_ids"],["c2","v1","v2"])
        self.assertIsNone(partial["conditional_comparison"])
        rows[0]["receipt_ids"].append("alloc-c-c1")
        matched=review_g3_cohort_records(p,e,d,g3,[export],allocations,rows)
        self.assertEqual(matched["unit_reviews"][0]["field_reviews"]["paid_costs"]["status"],"MATCHES_ASSERTED_CONTEXT_REVIEW_REQUIRED")
        self.assertEqual(matched["unit_reviews"][0]["field_reviews"]["unpaid_cost_commitments"]["status"],"G3_OBLIGATION_REVIEW_REQUIRED")
        self.assertIsNotNone(matched["conditional_comparison"])
        self.assertFalse(matched["actual_receipts_authenticated"]);self.assertFalse(matched["best_proven"])
        self.assertEqual(matched["review_route"],"INDEPENDENT_COMPLETE_OUTCOME_REVIEW_REQUIRED")
        mismatch=[dict(rows[0],paid_costs="1")]+rows[1:]
        r=review_g3_cohort_records(p,e,d,g3,[export],allocations,mismatch)
        self.assertEqual(r["unit_reviews"][0]["field_reviews"]["paid_costs"]["status"],"CONTEXT_EXCEEDS_DECLARATION")
        self.assertIsNone(r["conditional_comparison"])
        self.assertEqual(r["review_route"],"RECONCILE_SOURCE_CONTEXT_MISMATCH")
        env=dict(operation="review_g3_cohort_records",packet=p,experiment=e,design=d,g3_scope=g3,exports=[export],allocations=allocations,records=rows)
        self.assertEqual(dispatch(env),matched)
        for bad in ([dict(rows[0],paid_costs="1.001")], [dict(rows[0],unit_id="unknown")],
                    [dict(rows[0],arm="variant")], [rows[0],rows[0]]):
            with self.assertRaises(ValueError):review_g3_cohort_records(p,e,d,g3,[export],allocations,bad)


    def test_opt_in_g3_record_paired_diagnostics_preserve_record_holds(self):
        from execution_workbench_g3 import prepare_g3_cohort_review,review_g3_cohort_records
        from execution_workbench_cohort import compare
        from execution_workbench_cli import dispatch
        p,e,o,d,g3=setup();plan=prepare_g3_cohort_review(p,e,d,g3)
        q=next(q for q in plan["source_requests"] if q["function"]=="entriesOfKinds" and q["args"][0]["opportunityId"]=="opp-one")
        ex=money_export(q,[money_row("c","COST",200)])
        allocations=[alloc("c","c1",200)]
        _,_,_,rows=fixture();rows=[dict(r,customer_payments=r["settled_receipts"]) for r in rows]
        rows[0]["receipt_ids"].append("alloc-c-c1")
        args=(p,e,d,g3,[ex],allocations,rows)
        baseline=review_g3_cohort_records(*args)
        enabled=review_g3_cohort_records(*args,include_paired_diagnostics=True)
        self.assertEqual(enabled["conditional_comparison"],compare(p,e,d,rows,observed_through=END,include_paired_diagnostics=True))
        self.assertEqual(enabled["unit_reviews"],baseline["unit_reviews"])
        self.assertEqual(enabled["review_route"],baseline["review_route"])
        self.assertFalse(enabled["actual_receipts_authenticated"])
        self.assertEqual(review_g3_cohort_records(*args,include_paired_diagnostics=False),baseline)
        env=dict(operation="review_g3_cohort_records",packet=p,experiment=e,design=d,g3_scope=g3,exports=[ex],
                 allocations=allocations,records=rows,include_paired_diagnostics=True)
        self.assertEqual(dispatch(env),enabled)
        for bad in (rows[:1],[dict(rows[0],paid_costs="1"),*rows[1:]],
                    [dict(rows[0],receipt_ids=["out-c1"]),dict(rows[1],receipt_ids=["out-c2","alloc-c-c1"]),*rows[2:]]):
            original=review_g3_cohort_records(*args[:-1],bad)
            held=review_g3_cohort_records(*args[:-1],bad,include_paired_diagnostics=True)
            self.assertEqual(held,original)
            self.assertIsNone(held["conditional_comparison"])
        for bad in (1,"yes",None):
            with self.assertRaises(ValueError):
                review_g3_cohort_records(*args[:-1],rows[:1],include_paired_diagnostics=bad)


class G3JourneyReviewTests(unittest.TestCase):
    def test_exact_journey_projection_and_followup_requests(self):
        from execution_workbench_g3 import prepare_g3_cohort_review,review_g3_journey_exports
        from execution_workbench_cli import dispatch
        from execution_intelligence import _fingerprint
        p,e,o,d,g3=setup();plan=prepare_g3_cohort_review(p,e,d,g3)
        q={x["function"]:x for x in plan["source_requests"] if ("opp-one" in x["args"] or
            any(isinstance(a,dict) and a.get("opportunityId")=="opp-one" for a in x["args"]))}
        at="2026-12-26T12:00:00Z";later="2027-01-02T10:00:00Z"
        common=dict(projectId="fixture-project",opportunityId="opp-one",createdAt=at)
        action=dict(common,id="contact-c1",authorityId="authority",action="CONTACT_BUYER",performedBy="BRAIN",requestKeySha256=_fingerprint("act"))
        other=dict(action,id="contact-c2",action="ISSUE_INVOICE")
        obs=dict(common,id="obs",kind="BUYER_ACCEPTED",source="PROVIDER",amountCents=None,currency=None,observedAt=at,requestKeySha256=_fingerprint("obs"))
        agr=dict(common,id="agr",amountCents=5000,currency="USD",evidenceKind="WRITTEN_ACCEPTANCE",observationId="obs",
            state="RELEASED",updatedAt=later,releasedAt=later)
        inv=dict(common,id="inv",pipelineEntryId="pipeline",amountCents=5000,currency="USD",state="SETTLED",
            paymentEntryId="pay",settlementEntryId="settle",issuedAt=at,paidAt=at,settledAt=at,updatedAt=at)
        ful=dict(common,id="ful",agreementId="agr",kind="PERSON",updatedAt=at)
        exports=[money_export(q[k],rs) for k,rs in (("actionsFor",[action,other]),("observationsFor",[obs]),
            ("agreementsFor",[agr]),("listInvoices",[inv]),("fulfillmentsForOpportunity",[ful]))]
        review=review_g3_journey_exports(p,e,d,g3,exports,[])
        sources={r["row_id"]:r for r in review["row_reviews"]}
        self.assertIn("MUTABLE_STATE_AFTER_CUTOFF",sources["agr"]["flags"])
        self.assertIn("PROVIDER_LABEL_REQUIRES_G3_ACCEPTANCE_REVIEW",sources["obs"]["flags"])
        self.assertEqual(sources["obs"]["explicit_contact_unit_ids"],[])
        self.assertEqual(sources["contact-c1"]["explicit_contact_unit_ids"],["c1"])
        self.assertEqual(sources["contact-c2"]["explicit_contact_unit_ids"],[])
        self.assertIn("DECLARED_CONTACT_ID_NONCONTACT_ACTION",sources["contact-c2"]["flags"])
        self.assertIn("G3_OWNER_OBSERVATION_LINK_REVIEW_REQUIRED",sources["agr"]["flags"])
        self.assertEqual(len(review["dependent_event_requests"]),1)
        event_request=review["dependent_event_requests"][0]
        self.assertEqual(event_request["args"],["ful"]);self.assertEqual(event_request["consumer_unit_ids"],["c1","c2"])
        event=dict(common,id="delivery",fulfillmentId="ful",kind="DELIVERED",amountCents=None,refundKeySha256=None,
             recordedBySha256=_fingerprint("actor"),requestKeySha256=_fingerprint("delivery"))
        ex=money_export(event_request,[event])
        done=review_g3_journey_exports(p,e,d,g3,exports,[ex])
        self.assertEqual(done["event_reviews"][0]["row_id"],"delivery")
        self.assertEqual(done["event_reviews"][0]["candidate_unit_ids"],["c1","c2"])
        self.assertFalse(done["actual_receipts_authenticated"]);self.assertFalse(done["best_proven"])
        env=dict(operation="review_g3_journey_exports",packet=p,experiment=e,design=d,g3_scope=g3,exports=exports,event_exports=[ex])
        self.assertEqual(dispatch(env),done)
        for bad in (money_export(event_request,[dict(event,fulfillmentId="other")]),
                    money_export(event_request,[dict(event,kind="MADE_UP")]),
                    money_export(event_request,[dict(event,evidenceRef="private")])):
            with self.assertRaises(ValueError):review_g3_journey_exports(p,e,d,g3,exports,[bad])
        with self.assertRaises(ValueError):review_g3_journey_exports(p,e,d,g3,exports[:-1],[ex])

    def test_journey_scope_and_temporal_fail_closed(self):
        from execution_workbench_g3 import prepare_g3_cohort_review,review_g3_journey_exports
        from execution_intelligence import _fingerprint
        p,e,o,d,g3=setup();plan=prepare_g3_cohort_review(p,e,d,g3)
        q=next(q for q in plan["source_requests"] if q["function"]=="actionsFor" and q["args"]==["opp-one"])
        row=dict(id="contact-c1",projectId="fixture-project",opportunityId="opp-one",authorityId="authority",
            action="CONTACT_BUYER",performedBy="BRAIN",requestKeySha256=_fingerprint("act"),createdAt="2027-01-02T10:00:00Z")
        r=review_g3_journey_exports(p,e,d,g3,[money_export(q,[row])],[])
        self.assertIn("EVENT_AFTER_CUTOFF",r["row_reviews"][0]["flags"])
        self.assertEqual(r["row_reviews"][0]["explicit_contact_unit_ids"],[])
        self.assertEqual(r["unit_reviews"][-1]["binding_status"],"G3_IDENTITY_MISSING")
        for badrow in (dict(row,projectId="outside"),dict(row,opportunityId="opp-two"),dict(row,createdAt="2027-01-03T00:00:00Z"),
                       dict(row,requestKeySha256="raw-reference"),dict(row,detail="private")):
            with self.assertRaises(ValueError):review_g3_journey_exports(p,e,d,g3,[money_export(q,[badrow])],[])
        with self.assertRaises(ValueError):review_g3_journey_exports(p,e,d,g3,[money_export(q,[row,row])],[])

    def test_combined_evidence_review_routes_contradictory_links_before_comparison(self):
        from execution_workbench_g3 import prepare_g3_cohort_review,review_g3_cohort_evidence
        from execution_workbench_cli import dispatch
        p,e,o,d,g3=setup();plan=prepare_g3_cohort_review(p,e,d,g3)
        iq=next(q for q in plan["source_requests"] if q["function"]=="listInvoices" and q["args"][0]["opportunityId"]=="opp-one")
        mq=next(q for q in plan["source_requests"] if q["function"]=="entriesOfKinds" and q["args"][0]["opportunityId"]=="opp-one")
        at="2026-12-26T12:00:00Z"
        invoice=dict(id="inv",projectId="fixture-project",opportunityId="opp-one",pipelineEntryId="pipeline",
            amountCents=200,currency="USD",state="SETTLED",paymentEntryId="cost",settlementEntryId="not-exported",
            issuedAt=at,paidAt=at,settledAt=at,createdAt=at,updatedAt=at)
        cost=dict(money_row("cost","COST",200),commitmentId="held")
        ex=money_export(mq,[cost])
        _,_,_,rows=fixture();rows=[dict(r,customer_payments=r["settled_receipts"]) for r in rows]
        rows[0]["receipt_ids"].append("alloc-cost-c1")
        r=review_g3_cohort_evidence(p,e,d,g3,[ex],[alloc("cost","c1",200)],[money_export(iq,[invoice])],[],rows)
        links={(l["source_row_id"],l["target_row_id"]):l for l in r["reference_reviews"]}
        self.assertEqual(links["inv","cost"]["status"],"WRONG_LEDGER_KIND")
        self.assertEqual(links["inv","not-exported"]["status"],"TARGET_SOURCE_ROW_MISSING")
        self.assertEqual(links["cost","held"]["status"],"TARGET_SOURCE_ROW_MISSING")
        self.assertEqual(r["review_route"],"RECONCILE_CROSS_SOURCE_CONTRADICTIONS")
        self.assertIsNone(r["conditional_comparison"])
        self.assertTrue(any(t["action"]=="REQUEST_SOURCE_EXPORT" for t in r["review_tasks"]))
        self.assertTrue(any(t["action"]=="RECONCILE_CROSS_SOURCE_LINK" for t in r["review_tasks"]))
        self.assertFalse(r["best_proven"]);self.assertFalse(r["actual_receipts_authenticated"])
        env=dict(operation="review_g3_cohort_evidence",packet=p,experiment=e,design=d,g3_scope=g3,
            money_exports=[ex],allocations=[alloc("cost","c1",200)],journey_exports=[money_export(iq,[invoice])],event_exports=[],records=rows)
        self.assertEqual(dispatch(env),r)
        good=review_g3_cohort_evidence(p,e,d,g3,[ex],[alloc("cost","c1",200)],[],[],rows)
        self.assertIsNotNone(good["conditional_comparison"])
        self.assertEqual(good["review_route"],"INDEPENDENT_COMPLETE_OUTCOME_REVIEW_REQUIRED")
        self.assertFalse(good["actual_receipts_authenticated"])

    def test_opt_in_joined_paired_diagnostics_never_override_consolidated_hold(self):
        from execution_workbench_g3 import prepare_g3_cohort_review,review_g3_cohort_evidence
        from execution_workbench_cli import dispatch
        from execution_workbench_cohort import compare
        p,e,o,d,g3=setup();scope=prepare_g3_cohort_review(p,e,d,g3)
        iq=next(q for q in scope["source_requests"] if q["function"]=="listInvoices" and q["args"][0]["opportunityId"]=="opp-one")
        mq=next(q for q in scope["source_requests"] if q["function"]=="entriesOfKinds" and q["args"][0]["opportunityId"]=="opp-one")
        at="2026-12-26T12:00:00Z"
        invoice=dict(id="inv",projectId="fixture-project",opportunityId="opp-one",pipelineEntryId="pipeline",
            amountCents=200,currency="USD",state="SETTLED",paymentEntryId="cost",settlementEntryId="not-exported",
            issuedAt=at,paidAt=at,settledAt=at,createdAt=at,updatedAt=at)
        ex=money_export(mq,[money_row("cost","COST",200)])
        allocations=[alloc("cost","c1",200)]
        _,_,_,rows=fixture();rows=[dict(r,customer_payments=r["settled_receipts"]) for r in rows]
        rows[0]["receipt_ids"].append("alloc-cost-c1")
        args=(p,e,d,g3,[ex],allocations,[],[],rows)
        baseline=review_g3_cohort_evidence(*args)
        enabled=review_g3_cohort_evidence(*args,include_paired_diagnostics=True)
        self.assertEqual(enabled["conditional_comparison"],compare(p,e,d,rows,observed_through=END,include_paired_diagnostics=True))
        self.assertEqual(enabled["source_requests"],baseline["source_requests"])
        self.assertEqual(enabled["review_route"],baseline["review_route"])
        self.assertEqual(review_g3_cohort_evidence(*args,include_paired_diagnostics=False),baseline)
        self.assertFalse(enabled["best_proven"])
        held_args=(p,e,d,g3,[ex],allocations,[money_export(iq,[invoice])],[],rows)
        held=review_g3_cohort_evidence(*held_args,include_paired_diagnostics=True)
        self.assertEqual(held["review_route"],"RECONCILE_CROSS_SOURCE_CONTRADICTIONS")
        self.assertIsNone(held["conditional_comparison"])
        self.assertFalse(held["execution_authorized"])
        # Nested record-only conditional output is explicitly subordinate to the consolidated hold.
        nested=held["record_review"]["conditional_comparison"]
        self.assertFalse(nested["paired_diagnostics"]["actual_receipts_authenticated"])
        self.assertFalse(nested["paired_diagnostics"]["statistical_superiority_proven"])
        env=dict(operation="review_g3_cohort_evidence",packet=p,experiment=e,design=d,g3_scope=g3,
                 money_exports=[ex],allocations=allocations,journey_exports=[money_export(iq,[invoice])],
                 event_exports=[],records=rows,include_paired_diagnostics=True)
        self.assertEqual(dispatch(env),held)
        for bad in (1,"yes",None):
            with self.assertRaises(ValueError):
                review_g3_cohort_evidence(*held_args,include_paired_diagnostics=bad)


    def test_joined_exposure_context_preserves_full_population_and_prior_routes(self):
        from execution_workbench_g3 import review_g3_cohort_evidence
        from execution_workbench_exposure import review
        from execution_workbench_cli import dispatch
        from test_execution_workbench_exposure import ev,record
        p,e,o,d,g3=setup()
        _,_,_,rows=fixture();rows=[dict(r,customer_payments=r["settled_receipts"]) for r in rows]
        args=(p,e,d,g3,[],[],[],[],rows)
        baseline=review_g3_cohort_evidence(*args,include_paired_diagnostics=True)
        exposure=[record("c1",[ev("a","variant")]),record("c2",[ev("b","control","ATTEMPT_ONLY")])]
        joined=review_g3_cohort_evidence(*args,include_paired_diagnostics=True,exposure_records=exposure)
        self.assertEqual(joined["exposure_review"],review(p,e,d,exposure,observed_through=END))
        self.assertEqual(joined["conditional_comparison"],baseline["conditional_comparison"])
        self.assertEqual(joined["review_route"],baseline["review_route"])
        self.assertEqual(joined["source_requests"],baseline["source_requests"])
        self.assertEqual(joined["review_tasks"][:len(baseline["review_tasks"])],baseline["review_tasks"])
        self.assertEqual(joined["exposure_review"]["arms"]["control"]["eligible_count"],2)
        self.assertEqual(joined["exposure_review"]["arms"]["variant"]["missing_history_units"],2)
        self.assertFalse(joined["actual_exposure_authenticated"])
        self.assertFalse(joined["execution_authorized"])
        self.assertTrue(any(t["action"]=="RECONCILE_G3_EXPOSURE_CONTEXT" for t in joined["review_tasks"]))
        self.assertTrue(any(t["action"]=="INDEPENDENT_G3_EXPOSURE_REVIEW" for t in joined["review_tasks"]))
        env=dict(operation="review_g3_cohort_evidence",packet=p,experiment=e,design=d,g3_scope=g3,
            money_exports=[],allocations=[],journey_exports=[],event_exports=[],records=rows,
            include_paired_diagnostics=True,exposure_records=exposure)
        self.assertEqual(dispatch(env),joined)
        empty=review_g3_cohort_evidence(*args,exposure_records=[])
        self.assertEqual(sum(a["missing_history_units"] for a in empty["exposure_review"]["arms"].values()),4)
        for invalid in (None,True,{},[dict(exposure[0],unit_id="unknown")]):
            with self.assertRaises(ValueError):review_g3_cohort_evidence(*args,exposure_records=invalid)

    def test_cross_unit_exposure_outcome_or_allocation_reference_holds_joined_comparison(self):
        from execution_workbench_g3 import prepare_g3_cohort_review,review_g3_cohort_evidence
        from test_execution_workbench_exposure import ev,record
        p,e,o,d,g3=setup();plan=prepare_g3_cohort_review(p,e,d,g3)
        mq=next(q for q in plan["source_requests"] if q["function"]=="entriesOfKinds" and q["args"][0]["opportunityId"]=="opp-one")
        ex=money_export(mq,[money_row("cost","COST",200)])
        allocations=[alloc("cost","c1",200)]
        _,_,_,rows=fixture();rows=[dict(r,customer_payments=r["settled_receipts"]) for r in rows]
        rows[0]["receipt_ids"].append("alloc-cost-c1")
        args=(p,e,d,g3,[ex],allocations,[],[],rows)
        self.assertIsNotNone(review_g3_cohort_evidence(*args)["conditional_comparison"])
        same=review_g3_cohort_evidence(*args,exposure_records=[
            dict(record("c1",[]),receipt_ids=["alloc-cost-c1"])])
        self.assertIsNotNone(same["conditional_comparison"])
        item=same["exposure_receipt_reference_reviews"][0]
        self.assertEqual(item["status"],"SAME_UNIT_SHARED_CONTEXT_REVIEW")
        self.assertFalse(item["receipt_authenticated"])
        self.assertEqual({c["kind"] for c in item["linked_contexts"]},{"G3_ALLOCATION","OUTCOME_RECORD"})
        for exposure_ref in ("alloc-cost-c1",rows[0]["receipt_ids"][0]):
            crossed=review_g3_cohort_evidence(*args,exposure_records=[
                record("c2",[dict(ev("event","control"),receipt_ids=[exposure_ref])])])
            self.assertIsNone(crossed["conditional_comparison"])
            self.assertEqual(crossed["review_route"],"RECONCILE_CROSS_SOURCE_CONTRADICTIONS")
            item=crossed["exposure_receipt_reference_reviews"][0]
            self.assertEqual(item["status"],"FOREIGN_UNIT_EXPOSURE_OUTCOME_OR_ALLOCATION_REFERENCE")
            self.assertEqual(item["unit_id"],"c2")
            self.assertEqual({x["unit_id"] for x in item["linked_contexts"]},{"c1"})
            self.assertFalse(crossed["actual_receipts_authenticated"])
            self.assertTrue(any(t["action"]=="RECONCILE_G3_EXPOSURE_REFERENCE_SCOPE" for t in crossed["review_tasks"]))
        # A unique allocation receipt still owns one unit even if the
        # outcome record has not yet cited it.
        without_ref=copy.deepcopy(rows);without_ref[0]["receipt_ids"].remove("alloc-cost-c1")
        alloc_only=review_g3_cohort_evidence(*args[:-1],without_ref,exposure_records=[
            record("c2",[dict(ev("alloc-only","control"),receipt_ids=["alloc-cost-c1"])])])
        self.assertIsNone(alloc_only["conditional_comparison"])
        self.assertEqual({c["kind"] for c in alloc_only["exposure_receipt_reference_reviews"][0]["linked_contexts"]},{"G3_ALLOCATION"})
        contextual=review_g3_cohort_evidence(*args,exposure_records=[
            record("c2",[dict(ev("bind","control"),receipt_ids=["bind-c1"])])])
        self.assertIsNotNone(contextual["conditional_comparison"])
        self.assertEqual(contextual["exposure_receipt_reference_reviews"][0]["status"],"FOREIGN_UNIT_BINDING_CONTEXT_REVIEW")
        original=copy.deepcopy(g3)
        contextual["exposure_receipt_reference_reviews"][0]["linked_contexts"][0]["binding"]["contact_action_ids"].append("mutated")
        self.assertEqual(g3,original)


    def test_joined_exposure_does_not_override_existing_cross_source_hold(self):
        from execution_workbench_g3 import prepare_g3_cohort_review,review_g3_cohort_evidence
        from test_execution_workbench_exposure import ev,record
        p,e,o,d,g3=setup();plan=prepare_g3_cohort_review(p,e,d,g3)
        iq=next(q for q in plan["source_requests"] if q["function"]=="listInvoices" and q["args"][0]["opportunityId"]=="opp-one")
        mq=next(q for q in plan["source_requests"] if q["function"]=="entriesOfKinds" and q["args"][0]["opportunityId"]=="opp-one")
        at="2026-12-26T12:00:00Z"
        invoice=dict(id="inv",projectId="fixture-project",opportunityId="opp-one",pipelineEntryId="pipeline",
            amountCents=200,currency="USD",state="SETTLED",paymentEntryId="cost",settlementEntryId="not-exported",
            issuedAt=at,paidAt=at,settledAt=at,createdAt=at,updatedAt=at)
        _,_,_,rows=fixture();rows=[dict(r,customer_payments=r["settled_receipts"]) for r in rows]
        args=(p,e,d,g3,[money_export(mq,[money_row("cost","COST",200)])],[alloc("cost","c1",200)],
              [money_export(iq,[invoice])],[],rows)
        exposure=[record(u["unit_id"],[ev(u["unit_id"],u["arm"])]) for u in d["assignments"]]
        baseline=review_g3_cohort_evidence(*args)
        joined=review_g3_cohort_evidence(*args,exposure_records=exposure)
        self.assertIsNone(joined["conditional_comparison"])
        self.assertEqual(joined["review_route"],baseline["review_route"])
        self.assertEqual(joined["reference_reviews"],baseline["reference_reviews"])
        self.assertEqual(joined["exposure_review"]["review_route"],"INDEPENDENT_EXPOSURE_REVIEW_REQUIRED")
        self.assertFalse(joined["best_proven"])


class G3AllocationContextTests(unittest.TestCase):
    def case(self):
        from execution_workbench_allocation import prepare,reveal
        from test_execution_workbench_allocation import SEED,DIGEST
        p,e,o,d,g3=setup()
        roster=[{k:v for k,v in r.items() if k!="arm"} for r in o["assignments"]]
        eopts={k:e[k] for k in ("lever","control","variant","starts_at","closes_at")}
        opts={k:v for k,v in o.items() if k!="assignments"}
        c=prepare(p,eopts,opts,roster,DIGEST)
        context=dict(commitment=c,seed_hex=SEED,expected_commitment_fingerprint=c["commitment_fingerprint"])
        a=reveal(p,c,SEED,c["commitment_fingerprint"])
        return p,a,g3,context

    def rows(self,d):
        original={r["unit_id"]:r for r in fixture()[3]}
        return [dict(original[r["unit_id"]],arm=r["arm"],customer_payments=original[r["unit_id"]]["settled_receipts"])
                for r in d["assignments"]]

    def test_joined_exact_and_order_only_allocation_review(self):
        from execution_workbench_g3 import review_g3_cohort_evidence
        from execution_workbench_allocation import review_recorded_assignment
        from execution_workbench_cli import dispatch
        from test_execution_workbench_allocation import recorded,SEED
        p,a,g3,context=self.case()
        for e,d in ((a["experiment"],a["design"]),recorded(p,a,reverse=True)):
            args=(p,e,d,g3,[],[],[],[],self.rows(d))
            ordinary=review_g3_cohort_evidence(*args,include_paired_diagnostics=True)
            out=review_g3_cohort_evidence(*args,include_paired_diagnostics=True,allocation_context=context)
            self.assertEqual(out["allocation_review"],review_recorded_assignment(p,context["commitment"],SEED,
                context["expected_commitment_fingerprint"],e,d))
            self.assertTrue(out["allocation_review"]["assignment_content_matches"])
            self.assertEqual(out["conditional_comparison"],ordinary["conditional_comparison"])
            self.assertEqual(out["review_route"],ordinary["review_route"])
            self.assertEqual(out["review_tasks"][:len(ordinary["review_tasks"])],ordinary["review_tasks"])
            self.assertFalse(out["assignment_authenticated"]);self.assertFalse(out["execution_authorized"])
            self.assertNotIn(SEED,str(out))
            env=dict(operation="review_g3_cohort_evidence",packet=p,experiment=e,design=d,g3_scope=g3,
                money_exports=[],allocations=[],journey_exports=[],event_exports=[],records=self.rows(d),
                include_paired_diagnostics=True,allocation_context=context)
            self.assertEqual(dispatch(env),out)
            nested_ids={t["task_id"] for t in out["allocation_review"]["review_tasks"]}
            self.assertEqual({t["scope"]["original_allocation_task_id"] for t in out["review_tasks"]
                              if "original_allocation_task_id" in t["scope"]},nested_ids)

    def test_changed_arms_hold_only_consolidated_comparison_and_preserve_prior_hold(self):
        from execution_workbench_g3 import review_g3_cohort_evidence,prepare_g3_cohort_review
        from test_execution_workbench_allocation import recorded
        from test_execution_workbench_exposure import record,ev
        p,a,g3,context=self.case()
        swapped=[dict(r,arm="control" if r["arm"]=="variant" else "variant") for r in a["design"]["assignments"]]
        e,d=recorded(p,a,assignments=swapped)
        rows=self.rows(d);args=(p,e,d,g3,[],[],[],[],rows)
        baseline=review_g3_cohort_evidence(*args,include_paired_diagnostics=True)
        out=review_g3_cohort_evidence(*args,include_paired_diagnostics=True,allocation_context=context)
        self.assertEqual(out["review_route"],"RECONCILE_RECORDED_ASSIGNMENT_DIFFERENCES")
        self.assertIsNone(out["conditional_comparison"])
        self.assertEqual(out["record_review"],baseline["record_review"])
        self.assertEqual(out["allocation_review"]["material_unit_difference_count"],4)
        self.assertFalse(out["best_proven"])
        own=next(r for r in rows if r["unit_id"]=="c1")
        crossed=[record("c2",[dict(ev("foreign","control"),receipt_ids=own["receipt_ids"])])]
        held=review_g3_cohort_evidence(*args,allocation_context=context,exposure_records=crossed)
        self.assertEqual(held["review_route"],"RECONCILE_CROSS_SOURCE_CONTRADICTIONS")
        self.assertIsNone(held["conditional_comparison"])
        self.assertFalse(held["allocation_review"]["assignment_content_matches"])
        self.assertTrue(any(t["action"]=="RECONCILE_G3_EXPOSURE_REFERENCE_SCOPE" for t in held["review_tasks"]))

    def test_joined_margin_reuses_one_comparison_and_allocation_exactly(self):
        from unittest.mock import patch
        from execution_intelligence import _fingerprint
        from execution_workbench_g3 import review_g3_cohort_evidence
        from execution_workbench_paired_inference import diagnose
        from execution_workbench_cli import dispatch
        import execution_workbench_allocation as alloc_module
        import execution_workbench_cohort as cohort_module
        p,a,g3,ctx=self.case();e,d=a["experiment"],a["design"];rows=self.rows(d);args=(p,e,d,g3,[],[],[],[],rows)
        expected=review_g3_cohort_evidence(*args,allocation_context=ctx,include_paired_diagnostics=True)
        with patch.object(alloc_module,"review_recorded_assignment",wraps=alloc_module.review_recorded_assignment) as ar,             patch.object(cohort_module,"compare",wraps=cohort_module.compare) as comp:
            out=review_g3_cohort_evidence(*args,allocation_context=ctx,include_practical_margin_diagnostic=True)
        self.assertEqual((ar.call_count,comp.call_count),(1,1))
        m=out["practical_margin_review"];self.assertEqual(m["status"],"CONDITIONAL_DIAGNOSTIC_ONLY");self.assertEqual(m["holds"],[])
        own=diagnose(p,ctx["commitment"],ctx["seed_hex"],ctx["expected_commitment_fingerprint"],e,d,rows,
            observed_through=END,include_practical_margin_diagnostic=True)
        self.assertEqual(m["diagnostic"],own["practical_margin_diagnostic"])
        self.assertEqual(m["consolidated_comparison_fingerprint"],_fingerprint(out["conditional_comparison"]))
        self.assertEqual(m["allocation_review_fingerprint"],out["allocation_review"]["recorded_assignment_review_fingerprint"])
        old={k:v for k,v in out.items() if k not in ("practical_margin_review","cohort_evidence_review_fingerprint")}
        self.assertEqual(dict(old,cohort_evidence_review_fingerprint=_fingerprint(old)),expected)
        self.assertEqual(review_g3_cohort_evidence(*args,allocation_context=ctx,include_paired_diagnostics=True,
            include_practical_margin_diagnostic=False),expected)
        self.assertEqual(dispatch(dict(operation="review_g3_cohort_evidence",packet=p,experiment=e,design=d,g3_scope=g3,
            money_exports=[],allocations=[],journey_exports=[],event_exports=[],records=rows,allocation_context=ctx,
            include_practical_margin_diagnostic=True)),out)
        self.assertFalse(m["commercial_superiority_proven"]);self.assertFalse(m["execution_authorized"])
        self.assertNotIn(ctx["seed_hex"],str(out))
        for bad in (None,0,1,"true",[]):
            with self.assertRaises(ValueError):review_g3_cohort_evidence(*args,include_practical_margin_diagnostic=bad)

    def test_joined_margin_holds_on_nonexact_allocation_and_all_consolidated_holds(self):
        from unittest.mock import patch
        from execution_workbench_g3 import review_g3_cohort_evidence,prepare_g3_cohort_review
        from test_execution_workbench_allocation import recorded
        from test_execution_workbench_exposure import ev,record
        from execution_workbench_partial_outcomes import review
        from test_execution_workbench_partial_outcomes import partial,claim
        import execution_workbench_paired_inference as inference
        p,a,g3,ctx=self.case();e,d=a["experiment"],a["design"];rows=self.rows(d);args=(p,e,d,g3,[],[],[],[],rows)
        def check(args,holds,*,context=True,nested=True,**other):
            if context:other["allocation_context"]=ctx
            with patch.object(inference,"_margin_diagnostic",wraps=inference._margin_diagnostic) as arithmetic:
                out=review_g3_cohort_evidence(*args,include_practical_margin_diagnostic=True,**other)
            self.assertEqual(arithmetic.call_count,0)
            m=out["practical_margin_review"];self.assertEqual(m["status"],"HELD")
            self.assertEqual(m["holds"],holds);self.assertIsNone(m["diagnostic"])
            self.assertEqual(out["conditional_comparison"] is not None,"CONSOLIDATED_G3_COMPARISON_HELD" not in holds)
            if nested:self.assertIsNotNone(out["record_review"]["conditional_comparison"])
            return out
        check(args,["EXPLICIT_ALLOCATION_CONTEXT_REQUIRED"],context=False)
        er,dr=recorded(p,a,reverse=True);ordered=check((p,er,dr,g3,[],[],[],[],self.rows(dr)),["RECORDED_ASSIGNMENT_REVIEW_REQUIRED"])
        self.assertTrue(ordered["allocation_review"]["assignment_content_matches"])
        swapped=[dict(row,arm="variant" if row["arm"]=="control" else "control") for row in d["assignments"]]
        es,ds=recorded(p,a,assignments=swapped)
        check((p,es,ds,g3,[],[],[],[],self.rows(ds)),["CONSOLIDATED_G3_COMPARISON_HELD","RECORDED_ASSIGNMENT_REVIEW_REQUIRED"])
        check((*args[:-1],rows[:-1]),["CONSOLIDATED_G3_COMPARISON_HELD"],nested=False)
        refs=next(r["receipt_ids"] for r in rows if r["unit_id"]=="c1")
        exposed=check(args,["CONSOLIDATED_G3_COMPARISON_HELD"],exposure_records=[record("c2",[dict(ev("foreign","control"),receipt_ids=refs)])])
        self.assertEqual(exposed["review_route"],"RECONCILE_CROSS_SOURCE_CONTRADICTIONS")
        plan=prepare_g3_cohort_review(p,e,d,g3)
        mq=next(q for q in plan["source_requests"] if q["function"]=="entriesOfKinds" and q["args"][0]["opportunityId"]=="opp-one")
        iq=next(q for q in plan["source_requests"] if q["function"]=="listInvoices" and q["args"][0]["opportunityId"]=="opp-one")
        cashrow=money_row("cost","COST",200);newrows=copy.deepcopy(rows)
        next(r for r in newrows if r["unit_id"]=="c1")["receipt_ids"].append("alloc-cost-c1")
        at="2026-12-26T12:00:00Z"
        inv=dict(id="inv",projectId="fixture-project",opportunityId="opp-one",pipelineEntryId="pipeline",amountCents=200,currency="USD",
            state="SETTLED",paymentEntryId="cost",settlementEntryId="missing",issuedAt=at,paidAt=at,settledAt=at,createdAt=at,updatedAt=at)
        check((p,e,d,g3,[money_export(mq,[cashrow])],[alloc("cost","c1",200)],[money_export(iq,[inv])],[],newrows),
            ["CONSOLIDATED_G3_COMPARISON_HELD"])
        first=rows[0];before=[partial(first["unit_id"],first["arm"],claim("paid_costs","999","prior-cost"))]
        prior=review(p,e,d,[],before,observed_through=END)
        history=check(args,["CONSOLIDATED_G3_COMPARISON_HELD"],prior_outcome_context=dict(prior_complete_records=[],
            prior_partial_records=before,expected_prior_review_fingerprint=prior["partial_outcome_review_fingerprint"]))
        self.assertEqual(history["review_route"],"RECONCILE_RETAINED_OUTCOME_DIFFERENCES")

    def test_missing_and_uncommitted_units_remain_visible_and_invalid_context_rejected(self):
        from execution_workbench_g3 import review_g3_cohort_evidence
        from test_execution_workbench_allocation import recorded
        p,a,g3,context=self.case()
        new=[dict(r,unit_id="new-"+r["unit_id"],eligibility_receipt_ids=["elig-new-"+r["unit_id"]])
             for r in a["design"]["assignments"]]
        e,d=recorded(p,a,assignments=new)
        rows=[dict(fixture()[3][0],unit_id=r["unit_id"],arm=r["arm"],customer_payments="0",
                   receipt_ids=["out-"+r["unit_id"]]) for r in new]
        args=(p,e,d,dict(project_id="fixture-project",bindings=[]),[],[],[],[],rows)
        out=review_g3_cohort_evidence(*args,allocation_context=context)
        self.assertIsNone(out["conditional_comparison"])
        self.assertEqual(out["allocation_review"]["material_unit_difference_count"],8)
        task_units={uid for t in out["review_tasks"] if "original_allocation_task_id" in t["scope"]
                    for uid in t["consumer_unit_ids"]}
        self.assertEqual(task_units,{r["unit_id"] for r in new+a["design"]["assignments"]})
        for invalid in (None,[],{},dict(context,unexpected=True),dict(context,seed_hex="00"*32),
                        dict(context,expected_commitment_fingerprint="00"*32)):
            with self.assertRaises(ValueError):review_g3_cohort_evidence(*args,allocation_context=invalid)


class G3PartialOutcomeContextTests(unittest.TestCase):
    def case(self):
        p,e,o,d,g3=setup()
        _,_,_,rows=fixture();rows=[dict(r,customer_payments=r["settled_receipts"]) for r in rows]
        return p,e,d,g3,rows

    def test_partial_known_context_replaces_no_observation_without_duplicate_completion(self):
        from execution_workbench_g3 import review_g3_cohort_evidence
        from execution_workbench_partial_outcomes import review
        from execution_workbench_cli import dispatch
        from test_execution_workbench_partial_outcomes import partial,claim
        p,e,d,g3,rows=self.case()
        args=(p,e,d,g3,[],[],[],[],rows[:1])
        partials=[partial("c2","control",claim("paid_costs","3","cost"),claim("complaints",None,"unknown"))]
        baseline=review_g3_cohort_evidence(*args)
        joined=review_g3_cohort_evidence(*args,partial_outcome_records=partials)
        self.assertEqual(joined["partial_outcome_review"],review(p,e,d,rows[:1],partials,observed_through=END))
        self.assertEqual(joined["record_review"],baseline["record_review"])
        self.assertEqual(joined["source_requests"],baseline["source_requests"])
        self.assertEqual(joined["review_route"],"COMPLETE_ALL_ELIGIBLE_UNIT_RECORDS")
        self.assertIsNone(joined["conditional_comparison"])
        complete=[t for t in joined["review_tasks"] if t["action"]=="COMPLETE_ELIGIBLE_UNIT_RECORD"]
        self.assertEqual(len(complete),3)
        c2=next(t for t in complete if t["consumer_unit_ids"]==["c2"])
        self.assertTrue(c2["scope"]["partial_record_fingerprint"])
        self.assertIn("partial",c2["reason"].lower())
        self.assertNotIn("No observation supplied",c2["reason"])
        self.assertEqual([t for t in complete if t["consumer_unit_ids"]!=["c2"]],
                         [t for t in baseline["review_tasks"] if t["action"]=="COMPLETE_ELIGIBLE_UNIT_RECORD" and t["consumer_unit_ids"]!=["c2"]])
        nested_ids={t["task_id"] for t in joined["partial_outcome_review"]["review_tasks"] if t["consumer_unit_ids"]==["c2"]}
        self.assertEqual({t["scope"]["original_partial_task_id"] for t in joined["review_tasks"]
                          if "original_partial_task_id" in t["scope"]},nested_ids)
        self.assertFalse(joined["execution_authorized"])
        env=dict(operation="review_g3_cohort_evidence",packet=p,experiment=e,design=d,g3_scope=g3,
            money_exports=[],allocations=[],journey_exports=[],event_exports=[],records=rows[:1],partial_outcome_records=partials)
        self.assertEqual(dispatch(env),joined)
        explicit_empty=review_g3_cohort_evidence(*args,partial_outcome_records=[])
        self.assertEqual(explicit_empty["review_tasks"],baseline["review_tasks"])
        for invalid in (None,{},[partial("c1","control",claim("paid_costs","1","ref"))]):
            with self.assertRaises(ValueError):review_g3_cohort_evidence(*args,partial_outcome_records=invalid)

    def test_partial_cash_context_uses_exact_cents_and_keeps_uncovered_unknowns(self):
        from execution_workbench_g3 import review_g3_cohort_evidence,prepare_g3_cohort_review
        from test_execution_workbench_partial_outcomes import partial,claim
        p,e,d,g3,rows=self.case();plan=prepare_g3_cohort_review(p,e,d,g3)
        mq=next(q for q in plan["source_requests"] if q["function"]=="entriesOfKinds" and q["args"][0]["opportunityId"]=="opp-one")
        ex=money_export(mq,[money_row("cost","COST",333)]);allocations=[alloc("cost","c2",333)]
        args=(p,e,d,g3,[ex],allocations,[],[],rows[:1])
        part=[partial("c2","control",claim("paid_costs","3.33","alloc-cost-c2"),
                       claim("unpaid_cost_commitments","2","held"),claim("settled_receipts","0","settled"))]
        out=review_g3_cohort_evidence(*args,partial_outcome_records=part)
        fs={f["field"]:f for f in out["partial_money_field_reviews"]}
        self.assertEqual(fs["paid_costs"]["assertions"][0]["declared_cents"],333)
        self.assertEqual(fs["paid_costs"]["assertions"][0]["status"],"MATCHES_ASSERTED_CONTEXT_REVIEW_REQUIRED")
        self.assertEqual(fs["settled_receipts"]["assertions"][0]["status"],"ZERO_NEEDS_INDEPENDENT_COMPLETENESS")
        self.assertEqual(fs["unpaid_cost_commitments"]["assertions"][0]["status"],"G3_OBLIGATION_REVIEW_REQUIRED")
        self.assertEqual(out["partial_receipt_reference_reviews"][0]["status"],"SAME_UNIT_SHARED_PARTIAL_CONTEXT_REVIEW")
        for value,status in (("3.32","CONTEXT_EXCEEDS_PARTIAL_DECLARATION"),("3.333","NOT_EXACT_CENTS_FOR_G3_CONTEXT")):
            out=review_g3_cohort_evidence(*args,partial_outcome_records=[
                partial("c2","control",claim("paid_costs",value,"alloc-cost-c2"))])
            self.assertEqual(out["partial_money_field_reviews"][0]["assertions"][0]["status"],status)
            self.assertEqual(out["review_route"],"RECONCILE_PARTIAL_OUTCOME_CONTEXT")
            self.assertIsNone(out["conditional_comparison"])

    def test_cross_unit_allocated_and_exposure_receipts_from_missing_units_hold_context(self):
        from execution_workbench_g3 import review_g3_cohort_evidence,prepare_g3_cohort_review
        from test_execution_workbench_partial_outcomes import partial,claim
        from test_execution_workbench_exposure import record,ev
        p,e,d,g3,rows=self.case();plan=prepare_g3_cohort_review(p,e,d,g3)
        mq=next(q for q in plan["source_requests"] if q["function"]=="entriesOfKinds" and q["args"][0]["opportunityId"]=="opp-one")
        ex=money_export(mq,[money_row("cost","COST",200)]);allocations=[alloc("cost","c1",200)]
        args=(p,e,d,g3,[ex],allocations,[],[],[])
        exposures=[record("v1",[ev("other","variant")])]
        for receipt,kind in (("alloc-cost-c1","G3_ALLOCATION"),("ev-other","EXPOSURE_EVENT"),("history-v1","EXPOSURE_HISTORY")):
            out=review_g3_cohort_evidence(*args,partial_outcome_records=[
                partial("c2","control",claim("paid_costs","2",receipt))],exposure_records=exposures)
            self.assertEqual(out["review_route"],"RECONCILE_CROSS_SOURCE_CONTRADICTIONS")
            self.assertIsNone(out["conditional_comparison"])
            ref=out["partial_receipt_reference_reviews"][0]
            self.assertEqual(ref["status"],"FOREIGN_UNIT_PARTIAL_ALLOCATION_OR_EXPOSURE_REFERENCE")
            self.assertIn(kind,{c["kind"] for c in ref["linked_contexts"]})
            self.assertFalse(ref["independent_corroboration_proven"])
        out=review_g3_cohort_evidence(*args,partial_outcome_records=[
            partial("c2","control",claim("paid_costs","1","bind-c1"))])
        self.assertEqual(out["partial_receipt_reference_reviews"][0]["status"],"FOREIGN_UNIT_PARTIAL_BINDING_CONTEXT_REVIEW")
        self.assertEqual(out["review_route"],"COMPLETE_ALL_ELIGIBLE_UNIT_RECORDS")

    def test_partial_context_does_not_override_existing_source_or_allocation_hold(self):
        from execution_workbench_g3 import review_g3_cohort_evidence,prepare_g3_cohort_review
        from test_execution_workbench_partial_outcomes import partial,claim
        from test_execution_workbench_allocation import recorded
        p,e,d,g3,rows=self.case()
        p,a,g3,context=G3AllocationContextTests().case()
        changed=[dict(r,arm="control" if r["arm"]=="variant" else "variant") for r in a["design"]["assignments"]]
        e,d=recorded(p,a,assignments=changed)
        uid=d["assignments"][0]["unit_id"];arm=d["assignments"][0]["arm"]
        args=(p,e,d,g3,[],[],[],[],[])
        out=review_g3_cohort_evidence(*args,allocation_context=context,partial_outcome_records=[
            partial(uid,arm,claim("paid_costs","1","a"),claim("paid_costs","2","b"))])
        self.assertEqual(out["review_route"],"RECONCILE_RECORDED_ASSIGNMENT_DIFFERENCES")
        self.assertEqual(out["partial_outcome_review"]["review_route"],"RECONCILE_PARTIAL_OUTCOME_CONTEXT")
        self.assertIsNone(out["conditional_comparison"])
        self.assertFalse(out["allocation_review"]["assignment_content_matches"])

    def test_mixed_complete_partial_amounts_never_round_in_caller_decimal_context(self):
        from decimal import localcontext
        from execution_workbench_g3 import review_g3_cohort_evidence
        from test_execution_workbench_partial_outcomes import partial,claim
        p,e,d,g3,rows=self.case()
        raw=[partial("c2","control",claim("paid_costs","3.333","subcent"))]
        valid_rows=[dict(rows[0],paid_costs="1.23")]
        invalid_rows=[dict(rows[0],paid_costs="1.234")]
        valid=(p,e,d,g3,[],[],[],[],valid_rows)
        invalid=(p,e,d,g3,[],[],[],[],invalid_rows)
        expected=review_g3_cohort_evidence(*valid,partial_outcome_records=raw)
        for precision in (28,3,1):
            with localcontext() as ctx:
                ctx.prec=precision
                with self.assertRaises(ValueError):
                    review_g3_cohort_evidence(*invalid,partial_outcome_records=raw)
                self.assertEqual(review_g3_cohort_evidence(*valid,partial_outcome_records=raw),expected)


class G3OutcomeTransitionContextTests(unittest.TestCase):
    def case(self,value):
        from execution_workbench_partial_outcomes import review
        from test_execution_workbench_partial_outcomes import partial,claim
        p,e,o,d,g3=setup();_,_,_,rows=fixture();rows=[dict(r,customer_payments=r["settled_receipts"]) for r in rows]
        before=[partial("c2","control",claim("paid_costs",value,"prior-cost"))]
        original=review(p,e,d,[],before,observed_through=END)
        prior=dict(prior_complete_records=[],prior_partial_records=before,
                   expected_prior_review_fingerprint=original["partial_outcome_review_fingerprint"])
        return p,e,d,g3,rows,prior

    def test_restatement_conflict_holds_current_complete_comparison_without_overwriting_record(self):
        from execution_workbench_g3 import review_g3_cohort_evidence
        from execution_workbench_cli import dispatch
        p,e,d,g3,rows,prior=self.case("3")
        args=(p,e,d,g3,[],[],[],[],rows)
        ordinary=review_g3_cohort_evidence(*args,include_paired_diagnostics=True)
        self.assertIsNotNone(ordinary["conditional_comparison"])
        out=review_g3_cohort_evidence(*args,include_paired_diagnostics=True,prior_outcome_context=prior)
        self.assertEqual(out["review_route"],"RECONCILE_RETAINED_OUTCOME_DIFFERENCES")
        self.assertIsNone(out["conditional_comparison"])
        self.assertEqual(out["record_review"],ordinary["record_review"])
        self.assertEqual(out["source_requests"],ordinary["source_requests"])
        self.assertEqual(out["review_tasks"][:len(ordinary["review_tasks"])],ordinary["review_tasks"])
        t=out["outcome_transition_review"]
        self.assertTrue(t["retained_reconciliation_required"])
        self.assertEqual({q["scope"]["original_transition_task_id"] for q in out["review_tasks"] if "original_transition_task_id" in q["scope"]},
                         {q["task_id"] for q in t["review_tasks"]})
        self.assertFalse(out["best_proven"]);self.assertFalse(out["execution_authorized"])
        env=dict(operation="review_g3_cohort_evidence",packet=p,experiment=e,design=d,g3_scope=g3,
            money_exports=[],allocations=[],journey_exports=[],event_exports=[],records=rows,include_paired_diagnostics=True,
            prior_outcome_context=prior)
        self.assertEqual(dispatch(env),out)

    def test_matching_transition_preserves_comparison_and_reuses_current_partial_review(self):
        from execution_workbench_g3 import review_g3_cohort_evidence
        from execution_workbench_partial_outcomes import review_completion_transition
        from test_execution_workbench_partial_outcomes import partial,claim
        p,e,d,g3,rows,prior=self.case("2.00");args=(p,e,d,g3,[],[],[],[],rows)
        baseline=review_g3_cohort_evidence(*args)
        out=review_g3_cohort_evidence(*args,prior_outcome_context=prior)
        self.assertEqual(out["review_route"],baseline["review_route"])
        self.assertEqual(out["conditional_comparison"],baseline["conditional_comparison"])
        self.assertNotIn("partial_outcome_review",out)
        self.assertFalse(out["outcome_transition_review"]["retained_reconciliation_required"])
        part=[partial("c2","control",claim("paid_costs","2","new-cost"))]
        args=(p,e,d,g3,[],[],[],[],rows[:1])
        out=review_g3_cohort_evidence(*args,partial_outcome_records=part,prior_outcome_context=prior)
        self.assertEqual(out["partial_outcome_review"],out["outcome_transition_review"]["current_review"])
        self.assertEqual(out["review_route"],"COMPLETE_ALL_ELIGIBLE_UNIT_RECORDS")
        for invalid in (None,{},dict(prior,expected_prior_review_fingerprint="0"*64)):
            with self.assertRaises(ValueError):review_g3_cohort_evidence(*args,prior_outcome_context=invalid)

    def test_prior_exposure_reference_hold_and_existing_cross_source_precedence(self):
        from execution_workbench_g3 import review_g3_cohort_evidence
        from test_execution_workbench_exposure import record,ev
        p,e,d,g3,rows,prior=self.case("2")
        args=(p,e,d,g3,[],[],[],[],rows)
        exposures=[record("v1",[dict(ev("other","variant"),receipt_ids=["prior-cost"])])]
        out=review_g3_cohort_evidence(*args,prior_outcome_context=prior,exposure_records=exposures)
        self.assertEqual(out["review_route"],"RECONCILE_CROSS_SOURCE_CONTRADICTIONS")
        self.assertIsNone(out["conditional_comparison"])
        self.assertEqual(out["prior_outcome_reference_reviews"][0]["status"],"FOREIGN_UNIT_PARTIAL_ALLOCATION_OR_EXPOSURE_REFERENCE")
        # A prior amount discrepancy must not override an already existing
        # cross-source contradiction in the current record/exposure review.
        p,e,d,g3,rows,prior=self.case("3");args=(p,e,d,g3,[],[],[],[],rows)
        exposures=[record("v1",[dict(ev("other","variant"),receipt_ids=rows[0]["receipt_ids"])])]
        out=review_g3_cohort_evidence(*args,prior_outcome_context=prior,exposure_records=exposures)
        self.assertEqual(out["review_route"],"RECONCILE_CROSS_SOURCE_CONTRADICTIONS")
        self.assertTrue(out["outcome_transition_review"]["retained_reconciliation_required"])

    def test_prior_complete_receipt_cannot_be_reassigned_when_current_row_replaces_it(self):
        from execution_workbench_g3 import review_g3_cohort_evidence
        from execution_workbench_partial_outcomes import review
        from test_execution_workbench_exposure import record,ev
        p,e,d,g3,rows,_=self.case("2")
        before=[dict(rows[0],receipt_ids=["old-complete-c1"])]
        prior=dict(prior_complete_records=before,prior_partial_records=[],
            expected_prior_review_fingerprint=review(p,e,d,before,[],observed_through=END)["partial_outcome_review_fingerprint"])
        args=(p,e,d,g3,[],[],[],[],rows)
        exp=[record("v1",[dict(ev("other","variant"),receipt_ids=["old-complete-c1"])])]
        out=review_g3_cohort_evidence(*args,prior_outcome_context=prior,exposure_records=exp)
        self.assertEqual(out["review_route"],"RECONCILE_CROSS_SOURCE_CONTRADICTIONS")
        self.assertIsNone(out["conditional_comparison"])
        ref=out["prior_outcome_reference_reviews"][0]
        self.assertEqual(ref["status"],"FOREIGN_UNIT_RETAINED_COMPLETE_ALLOCATION_OR_EXPOSURE_REFERENCE")
        self.assertEqual(ref["unit_id"],rows[0]["unit_id"])
        self.assertFalse(ref["receipt_authenticated"])
        # No duplicate historical-only reference for a still-current record.
        args=(p,e,d,g3,[],[],[],[],[before[0],*rows[1:]])
        out=review_g3_cohort_evidence(*args,prior_outcome_context=prior,exposure_records=exp)
        self.assertEqual(out["review_route"],"RECONCILE_CROSS_SOURCE_CONTRADICTIONS")
        self.assertFalse(out["prior_outcome_reference_reviews"])


class G3ExplicitUnknownNumericOutcomeTests(unittest.TestCase):
    case=G3PartialOutcomeContextTests.case
    def test_explicit_unknown_native_amount_does_not_become_subcent_or_zero(self):
        from execution_workbench_g3 import review_g3_cohort_evidence,prepare_g3_cohort_review
        from execution_workbench_partial_outcomes import review
        from test_execution_workbench_partial_outcomes import partial,claim
        p,e,d,g3,rows=self.case();plan=prepare_g3_cohort_review(p,e,d,g3)
        mq=next(q for q in plan["source_requests"] if q["function"]=="entriesOfKinds" and q["args"][0]["opportunityId"]=="opp-one")
        ex=money_export(mq,[money_row("cost","COST",333)]);allocations=[alloc("cost","c2",333)]
        args=(p,e,d,g3,[ex],allocations,[],[],rows[:1])
        raw=[partial("c2","control",claim("paid_costs",None,"alloc-cost-c2"),claim("settled_receipts",None,"unknown-settlement"),
                     claim("unpaid_cost_commitments",None,"unknown-commitment"),claim("human_minutes",None,"unknown-minutes"))]
        out=review_g3_cohort_evidence(*args,partial_outcome_records=raw)
        fields={f["field"]:f for f in out["partial_money_field_reviews"]}
        self.assertEqual(fields["paid_costs"]["context_cents"],333)
        for k in ("paid_costs","settled_receipts","unpaid_cost_commitments"):
            a=fields[k]["assertions"][0]
            self.assertIsNone(a["declared_cents"]);self.assertIsNone(a["asserted_value"])
            self.assertEqual(a["status"],"EXPLICIT_AMOUNT_UNKNOWN")
        self.assertEqual(out["review_route"],"COMPLETE_ALL_ELIGIBLE_UNIT_RECORDS")
        self.assertIsNone(out["conditional_comparison"])
        self.assertEqual(out["partial_receipt_reference_reviews"][0]["status"],"SAME_UNIT_SHARED_PARTIAL_CONTEXT_REVIEW")
        self.assertTrue(any("original_partial_task_id" in t["scope"] and
                            t["scope"].get("original_action")=="COMPLETE_MISSING_OR_UNRESOLVED_FIELDS" and
                            len(t["scope"]["partial_money_field_review_fingerprints"])==3 for t in out["review_tasks"]))


class G3OutcomeHistoryContextTests(unittest.TestCase):
    case=G3PartialOutcomeContextTests.case

    @staticmethod
    def snapshot(complete=(),partials=()):
        return dict(complete_records=list(complete),partial_records=list(partials))

    def context(self,p,e,d,prior):
        from execution_workbench_partial_outcomes import review_outcome_history
        out=review_outcome_history(p,e,d,prior[:1],observed_through=END)
        for n in range(2,len(prior)+1):
            out=review_outcome_history(p,e,d,prior[:n],observed_through=END,
                expected_prior_history_fingerprint=out["history_fingerprint"])
        return dict(prior_snapshots=prior,expected_prior_history_fingerprint=out["history_fingerprint"])

    def test_earlier_conflict_holds_consolidated_review_after_matching_later_records(self):
        from execution_workbench_g3 import review_g3_cohort_evidence
        from execution_workbench_partial_outcomes import review,review_outcome_history
        from test_execution_workbench_partial_outcomes import claim,partial
        from execution_workbench_cli import dispatch
        p,e,d,g3,rows=self.case();args=(p,e,d,g3,[],[],[],[],rows)
        prior=[self.snapshot(partials=[partial("c2","control",claim("paid_costs","2","a"),claim("paid_costs","3","b"))]),
               self.snapshot(complete=rows)]
        context=self.context(p,e,d,prior)
        ordinary=review_g3_cohort_evidence(*args)
        pair=dict(prior_complete_records=rows,prior_partial_records=[],
            expected_prior_review_fingerprint=review(p,e,d,rows,[],observed_through=END)["partial_outcome_review_fingerprint"])
        self.assertIsNotNone(review_g3_cohort_evidence(*args,prior_outcome_context=pair)["conditional_comparison"])
        out=review_g3_cohort_evidence(*args,outcome_history_context=context)
        self.assertEqual(out["review_route"],"RECONCILE_RETAINED_OUTCOME_HISTORY")
        self.assertIsNone(out["conditional_comparison"])
        self.assertEqual(out["record_review"],ordinary["record_review"])
        self.assertEqual(out["review_tasks"][:len(ordinary["review_tasks"])],ordinary["review_tasks"])
        self.assertEqual(out["source_requests"],ordinary["source_requests"])
        history=review_outcome_history(p,e,d,[*prior,self.snapshot(complete=rows)],observed_through=END,
            expected_prior_history_fingerprint=context["expected_prior_history_fingerprint"])
        self.assertEqual(out["outcome_history_review"],history)
        self.assertEqual({r["history_task_id"] for r in out["outcome_history_task_links"]},{t["task_id"] for t in history["review_tasks"]})
        self.assertFalse(out["best_proven"]);self.assertFalse(out["execution_authorized"])
        env=dict(operation="review_g3_cohort_evidence",packet=p,experiment=e,design=d,g3_scope=g3,
            money_exports=[],allocations=[],journey_exports=[],event_exports=[],records=rows,outcome_history_context=context)
        self.assertEqual(dispatch(env),out)
        with self.assertRaises(ValueError):review_g3_cohort_evidence(*args,prior_outcome_context=pair,outcome_history_context=context)
        for invalid in (None,{},dict(context,prior_snapshots=[]),dict(context,expected_prior_history_fingerprint="0"*64)):
            with self.assertRaises(ValueError):review_g3_cohort_evidence(*args,outcome_history_context=invalid)

    def test_historical_only_complete_reference_checked_against_current_exposure_and_allocation(self):
        from execution_workbench_g3 import review_g3_cohort_evidence,prepare_g3_cohort_review
        from test_execution_workbench_exposure import record,ev
        p,e,d,g3,rows=self.case()
        before=[dict(rows[0],receipt_ids=["historical-only"])]
        prior=[self.snapshot(complete=before),self.snapshot(complete=rows)]
        context=self.context(p,e,d,prior)
        exp=[record("v1",[dict(ev("other","variant"),receipt_ids=["historical-only"])])]
        out=review_g3_cohort_evidence(p,e,d,g3,[],[],[],[],rows,outcome_history_context=context,exposure_records=exp)
        self.assertFalse(out["outcome_history_review"]["retained_reconciliation_required"])
        self.assertEqual(out["review_route"],"RECONCILE_CROSS_SOURCE_CONTRADICTIONS")
        self.assertIsNone(out["conditional_comparison"])
        group=next(g for g in out["outcome_history_reference_reviews"] if g["receipt_id"]=="historical-only")
        self.assertEqual(group["status"],"FOREIGN_UNIT_RETAINED_COMPLETE_ALLOCATION_OR_EXPOSURE_REFERENCE")
        self.assertEqual(group["unit_id"],rows[0]["unit_id"])
        self.assertEqual(len(group["variants"]),1)
        self.assertFalse(group["variants"][0]["reference_review"]["receipt_authenticated"])
        plan=prepare_g3_cohort_review(p,e,d,g3)
        mq=next(q for q in plan["source_requests"] if q["function"]=="entriesOfKinds" and q["args"][0]["opportunityId"]=="opp-one")
        # The original historical receipt is now asserted as an allocation for c2.
        ex=money_export(mq,[money_row("cost","COST",200)]);allocation=dict(alloc("cost","c2",200),allocation_receipt_id="historical-only")
        out=review_g3_cohort_evidence(p,e,d,g3,[ex],[allocation],[],[],rows,outcome_history_context=context)
        self.assertEqual(out["review_route"],"RECONCILE_CROSS_SOURCE_CONTRADICTIONS")
        self.assertTrue(any(c["kind"]=="G3_ALLOCATION" for g in out["outcome_history_reference_reviews"]
                            for v in g["variants"] for c in v["reference_review"]["linked_contexts"]))

    def test_current_partial_snapshot_and_exact_task_reference_reused(self):
        from execution_workbench_g3 import review_g3_cohort_evidence
        from execution_workbench_partial_outcomes import review_outcome_history
        import execution_workbench_partial_outcomes as module
        from unittest.mock import patch
        from test_execution_workbench_partial_outcomes import claim,partial
        from test_execution_workbench_exposure import record,ev
        p,e,d,g3,rows=self.case();part=[partial("c2","control",claim("paid_costs","2","same-receipt"))]
        snap=self.snapshot(complete=rows[:1],partials=part)
        context=self.context(p,e,d,[snap,snap])
        exp=[record("c2",[dict(ev("same","control"),receipt_ids=["same-receipt"])])]
        args=(p,e,d,g3,[],[],[],[],rows[:1])
        baseline=review_g3_cohort_evidence(*args,partial_outcome_records=part,exposure_records=exp)
        with patch.object(module,"review",wraps=module.review) as counted:
            out=review_g3_cohort_evidence(*args,partial_outcome_records=part,exposure_records=exp,outcome_history_context=context)
            self.assertEqual(counted.call_count,1)
        self.assertEqual(out["review_route"],baseline["review_route"])
        self.assertEqual(out["partial_outcome_review"],baseline["partial_outcome_review"])
        self.assertEqual(out["review_tasks"],baseline["review_tasks"])
        self.assertEqual({r["disposition"] for r in out["outcome_history_task_links"]},{"REUSED_CURRENT_TASK"})
        refs=out["outcome_history_reference_reviews"]
        self.assertEqual(len(refs),1)
        self.assertTrue(refs[0]["variants"][0]["reused_current_task_id"])
        self.assertFalse(any(t["action"]=="RECONCILE_G3_OUTCOME_HISTORY_REFERENCE_SCOPE" for t in out["review_tasks"]))
        retained=out["outcome_history_review"]["snapshot_records"][out["outcome_history_review"]["snapshot_order"][-1]]["review"]
        original=copy.deepcopy(retained)
        out["partial_outcome_review"]["review_tasks"].clear()
        self.assertEqual(retained,original)
        self.assertTrue(part[0]["assertions"])

    def test_distinct_historical_partial_variants_share_one_native_reference_scope_task(self):
        from execution_workbench_g3 import review_g3_cohort_evidence
        from test_execution_workbench_partial_outcomes import claim,partial
        from test_execution_workbench_exposure import record,ev
        p,e,d,g3,rows=self.case()
        a=self.snapshot(partials=[partial("c2","control",claim("paid_costs","2","old"))])
        b=self.snapshot(partials=[partial("c2","control",claim("paid_costs","2","old"),claim("human_minutes",4,"time"))])
        context=self.context(p,e,d,[a,b])
        exp=[record("v1",[dict(ev("foreign","variant"),receipt_ids=["old"])])]
        out=review_g3_cohort_evidence(p,e,d,g3,[],[],[],[],rows,outcome_history_context=context,exposure_records=exp)
        self.assertEqual(out["review_route"],"RECONCILE_CROSS_SOURCE_CONTRADICTIONS")
        group=next(g for g in out["outcome_history_reference_reviews"] if g["receipt_id"]=="old")
        self.assertEqual(len(group["variants"]),2)
        self.assertEqual(len([t for t in out["review_tasks"] if t["action"]=="RECONCILE_G3_OUTCOME_HISTORY_REFERENCE_SCOPE"
                              and t["scope"]["receipt_id"]=="old"]),1)
        self.assertEqual({sid for v in group["variants"] for sid in v["prior_snapshot_ids"]},
                         set(out["outcome_history_review"]["snapshot_order"][:-1]))


class G3GuardrailSensitivityTests(unittest.TestCase):
    def case(self):
        from execution_workbench_cohort import GUARDRAIL_METRICS
        p,e,o,_,g3=setup()
        o["guardrails"]=[dict(metric=k,maximum_regression_per_eligible="0") for k in GUARDRAIL_METRICS]
        d=design(p,e,**o)
        rows=[dict(r,customer_payments=r["settled_receipts"]) for r in fixture()[3]]
        rows[2]["reliability"]="UNKNOWN"
        rows[0]["customer_outcome"]="NOT_APPLICABLE"
        rows[1]["reliability"]="UNKNOWN"
        return p,e,d,g3,rows

    def test_joined_sensitivity_reuses_checked_comparison_and_preserves_tasks(self):
        from decimal import localcontext
        from unittest.mock import patch
        from execution_intelligence import _fingerprint
        import execution_workbench_cohort as cm
        from execution_workbench_g3 import review_g3_cohort_evidence
        from execution_workbench_cli import dispatch
        p,e,d,g3,rows=self.case();args=(p,e,d,g3,[],[],[],[],rows)
        expected=cm.compare(p,e,d,rows,observed_through=END,include_guardrail_sensitivity=True)["guardrail_sensitivity"]
        for recovery in (False,True):
            ordinary=review_g3_cohort_evidence(*args,include_unresolved_outcome_recovery=recovery)
            with patch.object(cm,"compare",wraps=cm.compare) as comp,patch.object(
                     cm,"_guardrail_sensitivity",wraps=cm._guardrail_sensitivity) as diag,localcontext() as ctx:
                ctx.prec=3
                out=review_g3_cohort_evidence(*args,include_unresolved_outcome_recovery=recovery,include_guardrail_sensitivity=True)
            self.assertEqual((comp.call_count,diag.call_count),(1,1))
            m=out["guardrail_sensitivity_review"]
            self.assertEqual(m["status"],"CONDITIONAL_DIAGNOSTIC_ONLY")
            self.assertEqual(m["diagnostic"],expected)
            self.assertEqual(m["consolidated_comparison_fingerprint"],_fingerprint(out["conditional_comparison"]))
            self.assertEqual(m["holds"],[])
            links={x["unit_id"]:x for x in m["task_metric_advisories"]}
            self.assertEqual(set(links),{"c2","v1"})
            tasks={x["scope"]["unit_id"]:x for x in out["review_tasks"] if x["action"]=="INDEPENDENT_ALL_REQUIREMENTS_REVIEW"}
            for uid,v in links.items():
                self.assertEqual(v["task_id"],tasks[uid]["task_id"])
                self.assertTrue(v["all_original_review_required"])
            compliance=next(x for x in links["v1"]["unresolved_fields"] if x["field"]=="compliance")
            self.assertTrue(compliance["affects_compliance_gate"])
            self.assertEqual(compliance["affected_metric_statuses"],[])
            self.assertEqual(next(x for x in links["c2"]["unresolved_fields"] if x["field"]=="reliability")["affected_metric_statuses"],
                [dict(metric="reliability_failed",status="DECISION_SENSITIVE_UNKNOWN")])
            old={k:v for k,v in out.items() if k not in ("guardrail_sensitivity_review","cohort_evidence_review_fingerprint")}
            self.assertEqual(dict(old,cohort_evidence_review_fingerprint=_fingerprint(old)),ordinary)
            self.assertEqual(out,dispatch(dict(operation="review_g3_cohort_evidence",packet=p,experiment=e,design=d,g3_scope=g3,
                money_exports=[],allocations=[],journey_exports=[],event_exports=[],records=rows,
                include_guardrail_sensitivity=True,include_unresolved_outcome_recovery=recovery)))
            self.assertFalse(m["execution_authorized"]);self.assertFalse(m["actual_receipts_authenticated"])
        for bad in (None,0,1,"true",[]):
            with self.assertRaises(ValueError):review_g3_cohort_evidence(*args,include_guardrail_sensitivity=bad)
        with self.assertRaises(ValueError):
            cm._guardrail_sensitivity_from_checked_comparison(out["conditional_comparison"],rows[::-1])
        # Opt-in mutable diagnostic must not alter the original design or
        # fingerprinted sibling comparison through a shared tolerance dict.
        original_design=copy.deepcopy(d);original_comparison=copy.deepcopy(out["conditional_comparison"])
        diagnostic=out["guardrail_sensitivity_review"]["diagnostic"]
        diagnostic["metrics"][0]["predeclared_tolerance"]["maximum_regression_per_eligible"]="0.25"
        self.assertEqual(d,original_design)
        self.assertEqual(out["conditional_comparison"],original_comparison)
        standalone=cm.compare(p,e,d,rows,observed_through=END,include_guardrail_sensitivity=True)
        original_guardrails=copy.deepcopy(standalone["guardrail_comparisons"])
        standalone["guardrail_sensitivity"]["metrics"][0]["predeclared_tolerance"]["maximum_regression_per_eligible"]="0.75"
        self.assertEqual(standalone["guardrail_comparisons"],original_guardrails)
        self.assertEqual(d,original_design)


    def test_held_consolidated_review_does_not_compute_or_change_tasks(self):
        from unittest.mock import patch
        from execution_intelligence import _fingerprint
        import execution_workbench_cohort as cm
        from execution_workbench_g3 import review_g3_cohort_evidence,prepare_g3_cohort_review
        from execution_workbench_partial_outcomes import review
        from test_execution_workbench_partial_outcomes import partial,claim
        from test_execution_workbench_exposure import ev,record
        p,e,d,g3,rows=self.case();args=(p,e,d,g3,[],[],[],[],rows)
        def check(arguments,**kw):
            old=review_g3_cohort_evidence(*arguments,**kw)
            with patch.object(cm,"_guardrail_sensitivity",wraps=cm._guardrail_sensitivity) as diag:
                out=review_g3_cohort_evidence(*arguments,include_guardrail_sensitivity=True,**kw)
            self.assertEqual(diag.call_count,0)
            self.assertIsNone(out["conditional_comparison"])
            m=out["guardrail_sensitivity_review"]
            self.assertEqual(m["status"],"HELD");self.assertEqual(m["holds"],["CONSOLIDATED_G3_COMPARISON_HELD"])
            self.assertIsNone(m["diagnostic"]);self.assertEqual(m["task_metric_advisories"],[])
            stripped={k:v for k,v in out.items() if k not in ("guardrail_sensitivity_review","cohort_evidence_review_fingerprint")}
            self.assertEqual(dict(stripped,cohort_evidence_review_fingerprint=_fingerprint(stripped)),old)
            return out
        check((*args[:-1],rows[:-1]))
        check(args,exposure_records=[record("c2",[dict(ev("foreign","control"),receipt_ids=rows[0]["receipt_ids"])])])
        prior_records=[partial("c1","control",claim("paid_costs","999","prior-cost"))]
        prior=review(p,e,d,[],prior_records,observed_through=END)
        check(args,prior_outcome_context=dict(prior_complete_records=[],prior_partial_records=prior_records,
            expected_prior_review_fingerprint=prior["partial_outcome_review_fingerprint"]))
        plan=prepare_g3_cohort_review(p,e,d,g3)
        mq=next(q for q in plan["source_requests"] if q["function"]=="entriesOfKinds" and q["args"][0]["opportunityId"]=="opp-one")
        check((p,e,d,g3,[money_export(mq,[money_row("cost","COST",999)])],[alloc("cost","c1",999)],[],[],rows))
        f=G3AllocationContextTests();p,a,g3,ctx=f.case();from test_execution_workbench_allocation import recorded
        swapped=[dict(row,arm="variant" if row["arm"]=="control" else "control") for row in a["design"]["assignments"]]
        es,ds=recorded(p,a,assignments=swapped)
        check((p,es,ds,g3,[],[],[],[],f.rows(ds)),allocation_context=ctx)
