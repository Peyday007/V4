"""Synthetic contract-bound G3 review inputs; no real event data or actions."""
import copy
import unittest
from test_execution_workbench_cohort import fixture, END
from execution_workbench_cohort import design


def setup():
    p,e,o,_=fixture()
    o["conversion_basis"]="GROSS_CUSTOMER_PAYMENT"
    d=design(p,e,**o)
    g3=dict(project_id="fixture-project",bindings=[
        dict(unit_id="c1",opportunity_id="opp-one",binding_receipt_id="bind-c1",contact_action_ids=["contact-c1"]),
        dict(unit_id="c2",opportunity_id="opp-one",binding_receipt_id="bind-c2",contact_action_ids=["contact-c2"]),
        dict(unit_id="v1",opportunity_id="opp-two",binding_receipt_id=None,contact_action_ids=[]),
    ])
    return p,e,o,d,g3


class G3ReviewTests(unittest.TestCase):
    def test_dedup_source_requests_without_assuming_unit_allocation(self):
        from execution_workbench_g3 import prepare_g3_cohort_review
        from execution_workbench_cli import dispatch
        p,e,o,d,g3=setup()
        r=prepare_g3_cohort_review(p,e,d,g3)
        units={u["unit_id"]:u for u in r["units"]}
        self.assertEqual(set(units),{"c1","c2","v1","v2"})
        self.assertEqual(units["c1"]["binding_status"],"SHARED_OPPORTUNITY_ALLOCATION_REQUIRED")
        self.assertEqual(units["c2"]["binding_status"],"SHARED_OPPORTUNITY_ALLOCATION_REQUIRED")
        self.assertEqual(units["v1"]["binding_status"],"UNVERIFIED_BINDING_RECEIPT_MISSING")
        self.assertEqual(units["v2"]["binding_status"],"G3_IDENTITY_MISSING")
        money=[q for q in r["source_requests"] if q["function"]=="entriesOfKinds"]
        self.assertEqual(len(money),2)
        shared=next(q for q in money if q["args"][0]["opportunityId"]=="opp-one")
        self.assertEqual(set(shared["consumer_unit_ids"]),{"c1","c2"})
        self.assertIn("SETTLEMENT",shared["args"][0]["kinds"])
        self.assertIn("CUSTOMER_PAYMENT",shared["args"][0]["kinds"])
        self.assertEqual(shared["args"][0]["currency"],"USD")
        self.assertEqual(shared["cutoff"],END)
        self.assertIn("verifiedReferenceSha256",shared["minimum_projection_fields"])
        self.assertNotIn("verifiedReference",shared["minimum_projection_fields"])
        self.assertEqual(shared["owner_side_sha256_fields"]["verifiedReference"],"verifiedReferenceSha256")
        self.assertTrue(all(x["status"]=="REQUIRED_UNVERIFIED" for u in units.values() for x in u["requirements"]))
        self.assertEqual(len([q for q in r["source_requests"] if q["function"]=="listCommitments"]),1)
        self.assertFalse(r["actual_receipts_authenticated"]);self.assertFalse(r["execution_authorized"])
        self.assertTrue(r["shared_project_cost_allocation_required"])
        self.assertEqual(dispatch(dict(operation="prepare_g3_cohort_review",packet=p,experiment=e,design=d,g3_scope=g3)),r)

    def test_wrong_scope_legacy_or_conflicting_action_bindings_rejected(self):
        from execution_workbench_g3 import prepare_g3_cohort_review
        p,e,o,d,g3=setup()
        for mutate in ("unknown_unit","duplicate_unit","duplicate_contact","duplicate_receipt","contact_without_opp"):
            s=copy.deepcopy(g3)
            if mutate=="unknown_unit":s["bindings"][0]["unit_id"]="outside"
            if mutate=="duplicate_unit":s["bindings"].append(s["bindings"][0])
            if mutate=="duplicate_contact":s["bindings"][1]["contact_action_ids"]=["contact-c1"]
            if mutate=="duplicate_receipt":s["bindings"][1]["binding_receipt_id"]="bind-c1"
            if mutate=="contact_without_opp":s["bindings"][0]["opportunity_id"]=None
            with self.subTest(mutate=mutate),self.assertRaises(ValueError):prepare_g3_cohort_review(p,e,d,s)
        old=design(p,e,**{k:v for k,v in o.items() if k!="conversion_basis"})
        with self.assertRaises(ValueError):prepare_g3_cohort_review(p,e,old,g3)
        changed=copy.deepcopy(d);changed["currency"]="EUR"
        with self.assertRaises(ValueError):prepare_g3_cohort_review(p,e,changed,g3)
        blank=prepare_g3_cohort_review(p,e,d,dict(project_id="fixture-project",bindings=[]))
        self.assertEqual(blank["source_requests"],[])
        self.assertEqual(len(blank["units"]),4)
        self.assertTrue(all(u["binding_status"]=="G3_IDENTITY_MISSING" for u in blank["units"]))
