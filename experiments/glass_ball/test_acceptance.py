"""Representative GB1 CLI workloads. Proposal numbers are explicit Brain-supplied
hypotheses, never market findings or authorization to spend. Actual previous user
target/cap/preproof structure is exercised without exposing private data."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from decimal import Decimal as D

RUNTIME = Path(__file__).with_name("runtime.py")
GOAL = dict(objective="Collect $1000 net operating cash", target=1000,
            target_kind="net_cash", cap=300, preproof_cap=50,
            starting_cash=300, deadline_days=30)
BROKER = dict(mechanism="Independent customer-paid service brokerage",
              buyer="Local business operators", offer="Fixed coordination fee",
              acquisition="Direct eligible-prospect outreach",
              fulfillment="Matched subcontractor coordination", price=250,
              cost_per_sale=5, setup_cost=0, fee_rate=.02,
              reply_rate=.2, close_rate=.25, setup_days=0, sales_days=1,
              collection_days=1, contacts_per_day=20, market_sales=20,
              capacity_per_day=2, customer_prepay=True, inventory_required=False)

class RepresentativeWorkload(unittest.TestCase):
    def invoke(self, name, goal, proposals=None):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            (p/"goal.json").write_text(json.dumps(goal))
            cmd=[sys.executable,str(RUNTIME),"gb1","--goal",str(p/"goal.json")]
            if proposals is not None:
                (p/"brain-proposals.json").write_text(json.dumps(proposals))
                cmd.extend(["--proposals",str(p/"brain-proposals.json")])
            # Deliberately no model, network or GB2-state dependency.
            run=subprocess.run(cmd,capture_output=True,text=True,check=True)
            receipt=json.loads(run.stdout)
            print(json.dumps({"case":name,"input":{"goal":goal,"brain_proposals":proposals},
                "receipt":receipt,"classification":"representative conditional arithmetic; not market evidence"},sort_keys=True))
            self.assertFalse(receipt.get("execution_authorized",False))
            for r in receipt.get("proposals",[]):
                self.assertFalse(r.get("execution_authorized",False))
                self.assertFalse(r.get("commercially_supported",False))
            return receipt

    def test_objective_only_real_target_shape(self):
        # Capacity/cash is an explicit test assumption; no private customer or quote.
        g=dict(GOAL,objective="Earn $10000 net cash in 30 days",target=10000,
               cap=2000,preproof_cap=300,starting_cash=2000)
        r=self.invoke("owner-scale-objective",g)
        self.assertEqual(r["verdict"],"STRUCTURAL_GUIDANCE_READY")
        self.assertEqual(r["objective_contract"]["target"],"10000")
        self.assertEqual(r["objective_contract"]["spending_cap"],"2000")
        self.assertEqual(r["objective_contract"]["preproof_cap"],"300")
        self.assertEqual(r["proposals"],[])
        self.assertEqual({c["id"] for c in r["structural_constraints"]},
            {"unit_economics","target","acquisition","capacity","timing","liquidity","provenance","readiness"})

    def test_conditional_brokerage_cash_and_shortfall(self):
        a=self.invoke("independent-brokerage",GOAL,[BROKER])["proposals"][0]
        self.assertEqual(a["verdict"],"CONDITIONAL_ARITHMETIC_PASS")
        self.assertEqual(a["conditional_cash"]["settled_sales"],5)
        self.assertEqual(D(a["conditional_cash"]["net_cash"]),1200)
        self.assertEqual(a["conditional_cash"]["first_target_day"],6)
        self.assertEqual(a["conversion_requirements"]["minimum_required_settled_sales"],5)
        self.assertEqual(a["conversion_requirements"]["zero_conversion_sensitivity"]["settled_sales"],0)
        b=self.invoke("same-market-insufficient-capacity",dict(GOAL,target=10000,cap=2000,preproof_cap=300,starting_cash=2000),[BROKER])["proposals"][0]
        self.assertEqual(b["verdict"],"STRUCTURAL_CORRECTION_REQUIRED")
        self.assertEqual(b["required_thresholds"]["minimum_settled_sales_at_original_price"],42)
        self.assertEqual(b["required_thresholds"]["market_sale_shortfall_at_original_price"],22)

    def test_collections_are_not_net_cash(self):
        sample=dict(BROKER,price=500,cost_per_sale=100,fee_rate=.1,market_sales=2,
                    setup_cost=0,collection_days=1)
        # A 150 first-order commitment cannot fit the original 50 proof cap.
        blocked=self.invoke("collected-cash-preproof-block",dict(GOAL,cap=400,starting_cash=400,target_kind="collected_cash"),[sample])["proposals"][0]
        self.assertEqual(blocked["conditional_cash"]["settled_sales"],0)
        self.assertIn("PREPROOF_COMMITMENT_CAP",blocked["conditional_cash"]["binding"])
        # Distinct hypothetical authorization, not a change to the original goal.
        goal=dict(GOAL,cap=400,starting_cash=400,preproof_cap=150)
        a=self.invoke("collected-cash",dict(goal,target_kind="collected_cash"),[sample])["proposals"][0]
        b=self.invoke("net-cash",goal,[sample])["proposals"][0]
        self.assertEqual(a["verdict"],"CONDITIONAL_ARITHMETIC_PASS")
        self.assertEqual(b["verdict"],"STRUCTURAL_CORRECTION_REQUIRED")
        for p in [a,b]:
            self.assertEqual(D(p["conditional_cash"]["collected_cash"]),1000)
            self.assertEqual(D(p["conditional_cash"]["net_cash"]),700)

    def test_timing_and_working_cash_gates(self):
        late=dict(BROKER,sales_days=2,collection_days=6)
        no_cash=dict(BROKER,cost_per_sale=100,customer_prepay=False)
        prepay=dict(no_cash,customer_prepay=True)
        r=self.invoke("deadline-and-funding",dict(GOAL,deadline_days=7,cap=1000),[late,no_cash,prepay])
        a,b,c=r["proposals"]
        self.assertEqual(a["conditional_cash"]["settled_sales"],0)
        self.assertIn("SETTLEMENT_DEADLINE",a["conditional_cash"]["binding"])
        self.assertEqual(b["conditional_cash"]["settled_sales"],0)
        self.assertIn("SPENDING_OR_WORKING_CAPITAL",b["conditional_cash"]["binding"])
        self.assertEqual(c["conditional_cash"]["settled_sales"],0)
        self.assertIn("PREPROOF_COMMITMENT_CAP",c["conditional_cash"]["binding"])
        # Prepayment does change working-capital feasibility, once the
        # same total commitment fits the explicitly supplied proof ceiling.
        separate=self.invoke("working-cash-vs-prepaid",dict(GOAL,deadline_days=7,cap=1000,preproof_cap=105,starting_cash=50),[no_cash,prepay])["proposals"]
        self.assertEqual(separate[0]["conditional_cash"]["settled_sales"],0)
        self.assertGreater(separate[1]["conditional_cash"]["settled_sales"],0)

    def test_missing_invalid_and_unmodeled_terms_do_not_pass(self):
        r=self.invoke("missing-objective-capacity",dict(GOAL,starting_cash=None))
        self.assertEqual(r["verdict"],"MISSING_OBJECTIVE_INPUTS")
        self.assertIn("starting_cash",r["missing_objective_inputs"])
        invalid=dict(BROKER,close_rate=25)
        missing=dict(BROKER,price=None)
        # A conditional print or service batch commitment cannot be silently discarded.
        # A $1649 obligation would make the otherwise-passing $300 spend model false.
        unmodeled=dict(BROKER,minimum_paid_before_commitment=12,vendor_batch_cost=1649)
        r=self.invoke("missing-invalid-unmodeled",GOAL,[missing,invalid,unmodeled,BROKER])
        a,b,c,d=r["proposals"]
        self.assertEqual(a["verdict"],"MISSING_INPUTS")
        self.assertEqual(b["verdict"],"INVALID")
        self.assertEqual(c["verdict"],"UNMODELED_TERMS")
        self.assertEqual(set(c["unmodeled_terms"]),{"minimum_paid_before_commitment","vendor_batch_cost"})
        self.assertNotIn("conditional_cash",c)
        self.assertEqual(d["verdict"],"CONDITIONAL_ARITHMETIC_PASS")

    def test_unmodeled_objective_and_losses_cannot_be_hidden(self):
        import planning,baseline
        blocked=planning.structural_guidance(dict(GOAL,owner_hours_per_day=1,maximum_refund_exposure=0),[BROKER],{},baseline.excluded_affiliate)
        self.assertEqual(blocked['verdict'],'UNMODELED_OBJECTIVE_TERMS')
        self.assertEqual(set(blocked['unmodeled_goal_terms']),{'owner_hours_per_day','maximum_refund_exposure'})
        self.assertEqual(blocked['proposals'],[])
        gross=dict(GOAL,target=100,cap=1000,starting_cash=1000,preproof_cap=1000,target_kind='collected_cash')
        loss=dict(BROKER,price=100,cost_per_sale=120,fee_rate=0,setup_cost=0,customer_prepay=False,collection_days=0)
        p=planning.structural_guidance(gross,[loss],{},baseline.excluded_affiliate)['proposals'][0]
        self.assertTrue(p['conditional_cash']['meets_target'])
        self.assertEqual(p['verdict'],'STRUCTURAL_CORRECTION_REQUIRED')
        self.assertIn('LOSS_MAKING_COLLECTIONS',[f['code'] for f in p['flags']])
        self.assertFalse(p['execution_authorized'])
    def test_conditional_arithmetic_never_supplies_unverified_plan_proof(self):
        import planning,baseline
        p=planning.structural_guidance(GOAL,[BROKER],{},baseline.excluded_affiliate)['proposals'][0]
        self.assertEqual(p['plan_defensibility']['status'],'NOT_PROVEN')
        self.assertTrue(all(not r['verified'] for r in p['plan_defensibility']['required_receipts'].values()))
        self.assertEqual(p['simultaneous_stress']['authority'],'CONDITIONAL_SENSITIVITY_NOT_MARKET_FORECAST')
        self.assertFalse(p['commercially_supported'])

    def test_rapid_cash_capacity_authority_grid(self):
        """1,728 cheap representative combinations test the actual GB1 audit."""
        import itertools
        import planning,baseline
        for mode,cap,cash,delay,prepay,fee,cost,conversion,market in itertools.product(
            ('net_cash','collected_cash'),(0,50,300),(0,300),(0,1,31),(False,True),
            (0,.2),(0,100,300),(0,.25),(0,5)):
            g=dict(GOAL,target_kind=mode,cap=cap,preproof_cap=min(50,cap),starting_cash=cash)
            p=dict(BROKER,collection_days=delay,customer_prepay=prepay,fee_rate=fee,
                cost_per_sale=cost,close_rate=conversion,market_sales=market)
            with self.subTest(mode=mode,cap=cap,cash=cash,delay=delay,prepay=prepay,fee=fee,cost=cost,conversion=conversion,market=market):
                z=planning.structural_guidance(g,[p],{},baseline.excluded_affiliate)['proposals'][0]
                a=z['conditional_cash']
                self.assertEqual(D(a['net_cash']),D(a['collected_cash'])-D(a['total_spend']))
                self.assertLessEqual(D(a['committed_spend']),cap)
                self.assertLessEqual(D(a['peak_working_cash']),cash)
                self.assertLessEqual(a['settled_sales'],a['booked_sales'])
                self.assertLessEqual(a['booked_sales'],market)
                self.assertEqual(D(a['collected_cash']),D(p['price'])*a['settled_sales'])
                self.assertEqual(a['meets_target'],D(a['net_cash'] if mode=='net_cash' else a['collected_cash'])>=g['target'])
                self.assertFalse(z['execution_authorized'])
                self.assertFalse(z['commercially_supported'])

if __name__=="__main__":
    unittest.main()
