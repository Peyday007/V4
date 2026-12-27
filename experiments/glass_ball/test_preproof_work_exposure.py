"""No real actions. Historical E-2 planning terms vs controlled bounded scenarios."""
import os
from pathlib import Path
import unittest
from planning import structural_guidance
from baseline import excluded_affiliate

GOAL={'objective':'Collect $10,000 net of refunds in 30 days','target':10000,'cap':2000,
      'deadline_days':30,'preproof_cap':300,'target_kind':'collected_cash'}
SCOPE='PREPROOF_WORK_AT_RISK_WITH_PER_INTAKE_REVISION_RESERVE'
# Copied from the archived Nov 26 v5 E-2 plan and its original ledger:
# $57 fixed, $15 drafting, $95 review, $3 revision API and up to $5 fee.
# Two paid orders is a proof requirement, NOT an established intake maximum.
# Unlimited revision promise and no documented opening cash.
HISTORICAL={'scope':SCOPE,'fixed_preproof_spend':57,'minimum_paid_orders':2,
            'maximum_attempted_intakes':None,'draft_cost_per_attempt':15,
            'review_cost_per_attempt':95,'revision_scope':'UNLIMITED','revision_round_limit':None,
            'revision_cost_per_round':3,'payment_fee_per_paid_order':5}

def audit(terms,goal=GOAL,extra=None):
    p={'mechanism':'Historical pay-after-approval service','preproof_work_contract':terms}
    p.update(extra or {})
    r=structural_guidance(goal,[p],{},excluded_affiliate)
    return r,r['proposals'][0]

