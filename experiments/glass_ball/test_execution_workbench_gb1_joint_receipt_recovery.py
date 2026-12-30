"""Controlled G2 fixtures; synthetic shared-address variants, no commercial receipts."""
from copy import deepcopy
from unittest.mock import patch
import unittest

from execution_workbench_cli import dispatch
from execution_workbench_gb1_resolution import (
    _group_claims, _CLAIM_FIELDS, _IDENTITIES, _ENVELOPE,
)
from execution_workbench_gb1 import _gb1_digest
from execution_workbench_gb1_recovery import prepare_recovery_manifest
from execution_workbench_gb1_work_events import prepare_work_event_recovery_manifest
from test_execution_workbench_gb1_staged_resolution import bundle,route,AS_OF
from test_execution_workbench_gb1_work_events import fixtures
from test_execution_workbench_gb1_held_work import raw


def event_route(c):
    r,rs=raw(c["contract"]);p,ps=raw(c["packet"])
    return dict(contract_json=r.decode(),contract_sha256=rs,candidate_packet_json=p.decode(),
                candidate_packet_sha256=ps)


def event_case(label):
    return next(c for c in fixtures() if c["label"]==label)


def controlled_doc(c=None):
    c=event_case("complete") if c is None else c
    return deepcopy(c["manual"]["routes"][0]["receipts"][0])


def retarget_synthetic_plan(case,doc,*,same_digest=True):
    """Keep a controlled native shape, rebind a noncash claim to synthetic document."""
    c=deepcopy(case);res=c["resolution"];w=c["protected_request"];r=w["current_request"]
    row=next(x for x in res["checks"].values() if not x["cash_allocations"] and
             any(v["kind"]=="external_receipt" for v in x["support_evidence"]))
    ref=next(v for v in row["support_evidence"] if v["kind"]=="external_receipt")
    ref["id"]=doc["id"]
    if same_digest:ref["sha256"]=doc["sha256"]
    proto=r["review_response_schema"]["response_protocol"]
    res["external_receipt_requirements"]=list(_group_claims(res["checks"],proto).values())
    nested={cid:{"status":v["claimed_status"],**{k:v[k] for k in _CLAIM_FIELDS}}
            for cid,v in res["checks"].items()}
    res["response_fingerprint"]=_gb1_digest(dict(protocol=_ENVELOPE,
        protected_request_fingerprint=w["fingerprint"],plan_review_response=dict(
        protocol=proto,request_fingerprint=r["fingerprint"],**{k:r[k] for k in _IDENTITIES},
        decision=res["claimed_decision"],checks=nested,
        cheapest_real_world_test=res["cheapest_real_world_test_claim"])))
    return c


def joint(pr,er,docs=()):
    from execution_workbench_gb1_joint_receipts import prepare_joint_receipt_recovery_preflight
    return prepare_joint_receipt_recovery_preflight(pr,er,list(docs),origin="FIXTURE",as_of=AS_OF)


