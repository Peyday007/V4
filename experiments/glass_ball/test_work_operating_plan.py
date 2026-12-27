"""Archived E-2 terms and controlled worksheet tests, never market outcomes."""
import unittest
import test_dated_work_exposure as d
from test_preproof_work_exposure import audit, HISTORICAL
from test_work_deadline_proof import goal, late_payouts
from test_work_late_owner_capacity import late_work
import test_work_at_risk_fit_bridge as bridge
from plan_integration import fingerprint


class WorkOperatingPlan(unittest.TestCase):
    def check_held(self,item):
        self.assertEqual(item['verdict'],'PREPROOF_WORK_DIAGNOSTIC_ONLY')
        p=item['conditional_operating_plan']
        self.assertEqual(p['protocol'],'gb1_conditional_operating_plan_v1')
        self.assertTrue(p['status'].startswith('HOLD_'))
        self.assertFalse(p['execution_authorized'])
        self.assertFalse(p['commercially_supported'])
        self.assertFalse(p['roles_assigned'])
        self.assertFalse(p['proof_release_authorized'])
        self.assertFalse(p['modeled_outcome']['meets_target'])
        self.assertFalse(p['modeled_outcome']['no_proof_release_meets_target'])
        self.assertEqual(item['plan_defensibility']['status'],'NOT_PROVEN')
        proofs=item['plan_defensibility']['required_receipts']
        self.assertGreaterEqual(len(proofs),8)
        self.assertTrue(all(not v['verified'] for v in proofs.values()))
        self.assertTrue(all(not s['established'] for s in p['stages']))
        by={s['id']:s for s in p['stages']}
        for name in ('proof_review','reconcile'):
            self.assertEqual(by[name]['depends_on'],[])
            self.assertEqual(by[name]['depends_on_any'],[])
            self.assertTrue({'NOT_RUN','ZERO_PAID_OR_REJECTED','REFUNDED_OR_REVERSED',
                             'CENSORED_OR_UNRECONCILED','COMPLETE'}<=set(by[name]['required_resolutions_by_branch']))
        self.assertEqual(by['proof_review']['review_due_no_later_than_day'],30)
        self.assertEqual(by['reconcile']['day'],30)
        self.assertGreaterEqual(len(p['alternatives']),2)
        return p,by

    def test_bounded_path_shows_cash_obligations_and_comparison_without_selection(self):
        g=goal()
        r,item=audit(d.TERMS,g,{'dated_work_contract':dict(scope=d.SCOPE,events=d.two_orders(),
                     minimum_paid_amount_per_order=1250,capture_proof_deadline_day=14)})
        p,by=self.check_held(item)
        a=item['conditional_dated_work_audit'];o=p['modeled_outcome']
        self.assertEqual(o['maximum_preproof_commitment'],'299')
        self.assertEqual(o['maximum_no_payment_loss'],'289')
        self.assertEqual(o['conditional_objective_check'],a['conditional_objective_check'])
        self.assertTrue(o['conditional_objective_check']['target_met_on_declared_path'])
        self.assertEqual(o['at_objective_deadline'],a['at_objective_deadline'])
        self.assertEqual(o['at_objective_deadline']['net_bank_after_all_retained_reserves'],'-299')
        self.assertEqual(o['at_objective_deadline']['open_intakes'],['a','b'])
        self.assertEqual(o['final'],a['final'])
        self.assertEqual(by['capture_checkpoint']['day'],14)
        self.assertEqual(by['capture_checkpoint']['depends_on'],[])
        self.assertEqual(by['bounded_intake']['maximum_attempted_intakes'],2)
        self.assertIn('reserve_commitments',by['bounded_intake']['depends_on'])
        self.assertEqual(by['reserve_commitments']['conditional_event_refs'][0]['day'],0)
        self.assertNotIn('FIXED_SPEND',[r['kind'] for r in by['work_and_acceptance']['conditional_event_refs']])
        self.assertEqual(by['payout']['conditional_event_refs'][0]['day'],24)
        self.assertEqual(by['closure']['conditional_event_refs'][0]['day'],37)
        c=r['conditional_approach_comparison']
        self.assertEqual(c['audited_approaches'][0]['status'],p['status'])
        self.assertIsNone(c['selected_approach'])

    def test_archived_unbounded_does_not_invent_cash_cutoff_or_schedule(self):
        _,item=audit(HISTORICAL)
        p,by=self.check_held(item)
        self.assertIsNone(by['bounded_intake']['maximum_attempted_intakes'])
        self.assertIsNone(by['capture_checkpoint']['day'])
        self.assertIsNone(p['modeled_outcome']['maximum_preproof_commitment'])
        self.assertIsNone(p['modeled_outcome']['at_objective_deadline'])
        self.assertEqual(by['payout']['conditional_event_refs'],[])
        self.assertIn('MAXIMUM_ATTEMPTED_INTAKES',p['modeled_outcome']['unresolved_envelope_inputs'])

    def test_failure_paths_retain_terminal_duties(self):
        no_pay=d.ordered([(0,d.action('FIXED_SPEND',amount=57)),
            (1,d.intake('a','buyer-a')),(2,d.action('WORK_SPEND',order_id='a',amount=110)),
            (37,d.action('CLOSE',order_id='a'))])
        refund=d.two_orders()[:-2]+[dict(day=25,sequence=12,owner_minutes=0,kind='REFUND',order_id='b',amount=1250)]
        for label,rows in [('no_run',[]),('no_pay',no_pay),('refund',refund),('late',late_payouts())]:
            with self.subTest(label=label):
                item=d.model(rows,goal=goal());p,by=self.check_held(item)
                self.assertEqual(by['capture_checkpoint']['day'],14)
                self.assertEqual(p['modeled_outcome']['at_objective_deadline'],d.timeline(item)['at_objective_deadline'])
                self.assertFalse(p['modeled_outcome']['conditional_objective_check']['target_met_on_declared_path'])
        item=d.model(refund,goal=goal());p,by=self.check_held(item)
        self.assertEqual(by['refund']['conditional_event_refs'][0]['day'],25)

    def test_breach_subset_and_late_capacity_are_retained(self):
        for item in (d.model(d.two_orders(),goal=goal(preproof_cap=298)),
                     d.model(late_work(),goal=goal()),
                     audit(d.TERMS,goal(),{'setup_cost':0,'dated_work_contract':dict(scope=d.SCOPE,
                           events=d.two_orders(),minimum_paid_amount_per_order=1250,capture_proof_deadline_day=14)})[1]):
            p,_=self.check_held(item)
            a=d.timeline(item)
            self.assertEqual(p['modeled_outcome']['dated_status'],a['status'])
            self.assertEqual(p['modeled_outcome']['conditional_objective_check'],a['conditional_objective_check'])
            self.assertEqual(p['modeled_outcome']['postdeadline_owner_capacity'],a.get('postdeadline_owner_capacity'))
            self.assertEqual(p['modeled_outcome']['unmodeled_proposal_terms'],item.get('unmodeled_proposal_terms',{}))

    def test_authenticated_candidate_cannot_promote_worksheet(self):
        b=bridge.WorkAtRiskFitBridge()
        s,packet,p,g,refs,target=b.setup_case()
        r,item,link,_=b.run_case(s,p,g,refs,target)
        self.check_held(item)
        self.assertEqual(link['work_at_risk_hold']['conditional_operating_plan_sha256'],
                         fingerprint(item['conditional_operating_plan']))
        self.assertFalse(link['work_at_risk_hold']['execution_authorized'])


if __name__=='__main__':unittest.main()
