import json,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import runtime
GOAL={"objective":"Collect $1000 in net operating cash within 30 days","target":1000,"target_kind":"net_cash","cap":300,"preproof_cap":50,"starting_cash":300,"deadline_days":30}
# Exact previously generated GB1 candidate (run 50605234848). Not a market finding.
OLD=dict(mechanism="Independent Customer-Paid Matchmaking",buyer="Small Business",offer="Custom Marketing Services",acquisition="Consultation and Proposal",fulfillment="Marketing Campaign Execution",price=150,cost_per_sale=30,setup_cost=50,fee_rate=.05,reply_rate=.8,close_rate=.6,setup_days=5,sales_days=10,collection_days=15,contacts_per_day=2,market_sales=10,capacity_per_day=1,customer_prepay=True,inventory_required=False,evidence_ids=['source-36f4991ef52c6b89'])
class StructuralTest(unittest.TestCase):
    def invoke(self,goal,proposals=None):
        with tempfile.TemporaryDirectory() as d:
            g=Path(d)/"goal.json";g.write_text(json.dumps(goal))
            p=Path(d)/"proposal.json";p.write_text(json.dumps(proposals))
            state=Path(d)/"state.json";state.write_text(json.dumps({"claims":{"source-36f4991ef52c6b89":{"id":"source-36f4991ef52c6b89","url":"https://docs.stripe.com/payments/ach-direct-debit.md","quote":"ACH Direct Debit lets you accept payments from customers with a US bank account.","statement":"Stripe allows accepting payments from US bank accounts using ACH Direct Debit."}},"cycles":[]}))
            with patch("runtime.ask",side_effect=AssertionError("GB1 must not invoke an inference model")):
                return runtime.gb1(SimpleNamespace(goal=str(g),proposals=str(p) if proposals is not None else None,state=str(state)))
    def test_goal_alone_gives_structure_without_invention(self):
        r=self.invoke(GOAL)
        self.assertEqual(r["verdict"],"STRUCTURAL_GUIDANCE_READY")
        self.assertEqual(r["proposals"],[])
        self.assertEqual(len(r["structural_constraints"]),8)
        self.assertFalse(r["execution_authorized"])
        self.assertNotIn("mechanism",r)
        self.assertEqual(r["objective_contract"]["target"],"1000")
        print("GB1 objective-only output:",json.dumps(r))
    def test_prior_bad_plan_audit(self):
        r=self.invoke(GOAL,[OLD]);p=r["proposals"][0]
        self.assertEqual(p["verdict"],"STRUCTURAL_CORRECTION_REQUIRED")
        self.assertEqual(p["conditional_cash"]["net_cash"],"-50.00")
        self.assertEqual(p["conversion_requirements"]["minimum_required_settled_sales"],10)
        self.assertEqual(p["conversion_requirements"]["maximum_modelled_contacts_before_deadline"],2)
        self.assertFalse(p["conversion_requirements"]["possible_even_at_full_conversion"])
        self.assertEqual(p["supplied_terms"]["price"],"150")
        self.assertFalse(p["execution_authorized"])
        self.assertIn('UNADMITTED_CONTEXT_REFERENCE',[f['code'] for f in p['flags']])
        print("GB1 actual prior candidate audit:",json.dumps(p))
    def test_missing_terms_not_guessed(self):
        p=self.invoke(GOAL,[dict(OLD,price=None)])["proposals"][0]
        self.assertEqual(p["verdict"],"MISSING_INPUTS");self.assertIn("price",p["missing"])
        r=self.invoke({k:v for k,v in GOAL.items() if k!="starting_cash"})
        self.assertEqual(r["verdict"],"MISSING_OBJECTIVE_INPUTS")
        self.assertIsNone(r["objective_contract"]["starting_cash"])
        null=self.invoke(dict(GOAL,target_kind=None))
        self.assertEqual(null["verdict"],"MISSING_OBJECTIVE_INPUTS")
        self.assertIn("target_kind",null["missing_objective_inputs"])
    def test_brain_supplied_conditional_plan_is_not_market_proof(self):
        sample=dict(OLD,evidence_ids=[],price=250,cost_per_sale=5,setup_cost=0,fee_rate=.02,reply_rate=.2,close_rate=.25,setup_days=0,sales_days=1,collection_days=1,contacts_per_day=20,market_sales=20,capacity_per_day=2)
        p=self.invoke(GOAL,[sample])["proposals"][0]
        self.assertEqual(p["verdict"],"CONDITIONAL_ARITHMETIC_PASS")
        self.assertFalse(p["commercially_supported"]);self.assertFalse(p["execution_authorized"])
        print("GB1 Brain-supplied synthetic control (not a real business):",p["conditional_cash"]["net_cash"],p["verdict"])
    def test_scope_unchanged(self):
        self.assertEqual(self.invoke(dict(GOAL,objective="Earn from provider affiliate program"))["verdict"],"OUT_OF_SCOPE")
if __name__=="__main__":unittest.main()
