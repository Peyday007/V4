"""No actual market or authorization: finite dated standing payment controls."""
from decimal import Decimal as D
import json, os, unittest
from pathlib import Path
from planning import candidate, contract, read
from plan_integration import source_term_manifest
from test_plan_integration import fixture, invoke
import test_batch_cash
from test_acquisition_cash import terms
from test_structural import GOAL
import test_objective_fit_packet

SCOPE='ALL_NONCANCELLABLE_STANDING_COSTS_WITHIN_DEADLINE_EXCLUDED_FROM_OTHER_COSTS'
def schedule(*payments):
    return {'scope':SCOPE,'payments':[{'id':i,'due_day':d,'amount':a} for i,d,a in payments]}
def raw(**overrides):
    p=terms(0, setup_cost=10, setup_days=0, sales_days=0, collection_days=1,
            contacts_per_day=1, reply_rate=1, close_rate=1)
    p.update(standing_cost_contract=schedule(('gateway-1',0,20),('gateway-2',3,30)),**overrides)
    return p

class StandingCash(unittest.TestCase):
    def test_standing_costs_reserved_at_start_and_paid_even_with_zero_sales(self):
        g=dict(GOAL,target=100,cap=100,preproof_cap=60,starting_cash=60,deadline_days=4)
        r=read(candidate(raw(reply_rate=0),{},lambda *_:False),contract(g),trace=True,allow_assumed_proof_release=False)
        e=r['cash_events']
        self.assertEqual(D(r['standing_cost_spend']),50)
        self.assertEqual(D(r['net_cash']),-60)
        self.assertEqual(D(r['committed_spend']),60)
        self.assertEqual([(x['day'],D(x['spend_delta'])) for x in e if x['action']=='PAY_STANDING_COST'],[(0,D(20)),(3,D(30))])
        self.assertTrue(all(D(x['available_cash_after_standing_reserve'])>=0 for x in e))
        self.assertEqual(r['settled_sales'],0)
    def test_reserve_prevents_false_preproof_or_liquidity_pass(self):
        for c,pc in [(59,59),(50,100)]:
            g=dict(GOAL,target=20,cap=100,preproof_cap=pc,starting_cash=c,deadline_days=4)
            a=invoke(fixture()[0],[raw()],g)['proposals'][0]
            self.assertFalse(a['conditional_cash']['meets_target'])
            self.assertEqual(D(a['conditional_cash']['committed_spend']),0)
            self.assertIn('STANDING_COMMITMENT_OR_CASH',a['conditional_cash']['binding'])
    def test_future_owed_cost_cannot_be_ignored_in_first_target_milestone(self):
        g=dict(GOAL,target=50,cap=200,preproof_cap=200,starting_cash=200,deadline_days=4)
        a=invoke(fixture()[0],[raw()],g)['proposals'][0]
        r=a['conditional_cash']
        self.assertEqual(r['first_target_day'],2)
        self.assertEqual(r['settled_sales'],2)
        self.assertEqual(D(r['net_cash']),100)
        self.assertEqual(D(r['standing_cost_outstanding']),0)
        e=a['conditional_execution_sequence']['cash_events']
        self.assertIn((3,'PAY_STANDING_COST'),[(x['day'],x['action']) for x in e])
        self.assertFalse(a['execution_authorized'])
    def test_contract_scope_duplicate_and_beyond_horizon_refused(self):
        for st in [schedule(('a',5,1)),schedule(('a',1,1),('a',2,1)),
                   dict(schedule(('a',1,1)),scope='MAY_BE_IN_COST_PER_SALE')]:
            g=dict(GOAL,target=20,cap=100,preproof_cap=100,starting_cash=100,deadline_days=4)
            p=raw();p['standing_cost_contract']=st
            a=invoke(fixture()[0],[p],g)['proposals'][0]
            self.assertEqual(a['verdict'],'INVALID')
            self.assertNotIn('conditional_cash',a)
    def test_refundable_batch_cannot_fund_standing_or_shared_commitment(self):
        t=test_batch_cash.BatchCashTest()
        p=t.terms()
        p['standing_cost_contract']=schedule(('gateway',4,20))
        g=dict(GOAL,target=300,cap=300,preproof_cap=60,starting_cash=60,deadline_days=6)
        s=t.audit(p,g)['conditional_batch_audit']['if_independent_proof_and_authorization_at_cutoff']
        self.assertEqual(s['terminal_status'],'CANCELLED_UNRESTRICTED_CASH')
        self.assertEqual(D(s['standing_cost_spend']),20)
        self.assertEqual(D(s['refunds_paid']),600)
        self.assertEqual(D(s['net_cash']),-60)
        self.assertTrue(all(D(e['available_cash_after_standing_reserve'])>=0 for e in s['events']))
    def test_standing_schedule_cannot_match_a_per_sale_source_cost(self):
        s,_,p,g=test_objective_fit_packet.ObjectiveFitPacket().feasible()
        p['standing_cost_contract']=schedule(('gateway-1',0,1))
        a=invoke(s,[p],g)['proposals'][0]
        self.assertEqual(a['gb2_binding']['numeric_reconciliation']['status'],'TRANSLATION_REQUIRED')
        self.assertNotIn('objective_fit_review_request',a['gb2_binding'])
        self.assertFalse(a['execution_authorized'])
    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'Exact immutable ledger required')
    def test_actual_monthly_cost_missing_term_and_scope_not_promoted(self):
        p=Path(os.environ['GOAL2_REAL_LEDGER'])
        d=json.loads(p.read_text())['investigations']['dossiers']['niche_data_aggregation_licensing'][-1]
        m=source_term_manifest(d['model'],d['result'],d['findings'])
        self.assertIn('gateway_monthly_fee * gateway_months',m['original_formulas']['direct_costs'])
        self.assertEqual(m['terms']['gateway_monthly_fee']['computed_range'],[20.,30.])
        self.assertEqual(m['terms']['gateway_months']['source_state'],'ASSUMED_NOT_SOURCE_PROOF')
        self.assertIsNone(m['terms']['price_per_dataset']['computed_range'])
        self.assertFalse(m['local_translation_verified'])
        # Controlled counterfactual using two dates and the actual declared
        # monthly cost endpoints. Two months are NOT verified actual terms.
        g=dict(GOAL,target=100,cap=100,preproof_cap=50,starting_cash=100,deadline_days=31)
        outputs=[]
        for cost in m['terms']['gateway_monthly_fee']['computed_range']:
            q=raw(reply_rate=0,setup_cost=0)
            q['standing_cost_contract']=schedule(('gateway-1',0,cost),('gateway-2',30,cost))
            rr=read(candidate(q,{},lambda *_:False),contract(g),allow_assumed_proof_release=False)
            outputs.append((D(rr['standing_cost_schedule_amount']),D(rr['standing_cost_spend']),rr['settled_sales']))
        self.assertEqual(outputs,[(D(40),D(40),0),(D(60),D(0),0)])
        self.assertIsNone(invoke(p)['gb2_integration']['selected_plan'])
