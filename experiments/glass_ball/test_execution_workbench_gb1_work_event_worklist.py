"""Unresolved work-event proof routing against exact upstream audit fixtures."""
import hashlib
import json
import lzma
from pathlib import Path
import unittest

from test_execution_workbench_gb1_work_events import fixtures,prepare
from test_execution_workbench_gb1_work_event_recovery import invoke,pool

PARTIAL=Path(__file__).with_name("goal5_g2_work_event_partial_fixture_20261226.json.xz")

def partial():
    b=PARTIAL.read_bytes()
    assert hashlib.sha256(b).hexdigest()=="effea6cf114eb727cfc4f19886fd6d9668a78ec887f24061192d43315fcc5915"
    return json.loads(lzma.decompress(b))["cases"][0]

class EventWorklist(unittest.TestCase):
    def test_matches_competent_manual_requirement_claim_join(self):
        for c in fixtures()+[partial()]:
            with self.subTest(case=c["label"]):
                m=c["contract"]["work_event_receipt_contract"];a=c["contract"]["work_event_receipt_claim_audit"]
                expected=[]
                for ident in a["unresolved_requirements"]:
                    row=next(r for r in m["requirements"] if r["id"]==ident)
                    rows=[(i,r) for i,r in enumerate(a.get("claimed_rows",[])) if r["requirement_id"]==ident]
                    expected.append((row,rows))
                w=prepare(c)["work_event_recovery"];work=w["unresolved_claim_worklist"]
                self.assertEqual(len(work),len(expected))
                self.assertEqual(w["event_scope_status"],m["scope_status"])
                for item,(r,rows) in zip(work,expected):
                    self.assertEqual(item["requirement"],r)
                    self.assertEqual(item["claimed_rows"],[dict(row_index=i,occurrence_id=x["occurrence_id"],receipt=x["receipt"],
                                line_locator=x["line_locator"],amount=x["amount"],owner_minutes=x["owner_minutes"]) for i,x in rows])
                    self.assertEqual(item["route"],"REPAIR_CURRENT_INVALID_CLAIM_SET" if a["status"]=="INVALID_EVENT_RECEIPT_CLAIMS"
                                     else "RECONCILE_INCOMPLETE_DECLARED_ALLOCATION" if rows else "SUPPLY_MISSING_EXACT_EVENT_CLAIM")
                    self.assertFalse(item["evidence_verified"]);self.assertFalse(item["execution_authorized"])
                self.assertEqual(invoke([c],pool([c]))["route_diagnostics"][0]["unresolved_claim_worklist"],work)
                if c["label"]=="unscoped":self.assertIn("CONFIRM_DECLARED_EVENT_SCOPE",w["pending_claim_actions"])
                if c["label"]=="empty":self.assertIn("REVIEW_NO_DECLARED_EVENTS",w["pending_claim_actions"])
                if c["label"]=="bad_claims":self.assertIn("REPAIR_CURRENT_INVALID_CLAIM_SET",w["pending_claim_actions"])
                if c["label"]=="partial_claim":
                    self.assertEqual(work[0]["requirement"]["amount"],"110")
                    self.assertEqual(work[0]["claimed_rows"][0]["amount"],"15")
                    self.assertNotIn("missing_amount",work[0])
