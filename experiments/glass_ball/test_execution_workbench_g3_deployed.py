"""Synthetic replay of exact hosted and canonical owner contracts, no receipts."""
import unittest
from test_execution_workbench_g3 import setup, money_row, money_export, alloc
from test_execution_workbench_cohort import fixture
from execution_workbench_g3 import (
    G3_REVISION, G3_CURRENT_REVISION, prepare_g3_cohort_review,
    review_g3_money_exports, review_g3_journey_exports, review_g3_cohort_evidence,
)
from execution_intelligence import _fingerprint

# All exact V5 revisions use inspected identical reader blobs.
REVISIONS = ("166055c10a7cc00b0dd85d27bd006e26f7eb5d4a", "01d67c1a466e4ee8a27a843ecaaf4c71e3d3f08c",
             "0c902a05d1070aa0a0303f077faac36d2cbff28d")
BLOBS = {
    "entriesOfKinds": "36aa17ed9f29e4427236f8ac9e4a37a94a5d5f58",
    "actionsFor": "f0fea21b9991bf72aff188afb40c9c326f581b49",
    "observationsFor": "da25caf3c28411138619257bfedc644d1203893e",
    "agreementsFor": "da25caf3c28411138619257bfedc644d1203893e",
    "listInvoices": "81d8e68ba4ff2a2f7c80f50cc55ee0708673b783",
    "fulfillmentsForOpportunity": "9dedd549230443e894baa569b801f89ada33d438",
    "fulfillmentEvents": "9dedd549230443e894baa569b801f89ada33d438",
    "listCommitments": "14a44bc5ab4503177776a1df87d7b2c0757458e3",
}


