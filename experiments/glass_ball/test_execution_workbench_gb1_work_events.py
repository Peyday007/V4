"""Exact current GB1 controlled held work contract; no real receipts."""
import copy
import hashlib
import json
import lzma
from pathlib import Path
import unittest

from execution_workbench_gb1 import _gb1_digest
from execution_workbench_gb1_held_work import prepare_held_work
from test_execution_workbench_gb1_held_work import raw, AT

FIXTURE=Path(__file__).with_name("goal5_g2_work_event_fixture_20261226.json.xz")

def fixtures():
    b=FIXTURE.read_bytes()
    assert hashlib.sha256(b).hexdigest()=="468c1b884ae96587e8a4a6e587d02409f39cac803f3beaadca67216bd42d3586"
    return json.loads(lzma.decompress(b))["cases"]

def prepare(case,selected=()):
    return prepare_held_work(*raw(case["contract"]),*raw(case["packet"]),
        origin="FIXTURE",as_of=AT,check_ids=list(selected))

def refresh(c):
    c["fingerprint"]=_gb1_digest({k:v for k,v in c.items() if k!="fingerprint"})

class WorkEvents(unittest.TestCase):
    def test_exact_current_inventory(self):
        for c in fixtures():
            with self.subTest(label=c["label"]):
                r=prepare(c)
                original=c["contract"]
                m=original["work_event_receipt_contract"];a=original["work_event_receipt_claim_audit"]
                w=r["work_event_recovery"]
                self.assertEqual(r["contract"],original)
                self.assertEqual(w["work_event_contract_fingerprint"],m["fingerprint"])
                self.assertEqual(w["claim_status"],a["status"])
                self.assertEqual(w["unresolved_requirements"],a.get("unresolved_requirements",[]))
                self.assertEqual(w["requirement_count"],len(m["requirements"]))
                self.assertEqual(w["submitted_claims_sha256"],a.get("submitted_claims_sha256"))
                self.assertEqual(w["claimed_row_count"],len(a.get("claimed_rows",[])))
                self.assertEqual([(d["id"],d["sha256"]) for d in w["receipt_addresses"]],
                                 [(d["id"],d["sha256"]) for d in a.get("external_receipt_addresses",[])])
                recovered=[x for d in w["receipt_addresses"] for x in d["claims"]]
                self.assertEqual(sorted(x["row_index"] for x in recovered),list(range(len(a.get("claimed_rows",[])))))
                for x in recovered:
                    row=a["claimed_rows"][x["row_index"]]
                    self.assertEqual(x["requirement_id"],row["requirement_id"])
                    self.assertEqual(x["occurrence_id"],row["occurrence_id"])
                    self.assertEqual(x["line_locator"],row["line_locator"])
                self.assertFalse(w["execution_authorized"])
                self.assertFalse(w["evidence_verified"])
                self.assertIsNone(r["request"])

    def test_new_shape_keeps_public_context_selected_only(self):
        c=fixtures()[0];r=prepare(c,["capacity","capture_and_payout"])
        self.assertEqual(set(r["selected_context_task_ids"]),{"capacity"})
        self.assertFalse(r["work_event_recovery"]["receipt_authenticated"])
        r=prepare(next(c for c in fixtures() if c["label"]=="unscoped"),["capacity"])
        self.assertIsNone(r["request"])

    def test_reject_modified_nested_addresses_flags_and_scope(self):
        c=fixtures()[0]
        for label in ("outer_half","nested_digest","nested_anchor","audit_authority","row_change","extra_address","public_alias","status_upgrade"):
            with self.subTest(label=label):
                q=copy.deepcopy(c);h=q["contract"];m=h["work_event_receipt_contract"];a=h["work_event_receipt_claim_audit"]
                if label=="outer_half":h.pop("work_event_receipt_contract")
                elif label=="nested_digest":m["fingerprint"]="0"*64
                elif label=="nested_anchor":m["objective_proposal_fingerprint"]="0"*64;refresh(m)
                elif label=="audit_authority":a["execution_authorized"]=True
                elif label=="row_change":a["claimed_rows"][0]["occurrence_id"]="changed"
                elif label=="extra_address":a["external_receipt_addresses"].append(dict(id="extra",sha256="0"*64))
                elif label=="public_alias":
                    m["retained_context_not_receipt_digests"].append(a["external_receipt_addresses"][0]["sha256"]);refresh(m)
                else:a["status"]="VERIFIED"
                refresh(h)
                with self.assertRaises(ValueError):prepare(q)
