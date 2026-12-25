"""Exact controlled upstream shapes, never actual reviews or receipt bytes."""
import copy
import gzip
import hashlib
import json
from pathlib import Path
import unittest

from execution_workbench_gb1 import _gb1_digest

FIXTURE = Path(__file__).with_name("goal5_g2_v14_resolution_fixture_20261225.json.gz")

def bundle():
    return json.loads(gzip.decompress(FIXTURE.read_bytes()))["cases"]

def raw(value):
    return json.dumps(value,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode()

def prepare(case, selected, *, origin="FIXTURE"):
    from execution_workbench_gb1_resolution import prepare_resolution
    w,r=raw(case["protected_request"]),raw(case["resolution"])
    return prepare_resolution(w,hashlib.sha256(w).hexdigest(),r,hashlib.sha256(r).hexdigest(),
        origin=origin,as_of="2026-12-25T23:00:00Z",focus={},check_ids=selected,waves=[])

class GB1ResolutionTests(unittest.TestCase):
    def test_all_four_upstream_hold_routes_remain_holds(self):
        expected={
            "shared_counter_and_support":"HOLD_CONTRADICTION_REVISE_OR_STOP",
            "claimed_pass_physical_spans":"HOLD_MISSING_DECLARED_PLAN_INPUTS",
            "complete_declarations_claimed_pass":"HOLD_CLAIMED_PASS_PENDING_EXTERNAL_PROOF",
            "complete_declarations_unresolved":"HOLD_DECISIVE_EVIDENCE_REQUIRED",
        }
        for name,case in bundle().items():
            with self.subTest(name=name):
                self.assertEqual(hashlib.sha256(raw(case["protected_request"])).hexdigest(),case["protected_request_sha256"])
                self.assertEqual(hashlib.sha256(raw(case["resolution"])).hexdigest(),case["resolution_sha256"])
                out=prepare(case,[])
                self.assertEqual(out["status"],expected[name])
                self.assertEqual(out["original_protected_request"],case["protected_request"])
                self.assertEqual(out["original_resolution"],case["resolution"])
                self.assertEqual(set(out["checks"]),set(case["resolution"]["checks"]))
                self.assertEqual(out["prepared_selected_checks"]["checks"].keys(),out["checks"].keys())
                for key,row in out["checks"].items():
                    self.assertEqual(row["original_claim"],case["resolution"]["checks"][key])
                    self.assertFalse(row["resolved"])
                    self.assertEqual(row["route"],"NOT_SELECTED_RETAINED")
                for flag in ("plan_approved","source_context_authenticated","independent_review_authenticated","execution_authorized"):
                    self.assertIs(out[flag],False)
                self.assertEqual(out["selected_public_context_check_ids"],[])

    def test_shared_receipt_and_counterclaim_no_public_transport(self):
        case=bundle()["shared_counter_and_support"]
        out=prepare(case,["local:price","startup:1","local:fee_rate"])
        self.assertEqual(out["checks"]["local:price"]["route"],"ACTUAL_RECEIPT_OR_SCOPE_REVIEW_REQUIRED")
        self.assertEqual(out["checks"]["startup:1"]["route"],"CONTRADICTION_INDEPENDENT_REVIEW_REQUIRED")
        self.assertEqual(out["selected_public_context_check_ids"],["local:fee_rate"])
        self.assertEqual(out["checks"]["local:fee_rate"]["route"],"RETRIEVE_EXACT_PUBLIC_CONTEXT")
        self.assertEqual(out["original_resolution"]["external_receipt_requirements"],case["resolution"]["external_receipt_requirements"])
        self.assertEqual(len(out["original_resolution"]["external_receipt_requirements"]),1)
        self.assertEqual({tuple(sorted(x.items())) for x in out["original_resolution"]["external_receipt_requirements"][0]["check_roles"]},
                         {tuple(sorted(x.items())) for x in [{"check_id":"local:price","role":"support_evidence"},{"check_id":"startup:1","role":"counterevidence"}]})
        self.assertIsNone(out["checks"]["local:price"]["task_id"])

    def test_all_claimed_pass_physical_spans_pending_original_bytes(self):
        for name,count in [("claimed_pass_physical_spans",10),("complete_declarations_claimed_pass",7)]:
            case=bundle()[name]
            keys=list(case["resolution"]["checks"])
            out=prepare(case,keys)
            self.assertEqual(out["selected_public_context_check_ids"],[])
            self.assertTrue(all(x["route"]=="CLAIMED_STATUS_PENDING_EXTERNAL_PROOF" for x in out["checks"].values()))
            allocs=[a for r in out["original_resolution"]["external_receipt_requirements"] for a in r.get("unverified_cash_allocations",[])]
            self.assertEqual(len(allocs),count)
            for a in allocs:
                first,last=a["claim"]["line_locator"].split(":")[1].split("-")
                self.assertEqual(a["declared_physical_line_span"],{"first":int(first),"last":int(last)})
                self.assertEqual(a["receipt_byte_resolution_status"],"PENDING_AUTHORIZED_ORIGINAL_BYTES_AND_LINEAGE")
            self.assertFalse(out["execution_authorized"])

    def test_refuse_tampered_identity_and_incomplete_claim_catalog_even_with_new_byte_digest(self):
        case=bundle()["shared_counter_and_support"]
        def mutate(path,value):
            c=copy.deepcopy(case)
            obj=c
            for k in path[:-1]:obj=obj[k]
            obj[path[-1]]=value
            return c
        probes=[
            mutate(["resolution","ledger_sha256"],"b"*64),
            mutate(["resolution","response_fingerprint"],"c"*64),
            mutate(["resolution","evidence_verified"],True),
            mutate(["resolution","status"],"HOLD_CLAIMED_PASS_PENDING_EXTERNAL_PROOF"),
            mutate(["resolution","checks","local:price","verified"],True),
            mutate(["resolution","checks","local:price","reason"],"Changed but rehashed claim."),
            mutate(["resolution","checks","local:price","descriptor","term"],"anything"),
            mutate(["resolution","claim_counts","CONTRADICTED"],0),
            mutate(["resolution","external_receipt_requirements",0,"check_roles"],[{"check_id":"local:price","role":"support_evidence"}]),
            mutate(["resolution","decisive_checks"],[]),
        ]
        dropped=copy.deepcopy(case);del dropped["resolution"]["checks"]["startup:1"];probes.append(dropped)
        w=copy.deepcopy(case);w["protected_request"]["candidate_review_receipt_sha256"]="d"*64;probes.append(w)
        w=copy.deepcopy(case);w["protected_request"]["review_purpose"]="WHOLE_PLAN_EVIDENCE_REVIEW_INPUT_ONLY"
        w["protected_request"]["fingerprint"]=_gb1_digest({k:v for k,v in w["protected_request"].items() if k!="fingerprint"})
        w["resolution"]["protected_request_fingerprint"]=w["protected_request"]["fingerprint"];probes.append(w)
        for n,p in enumerate(probes):
            with self.subTest(n=n),self.assertRaises(ValueError):prepare(p,[])
        for selected in (["local:price","local:price"],["unknown"]):
            with self.assertRaises(ValueError):prepare(case,selected)
        # Synthetic comment IDs never qualify as actual supplied-current addresses.
        with self.assertRaises(ValueError):prepare(case,[],origin="GB1_SUPPLIED")

    def test_physical_span_and_allocation_loss_refused(self):
        case=bundle()["claimed_pass_physical_spans"]
        i=next(i for i,x in enumerate(case["resolution"]["external_receipt_requirements"]) if x.get("unverified_cash_allocations"))
        for mutation in ("span","drop","state","outer_receipt"):
            c=copy.deepcopy(case);r=c["resolution"]["external_receipt_requirements"][i]
            if mutation=="span":r["unverified_cash_allocations"][0]["declared_physical_line_span"]["last"]+=1
            elif mutation=="drop":r["unverified_cash_allocations"]=[]
            elif mutation=="state":r["unverified_cash_allocations"][0]["receipt_byte_resolution_status"]="VERIFIED"
            elif mutation=="outer_receipt":r["sha256"]="b"*64
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):prepare(c,[])

    def test_exact_bytes_and_cli_contract(self):
        from execution_workbench_gb1_resolution import prepare_resolution
        from execution_workbench_cli import dispatch
        case=bundle()["shared_counter_and_support"];w,r=raw(case["protected_request"]),raw(case["resolution"])
        opts=dict(origin="FIXTURE",as_of="2026-12-25T23:00:00Z",focus={},check_ids=["local:price"],waves=[])
        with self.assertRaises(ValueError):prepare_resolution(w,"a"*64,r,case["resolution_sha256"],**opts)
        with self.assertRaises(ValueError):prepare_resolution(w,case["protected_request_sha256"],r,"a"*64,**opts)
        envelope=dict(operation="prepare_gb1_resolution",protected_request_json=w.decode(),protected_request_sha256=case["protected_request_sha256"],
                      resolution_json=r.decode(),resolution_sha256=case["resolution_sha256"],**opts)
        self.assertEqual(dispatch(envelope),prepare(case,["local:price"]))
        with self.assertRaises(ValueError):dispatch(dict(envelope,auto_search=True))
