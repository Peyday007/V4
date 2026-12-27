"""Current actionable GB1 route, real aggregate counterexample, controlled positive routes."""
import copy
import unittest
from unittest.mock import patch

import plan_integration as integration
import qualification
from test_candidate_review_bridge import verified
from test_protected_plan_review_bridge import invoke
from test_whole_plan_ready import complete_inputs
from test_whole_plan_recovery import case, complete_fixture, ACTUAL_AGGREGATE
from test_acquisition_event_lineage import encode
from whole_plan_review import request

class CurrentPlanAction(unittest.TestCase):
    def test_ready_whole_task_is_next_not_repeated_local_construction(self):
        f,doc,src,raw=complete_inputs()
        run,m=case(f,encode(doc),(src,raw),all_receipts=True)
        out=run(m,whole_request=True,whole_task=True)
        o=out['current_result'];i=o['gb2_integration'];w=i['construction_worksheets'][0]
        self.assertEqual(i['next_action_code'],'PREPARE_CURRENT_WHOLE_OBJECTIVE_TASK')
        self.assertIn('--gb1-whole-review-task',i['next_action'])
        self.assertEqual(w['status'],'AUTHENTICATED_CANDIDATE_CURRENT_LOCAL_REVIEW_ROUTED')
        self.assertIsNone(w['proposal_template'])
        self.assertEqual(w['fingerprint'],integration.fingerprint({k:v for k,v in w.items() if k!='fingerprint'}))
        route=o['proposals'][0]['gb2_binding']['plan_review_resolution']
        self.assertEqual(w['current_local_review_routes'][0]['review_receipt_fingerprint'],route['review_receipt_fingerprint'])
        self.assertIsNotNone(out['whole_review_task']);self.assertIsNotNone(out['whole_review_request'])
        self.assertEqual(out['whole_review_request'],request(f[2],[f[1]],o))
        self.assertTrue(integration.whole_plan_challenge_matches_inputs(i['whole_plan_challenge_manifest']['fingerprint'],f[2],[f[1]],o))
        self.assertFalse(o['execution_authorized']);self.assertIsNone(i['selected_plan'])

    def test_actual_aggregate_is_not_a_cohort_and_original_recovery_is_not_construction(self):
        f=complete_fixture()
        run,m=case(f,ACTUAL_AGGREGATE,all_receipts=True)
        no_bytes=run();i=no_bytes['gb2_integration']
        self.assertEqual(i['next_action_code'],'FOLLOW_CURRENT_LOCAL_REVIEW_ROUTES')
        self.assertIn('Recover exact cited receipt bytes',i['next_action'])
        out=run(m,whole_request=True);o=out['current_result'];i=o['gb2_integration']
        self.assertEqual(i['next_action_code'],'FOLLOW_CURRENT_LOCAL_REVIEW_ROUTES')
        self.assertIn('Resolve the named deterministic holds',i['next_action'])
        self.assertEqual(i['construction_worksheets'][0]['current_local_review_routes'][0]['preparation_status'],'HOLD_DETERMINISTIC_RECONCILIATION')
        self.assertIsNone(out['whole_review_request'])
        self.assertEqual(o['proposals'][0]['gb2_binding']['plan_review_resolution']['receipt_byte_binding']['acquisition_cohort_arithmetic']['status'],'HOLD_NO_MATCHED_TYPED_COHORT')
        self.assertFalse(o['execution_authorized'])
        invalid=copy.deepcopy(m);invalid['routes'][0]['protected_request_fingerprint']='a'*64
        i=run(invalid)['gb2_integration']
        self.assertEqual(i['next_action_code'],'RESOLVE_CURRENT_REVIEW_OR_RECOVERY_SET')
        self.assertIn('invalid',i['next_action'].lower())

    def test_missing_objective_holds_plan_construction_not_independent_candidate(self):
        s,p,g,refs,_,_=complete_fixture()
        goal={k:v for k,v in g.items() if k!='starting_cash'}
        with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True):
            o=invoke(s,p,goal,refs)
        i=o['gb2_integration'];w=i['construction_worksheets'][0]
        self.assertEqual(i['authenticated_qualified_count'],1)
        self.assertEqual(i['next_action_code'],'RESOLVE_OBJECTIVE_INPUTS')
        self.assertEqual(w['status'],'HOLD_OBJECTIVE_INPUTS')
        self.assertIsNone(w['proposal_template'])
        self.assertTrue(w['candidate_qualification_authenticated'])
        self.assertEqual(w['missing_objective_inputs'],['starting_cash'])
        self.assertFalse(o['execution_authorized'])

if __name__=='__main__':unittest.main()