class JointReceiptRecoveryTests(unittest.TestCase):
    def test_actual_controlled_native_shape_parity_and_retained_unknowns(self):
        for plan,event in (("ordinary","complete"),("staged_pass","omitted_fee"),("staged_unresolved","no_claims")):
            pr=[route(bundle()[plan])];er=[event_route(event_case(event))]
            p=prepare_recovery_manifest(pr,[],origin="FIXTURE",as_of=AS_OF)
            e=prepare_work_event_recovery_manifest(er,[],origin="FIXTURE",as_of=AS_OF)
            before=deepcopy((pr,er));out=joint(pr,er)
            self.assertEqual(out["plan_preflight"],p);self.assertEqual(out["work_event_preflight"],e)
            union={(x["id"],x["sha256"]) for x in p["missing_original_worklist"]+e["missing_original_worklist"]}
            self.assertEqual({(x["id"],x["sha256"]) for x in out["missing_original_worklist"]},union)
            self.assertEqual(out["unique_missing_count"],len(union))
            self.assertFalse(out["execution_authorized"]);self.assertEqual(before,(pr,er))
            self.assertEqual(out,dispatch(dict(operation="prepare_gb1_joint_receipt_recovery_preflight",
                plan_routes=pr,work_event_routes=er,originals=[],origin="FIXTURE",as_of=AS_OF)))

    def test_exact_shared_synthetic_address_one_pool_validation_separate_manifest_parity(self):
        doc=controlled_doc()
        pr=[route(retarget_synthetic_plan(bundle()["ordinary"],doc))]
        er=[event_route(event_case("complete"))]
        p=prepare_recovery_manifest(pr,[doc],origin="FIXTURE",as_of=AS_OF)
        e=prepare_work_event_recovery_manifest(er,[doc],origin="FIXTURE",as_of=AS_OF)
        import execution_workbench_gb1_recovery as core
        with patch.object(core,"_prepare_original_pool",wraps=core._prepare_original_pool) as validate:
            out=joint(pr,er,[doc])
            self.assertEqual(validate.call_count,1)
        self.assertEqual(out["plan_preflight"],p);self.assertEqual(out["work_event_preflight"],e)
        self.assertEqual(out["unique_supplied_count"],1)
        self.assertEqual(out["metrics"]["cross_family_shared_addresses"],1)
        self.assertEqual(out["metrics"]["separate_unique_supplied_count"],2)
        self.assertEqual(out["metrics"]["separate_unique_required_count"]-out["unique_required_count"],1)
        self.assertEqual(out["plan_preflight"]["manifest"]["routes"][0]["receipts"],[doc])
        self.assertEqual(out["work_event_preflight"]["manifest"]["routes"][0]["receipts"],[doc])
        # Two independent native output payloads, not two independent proofs.
        out["plan_preflight"]["manifest"]["routes"][0]["receipts"][0]["data_base64"]="changed"
        self.assertEqual(out["work_event_preflight"]["manifest"]["routes"][0]["receipts"],[doc])
        self.assertNotEqual(doc["data_base64"],"changed")

    def test_shared_missing_route_provenance_and_distinct_digest_versions(self):
        doc=controlled_doc();er=[event_route(event_case("complete"))]
        pr=[route(retarget_synthetic_plan(bundle()["ordinary"],doc))]
        out=joint(pr,er)
        row=next(x for x in out["missing_original_worklist"] if x["id"]==doc["id"])
        self.assertEqual(row["sha256"],doc["sha256"])
        self.assertEqual({x["family"] for x in row["references"]},{"PLAN_REVIEW","WORK_EVENT"})
        self.assertEqual(len(row["references"]),2)
        bad=[route(retarget_synthetic_plan(bundle()["ordinary"],doc,same_digest=False))]
        out=joint(bad,er,[doc])
        self.assertEqual(out["status"],"HOLD_DISTINCT_ADDRESS_VERSIONS")
        self.assertEqual(out["address_version_holds"][0]["id"],doc["id"])
        self.assertEqual(len(out["address_version_holds"][0]["versions"]),2)
        self.assertEqual(out["metrics"]["cross_family_shared_addresses"],0)
        self.assertEqual(out["plan_preflight"]["unique_supplied_count"],0)
        self.assertEqual(out["work_event_preflight"]["unique_supplied_count"],1)

    def test_invalid_unrequested_duplicate_and_wrong_family_bounds_fail_closed(self):
        d=controlled_doc();pr=[route(bundle()["ordinary"])];er=[event_route(event_case("complete"))]
        for docs in ([d,d],[dict(d,sha256="0"*64)],[dict(d,data_base64="!!!!")],
                     [dict(d,id="unrequested")]):
            with self.subTest(),self.assertRaises(ValueError):joint(pr,er,docs)
        for p,e in (([],er),(pr,[]),(pr*37,er),(pr,er*37),(pr*2,er),(pr,er*2)):
            with self.subTest(),self.assertRaises(ValueError):joint(p,e)
        bad=deepcopy(er);bad[0]["candidate_packet_sha256"]="0"*64
        with self.assertRaises(ValueError):joint(pr,bad)

if __name__=="__main__":
    unittest.main()
