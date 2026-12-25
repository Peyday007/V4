"""Offline controls for objective-specific construction, never market proof."""
import copy
import os
from pathlib import Path
import unittest

import investigation
from test_plan_integration import fixture, invoke
from test_structural import GOAL
from plan_integration import fingerprint


class CandidateConstruction(unittest.TestCase):
    def test_goal_only_has_source_worksheet_and_conditional_budget_gap(self):
        state,packet,_=fixture()
        result=invoke(state)
        ws=result['gb2_integration']['construction_worksheets'][0]
        self.assertEqual(ws['candidate_packet_fingerprint'],packet['fingerprint'])
        self.assertEqual(ws['ledger_sha256'],result['gb2_integration']['ledger_sha256'])
        self.assertEqual(ws['status'],'WAITING_FOR_AUTHENTICATED_CANDIDATE_REVIEW_AND_LOCAL_TERMS')
        self.assertEqual(ws['transaction_frame']['buyer'],'shipper')
        self.assertEqual(ws['transaction_unit'],'one completed shipment')
        self.assertEqual(ws['source_economics']['unit_price'],'900.0')
        self.assertEqual(ws['source_economics']['combined_unit_cost'],'620.0')
        self.assertEqual(ws['source_economics']['unit_contribution'],'280.0')
        self.assertEqual({x['name'] for x in ws['source_economics']['cost_components']},{'fulfillment','acquisition','payment','overhead','obligations'})
        self.assertEqual(ws['source_economics']['revenue_component']['finding_ids'],['price'])
        self.assertEqual(ws['source_arithmetic_scenario']['required_settled_units'],4)
        self.assertEqual(ws['source_arithmetic_scenario']['component_cost_for_required_units'],'2480.0')
        self.assertEqual(ws['source_arithmetic_scenario']['component_cost_above_cap'],'2180.0')
        self.assertIsNone(ws['proposal_template']['price'])
        self.assertIsNone(ws['proposal_template']['fee_rate'])
        self.assertIsNone(ws['proposal_template']['setup_cost'])
        self.assertIsNone(ws['proposal_template']['customer_prepay'])
        self.assertIsNone(ws['proposal_template']['fulfillment'])
        self.assertIn('demand',ws['support_context'])
        self.assertFalse(ws['independently_verified'])
        self.assertFalse(ws['execution_authorized'])
        self.assertEqual(ws['fingerprint'],fingerprint({k:v for k,v in ws.items() if k!='fingerprint'}))
        self.assertEqual(result['proposals'],[])

    def test_target_kind_changes_scenario_and_fingerprint(self):
        state,_,_=fixture()
        def ws(g):return invoke(state,goal=g)['gb2_integration']['construction_worksheets'][0]
        a=ws(GOAL); b=ws(dict(GOAL,target_kind='collected_cash'))
        self.assertEqual(b['source_arithmetic_scenario']['required_settled_units'],2)
        self.assertNotEqual(a['fingerprint'],b['fingerprint'])
        c=ws({k:v for k,v in GOAL.items() if k!='starting_cash'})
        self.assertIsNone(c['source_arithmetic_scenario'])
        self.assertEqual(c['missing_objective_inputs'],['starting_cash'])
        self.assertIsNone(ws(dict(GOAL,unmodeled_obligation=20))['source_arithmetic_scenario'])

    def test_changed_source_invalidates_worksheet_not_an_assumed_local_quote(self):
        state,_,_=fixture()
        orig=invoke(state)['gb2_integration']['construction_worksheets'][0]
        revised=copy.deepcopy(state)
        d=revised['investigations']['dossiers']['freight'][-1]
        d['findings'][0].update(quote='The broker receives $950 per completed shipment for price.',low=950,high=950)
        d['model']['inputs'][0].update(low=950,high=950)
        d['challenge_fingerprint']=investigation.decision_fingerprint(d['model'],d['findings'],d['frame'],None)
        new=invoke(revised)['gb2_integration']['construction_worksheets'][0]
        self.assertNotEqual(orig['fingerprint'],new['fingerprint'])
        self.assertEqual(new['source_economics']['unit_price'],'950.0')
        self.assertEqual(new['source_arithmetic_scenario']['required_settled_units'],4)
        self.assertIsNone(new['proposal_template']['price'])

    def test_ranged_dossier_not_collapsed_to_fictitious_price(self):
        state,_,_=fixture()
        d=state['investigations']['dossiers']['freight'][-1]
        d['findings'][0].update(quote='The broker receives $900 to $950 per completed shipment for price.',low=900,high=950)
        d['model']['inputs'][0].update(low=900,high=950)
        d['challenge_fingerprint']=investigation.decision_fingerprint(d['model'],d['findings'],d['frame'],None)
        ws=invoke(state)['gb2_integration']['construction_worksheets'][0]
        self.assertEqual(ws['source_economics']['status'],'TRANSLATION_REQUIRED')
        self.assertIsNone(ws['source_arithmetic_scenario'])
        self.assertIsNone(ws['proposal_template']['price'])
        self.assertEqual(ws['source_model']['inputs'][0]['low'],900)
        self.assertEqual(ws['source_model']['inputs'][0]['high'],950)

    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'Explicit live artifact required')
    def test_current_unqualified_ledger_produces_no_worksheet_or_plan(self):
        result=invoke(Path(os.environ['GOAL2_REAL_LEDGER']))
        self.assertEqual(result['gb2_integration']['construction_worksheets'],[])
        self.assertIsNone(result['gb2_integration']['selected_plan'])
        self.assertFalse(result['execution_authorized'])
