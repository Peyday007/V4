"""G2 owner-generated held fixtures, not live commercial outcomes."""
import copy
import hashlib
import json
import lzma
from pathlib import Path
import unittest

from execution_intelligence import _fingerprint
from execution_workbench_gb1 import _gb1_digest
from execution_workbench_gb1_held_work import prepare_held_work, PUBLIC_CONTEXT, REQUIREMENTS
from execution_workbench_cli import dispatch

FIXTURE=Path(__file__).with_name("goal5_g2_held_work_fixture_20261226.json.xz")
FIXTURE_SHA="763f7dd5862146d917330845ea09fd5007d4412ba4c329241a78fddda758a0ca"
AT="2026-12-26T22:00:00Z"

def raw(value):
    b=json.dumps(value,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode()
    return b,hashlib.sha256(b).hexdigest()

class HeldWork(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        b=FIXTURE.read_bytes()
        assert hashlib.sha256(b).hexdigest()==FIXTURE_SHA
        fixture=json.loads(lzma.decompress(b))
        cls.packet=fixture["packet"]
        cls.cases={c["label"]:c["contract"] for c in fixture["cases"]}

    def run_case(self, contract, selection=(), packet=None, **kwargs):
        return prepare_held_work(*raw(contract),*raw(self.packet if packet is None else packet),
            origin=kwargs.get("origin","FIXTURE"),as_of=kwargs.get("as_of",AT),check_ids=list(selection))

    def test_exact_all_held_requirements_and_evidence_retained(self):
        for label,c in self.cases.items():
            with self.subTest(label=label):
                r=self.run_case(c,REQUIREMENTS)
                self.assertEqual(r["contract"],c)
                self.assertEqual(r["candidate_packet"],self.packet)
                self.assertEqual(set(r["routes"]),set(c["evidence_requirements"]))
                for key,row in r["routes"].items():
                    self.assertEqual(row["requirement"],c["evidence_requirements"][key]["requirement"])
                    self.assertFalse(row["verified"])
                    self.assertTrue(row["original_proof_required"])
                self.assertFalse(r["execution_authorized"])
                self.assertFalse(r["evidence_verified"])
                self.assertFalse(r["independent_lineage_verified"])
                self.assertFalse(r["review_request_created"])

    def test_selective_context_only_when_scope_established(self):
        for label in ("scoped","no_references","changed_objective","changed_event","unbounded"):
            with self.subTest(label=label):
                r=self.run_case(self.cases[label],["bounded_contract","capture_and_payout","capacity"])
                self.assertEqual(set(r["selected_context_task_ids"]),{"bounded_contract","capacity"})
                self.assertEqual(r["routes"]["capture_and_payout"]["route"],"ORIGINAL_SETTLEMENT_RECEIPTS_REQUIRED")
                self.assertEqual(len(r["request"]["supplemental"]),2)
                self.assertTrue(all(not row["verified"] for row in r["routes"].values()))
                self.assertEqual(r["request"]["scope"]["plan_id"],self.cases[label]["fingerprint"])
        for label in ("unscoped","invalid_reference"):
            r=self.run_case(self.cases[label],PUBLIC_CONTEXT)
            self.assertFalse(r["selected_context_task_ids"])
            self.assertIsNone(r["request"])
            self.assertTrue(r["scope_or_reference_blockers"])
        self.assertIsNone(self.run_case(self.cases["scoped"])["request"])

    def test_material_changes_do_not_reuse_task_identity(self):
        base=self.run_case(self.cases["scoped"],["bounded_contract"])
        for label in ("changed_objective","changed_event","unbounded","no_references"):
            other=self.run_case(self.cases[label],["bounded_contract"])
            self.assertNotEqual(base["selected_context_task_ids"],other["selected_context_task_ids"])

    def test_tamper_and_malformed_protocol_rejected(self):
        original=self.cases["scoped"]
        def reject(change, refresh=True):
            c=copy.deepcopy(original);change(c)
            if refresh:c["fingerprint"]=_gb1_digest({k:v for k,v in c.items() if k!="fingerprint"})
            with self.assertRaises(ValueError):self.run_case(c,["bounded_contract"])
        reject(lambda c:c.update(execution_authorized=True))
        reject(lambda c:c.update(evidence_verified=True))
        reject(lambda c:c.update(authority="APPROVED"))
        reject(lambda c:c["evidence_requirements"].pop("capacity"))
        reject(lambda c:c["evidence_requirements"]["capacity"].update(verified=True))
        reject(lambda c:c.update(ledger_sha256="invalid"))
        reject(lambda c:c.update(candidate="other"))
        reject(lambda c:c.update(reference_status="NO_REFERENCES_SUBMITTED"))
        reject(lambda c:c["retained_source_context"][next(iter(c["retained_source_context"]))].update(excerpt="altered"))
        reject(lambda c:c["local_evidence_links"]["preproof_work_contract.draft_cost_per_attempt"][0].update(local_scope_verified=True))
        reject(lambda c:c.update(candidate_packet_fingerprint="0"*64))
        reject(lambda c:c.update(objective={"objective":"different"}),False)
        packet=copy.deepcopy(self.packet);packet["frame"]["customer"]="other"
        with self.assertRaises(ValueError):self.run_case(original,packet=packet)
        packet["fingerprint"]=_fingerprint({k:v for k,v in packet.items() if k!="fingerprint"})
        with self.assertRaises(ValueError):self.run_case(original,packet=packet)
        for selected in (["bogus"],["capacity","capacity"]):
            with self.assertRaises(ValueError):self.run_case(original,selected)

    def test_cli_exact_bytes_matches_callable(self):
        c=self.cases["scoped"];cr,ch=raw(c);pr,ph=raw(self.packet)
        envelope=dict(operation="prepare_gb1_held_work",contract_json=cr.decode(),contract_sha256=ch,
                      candidate_packet_json=pr.decode(),candidate_packet_sha256=ph,origin="FIXTURE",
                      as_of=AT,check_ids=["capacity"])
        self.assertEqual(dispatch(envelope),self.run_case(c,["capacity"]))
        with self.assertRaises(ValueError):dispatch(dict(envelope,contract_sha256="0"*64))
        with self.assertRaises(ValueError):dispatch(dict(envelope,execute=True))

if __name__=="__main__":unittest.main()
