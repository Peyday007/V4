"""Controlled original G2 holds; no actual transactions."""
import copy
import hashlib
import json
import lzma
from pathlib import Path
import unittest
from execution_workbench_gb1_held_payer import prepare_held_payer
from execution_workbench_gb1 import _gb1_digest
from execution_workbench_cli import dispatch
from test_execution_workbench_gb1_held_work import raw
FIXTURE=Path(__file__).with_name("goal5_g2_held_payer_fixture_20261226.json.xz")

class HeldPayer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        b=FIXTURE.read_bytes()
        assert hashlib.sha256(b).hexdigest()=="9d9a8ab91182286088b72ad9e307b30f4ffb11c679345aa3045fbd213788fbe9"
        f=json.loads(lzma.decompress(b));cls.packet=f["packet"];cls.cases={x["label"]:x["contract"] for x in f["cases"]}
    def run_case(self,c):return prepare_held_payer(*raw(c),*raw(self.packet),origin="FIXTURE")
    def test_all_requirements_events_and_unknowns_preserved(self):
        for label,c in self.cases.items():
            with self.subTest(label=label):
                r=self.run_case(c);a=c["cash_allocation_contract"]["complex_local"]
                self.assertEqual(r["contract"],c)
                self.assertEqual(set(r["requirements"]),set(c["evidence_requirements"]))
                self.assertEqual({k:v["declared_event"] for k,v in r["events"].items()},a["events"])
                self.assertEqual(r["unresolved_events"],a["unresolved_events"])
                self.assertTrue(all(not x["verified"] for x in r["events"].values()))
                self.assertFalse(r["execution_authorized"]);self.assertFalse(r["evidence_verified"])
                self.assertIsNone(r["public_research_request"])
        unknown=self.run_case(self.cases["unknown_vendor"])
        self.assertIn("vendor_payment",unknown["unresolved_events"]);self.assertNotIn("vendor_payment",unknown["events"])
    def test_three_distinct_payer_roles_do_not_merge(self):
        for route,expected in (("BUYER_PAYS_VENDOR_DIRECT","OUTSIDE_OPERATOR_CASH"),("COORDINATOR_BEAR_UNREIMBURSED","OPERATOR_EXPENSE"),("COORDINATOR_ADVANCES_REIMBURSED","OPERATOR_PRINCIPAL_DISBURSEMENT")):
            r=self.run_case(self.cases[route])
            self.assertEqual(r["events"]["price"]["declared_economic_effect"],"OWN_EARNED_FEE")
            self.assertEqual(r["events"]["vendor_payment"]["declared_economic_effect"],expected)
            self.assertEqual("vendor_principal_clearance" in r["events"],route=="COORDINATOR_ADVANCES_REIMBURSED")
        a=self.run_case(self.cases["COORDINATOR_ADVANCES_REIMBURSED"])
        self.assertEqual(a["events"]["vendor_principal_clearance"]["declared_economic_effect"],"PRINCIPAL_RECOVERY_NOT_EARNED_REVENUE")
    def test_tamper_and_cli(self):
        c=self.cases["COORDINATOR_ADVANCES_REIMBURSED"]
        for mutate in (lambda x:x.update(execution_authorized=True),lambda x:x["evidence_requirements"].pop("earned_fee"),
                       lambda x:x["cash_allocation_contract"]["receipt_line_locator_contract"].update(syntax="other"),
                       lambda x:x.update(candidate_packet_fingerprint="0"*64),
                       lambda x:x["cash_allocation_contract"]["complex_local"]["events"]["vendor_payment"]["event_scope"].update(economic_effect="OWN_EARNED_FEE")):
            x=copy.deepcopy(c);mutate(x);x["fingerprint"]=_gb1_digest({k:v for k,v in x.items() if k!="fingerprint"})
            with self.assertRaises(ValueError):self.run_case(x)
        b,d=raw(c);p,h=raw(self.packet)
        self.assertEqual(dispatch(dict(operation="prepare_gb1_held_payer",contract_json=b.decode(),contract_sha256=d,candidate_packet_json=p.decode(),candidate_packet_sha256=h,origin="FIXTURE")),self.run_case(c))
