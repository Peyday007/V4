"""Controlled fixtures (not market evidence) and optional immutable live-ledger control."""
import copy
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import qualification
import investigation
import runtime
from test_preflight_qualification import healthy_dossier
from test_structural import GOAL
from test_planning import A


def fixture():
    state = {'claims': {}, 'cycles': [], **healthy_dossier()}
    packet = qualification.review_packets(state)[0]
    proposal = dict(A, mechanism='freight brokerage', buyer='shipper',
                    offer='one completed shipment', acquisition='direct outreach',
                    fulfillment='carrier arrangement', price=900, cost_per_sale=620,
                    fee_rate=0, setup_cost=0, setup_days=0, sales_days=0,
                    collection_days=30, customer_prepay=False, inventory_required=False,
                    evidence_ids=[], gb2_binding={'candidate':'freight',
                    'packet_fingerprint':packet['fingerprint'], 'transaction_unit':'one completed shipment'})
    return state, packet, proposal


def invoke(state, proposals=None, goal=GOAL):
    with TemporaryDirectory() as tmp:
        root=Path(tmp)
        (root/'goal.json').write_text(json.dumps(goal))
        if isinstance(state,Path):
            statefile=state
        else:
            statefile=root/'ledger.json'; statefile.write_text(json.dumps(state))
        if proposals is not None:
            (root/'proposals.json').write_text(json.dumps(proposals))
        with patch('runtime.ask', side_effect=AssertionError('No paid/model calls')):
            return runtime.gb1(SimpleNamespace(goal=str(root/'goal.json'), state=str(statefile),
                proposals=str(root/'proposals.json') if proposals is not None else None))


