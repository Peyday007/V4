"""Exact G2-owned runtime outputs from synthetic fixtures, not real receipts."""
import copy,hashlib,json,lzma,unittest
from pathlib import Path
from execution_workbench_gb1_resolution import prepare_resolution
from execution_workbench_gb1 import _gb1_digest

FIXTURE=Path(__file__).with_name("goal5_g2_whole_receipt_recovery_fixture_20261226.json.xz")
SHA="4a2e527bb2348c5d5521d5b42b21bd2044d53dd40c5c3f00214a2eb5196a95c7"
def raw(v):
    b=json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
    return b,hashlib.sha256(b).hexdigest()
def fixtures():
    b=FIXTURE.read_bytes()
    assert hashlib.sha256(b).hexdigest()==SHA
    return json.loads(lzma.decompress(b))["cases"]
def route(c,res):
    return prepare_resolution(*raw(c["wrapper"]),*raw(res),origin="FIXTURE",as_of="2026-12-26T00:00:00Z",
             focus={},check_ids=[],waves=[])

class ReceiptRecoveryCompatibility(unittest.TestCase):
    def test_owner_initial_and_recovered_runtime_resolutions_stay_unverified(self):
        for c in fixtures():
            initial=route(c,c["initial"]);recovered=route(c,c["recovered"])
            self.assertEqual(initial["checks"],recovered["checks"])
            self.assertEqual(initial["original_resolution"],c["initial"])
            self.assertEqual(recovered["original_resolution"],c["recovered"])
            self.assertFalse(recovered["execution_authorized"])
            self.assertFalse(recovered["plan_approved"])
            self.assertFalse(recovered["independent_review_authenticated"])
            self.assertEqual(recovered["receipt_byte_binding_status"],"SUPPLIED_DIAGNOSTIC_ONLY_NOT_AUTHENTICATED")
            self.assertTrue(all(not x["resolved"] for x in recovered["checks"].values()))
        self.assertEqual(fixtures()[-1]["whole_plan_hold"],"HOLD_DETERMINISTIC_RECONCILIATION")

    def test_forged_transport_identity_and_authority_fail_closed(self):
        for c in fixtures():
            for mutation in ("target","receipt","response","core","authority","address","role","count","row_authority"):
                bad=copy.deepcopy(c["recovered"]);b=bad["receipt_byte_binding"]
                if mutation=="target":b["protected_request_fingerprint"]="0"*64
                elif mutation=="receipt":b["review_receipt_fingerprint"]="0"*64
                elif mutation=="response":b["response_fingerprint"]="0"*64
                elif mutation=="core":b["resolution_fingerprint"]="0"*64
                elif mutation=="authority":b["receipt_authenticated"]=True
                elif mutation=="address":b["receipts"][0]["id"]="unbound"
                elif mutation=="role":b["receipts"][0]["check_roles"]=[]
                elif mutation=="count":b["matched_count"]+=1
                else:b["receipts"][0]["semantic_scope_verified"]=True
                with self.subTest(case=c["label"],mutation=mutation),self.assertRaises(ValueError):
                    route(c,bad)

if __name__=="__main__":unittest.main()
