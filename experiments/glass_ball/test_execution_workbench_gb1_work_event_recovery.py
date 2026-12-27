"""Byte packaging against exact upstream manual recovery fixtures."""
import copy
import unittest

from execution_workbench_cli import dispatch
from test_execution_workbench_gb1_work_events import fixtures, raw, AT

def route(c):
    cr,ch=raw(c["contract"]);pr,ph=raw(c["packet"])
    return dict(contract_json=cr.decode(),contract_sha256=ch,candidate_packet_json=pr.decode(),candidate_packet_sha256=ph)

def pool(cases):
    return list({(d["id"],d["sha256"]):d for c in cases if c["manual"] for d in c["manual"]["routes"][0]["receipts"]}.values())

def invoke(cases, originals):
    return dispatch(dict(operation="prepare_gb1_work_event_receipt_recovery_manifest",origin="FIXTURE",as_of=AT,
                         routes=[route(c) for c in cases],originals=originals))

class EventRecovery(unittest.TestCase):
    def test_exact_manual_manifests_and_preserved_holds(self):
        for c in fixtures():
            with self.subTest(label=c["label"]):
                r=invoke([c],pool([c]));a=c["contract"]["work_event_receipt_claim_audit"]
                self.assertEqual(r["manifest"],c["manual"])
                self.assertEqual(r["route_diagnostics"][0]["unresolved_requirements"],a["unresolved_requirements"])
                self.assertEqual(r["route_diagnostics"][0]["claim_status"],a["status"])
                self.assertFalse(r["actual_observations"]);self.assertFalse(r["receipt_authenticated"])
                self.assertFalse(r["receipt_lines_verified"]);self.assertFalse(r["execution_authorized"])
                self.assertFalse(r["evidence_verified"])
                if c["manual"] is not None:
                    self.assertEqual(r["missing_count"],0)
                    self.assertEqual(r["routed_receipt_count"],len(pool([c])))
                    missing=invoke([c],[])
                    self.assertEqual(missing["manifest"]["routes"][0]["receipts"],[])
                    self.assertEqual(missing["missing_count"],len(pool([c])))
                    self.assertEqual(missing["status"],"HOLD_MISSING_ORIGINAL_BYTES")
                else:
                    self.assertEqual(r["status"],"HOLD_NO_RECOVERABLE_ORIGINAL_ADDRESSES")

    def test_shared_exact_pool_routes_every_occurrence_and_omissions(self):
        cs=[c for c in fixtures() if c["label"] in ("complete","omitted_fee","unpaid","refunded","split_documents","bad_claims")]
        p=pool(cs);r=invoke(cs,p)
        self.assertEqual(r["unique_supplied_count"],2)
        manual=[c["manual"]["routes"][0] for c in cs if c["manual"]]
        self.assertEqual(r["manifest"],dict(protocol="gb1_held_work_receipt_recovery_v1",routes=manual))
        self.assertEqual(r["routed_receipt_count"],6)
        self.assertEqual(r["status"],"HOLD_UNRESOLVED_EVENT_CLAIMS")
        self.assertEqual(len(r["route_diagnostics"]),len(cs))
        self.assertEqual(sum(len(d["missing"]) for d in r["route_diagnostics"]),0)
        missing=invoke(cs,p[:1])
        self.assertEqual(missing["missing_count"],1)
        self.assertEqual(missing["route_diagnostics"][-1]["missing"][0]["id"],p[1]["id"])
        self.assertTrue(missing["route_diagnostics"][-1]["missing"][0]["claims"])

    def test_refuse_bad_pool_cross_objective_and_duplicate_routes(self):
        cs={c["label"]:c for c in fixtures()};c=cs["complete"];p=pool([c]);doc=p[0]
        for children,originals in (([c,c],p),([c,cs["changed_objective"]],p),([c],p+p),
                                  ([c],[dict(doc,id="not-requested")]),([c],[dict(doc,data_base64="YQ==")]),
                                  ([c],[dict(doc,data_base64="?")]),([cs["bad_claims"]],p)):
            with self.subTest(children=len(children),originals=len(originals)):
                with self.assertRaises(ValueError):invoke(children,originals)
        r=route(c);r["contract_sha256"]="0"*64
        with self.assertRaises(ValueError):
            dispatch(dict(operation="prepare_gb1_work_event_receipt_recovery_manifest",origin="FIXTURE",as_of=AT,routes=[r],originals=p))
