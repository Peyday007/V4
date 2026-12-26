"""Controlled source-startup checks; genuine failures only in separate replay."""
import copy, unittest
import investigation, qualification
import plan_integration as p
import test_objective_fit_packet
from test_plan_integration import invoke
from test_plan_review_response import shaped, synthetic_pass_shape, fake_receipt
from test_investigation import finding


def startup_case():
    s,_,proposal,g=test_objective_fit_packet.ObjectiveFitPacket().feasible()
    d=s["investigations"]["dossiers"]["freight"][-1]
    d["findings"].append(finding("license","The initial broker license fee is $50.",50,50))
    d["model"]["startup"]=[
        {"what":"broker license fee","low":50,"high":50,"finding_ids":["license"]},
        {"what":"bond collateral or working capital","low":None,"high":None,"finding_ids":["obligation_gate"]},
    ]
    d["challenge_fingerprint"]=investigation.decision_fingerprint(d["model"],d["findings"],d["frame"],None)
    packet=qualification.review_packets(s)[0]
    proposal["gb2_binding"]["packet_fingerprint"]=packet["fingerprint"]
    proposal["setup_cost"]=50
    return s,proposal,g,packet


class StartupSourceBinding(unittest.TestCase):
    def test_exact_unit_cost_cannot_bypass_startup_translation(self):
        s,proposal,g,packet=startup_case()
        self.assertEqual(packet["startup"]["items"][0]["low"],50)
        self.assertEqual(len(packet["startup"]["items"]),1)
        result=invoke(s,[proposal],g)
        worksheet=result["gb2_integration"]["construction_worksheets"][0]
        self.assertEqual(worksheet["source_startup_authority"]["raw_declarations"],packet["model"]["startup"])
        self.assertTrue(worksheet["source_startup_authority"]["priced_subset_only"])
        out=result["proposals"][0]["gb2_binding"]
        self.assertNotIn("objective_fit_review_request",out)
        self.assertIn("source_to_local_translation_request",out)
        req=out["source_to_local_translation_request"]
        self.assertEqual(req["numeric_reconciliation"]["status"],"TRANSLATION_REQUIRED")
        checks=req["review_response_schema"]["checks"]
        self.assertEqual(checks["startup:0"]["candidate_finding_ids"],["license"])
        self.assertEqual(checks["startup:1"]["candidate_finding_ids"],["obligation_gate"])
        self.assertEqual(checks["startup:1"]["source_declaration"]["low"],None)
        self.assertFalse(req["execution_authorized"])

    def test_startup_cannot_be_omitted_or_moved_to_revenue(self):
        s,proposal,g,_=startup_case()
        # Explicit local acquisition cost forces old and new complex paths.
        proposal.update(acquisition_cost_scope="PER_DISTINCT_ELIGIBLE_CONTACT_EXCLUDED_FROM_OTHER_COSTS",acquisition_cost_per_contact=1)
        req=invoke(s,[proposal],g)["proposals"][0]["gb2_binding"]["source_to_local_translation_request"]
        self.assertIn("startup:0",req["review_response_schema"]["checks"])
        good=shaped(req)
        self.assertTrue(p.validate_plan_review_response(req,good)["valid_response"])
        invalid=copy.deepcopy(good)
        del invalid["checks"]["startup:1"]
        self.assertFalse(p.validate_plan_review_response(req,invalid)["valid_response"])
        def mark_local(response,term):
            response["checks"]["local:"+term].update(status="SUPPORTED",reason="Controlled local evidence assertion.",decisive_next_check=None,support_evidence=[fake_receipt("local-"+term)])
        for term in ("price","cost_per_sale","fee_rate"):
            invalid=copy.deepcopy(good)
            mark_local(invalid,term)
            row=invalid["checks"]["startup:1"]
            row.update(status="SUPPORTED",reason="Controlled incorrect mapping of collateral.",decisive_next_check=None,
                       mapped_local_terms=[term],support_evidence=[fake_receipt("startup")])
            for k in ("obligation_gate",):
                row["support_evidence"].append({"kind":"packet_finding","id":k,"sha256":req["review_response_schema"]["context_references"]["packet_finding:"+k]["sha256"]})
            self.assertFalse(p.validate_plan_review_response(req,invalid)["valid_response"])
        covered=copy.deepcopy(good)
        mark_local(covered,"setup_cost")
        ref={"kind":"packet_finding","id":"license","sha256":req["review_response_schema"]["context_references"]["packet_finding:license"]["sha256"]}
        covered["checks"]["startup:0"].update(status="SUPPORTED",reason="Controlled source setup expense claim.",decisive_next_check=None,mapped_local_terms=["setup_cost"],support_evidence=[covered["checks"]["local:setup_cost"]["support_evidence"][0],ref])
        event=req["review_response_schema"]["cash_allocation_contract"]["complex_local"]["events"]["setup_cost"]
        covered["checks"]["startup:0"]["cash_allocations"]=[dict(event_id="setup_cost",amount=event["amount"],
            receipt=covered["checks"]["local:setup_cost"]["support_evidence"][0],line_locator="lines:1-1",event_scope=copy.deepcopy(event["event_scope"]))]
        receipt=p.validate_plan_review_response(req,covered)
        self.assertTrue(receipt["valid_response"])
        self.assertFalse(receipt["evidence_verified"])
        self.assertFalse(receipt["translation_verified"])
        mismatch=copy.deepcopy(covered);mismatch["checks"]["startup:0"]["support_evidence"][0]=fake_receipt("unrelated")
        self.assertFalse(p.validate_plan_review_response(req,mismatch)["valid_response"])
        # No source-row proof can be replaced by a generic check.
        bad=copy.deepcopy(covered);bad["checks"]["startup:0"]["support_evidence"]=[fake_receipt("license")]
        self.assertFalse(p.validate_plan_review_response(req,bad)["valid_response"])
