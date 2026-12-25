"""Controlled acquisition contracts and unchanged real failed input replay."""
from decimal import Decimal as D
import json, os, unittest
from pathlib import Path
from planning import candidate, contract, read
from plan_integration import source_term_manifest
from test_plan_integration import fixture, invoke
import test_batch_cash
import test_objective_fit_packet
from test_structural import GOAL

SCOPE='PER_DISTINCT_ELIGIBLE_CONTACT_EXCLUDED_FROM_OTHER_COSTS'
def terms(cost=2, **overrides):
    _,_,p=fixture()
    p.update(price=100,cost_per_sale=20,fee_rate=0,setup_cost=10,
        setup_days=1,sales_days=2,collection_days=1,contacts_per_day=5,
        reply_rate=.5,close_rate=.4,market_sales=10,capacity_per_day=5,
        acquisition_cost_per_contact=cost,acquisition_cost_scope=SCOPE)
    p.pop('gb2_binding')
    p.update(overrides)
    return p

class AcquisitionCash(unittest.TestCase):
    def test_failed_attempts_spend_before_sale_and_with_zero_conversion(self):
        g=dict(GOAL,target=1000,cap=100,preproof_cap=40,starting_cash=50,deadline_days=6)
        p=candidate(terms(reply_rate=0),{},lambda *_:False)
        r=read(p,contract(g),trace=True,allow_assumed_proof_release=False)
        self.assertEqual(r['contacts_modelled'],15)
        self.assertEqual(D(r['acquisition_spend']),30)
        self.assertEqual(D(r['net_cash']),-40)
        self.assertEqual(r['settled_sales'],0)
        self.assertEqual([e['day'] for e in r['cash_events'] if e['action']=='ACQUIRE_CONTACTS'],[1,2,3])
        self.assertTrue(all(D(e['committed_spend'])<=40 and D(e['available_cash'])>=0 for e in r['cash_events']))

    def test_acquisition_order_conversion_lag_and_no_double_reservation(self):
        g=dict(GOAL,target=200,cap=200,preproof_cap=200,starting_cash=200,deadline_days=5)
        a=invoke(fixture()[0],[terms()],g)['proposals'][0]
        r=a['conditional_cash']; seq=a['conditional_execution_sequence']['cash_events']
        self.assertEqual([e['day'] for e in seq if e['action']=='ACQUIRE_CONTACTS'],[1,2])
        self.assertEqual([e['day'] for e in seq if e['action']=='BOOK'],[3,4])
        self.assertEqual([e['day'] for e in seq if e['action']=='CLEAR'],[4,5])
        # Only contacts bought through day 2 can clear by the deadline.
        self.assertEqual(D(r['acquisition_spend']),20)
        self.assertEqual(D(r['total_spend']),70)
        self.assertEqual(D(r['net_cash']),130)
        self.assertFalse(r['meets_target'])
        self.assertEqual(r['required_settled_sales'],3)
        self.assertFalse(a['execution_authorized'])

    def test_same_hypothesis_becomes_infeasible_when_failed_contacts_cost_cash(self):
        g=dict(GOAL,target=145,cap=200,preproof_cap=200,starting_cash=200,deadline_days=5)
        legacy={k:v for k,v in terms().items() if k not in ('acquisition_cost_per_contact','acquisition_cost_scope')}
        r=invoke(fixture()[0],[legacy,terms()],g)['proposals']
        self.assertTrue(r[0]['conditional_cash']['meets_target'])
        self.assertEqual(r[0]['conditional_cash']['acquisition_cost_status'],'UNSPECIFIED_PER_CONTACT_COST_NOT_INCLUDED')
        self.assertFalse(r[1]['conditional_cash']['meets_target'])
        self.assertEqual(r[1]['conditional_cash']['required_settled_sales'],3)
        self.assertEqual(r[1]['required_thresholds']['total_expense_for_required_sales_at_original_terms'],'100')
        self.assertEqual(r[1]['conversion_requirements']['required_conversion_fraction'],{'numerator':7,'denominator':32})
        self.assertFalse(r[1]['execution_authorized'])

    def test_scalar_dossier_cost_match_cannot_hide_new_acquisition_payment_basis(self):
        s,_,p,g=test_objective_fit_packet.ObjectiveFitPacket().feasible()
        a=invoke(s,[dict(p,acquisition_cost_per_contact=1,acquisition_cost_scope=SCOPE)],g)['proposals'][0]
        b=a['gb2_binding']
        self.assertEqual(b['numeric_reconciliation']['status'],'TRANSLATION_REQUIRED')
        self.assertNotIn('objective_fit_review_request',b)
        self.assertFalse(b['economic_input_verified'])

    def test_restricted_deposits_do_not_buy_next_contacts(self):
        p=test_batch_cash.BatchCashTest().terms()
        p.update(acquisition_cost_per_contact=1,acquisition_cost_scope=SCOPE,
                 contacts_per_day=5,fee_rate=0,reply_rate=1,close_rate=1)
        g=dict(GOAL,target=300,cap=300,preproof_cap=100,starting_cash=20,deadline_days=6)
        # Permit the fixture to book the full 6-unit batch; even cleared
        # deposits cannot finance a new contact while full refunds are owed.
        b=test_batch_cash.BatchCashTest().audit(p,g)['conditional_batch_audit']['no_proof_release']
        self.assertEqual(D(b['acquisition_spend']),10)
        self.assertEqual(D(b['raw_cleared_deposits']),400)
        self.assertEqual(D(b['net_cash']),-20)
        self.assertEqual(D(b['refunds_paid']),400)
        self.assertTrue(all(D(e['available_unrestricted_cash'])>=0 for e in b['events']))

    def test_ambiguous_or_duplicate_cost_scope_fails_closed(self):
        for p in (terms(acquisition_cost_scope='ALSO_IN_COST_PER_SALE'),
                  terms(acquisition_cost_per_contact=None),
                  {k:v for k,v in terms().items() if k!='acquisition_cost_scope'}):
            a=invoke(fixture()[0],[p])['proposals'][0]
            self.assertEqual(a['verdict'],'INVALID')
            self.assertNotIn('conditional_cash',a)

    def test_paid_contacts_cannot_be_funded_by_restricted_batch_cash(self):
        p=test_batch_cash.BatchCashTest().terms()
        p.update(acquisition_cost_per_contact=1,acquisition_cost_scope=SCOPE,reply_rate=0)
        g=dict(GOAL,target=300,cap=300,preproof_cap=40,starting_cash=300,deadline_days=6)
        batch=test_batch_cash.BatchCashTest().audit(p,g)['conditional_batch_audit']['no_proof_release']
        self.assertEqual(batch['paid_units'],0)
        self.assertEqual(D(batch['acquisition_spend']),30)
        self.assertEqual(D(batch['net_cash']),-40)
        self.assertEqual(batch['terminal_status'],'CANCELLED_MINIMUM_PAID_UNITS')

    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'Exact immutable ledger required')
    def test_actual_junk_removal_cost_formula_not_flattened_or_qualified(self):
        p=Path(os.environ['GOAL2_REAL_LEDGER'])
        d=json.loads(p.read_text())['investigations']['dossiers']['junk_removal_coordination'][-1]
        m=source_term_manifest(d['model'],d['result'],d['findings'])
        self.assertEqual(m['terms']['lead_cost']['computed_range'],[38.,150.])
        self.assertEqual(m['terms']['leads_per_job']['source_state'],'ASSUMED_NOT_SOURCE_PROOF')
        self.assertEqual(m['terms']['acquisition_share']['expression_roles'],['direct_costs','contribution'])
        self.assertIn('lead_cost * leads_per_job + acquisition_share * price_per_item',m['original_formulas']['direct_costs'])
        self.assertFalse(m['local_translation_verified'])
        # Replay only the actual dossier's declared cost endpoints in a
        # controlled zero-conversion, $50 proof-cap counterfactual. These
        # are not local quotes or verified eligible-contact prices.
        g=dict(GOAL,target=100,cap=300,preproof_cap=50,starting_cash=300,deadline_days=6)
        outputs=[]
        for declared_cost in m['terms']['lead_cost']['computed_range']:
            q=candidate(terms(declared_cost,setup_cost=0,reply_rate=0),{},lambda *_:False)
            rr=read(q,contract(g),allow_assumed_proof_release=False)
            outputs.append((rr['contacts_modelled'],D(rr['acquisition_spend']),rr['settled_sales']))
        self.assertEqual(outputs,[(1,D(38),0),(0,D(0),0)])
        self.assertIsNone(invoke(p)['gb2_integration']['selected_plan'])
