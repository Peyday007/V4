"""Synthetic native journey identity controls; no actual receipt or actions."""
import unittest
from execution_intelligence import _fingerprint
from execution_workbench_g3 import prepare_g3_cohort_review, review_g3_journey_exports
from test_execution_workbench_g3_receipt_window import case, FIXTURES, INSIDE, result
from test_execution_workbench_g3_revision import export

class JourneyIdentity(unittest.TestCase):
    def test_project_request_keys_route_disputes_without_counting_contact(self):
        for scope in FIXTURES:
            for mode in ("same_opp","cross_opp","late_partial","unique"):
                with self.subTest(scope=scope,mode=mode):
                    args=list(case(scope,payment=INSIDE,settlement=INSIDE,availability=INSIDE))
                    p,e,c,g=args[:4];g["bindings"][0]["contact_action_ids"]=["fixture_act_a"]
                    other="fixture_opp_b" if mode=="cross_opp" else "fixture_opp"
                    g["bindings"].append(dict(unit_id="fixture_b",opportunity_id=other,
                        binding_receipt_id="fixture_binding_b",contact_action_ids=["fixture_act_b"]))
                    plan=prepare_g3_cohort_review(p,e,c,g)
                    digest="a"*64
                    second="b"*64 if mode=="unique" else digest
                    a=dict(id="fixture_act_a",projectId=g["project_id"],opportunityId="fixture_opp",
                        authorityId="fixture_authority",action="CONTACT_BUYER",performedBy="BRAIN",
                        requestKeySha256=digest,createdAt=INSIDE)
                    b=dict(a,id="fixture_act_b",opportunityId=other,requestKeySha256=second,
                        createdAt="2026-12-25T12:00:00Z" if mode=="late_partial" else INSIDE)
                    x=dict(id="fixture_obs_a",projectId=g["project_id"],opportunityId="fixture_opp",
                        kind="BUYER_ACCEPTED",source="PERSON",amountCents=None,currency=None,
                        observedAt=INSIDE,createdAt=INSIDE,requestKeySha256=digest)
                    y=dict(x,id="fixture_obs_b",opportunityId=other,kind="BUYER_DECLINED",requestKeySha256=second)
                    rows={"actionsFor":[a,b],"observationsFor":[x,y]}
                    args[6]=[]
                    for q in plan["source_requests"]:
                        if q["function"] not in rows:continue
                        ex=export(q,[r for r in rows[q["function"]] if r["opportunityId"]==q["args"][0]])
                        if mode=="late_partial":
                            ex["claimed_complete_history"]=False
                            ex["export_fingerprint"]=_fingerprint({k:v for k,v in ex.items() if k!="export_fingerprint"})
                        args[6].append(ex)
                    j=review_g3_journey_exports(p,e,c,g,args[6],[])
                    r=result(args)
                    self.assertEqual(j,r["journey_review"])
                    self.assertEqual(len(j["row_reviews"]),4)
                    tasks=[t for t in r["review_tasks"] if t["action"]=="RECONCILE_G3_JOURNEY_REQUEST_IDENTITY"]
                    self.assertEqual(len(tasks),0 if mode=="unique" else 2)
                    groups=j.get("request_identity_review_groups",[])
                    self.assertEqual(len(groups),len(tasks))
                    self.assertEqual({t["scope"]["group_id"] for t in tasks},{gg["group_id"] for gg in groups})
                    indexed={x["row_id"]:x for x in j["row_reviews"]}
                    for gg in groups:
                        self.assertEqual(gg["request_key_sha256"],digest)
                        self.assertEqual(gg["consumer_unit_ids"],["fixture_a","fixture_b"])
                        self.assertEqual(len(gg["rows"]),2)
                        self.assertTrue(all(row["row_fingerprint"]==indexed[row["row_id"]]["row_fingerprint"] and
                            row["request_id"]==indexed[row["row_id"]]["request_id"] and
                            row["export_fingerprint"]==indexed[row["row_id"]]["export_fingerprint"] for row in gg["rows"]))
                    for u in j["unit_reviews"]:
                        cid="fixture_act_"+u["unit_id"][-1]
                        self.assertEqual(u["asserted_in_window_contact_ids"],[cid] if mode=="unique" else [])
                        self.assertEqual(u["unresolved_declared_contact_ids"],[] if mode=="unique" else [cid])
                    for row in j["row_reviews"]:
                        self.assertEqual("DUPLICATE_PROJECT_JOURNEY_REQUEST_KEY" in row["flags"],mode!="unique")
                    self.assertEqual(r["conditional_comparison"],r["record_review"]["conditional_comparison"])
                    self.assertFalse(r["actual_receipts_authenticated"]);self.assertFalse(r["execution_authorized"])