class DeployedG3Tests(unittest.TestCase):
    def test_exact_reader_pins_and_unresolved_unit_scope(self):
        p,e,o,d,g3=setup()
        legacy=prepare_g3_cohort_review(p,e,d,g3)
        self.assertEqual(legacy,prepare_g3_cohort_review(p,e,d,dict(g3,source_revision=G3_REVISION)))
        self.assertEqual(legacy["g3_revision"],G3_REVISION)
        identities=[]
        for rev in REVISIONS:
            scope=dict(g3,source_revision=rev)
            with self.subTest(revision=rev):
                plan=prepare_g3_cohort_review(p,e,d,scope)
                self.assertEqual({q["function"] for q in plan["source_requests"]},set(BLOBS)-{"fulfillmentEvents"})
                self.assertEqual(len(plan["source_requests"]),13)
                self.assertEqual(plan["units"][-1]["binding_status"],"G3_IDENTITY_MISSING")
                for q in plan["source_requests"]:
                    self.assertEqual(q["revision"],rev)
                    self.assertEqual(q["blob"],BLOBS[q["function"]])
                identities.append({q["request_id"] for q in plan["source_requests"]})
                self.assertFalse(plan["actual_receipts_authenticated"])
                self.assertFalse(plan["execution_authorized"])
                q=next(q for q in plan["source_requests"] if q["function"]=="fulfillmentsForOpportunity")
                at="2026-12-26T12:00:00Z"
                ful=dict(id="ful",projectId="fixture-project",opportunityId="opp-one",agreementId="agr",
                         kind="PERSON",createdAt=at,updatedAt=at)
                review=review_g3_journey_exports(p,e,d,scope,[money_export(q,[ful])],[])
                ev=review["dependent_event_requests"][0]
                self.assertEqual((ev["revision"],ev["blob"],ev["args"]),(rev,BLOBS["fulfillmentEvents"],["ful"]))
                self.assertFalse(review["best_proven"])
        for i,ids in enumerate(identities):
            for other in identities[i+1:]:self.assertFalse(ids&other)
        self.assertRaises(ValueError,prepare_g3_cohort_review,p,e,d,dict(g3,source_revision="not-inspected"))

    def test_only_inspected_asof_contract_may_request_historical_totals(self):
        p,e,o,d,g3=setup()
        _,_,_,rows=fixture()
        rows=[dict(r,customer_payments=r["settled_receipts"]) for r in rows]
        def inspect(rev):
            return review_g3_cohort_evidence(p,e,d,dict(g3,source_revision=rev),[],[],[],[],rows)
        def coverage(r):
            return next(t["scope"]["owner_coverage"] for t in r["review_tasks"]
                        if t["action"]=="RECONCILE_PROJECT_SHARED_COSTS")
        proposed=coverage(inspect(G3_CURRENT_REVISION))
        self.assertEqual(proposed["project_total_request"]["args"][0]["asOf"],e["closes_at"])
        self.assertIsNone(coverage(inspect(G3_REVISION))["project_total_request"])
        for rev in REVISIONS:
            with self.subTest(revision=rev):
                r=inspect(rev);c=coverage(r)
                self.assertIsNone(c["project_total_request"])
                self.assertIn("OWNER_ARCHIVE_REQUIRED",c["status"])
                self.assertEqual(c["bounded_row_context"]["blob"],BLOBS["entriesOfKinds"])
                self.assertFalse(c["bounded_row_context"]["complete_history_proven"])
                self.assertTrue(c["bounded_row_context"]["historical_owner_archive_required"])
                self.assertEqual(c["commitment_owner_projection"]["blob"],BLOBS["listCommitments"])
                self.assertFalse(c["unit_cost_completeness_proven"])
                self.assertFalse(r["best_proven"])
                self.assertFalse(r["execution_authorized"])
                # An archive-looking assertion forged from the proposal is not a valid request.
                forged=dict(request_id=proposed["project_total_request"]["request_id"],
                    source_revision=rev, source_blob=BLOBS["entriesOfKinds"],project_id="fixture-project",
                    currency="USD",cutoff=e["closes_at"],captured_at="2027-01-02T12:00:00Z",
                    claimed_complete_as_of=True,totals_by_kind={"COST":0})
                forged["export_fingerprint"]=_fingerprint(forged)
                with self.assertRaises(ValueError):
                    review_g3_cohort_evidence(p,e,d,dict(g3,source_revision=rev),[],[],[],[],rows,project_total_export=forged)

    def test_native_instant_and_revision_bound_export(self):
        p,e,o,d,g3=setup()
        def request(scope):
            plan=prepare_g3_cohort_review(p,e,d,scope)
            return next(q for q in plan["source_requests"] if q["function"]=="entriesOfKinds")
        legacy=request(g3)
        for rev in REVISIONS:
            with self.subTest(revision=rev):
                scope=dict(g3,source_revision=rev);q=request(scope)
                row=money_row("settled","SETTLEMENT",8000,ref="fixture-settlement",
                    occurred="2026-12-26T07:00:00.123-05:00",
                    created="2026-12-26T12:00:01.000Z",
                    available="2026-12-26T13:00:02.100+01:00")
                ex=money_export(q,[row]);a=[alloc("settled","c1",8000)]
                actual=review_g3_money_exports(p,e,d,scope,[ex],a)
                self.assertEqual(actual["row_reviews"][0]["flags"],[])
                self.assertFalse(actual["actual_receipts_authenticated"])
                for key,value in [("source_blob",legacy["blob"]),*(("source_revision",other) for other in REVISIONS if other!=rev)]:
                    bad=dict(ex,**{key:value});bad.pop("export_fingerprint")
                    bad["export_fingerprint"]=_fingerprint(bad)
                    with self.assertRaises(ValueError):review_g3_money_exports(p,e,d,scope,[bad],a)
                for value in ("2026-12-26T12:00:00.1234Z", "2026-12-26T12:00:00+24:00"):
                    bad_row=dict(row,occurredAt=value)
                    with self.assertRaises(ValueError):
                        review_g3_money_exports(p,e,d,scope,[money_export(q,[bad_row])],a)

    def test_native_journey_instants_preserve_source_projection_and_cutoff(self):
        p,e,o,d,g3=setup()
        _,_,_,rows=fixture()
        records=[dict(r,customer_payments=r["settled_receipts"]) for r in rows]
        for rev in REVISIONS:
            with self.subTest(revision=rev):
                scope=dict(g3,source_revision=rev)
                plan=prepare_g3_cohort_review(p,e,d,scope)
                q={x["function"]:x for x in plan["source_requests"] if (
                    x["function"]=="listCommitments" or "opp-one" in x["args"] or
                    any(isinstance(a,dict) and a.get("opportunityId")=="opp-one" for a in x["args"]))}
                common=dict(projectId="fixture-project",opportunityId="opp-one",
                            createdAt="2026-12-26T12:00:01.000Z")
                obs=dict(common,id="observation",kind="BUYER_ACCEPTED",source="PROVIDER",
                    amountCents=None,currency=None,observedAt="2026-12-26T07:00:00.123-05:00",
                    requestKeySha256=_fingerprint("observation"))
                commit=dict(common,id="commitment",amountCents=800,currency="USD",state="SETTLED",
                    spentCents=800,settledAt="2026-12-26T13:00:02.100+01:00",releasedAt=None,
                    updatedAt="2026-12-26T12:00:03.000Z",idempotencyKeySha256=_fingerprint("commitment"))
                exports=[money_export(q["observationsFor"],[obs]),money_export(q["listCommitments"],[commit])]
                r=review_g3_cohort_evidence(p,e,d,scope,[],[],exports,[],records)
                by={x["row_id"]:x for x in r["journey_review"]["row_reviews"]}
                self.assertEqual(by["observation"]["projection"],obs)
                self.assertEqual(by["observation"]["row_fingerprint"],_fingerprint(obs))
                self.assertEqual(by["commitment"]["projection"],commit)
                self.assertFalse(r["actual_receipts_authenticated"])
                self.assertFalse(r["best_proven"])
                for value in ("2026-12-26T12:00:00.1234Z","2026-12-26T12:00:00+24:00"):
                    bad=money_export(q["observationsFor"],[dict(obs,observedAt=value)])
                    with self.assertRaises(ValueError):
                        review_g3_journey_exports(p,e,d,scope,[bad],[])
                # Experiment/capture metadata remains explicit UTC even when native rows accept offsets.
                bad=dict(exports[0],captured_at="2027-01-02T07:00:00-05:00")
                bad.pop("export_fingerprint");bad["export_fingerprint"]=_fingerprint(bad)
                with self.assertRaises(ValueError):review_g3_journey_exports(p,e,d,scope,[bad],[])
