"""Controlled exact-byte role-alias cases, NOT actual receipts or reviewer provenance."""
import copy, os, unittest
from pathlib import Path
import plan_integration as integration
from planning import DELIVERY_SCOPE
from test_plan_review_response import fit_case, translation_case, shaped, fake_receipt
from test_payer_fixed_pilot import p, g, audit, DIRECT
from test_plan_integration import invoke

class ReceiptRoleIdentity(unittest.TestCase):
    def test_same_receipt_bytes_cannot_take_opposing_roles_under_alias(self):
        for req in (fit_case()[3],translation_case()):
            reply=shaped(req)
            row=reply['checks']['local:price'];source=fake_receipt('original')
            row.update(support_evidence=[source],counterevidence=[dict(source,id='different-address')])
            result=integration.validate_plan_review_response(req,reply)
            self.assertFalse(result['valid_response'],result)
            self.assertFalse(result['execution_authorized'])
    def test_padded_receipt_id_cannot_hide_a_conflicting_address_digest(self):
        for req in (fit_case()[3],translation_case()):
            reply=shaped(req)
            row=reply['checks']['local:price']
            original=fake_receipt('original')
            row['support_evidence']=[original]
            reply['checks']['local:cost_per_sale']['counterevidence']=[dict(original,id=' '+original['id']+' ',sha256='a'*64)]
            result=integration.validate_plan_review_response(req,reply)
            self.assertFalse(result['valid_response'],result)
            self.assertFalse(result['execution_authorized'])
    def test_identical_document_across_different_checks_keeps_both_roles(self):
        req=fit_case()[3];reply=shaped(req);source=fake_receipt('shared')
        reply['checks']['local:price']['support_evidence']=[source]
        reply['checks']['local:cost_per_sale']['counterevidence']=[dict(source,id='alternate-address')]
        result=integration.validate_plan_review_response(req,reply)
        self.assertTrue(result['valid_response'],result)
        self.assertEqual(len(result['unresolved_external_receipts']),2)
        self.assertFalse(result['evidence_verified'])
    def test_zero_adverse_lag_is_rejected_before_joined_arithmetic(self):
        # Earlier checkpoint hypothesized a same-day double count but the
        # actual supported fixed pilot requires a positive adverse lag.
        raw=p(DIRECT,sales_days=0,collection_days=0,delivery_contract={
            'scope':DELIVERY_SCOPE,'acceptance_lag_days':0,
            'post_acceptance_clearance_days':0,'late_clearance_sensitivity_days':0})
        row=audit(raw,g())
        self.assertEqual(row['verdict'],'INVALID')
        self.assertIn('bounded positive adverse delay',row['reason'])
        self.assertFalse(row['execution_authorized'])
    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'actual immutable ledger required')
    def test_actual_unqualified_ledger_has_no_plan_review(self):
        _,prop,goal,_=fit_case()
        out=invoke(Path(os.environ['GOAL2_REAL_LEDGER']),[prop],goal)
        self.assertEqual(out['gb2_integration']['authenticated_qualified_count'],0)
        self.assertIsNone(out['gb2_integration']['selected_plan'])
        self.assertNotIn('protected_plan_review_request',out['proposals'][0]['gb2_binding'])
        self.assertFalse(out['execution_authorized'])

if __name__=='__main__':unittest.main()
