"""Exact owner-generated synthetic review contracts, not actual opportunities."""
import copy
import hashlib
import json
import lzma
from pathlib import Path
import unittest

from execution_workbench_gb1 import prepare, prepare_checks, _gb1_digest

FIXTURE = Path(__file__).with_name("goal5_g2_stage_scope_fixture_20261229.json.xz")
OLD = Path(__file__).with_name("goal5_g2_whole_challenge_fixture_20261226.json.xz")
AS_OF = "2026-12-29T21:10:00Z"


def case_rows():
    return json.loads(lzma.decompress(FIXTURE.read_bytes()))["cases"]


def raw(r):
    b=json.dumps(r,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode()
    return b,hashlib.sha256(b).hexdigest()


def cohort(r):
    return next((k,v) for k,v in r["review_response_schema"]["checks"].items() if "cohort_scope" in v)


def rehash(r):
    r["fingerprint"]=_gb1_digest({k:v for k,v in r.items() if k!="fingerprint"})
    return raw(r)


class CurrentStageScope(unittest.TestCase):
    def test_exact_current_scope_preserves_all_checks_and_protected_cohort_route(self):
        cases=case_rows()
        self.assertEqual({cohort(c["request"])[1]["cohort_scope"]["model_mode"] for c in cases},
                         {"one_off","joint_batch","recurring_initial_cohort"})
        for c in cases:
            with self.subTest(case=c["label"]):
                r=c["request"];b,d=raw(r);self.assertEqual(d,c["exact_bytes_sha256"])
                cid,desc=cohort(r)
                for origin in ("FIXTURE","GB1_SUPPLIED"):
                    packet=prepare(b,d,origin=origin,as_of=AS_OF,focus={})
                    self.assertEqual(packet["original_gb1_request"],r)
                    self.assertEqual(packet["check_catalog"],r["review_response_schema"]["checks"])
                    picked=prepare_checks(b,d,packet["workbench_request"],[],[cid])
                    self.assertEqual(set(picked["checks"]),set(packet["check_catalog"]))
                    self.assertEqual(picked["checks"][cid]["original_check"],desc)
                    self.assertEqual(picked["checks"][cid]["route"],
                                     "ACTUAL_MATCHED_ACQUISITION_COHORT_AND_RECEIPTS_REQUIRED")
                    self.assertIsNone(picked["checks"][cid]["task_id"])
                    self.assertTrue(picked["checks"][cid]["external_receipt_required"])
                    self.assertTrue(all(not x["resolved"] for x in picked["checks"].values()))
                    self.assertFalse(picked["execution_authorized"])
                    self.assertFalse(picked["plan_approved"])
                    self.assertFalse(picked["independent_review_authenticated"])

    def test_missing_and_changed_batch_scope_and_export_contract_are_rejected(self):
        for c in case_rows():
            r=c["request"];cid,desc=cohort(r)
            if desc["cohort_scope"]["model_mode"]!="joint_batch":continue
            stage=desc["cohort_scope"]["stage_timing_terms"]
            changed_keys=[k for k in stage if k.startswith("batch_contract.")]
            for key in changed_keys:
                for mutation in ("omit","replace"):
                    with self.subTest(case=c["label"],field=key,mutation=mutation):
                        bad=copy.deepcopy(r);d=cohort(bad)[1]
                        if mutation=="omit":del d["cohort_scope"]["stage_timing_terms"][key]
                        else:d["cohort_scope"]["stage_timing_terms"][key]="wrong scope"
                        b,h=rehash(bad)
                        with self.assertRaises(ValueError):
                            prepare(b,h,origin="GB1_SUPPLIED",as_of=AS_OF,focus={})
            bad=copy.deepcopy(r)
            del cohort(bad)[1]["cohort_export_contract"]["joint_batch_receipt_fields"]
            b,h=rehash(bad)
            with self.assertRaises(ValueError):
                prepare(b,h,origin="GB1_SUPPLIED",as_of=AS_OF,focus={})

    def test_coordinated_omission_cannot_erase_declared_owner_audit_scope(self):
        for c in case_rows():
            r=c["request"];mode=cohort(r)[1]["cohort_scope"]["model_mode"]
            if mode=="joint_batch":
                bad=copy.deepcopy(r)
                key="batch_contract.minimum_paid_units"
                bad["local_terms"][key]["proposed_value"]=None
                bad["local_terms"][key]["status"]="LOCAL_TERM_NOT_SUPPLIED"
                bad["review_response_schema"]["checks"]["local:"+key]["allow_supported"]=False
                del cohort(bad)[1]["cohort_scope"]["stage_timing_terms"][key]
            elif mode=="one_off":
                bad=copy.deepcopy(r)
                del bad["supplied_terms"]["customer_prepay"]
                del cohort(bad)[1]["cohort_scope"]["stage_timing_terms"]["customer_prepay"]
            elif mode=="recurring_initial_cohort":
                bad=copy.deepcopy(r)
                key="recurring_contract.periods"
                bad["local_terms"][key]["proposed_value"]=None
                bad["local_terms"][key]["status"]="LOCAL_TERM_NOT_SUPPLIED"
                bad["review_response_schema"]["checks"]["local:"+key]["allow_supported"]=False
                del cohort(bad)[1]["cohort_scope"]["stage_timing_terms"][key]
            else:continue
            with self.subTest(case=c["label"]):
                b,d=rehash(bad)
                with self.assertRaises(ValueError):
                    prepare(b,d,origin="GB1_SUPPLIED",as_of=AS_OF,focus={})

    def test_explicit_null_presence_distinct_from_omitted_term(self):
        # Synthetic descriptor-only consistency control, not an owner-admitted
        # economically valid null-price/payment plan.
        r=copy.deepcopy(case_rows()[0]["request"]);key="customer_prepay"
        r["review_dossier"]["objective_plan_audit"]["supplied_terms"][key]=None
        r["supplied_terms"][key]=None
        r["review_dossier"]["local_term_evidence"][key]["proposed_value"]=None
        r["review_response_schema"]["checks"]["local:"+key]["allow_supported"]=False
        cohort(r)[1]["cohort_scope"]["stage_timing_terms"][key]=None
        b,d=rehash(r)
        p=prepare(b,d,origin="FIXTURE",as_of=AS_OF,focus={})
        self.assertIn(key,cohort(p["original_gb1_request"])[1]["cohort_scope"]["stage_timing_terms"])
        self.assertFalse(p["execution_authorized"])
        for part in ("descriptor","supplied","audit"):
            bad=copy.deepcopy(r)
            if part=="descriptor":del cohort(bad)[1]["cohort_scope"]["stage_timing_terms"][key]
            elif part=="supplied":del bad["supplied_terms"][key]
            else:del bad["review_dossier"]["objective_plan_audit"]["supplied_terms"][key]
            x,y=rehash(bad)
            with self.assertRaises(ValueError):
                prepare(x,y,origin="FIXTURE",as_of=AS_OF,focus={})

    def test_old_same_protocol_export_replays_only_as_labeled_fixture(self):
        prior=json.loads(lzma.decompress(OLD.read_bytes()))
        r=prior["cases"][0]["result"]["proposals"][0]["gb2_binding"]["objective_fit_review_request"]
        b,d=raw(r)
        result=prepare(b,d,origin="FIXTURE",as_of=AS_OF,focus={})
        self.assertEqual(result["original_gb1_request"],r)
        with self.assertRaises(ValueError):
            prepare(b,d,origin="GB1_SUPPLIED",as_of=AS_OF,focus={})
        current=copy.deepcopy(case_rows()[1]["request"])
        cohort(current)[1]["cohort_export_contract"]=cohort(r)[1]["cohort_export_contract"]
        x,y=rehash(current)
        for origin in ("FIXTURE","GB1_SUPPLIED"):
            with self.assertRaises(ValueError):
                prepare(x,y,origin=origin,as_of=AS_OF,focus={})
