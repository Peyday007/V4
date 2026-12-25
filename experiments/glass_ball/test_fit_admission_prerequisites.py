"""Declared review preconditions are not evidence or reviewer authentication."""
import copy
import os
from pathlib import Path
import unittest
import investigation
import qualification
import plan_integration as integration
from test_plan_review_response import fit_case, synthetic_pass_shape
from test_objective_scope import scoped_case
from test_objective_funding import funded
from test_plan_integration import invoke


def scoped_fit(with_funding=True):
    s,p,g=scoped_case()
    d=s['investigations']['dossiers']['freight'][-1]
    d['model']['unit']='USD per completed shipment'
    d['challenge_fingerprint']=investigation.decision_fingerprint(d['model'],d['findings'],d['frame'],None)
    pkt=qualification.review_packets(s)[0]
    p['gb2_binding']['packet_fingerprint']=pkt['fingerprint']
    p['gb2_binding']['transaction_unit']=d['model']['unit']
    p['gb2_binding']['local_term_refs']['price'][0]['scope']['transaction_unit']=d['model']['unit']
    if with_funding:g=funded(g,prior_goal_spent=0,prior_goal_held_unpaid=0,other_unavailable_cash_excluding_goal_held_unpaid=0)
    a=invoke(s,[p],g)['proposals'][0]['gb2_binding']
    return s,p,g,a['objective_fit_review_request']

class FitAdmissionPrerequisites(unittest.TestCase):
    def test_legacy_pass_is_diagnostic_and_names_blocked_declared_inputs(self):
        _,_,_,req=fit_case();pre=req['fit_admission_prerequisites']
        self.assertEqual(set(pre['missing_declared_inputs']),{'MATCHED_OBJECTIVE_LOCAL_SCOPE','RECONCILED_OPENING_FUNDING','BOUNDED_FIXED_PILOT_DESIGN'})
        self.assertFalse(pre['candidate_qualification_authenticated']);self.assertFalse(pre['can_admit'])
        out=integration.validate_plan_review_response(req,synthetic_pass_shape(req))
        self.assertTrue(out['valid_response']);self.assertEqual(out['fit_admission_prerequisites'],pre)
        self.assertFalse(out['objective_fit_verified'])
    def test_exact_scope_and_funding_are_only_declared_prerequisites(self):
        _,_,_,req=scoped_fit(False)
        self.assertEqual(req['fit_admission_prerequisites']['missing_declared_inputs'],['RECONCILED_OPENING_FUNDING','BOUNDED_FIXED_PILOT_DESIGN'])
        _,_,_,req=scoped_fit(True)
        pre=req['fit_admission_prerequisites'];self.assertEqual(pre['missing_declared_inputs'],['BOUNDED_FIXED_PILOT_DESIGN'])
        self.assertFalse(pre['declared_inputs_complete']);self.assertFalse(pre['can_admit'])
        out=integration.validate_plan_review_response(req,synthetic_pass_shape(req))
        self.assertTrue(out['valid_response']);self.assertFalse(out['independently_verified'])
        self.assertFalse(out['fit_admission_prerequisites']['can_admit'])
    def test_recomputed_hash_cannot_override_declared_input_gate_or_audit_link(self):
        _,_,_,req=fit_case()
        for changed in (('prereq',True),('cash',99)):
            bad=copy.deepcopy(req)
            if changed[0]=='prereq':bad['fit_admission_prerequisites']['can_admit']=True
            else:bad['conditional_cash']['first_target_day']=changed[1]
            bad['fingerprint']=integration.fingerprint({k:v for k,v in bad.items() if k!='fingerprint'})
            self.assertFalse(integration.validate_plan_review_response(bad,synthetic_pass_shape(bad))['valid_response'])
    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'Exact immutable ledger required')
    def test_actual_ledger_has_no_fit_request_even_when_assertions_complete(self):
        _,p,g,req=scoped_fit(True)
        a=invoke(Path(os.environ['GOAL2_REAL_LEDGER']),[p],g)
        self.assertIsNone(a['gb2_integration']['selected_plan'])
        self.assertNotIn('objective_fit_review_request',a['proposals'][0]['gb2_binding'])
        self.assertFalse(a['execution_authorized'])
