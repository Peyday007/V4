"""Controlled fixed cohort stage resolution; no actual pilot or authority."""
import copy
import unittest

import plan_integration as integration
from test_fixed_recurring_pilot import terms, g, audit
import test_fixed_batch_pilot as batch_fixture
from test_plan_integration import fixture, invoke
from test_plan_review_response import synthetic_pass_shape
from test_whole_plan_review_integrity import repack


def stages(row):
    return {r['id']:r for r in row['conditional_operating_plan']['stages']}


class ComplexTerminalReview(unittest.TestCase):
    def test_recurring_dated_review_is_not_success_gate_and_stop_is_sticky(self):
        row=audit(terms(),g())
        st=stages(row)
        for i in range(2):
            review=st[f'period_{i}_review'];next_commit=st[f'period_{i+1}_commit']
            self.assertEqual(review['depends_on'],[])
            self.assertIn('NOT_RUN',review['required_resolutions_by_period_branch'])
            self.assertIn('CENSORED_OR_UNRECONCILED',review['required_resolutions_by_period_branch'])
            self.assertEqual(review['allowed_review_decisions'],['STOP_OR_HOLD','CONTINUE_AUTHORIZED_FIXED_COHORT'])
            self.assertEqual(next_commit['depends_on'],[review['id']])
            self.assertEqual(next_commit['conditional_dependency_on_review_decision'],'CONTINUE_AUTHORIZED_FIXED_COHORT')
            self.assertIn('STICKY',next_commit['prior_stop_rule'])
            self.assertIn('every prior',review['continue_rule'])
        final=st['proof_review']
        self.assertEqual(final['depends_on'],[])
        self.assertNotIn('requires',final)
        self.assertIn('NOT_RUN',final['required_resolutions_by_pilot_branch'])
        self.assertIn('CENSORED_OR_UNRECONCILED',final['required_resolutions_by_pilot_branch'])
        self.assertEqual(st['reconcile']['depends_on'],['proof_review'])
        self.assertIn('KEEP_OUTSTANDING_LIABILITIES_OPEN',st['reconcile']['resolution_rule'])
        self.assertFalse(row['execution_authorized'])
        self.assertTrue(row['conditional_recurring_pilot_audit']['objective_path_fits'])

    def test_batch_cutoff_and_fixed_review_record_no_run_or_zero(self):
        row=batch_fixture.FixedBatchPilotTest().audit();st=stages(row)
        cut=st['batch_cutoff'];review=st['proof_review']
        self.assertEqual(cut['depends_on'],[])
        self.assertIn('NOT_RUN',cut['required_resolutions_by_cutoff_branch'])
        self.assertIn('CANCEL_OR_HOLD',cut['allowed_cutoff_decisions'])
        self.assertEqual(st['accepted_delivery']['conditional_dependency_on_cutoff_decision'],'COMMIT_AUTHORIZED_FIXED_BATCH')
        self.assertEqual(st['payout_clearance']['conditional_dependency_on_delivery_resolution'],'ACCEPTED')
        self.assertIn('REJECTED_DELIVERY_WITH_OUTSTANDING_DEPOSITS',st['refund']['required_refund_triggers'])
        self.assertEqual(review['depends_on'],[])
        self.assertNotIn('requires',review)
        self.assertIn('NOT_RUN',review['required_resolutions_by_cutoff_branch'])
        self.assertIn('CENSORED_OR_UNRECONCILED',review['required_resolutions_by_cutoff_branch'])
        self.assertIn('KEEP_OUTSTANDING_LIABILITIES_OPEN',st['reconcile']['resolution_rule'])
        self.assertTrue(row['conditional_batch_pilot_audit']['objective_path_fits'])
        self.assertFalse(row['execution_authorized'])

    def test_exact_review_rejects_success_dependency_or_unsafe_renewal_edits(self):
        state,_,base=fixture()
        batch=batch_fixture.FixedBatchPilotTest()
        for label,p,goal,mutations in [
            ('recurring',terms(),g(),[
                ('period_0_review','depends_on',['period_0_clear']),
                ('period_1_commit','conditional_dependency_on_review_decision','STOP_OR_HOLD'),
                ('period_1_commit','prior_stop_rule','ALLOW_RESTART'),
                ('proof_review','depends_on',['period_2_clear']),
                ('reconcile','resolution_rule','SUCCESS_ONLY')]),
            ('batch',batch.terms(),batch.goal(),[
                ('batch_cutoff','depends_on',['refundable_deposits']),
                ('accepted_delivery','conditional_dependency_on_cutoff_decision','CANCEL_OR_HOLD'),
                ('payout_clearance','conditional_dependency_on_delivery_resolution','REJECTED'),
                ('proof_review','depends_on',['batch_cutoff']),
                ('reconcile','resolution_rule','SUCCESS_ONLY')])]:
            p.update({k:base[k] for k in ('mechanism','buyer','offer','acquisition','fulfillment','gb2_binding')})
            req=invoke(state,[p],goal)['proposals'][0]['gb2_binding']['source_to_local_translation_request']
            valid=integration.validate_plan_review_response(req,synthetic_pass_shape(req))
            self.assertTrue(valid['valid_response'],label);self.assertFalse(valid['translation_verified'])
            for stage,key,val in mutations:
                changed=copy.deepcopy(req);a=changed['local_plan_audit'];stages(a)[stage][key]=val
                changed['local_plan_audit_sha256']=integration.fingerprint(a);repack(changed)
                self.assertFalse(integration.validate_plan_review_response(changed,synthetic_pass_shape(changed))['valid_response'],(label,stage,key))
