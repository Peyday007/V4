"""Exact review material and translation diagnostics, never authenticated review."""
import json
import os
from pathlib import Path
import unittest

from test_plan_integration import fixture, invoke
import test_objective_fit_packet
from plan_integration import fingerprint


class ReviewDossierTest(unittest.TestCase):
    def test_fit_request_contains_reviewable_exact_source_and_full_audit(self):
        state,packet,p,g=test_objective_fit_packet.ObjectiveFitPacket().feasible()
        result=invoke(state,[p],g)
        a=result['proposals'][0]
        request=a['gb2_binding']['objective_fit_review_request']
        d=request['review_dossier']
        self.assertEqual(d['candidate_packet'],packet)
        self.assertEqual(d['objective_plan_audit'],{k:v for k,v in a.items() if k!='gb2_binding'})
        self.assertEqual(fingerprint(d['objective_plan_audit']),request['conditional_audit_sha256'])
        self.assertEqual(fingerprint(d['objective_plan_audit']['conditional_execution_sequence']),
                         request['conditional_sequence_sha256'])
        self.assertTrue(d['objective_plan_audit']['conditional_execution_sequence']['cash_events'])
        self.assertIn('simultaneous_stress',d['objective_plan_audit'])
        self.assertEqual(d['source_term_manifest']['terms']['price']['computed_range'],[900.,900.])
        self.assertEqual(d['source_term_manifest']['terms']['price']['source_state'],'DOSSIER_COMPUTED_RANGE_NOT_LOCAL_TERMS')
        self.assertTrue(all(v['status']=='LOCAL_PROOF_REQUIRED' for v in d['local_term_evidence'].values()))
        self.assertFalse(d['independently_verified'])
        self.assertFalse(request['execution_authorized'])
        self.assertEqual(request['fingerprint'],fingerprint({k:v for k,v in request.items() if k!='fingerprint'}))

    def test_worksheet_manifest_is_same_as_review_source_terms(self):
        state,_,p,g=test_objective_fit_packet.ObjectiveFitPacket().feasible()
        r=invoke(state,[p],g)
        manifest=r['gb2_integration']['construction_worksheets'][0]['source_term_manifest']
        request=r['proposals'][0]['gb2_binding']['objective_fit_review_request']
        self.assertEqual(manifest,request['review_dossier']['source_term_manifest'])
        self.assertEqual(manifest['terms']['price']['expression_roles'],['revenue','contribution'])
        self.assertEqual(manifest['terms']['fulfillment']['expression_roles'],['direct_costs','contribution'])
        self.assertIn('fulfillment',manifest['terms']['fulfillment']['coverage_categories'])
        self.assertEqual(manifest['terms']['price']['finding_ids'],['price'])
        self.assertIn('quote',manifest['terms']['price']['retained_findings'][0])
        self.assertFalse(manifest['local_translation_verified'])

    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'Actual immutable ledger required')
    def test_actual_non_scalar_historical_models_preserve_unknown_and_shared_terms(self):
        from plan_integration import source_term_manifest
        path=Path(os.environ['GOAL2_REAL_LEDGER'])
        dossiers=json.loads(path.read_text())['investigations']['dossiers']
        for name in ('pooled_local_advertising','prepaid_event_access'):
            actual=dossiers[name][-1]
            manifest=source_term_manifest(actual['model'],actual['result'],actual['findings'])
            self.assertEqual(manifest['original_formulas']['direct_costs'],actual['model']['direct_costs'])
            self.assertFalse(manifest['local_translation_verified'])
            self.assertEqual(manifest['authority'],'INPUT-DIAGNOSTIC ONLY; NO TRANSACTION QUALIFICATION OR LOCAL TERM PROOF')
            if name=='pooled_local_advertising':
                terms=manifest['terms']
                self.assertIsNone(terms['ad_slot_price']['computed_range'])
                self.assertEqual(terms['ad_slot_price']['source_state'],'UNRESOLVED_OR_UNCOMPUTED')
                self.assertEqual(terms['homes_in_mailing']['computed_range'],[5000.,5000.])
                self.assertIn('direct_costs',terms['homes_in_mailing']['expression_roles'])
                self.assertEqual(terms['all_inclusive_per_home']['expression_roles'],[])
                self.assertIsNone(terms['printing_per_home']['computed_range'])
            else:
                self.assertIsNone(actual['result'])
                self.assertFalse(manifest['computed_result_present'])
                self.assertIn('direct_costs',manifest['terms']['expected_attendance']['expression_roles'])
                self.assertIn('direct_costs',manifest['terms']['refund_rate']['expression_roles'])
                self.assertIsNone(manifest['terms']['refund_rate']['computed_range'])
        actual=invoke(path)
        self.assertEqual(actual['gb2_integration']['construction_worksheets'],[])
        self.assertIsNone(actual['gb2_integration']['selected_plan'])