class PlanIntegration(unittest.TestCase):
    def test_goal_only_exposes_canonical_packets_but_no_selection(self):
        state,packet,_=fixture()
        result=invoke(state)['gb2_integration']
        self.assertEqual(result['review_packets'],[packet])
        self.assertEqual(result['selected_plan'],None)
        self.assertEqual(result['authenticated_qualified_count'],0)

    def test_exact_candidate_arithmetic_is_context_only_and_goal_fails(self):
        state,packet,proposal=fixture()
        r=invoke(state,[proposal]); p=r['proposals'][0]; link=p['gb2_binding']
        self.assertEqual(link['status'],'CURRENT_PACKET_REVIEW_REQUIRED')
        self.assertEqual(link['numeric_reconciliation']['status'],'EXACT_ARITHMETIC_MATCH_ONLY')
        self.assertEqual(link['numeric_reconciliation']['dossier_price'],'900.0')
        self.assertEqual(link['numeric_reconciliation']['dossier_total_unit_cost'],'620.0')
        self.assertFalse(link['independently_verified'])
        self.assertFalse(p['conditional_cash']['meets_target'])
        self.assertFalse(p['execution_authorized'])
        self.assertEqual(r['gb2_integration']['selected_plan'],None)
        self.assertEqual(p['plan_defensibility']['status'],'NOT_PROVEN')
        self.assertTrue(link['objective_proposal_fingerprint'])

    def test_matching_net_cannot_hide_wrong_price_and_cost(self):
        state,_,proposal=fixture()
        result=invoke(state,[dict(proposal,price=1000,cost_per_sale=720)])['proposals'][0]['gb2_binding']
        self.assertEqual(result['numeric_reconciliation']['status'],'DIFFERS_FROM_DOSSIER')
        self.assertEqual(set(result['numeric_reconciliation']['mismatched_terms']),{'price','total_unit_cost'})

    def test_wrong_buyer_unit_missing_or_stale_packet_fail_closed(self):
        state,_,proposal=fixture()
        proposals=[dict(proposal,buyer='household'),dict(proposal,gb2_binding=dict(proposal['gb2_binding'],transaction_unit='per month')),
                   dict(proposal,gb2_binding=dict(proposal['gb2_binding'],packet_fingerprint='wrong')),
                   dict(proposal,gb2_binding=None),dict(proposal,gb2_binding=dict(proposal['gb2_binding'],location='Detroit'))]
        r=invoke(state,proposals)
        self.assertEqual([p['gb2_binding']['status'] for p in r['proposals']],
                         ['SCOPE_MISMATCH','SCOPE_MISMATCH','PACKET_NOT_CURRENT','INVALID_BINDING','INVALID_BINDING'])
        self.assertTrue(all(not p['execution_authorized'] for p in r['proposals']))

    def test_forged_pass_validates_shape_only_and_goal_change_changes_fingerprint(self):
        state,packet,proposal=fixture()
        review={'fingerprint':packet['fingerprint'],'decision':'PASS','checks':{
            k:{'supported':True,'finding_ids':[i],'reason':'Scope matches this transaction'}
            for k,i in [('economics','price'),('demand','demand'),('acquisition','acquisition_gate'),('cash_timing','cash_timing'),('obligations','obligation_gate'),('startup_and_capacity','fulfillment')]},
            'cheapest_real_world_test':'Get an actual buyer and matching supplier quote.'}
        proposal['gb2_binding']['review_response']=review
        r=invoke(state,[proposal]); link=r['proposals'][0]['gb2_binding']
        self.assertTrue(link['review_response']['valid_response']);self.assertFalse(link['independently_verified'])
        self.assertEqual(r['gb2_integration']['authenticated_qualified_count'],0)
        changed=invoke(state,[proposal],dict(GOAL,deadline_days=60))['proposals'][0]['gb2_binding']
        self.assertNotEqual(link['objective_proposal_fingerprint'],changed['objective_proposal_fingerprint'])
        mutated=copy.deepcopy(state); d=mutated['investigations']['dossiers']['freight'][-1]
        d['findings'][0]['quote']='The source has changed its quotation.'
        result=invoke(mutated,[proposal])['proposals'][0]['gb2_binding']
        self.assertEqual(result['status'],'PACKET_NOT_CURRENT')

    def test_feasible_control_is_not_qualified_and_unmodeled_terms_are_not_hidden(self):
        state,_,proposal=fixture()
        goal=dict(GOAL,target=500,cap=2500,starting_cash=2500,preproof_cap=1240,deadline_days=60)
        r=invoke(state,[proposal,dict(proposal,refund_reserve=100)],goal)
        p=r['proposals'][0]
        self.assertTrue(p['conditional_cash']['meets_target'])
        self.assertFalse(p['commercially_supported'])
        self.assertFalse(p['execution_authorized'])
        self.assertIsNone(r['gb2_integration']['selected_plan'])
        self.assertEqual(r['proposals'][1]['verdict'],'UNMODELED_TERMS')
        self.assertEqual(r['proposals'][1]['gb2_binding']['status'],'PROPOSAL_NOT_AUDITABLE')

    def test_new_source_bound_packet_invalidates_old_link_and_updates_numbers(self):
        state,old,proposal=fixture()
        revised=copy.deepcopy(state); d=revised['investigations']['dossiers']['freight'][-1]
        d['findings'][0].update(quote='The broker receives $950 per completed shipment for price.',low=950,high=950)
        d['model']['inputs'][0].update(low=950,high=950)
        d['challenge_fingerprint']=investigation.decision_fingerprint(d['model'],d['findings'],d['frame'],None)
        new=qualification.review_packets(revised)[0]
        self.assertNotEqual(old['fingerprint'],new['fingerprint'])
        self.assertEqual(invoke(revised,[proposal])['proposals'][0]['gb2_binding']['status'],'PACKET_NOT_CURRENT')
        proposal['gb2_binding']['packet_fingerprint']=new['fingerprint']
        result=invoke(revised,[proposal])['proposals'][0]['gb2_binding']['numeric_reconciliation']
        self.assertEqual(result['dossier_price'],'950.0')
        self.assertEqual(result['mismatched_terms'],['price'])

    def test_absent_or_unverified_link_keeps_all_plan_gates_closed(self):
        state,_,p=fixture()
        del p['gb2_binding']; r=invoke(state,[p])
        self.assertEqual(r['proposals'][0]['gb2_binding']['status'],'NO_PACKET_BINDING')
        self.assertFalse(r['commercially_supported'])
        self.assertFalse(r['execution_authorized'])

    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'Explicit live artifact required')
    def test_actual_live_ledger_never_promotes_an_unqualified_candidate(self):
        ledger=Path(os.environ['GOAL2_REAL_LEDGER'])
        actual=invoke(ledger)
        self.assertEqual(actual['gb2_integration']['review_packets'],[])
        self.assertEqual(actual['gb2_integration']['authenticated_qualified_count'],0)
        self.assertEqual(actual['gb2_integration']['selected_plan'],None)
        self.assertFalse(actual['execution_authorized'])
        _,_,p=fixture()
        result=invoke(ledger,[p])
        self.assertEqual(result['proposals'][0]['gb2_binding']['status'],'PACKET_NOT_CURRENT')
        self.assertFalse(result['proposals'][0]['execution_authorized'])