class PreproofWork(unittest.TestCase):
    def test_actual_historical_unlimited_no_intake_or_cash_bound(self):
        r,p=audit(HISTORICAL)
        a=p['conditional_preproof_work_audit']
        self.assertEqual(a['status'],'HOLD_INCOMPLETE_OR_UNBOUNDED_EXPOSURE')
        self.assertIsNone(a['maximum_preproof_commitment'])
        self.assertIsNone(a['maximum_no_payment_loss'])
        self.assertIsNone(a['cash_backing_fits'])
        self.assertIn('MAXIMUM_ATTEMPTED_INTAKES',a['unresolved'])
        self.assertIn('FINITE_REVISION_OBLIGATION',a['unresolved'])
        self.assertIn('EXPLICIT_DEPLOYABLE_STARTING_CASH',a['unresolved'])
        self.assertFalse(r['execution_authorized'])
        self.assertFalse(p['commercially_supported'])
        self.assertNotIn('conditional_cash',p)
    def test_actual_archived_two_intake_sensitivity_matches_original_ledger(self):
        # Two attempts, two rounds IN THE ARCHIVED SCENARIO, not real bounds.
        t=dict(HISTORICAL,maximum_attempted_intakes=2,revision_scope='BOUNDED',revision_round_limit=2)
        _,p=audit(t)
        a=p['conditional_preproof_work_audit']
        self.assertEqual(a['maximum_preproof_commitment'],'299')
        self.assertEqual(a['maximum_no_payment_loss'],'289')
        self.assertTrue(a['preproof_cap_fits'])
        self.assertIsNone(a['cash_backing_fits'])
        # $25 external recheck plus $3 API per revision in archived adverse scenario.
        _,p=audit(dict(t,revision_cost_per_round=28))
        a=p['conditional_preproof_work_audit']
        self.assertEqual(a['maximum_preproof_commitment'],'399')
        self.assertEqual(a['maximum_no_payment_loss'],'389')
        self.assertEqual(a['status'],'HOLD_COMMITMENT_EXCEEDS_CAP_OR_CASH')
        self.assertFalse(a['preproof_cap_fits'])
    def test_all_bounds_conditional_only_and_zero_paid_costs_are_not_zero(self):
        t=dict(HISTORICAL,maximum_attempted_intakes=2,revision_scope='BOUNDED',revision_round_limit=2)
        g=dict(GOAL,starting_cash=300)
        r,p=audit(t,g)
        a=p['conditional_preproof_work_audit']
        self.assertEqual(a['status'],'CONDITIONAL_ENVELOPE_FITS_NOT_PLAN_PROOF')
        self.assertEqual(a['maximum_no_payment_loss'],'289')
        self.assertTrue(a['cash_backing_fits'])
        scalar={'price':1250,'cost_per_sale':0,'setup_cost':0}
        _,mixed=audit(t,g,scalar)
        b=mixed['conditional_preproof_work_audit']
        self.assertEqual(mixed['unmodeled_proposal_terms'],scalar)
        self.assertEqual(b['status'],'HOLD_INCOMPLETE_OR_UNBOUNDED_EXPOSURE')
        self.assertEqual(b['maximum_no_payment_loss'],'289')
        self.assertIsNone(b['cash_backing_fits'])
        self.assertTrue(b['modeled_subset_limit_checks']['cash_backing_fits'])
        self.assertEqual(p['verdict'],'PREPROOF_WORK_DIAGNOSTIC_ONLY')
        self.assertFalse(r['execution_authorized'])
        self.assertNotIn('conditional_cash',p)
    def test_negative_bounds_and_insufficient_cash(self):
        t=dict(HISTORICAL,maximum_attempted_intakes=2,revision_scope='BOUNDED',revision_round_limit=2)
        _,p=audit(t,dict(GOAL,starting_cash=298))
        self.assertEqual(p['conditional_preproof_work_audit']['status'],'HOLD_COMMITMENT_EXCEEDS_CAP_OR_CASH')
        _,p=audit(dict(t,maximum_attempted_intakes=1),dict(GOAL,starting_cash=300))
        self.assertEqual(p['conditional_preproof_work_audit']['status'],'HOLD_PROOF_THRESHOLD_EXCEEDS_INTAKE_BOUND')
        for bad in (dict(t,revision_round_limit=None),dict(t,revision_cost_per_round=-1),
                    dict(t,payment_fee_per_paid_order=True),dict(t,revision_scope='UNLIMITED'),
                    dict(t,extra_term=123)):
            with self.subTest(bad=bad):
                _,p=audit(bad,dict(GOAL,starting_cash=300))
                self.assertEqual(p['verdict'],'INVALID')
    def test_unlimited_free_claim_not_proof_and_missing_amount_stays_unknown(self):
        t=dict(HISTORICAL,maximum_attempted_intakes=2,revision_cost_per_round=0)
        _,p=audit(t,dict(GOAL,starting_cash=300))
        self.assertEqual(p['conditional_preproof_work_audit']['status'],'HOLD_INCOMPLETE_OR_UNBOUNDED_EXPOSURE')
        _,p=audit(dict(t,revision_scope='BOUNDED',revision_round_limit=2,review_cost_per_attempt=None),dict(GOAL,starting_cash=300))
        self.assertIsNone(p['conditional_preproof_work_audit']['maximum_no_payment_loss'])


    def test_existing_spend_and_held_cash_are_not_replenished(self):
        from test_objective_funding import funded, MARKET
        t=dict(HISTORICAL,maximum_attempted_intakes=2,revision_scope='BOUNDED',revision_round_limit=2)
        goal=funded(dict(GOAL,starting_cash=350),prior_goal_spent=1,prior_goal_held_unpaid=1,
                    other_unavailable_cash_excluding_goal_held_unpaid=60)
        _,p=audit(t,goal,{"local_scope":MARKET})
        a=p['conditional_preproof_work_audit']
        self.assertEqual(a['remaining_preproof_cap'],'298')
        self.assertEqual(a['remaining_total_cap'],'1998')
        self.assertEqual(a['asserted_deployable_starting_cash'],'289')
        self.assertFalse(a['preproof_cap_fits'])
        self.assertFalse(a['cash_backing_fits'])
        self.assertEqual(a['status'],'HOLD_COMMITMENT_EXCEEDS_CAP_OR_CASH')

    @unittest.skipUnless(os.environ.get("GOAL2_REAL_LEDGER"),"requires real ledger")
    def test_actual_ledger_with_historical_negative_no_selection_or_review(self):
        from test_plan_integration import invoke
        from unittest.mock import patch
        t=dict(HISTORICAL,maximum_attempted_intakes=2,revision_scope='BOUNDED',revision_round_limit=2)
        proposals=[{'mechanism':'Archived E-2 service','preproof_work_contract':HISTORICAL},
                   {'mechanism':'Controlled two-intake scenario','preproof_work_contract':t}]
        with patch('qualification.verify_independent_review',side_effect=AssertionError('no authority reads'),create=True) as gate:
            r=invoke(Path(os.environ['GOAL2_REAL_LEDGER']),proposals,GOAL)
            gate.assert_not_called()
        self.assertFalse(r['execution_authorized'])
        self.assertIsNone(r['gb2_integration']['selected_plan'])
        self.assertEqual(r['gb2_integration']['authenticated_qualified_count'],0)
        self.assertEqual(len(r['gb2_integration']['review_packets']),0)
        self.assertEqual(len(r['proposals']),2)
        for p in r['proposals']:
            self.assertEqual(p['verdict'],'PREPROOF_WORK_DIAGNOSTIC_ONLY')
            self.assertEqual(p['plan_defensibility']['status'],'NOT_PROVEN')
            self.assertNotIn('conditional_cash',p)
            self.assertNotIn('protected_plan_review_request',p['gb2_binding'])

    def test_existing_peak_constraints_apply_to_work_envelope(self):
        from test_objective_funding import funded, MARKET
        from test_peak_funding_windows import windowed
        t=dict(HISTORICAL,maximum_attempted_intakes=2,revision_scope='BOUNDED',revision_round_limit=2)
        base=funded(dict(GOAL,starting_cash=500),prior_goal_spent=0,prior_goal_held_unpaid=0,
                    other_unavailable_cash_excluding_goal_held_unpaid=0)
        # $299 new full commitment; $10 existing and $6 within trailing week.
        for total,before,weekly,expected in [(309,309,305,True),(308,309,305,False),
                (309,308,305,False),(309,309,304,False)]:
            with self.subTest(total=total,before=before,weekly=weekly):
                g=windowed(base,total=total,before=before,weekly=weekly)
                _,p=audit(t,g,{"local_scope":MARKET})
                a=p['conditional_preproof_work_audit']
                self.assertEqual(a['peak_funding_cap_fits'],expected)
                self.assertEqual(a['status'],'CONDITIONAL_ENVELOPE_FITS_NOT_PLAN_PROOF' if expected
                                 else 'HOLD_PEAK_FUNDING_EXCEEDS_LIMIT')
                self.assertFalse(p['execution_authorized'])
        # An unknown maximum never passes even where the paid threshold reserve fits.
        g=windowed(base,total=310,before=310,weekly=310)
        _,p=audit(HISTORICAL,g,{"local_scope":MARKET})
        a=p['conditional_preproof_work_audit']
        self.assertIsNone(a['peak_funding_cap_fits'])
        self.assertEqual(a['status'],'HOLD_INCOMPLETE_OR_UNBOUNDED_EXPOSURE')
        # Even the known paid threshold reserve alone cannot fit these ceilings.
        g=windowed(base,total=296,before=310,weekly=310)
        _,p=audit(HISTORICAL,g,{"local_scope":MARKET})
        a=p['conditional_preproof_work_audit']
        self.assertEqual(a['status'],'HOLD_PEAK_FUNDING_EXCEEDS_LIMIT')

    def test_zero_new_allocation_does_not_hide_existing_peak_breach(self):
        from test_objective_funding import funded, MARKET
        from test_peak_funding_windows import windowed
        t=dict(HISTORICAL,maximum_attempted_intakes=2,revision_scope='BOUNDED',revision_round_limit=0,
               fixed_preproof_spend=0,draft_cost_per_attempt=0,review_cost_per_attempt=0,
               revision_cost_per_round=0,payment_fee_per_paid_order=0)
        base=funded(dict(GOAL,starting_cash=500),prior_goal_spent=0,prior_goal_held_unpaid=0,
                    other_unavailable_cash_excluding_goal_held_unpaid=0)
        g=windowed(base,total=100,before=9,weekly=100)
        _,p=audit(t,g,{"local_scope":MARKET})
        a=p['conditional_preproof_work_audit']
        self.assertFalse(a['peak_funding_cap_fits'])
        self.assertEqual(a['status'],'HOLD_PEAK_FUNDING_EXCEEDS_LIMIT')

    def test_extra_proposal_terms_explicitly_unassessed_not_hidden(self):
        t=dict(HISTORICAL,maximum_attempted_intakes=2,revision_scope='BOUNDED',revision_round_limit=2)
        _,p=audit(t,dict(GOAL,starting_cash=300),{'price':1250,'cost_per_sale':0,'tax_liability':500})
        self.assertEqual(p['unassessed_proposal_fields'],['cost_per_sale','price','tax_liability'])
        self.assertEqual(p['plan_defensibility']['status'],'NOT_PROVEN')
