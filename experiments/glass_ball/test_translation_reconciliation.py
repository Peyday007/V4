"""Controlled source/local discrepancies must be reviewed, never assumed."""
import copy
import unittest

import plan_integration as integration
from test_plan_integration import invoke
import test_objective_fit_packet
from test_plan_review_response import translation_case, shaped
from test_whole_plan_review_integrity import repack

class TranslationReconciliation(unittest.TestCase):
    def test_local_price_cost_mismatch_requires_translation_not_fit(self):
        state,packet,p,goal=test_objective_fit_packet.ObjectiveFitPacket().feasible()
        p.update(price=1000,cost_per_sale=720)
        result=invoke(state,[p],goal)
        link=result['proposals'][0]['gb2_binding']
        self.assertEqual(link['numeric_reconciliation']['status'],'DIFFERS_FROM_DOSSIER')
        req=link['source_to_local_translation_request']
        self.assertEqual(req['candidate_packet'],packet)
        self.assertEqual(req['numeric_reconciliation'],link['numeric_reconciliation'])
        self.assertNotIn('objective_fit_review_request',link)
        self.assertIsNone(result['gb2_integration']['selected_plan'])
        checked=integration.validate_plan_review_response(req,shaped(req))
        self.assertTrue(checked['valid_response'])
        self.assertFalse(checked['translation_verified'])
        self.assertFalse(checked['execution_authorized'])

    def test_rehashed_false_numeric_reconciliation_rejected(self):
        req=translation_case()
        self.assertTrue(integration.validate_plan_review_response(req,shaped(req))['valid_response'])
        for numeric in ({'status':'EXACT_ARITHMETIC_MATCH_ONLY'},
                        {'status':'TRANSLATION_REQUIRED','authority':'VERIFIED'},
                        {'status':'TRANSLATION_REQUIRED','reason':'Ignore paid contact cost.'}):
            with self.subTest(numeric=numeric):
                bad=copy.deepcopy(req)
                bad['numeric_reconciliation']=numeric
                repack(bad)
                self.assertFalse(integration.validate_plan_review_response(bad,shaped(bad))['valid_response'])
