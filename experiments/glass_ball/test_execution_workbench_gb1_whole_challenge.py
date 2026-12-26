"""Exact G2 owner-generated controls, never actual plan/economic proof."""
import copy
import hashlib
import json
import lzma
from pathlib import Path
import unittest

from execution_workbench_cli import dispatch
from execution_workbench_gb1 import _gb1_digest
from execution_workbench_gb1_resolution import _canonical

FIXTURE=Path(__file__).with_name("goal5_g2_whole_challenge_fixture_20261226.json.xz")
def cases():
    return json.loads(lzma.decompress(FIXTURE.read_bytes()))["cases"]
def envelope(case,op="prepare_gb1_whole_challenge"):
    inputs=_canonical(dict(objective=case["goal"],proposals=case["proposals"]))
    result=_canonical(case["result"])
    return dict(operation=op,inputs_json=inputs.decode(),inputs_sha256=hashlib.sha256(inputs).hexdigest(),
        result_json=result.decode(),result_sha256=hashlib.sha256(result).hexdigest(),
        manifest_fingerprint=case["result"]["gb2_integration"]["whole_plan_challenge_manifest"]["fingerprint"],
        origin="FIXTURE")

class WholeChallenge(unittest.TestCase):
    def test_owner_cases_preserve_every_alternative_and_exact_address(self):
        for case in cases():
            with self.subTest(case=case["name"]):
                got=dispatch(envelope(case))
                manifest=case["result"]["gb2_integration"]["whole_plan_challenge_manifest"]
                self.assertEqual(got["original_manifest"],manifest)
                self.assertEqual([a["alternative"] for a in got["alternatives"]],manifest["alternatives"])
                self.assertEqual(got["no_action"],manifest["no_action_alternative"])
                expected={(r["id"],r["sha256"],a["index"],role["check_id"],role["role"])
                    for a in manifest["alternatives"] for r in a["external_receipt_addresses"] for role in r["check_roles"]}
                actual={(r["id"],r["sha256"],a["alternative_index"],a["check_id"],a["role"])
                    for r in got["receipt_work"] for a in r["associations"]}
                self.assertEqual(expected,actual)
                self.assertEqual(len(got["receipt_work"]),len({(i,h) for i,h,_,_,_ in expected}))
                self.assertEqual(got["status"],"HOLD_OWNER_PREREQUISITES")
                self.assertFalse(got["execution_authorized"])
                self.assertFalse(got["independent_review_authenticated"])
                self.assertIsNone(got["selected_alternative"])

    def test_stale_scope_alternative_and_result_mutations_refused(self):
        original=cases()[0]
        for mode in ("goal","order","alternate","audit","receipt","manifest","rehashed_row","rehashed_role"):
            c=copy.deepcopy(original)
            if mode=="goal":c["goal"]["target"]=1
            elif mode=="order":c["proposals"].reverse()
            elif mode=="alternate":c["proposals"][1]["refund_reserve"]=999
            elif mode=="audit":c["result"]["proposals"][0]["verdict"]="APPROVED"
            elif mode=="receipt":c["result"]["gb2_integration"]["plan_review_receipts"]=[]
            else:
                m=c["result"]["gb2_integration"]["whole_plan_challenge_manifest"]
                if mode=="manifest":m["execution_authorized"]=True
                elif mode=="rehashed_row":m["alternatives"][0]["audit_sha256"]="0"*64
                else:m["alternatives"][0]["external_receipt_addresses"][0]["check_roles"]=[]
                m["fingerprint"]=_gb1_digest({k:v for k,v in m.items() if k!="fingerprint"})
            with self.subTest(mode=mode),self.assertRaises(ValueError):dispatch(envelope(c))
        e=envelope(original)
        for invalid in (dict(e,origin="SELF_DISCOVERED"),dict(e,manifest_fingerprint="0"*64),
                        dict(e,result_sha256="0"*64)):
            with self.assertRaises(ValueError):dispatch(invalid)

    def test_deliberately_selected_route_uses_existing_resolution_adapter(self):
        c=next(c for c in cases() if c["name"]=="contradicted")
        old=c["result"]["proposals"][0]["gb2_binding"]["plan_review_resolution"]
        cid=next(k for k,v in old["checks"].items() if v["claimed_status"]=="CONTRADICTED")
        e=dict(envelope(c,"prepare_gb1_whole_alternative_checks"),alternative_index=0,
               as_of="2026-12-26T00:00:00Z",focus={},check_ids=[cid],waves=[])
        got=dispatch(e)
        self.assertEqual(got["manifest_fingerprint"],e["manifest_fingerprint"])
        self.assertEqual(got["alternative_index"],0)
        self.assertEqual(got["resolution_context"]["checks"][cid]["route"],"CONTRADICTION_INDEPENDENT_REVIEW_REQUIRED")
        self.assertFalse(got["execution_authorized"])
        self.assertFalse(got["resolution_context"]["selected_public_context_check_ids"])
        for bad in (dict(e,alternative_index=1),dict(e,alternative_index=True),dict(e,check_ids=["not-a-check"])):
            with self.assertRaises(ValueError):dispatch(bad)

if __name__=="__main__":unittest.main()
