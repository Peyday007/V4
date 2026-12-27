"""Route exact already-constructed requests, not duplicate construction or approval."""
import unittest
from unittest.mock import patch
import qualification
from test_candidate_review_bridge import fixture,verified
from test_candidate_review_set_alignment import two_packets,addresses
from test_protected_plan_review_bridge import invoke,prepare
from test_whole_plan_recovery import complete_fixture

class LocalReviewAction(unittest.TestCase):
    def test_complete_request_is_the_next_independent_task(self):
        s,p,g,refs,t,_=complete_fixture()
        with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True):
            o=invoke(s,p,g,refs)
        i=o['gb2_integration'];w=i['construction_worksheets'][0]
        self.assertEqual(i['next_action_code'],'AUTHENTICATE_CURRENT_LOCAL_REVIEW')
        self.assertEqual(i['next_action_review_requests'][0]['protected_request_fingerprint'],t['fingerprint'])
        self.assertEqual(w['status'],'AUTHENTICATED_CANDIDATE_CURRENT_LOCAL_REVIEW_REQUEST_READY')
        self.assertIsNone(w['proposal_template'])
        self.assertFalse(o['execution_authorized']);self.assertIsNone(i['selected_plan'])

    def test_incomplete_and_translation_requests_are_not_final_fit_tasks(self):
        for translate,code,purpose in [
                (False,'RESOLVE_CURRENT_LOCAL_DECLARATIONS','DIAGNOSTIC_INCOMPLETE_FIT_DECLARATIONS'),
                (True,'RESOLVE_CURRENT_SOURCE_TRANSLATION','SOURCE_TO_LOCAL_TRANSLATION_REVIEW_ONLY')]:
            s,packet,p,g,refs,t,_=prepare(translate)
            with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True):
                o=invoke(s,p,g,refs)
            i=o['gb2_integration'];w=i['construction_worksheets'][0]
            self.assertEqual(i['next_action_code'],code)
            a=i['next_action_review_requests'][0]
            self.assertEqual(a['review_purpose'],purpose)
            self.assertEqual(a['protected_request_fingerprint'],t['fingerprint'])
            self.assertEqual(a['missing_declared_inputs'],t['missing_declared_inputs'])
            self.assertFalse(a['declared_inputs_complete_for_final_fit_check'])
            self.assertEqual(w['status'],'AUTHENTICATED_CANDIDATE_AWAITING_LOCAL_TERMS')
            self.assertIsNotNone(w['proposal_template'])
            self.assertFalse(o['execution_authorized'])

    def test_another_qualified_candidate_without_proposal_is_not_suppressed(self):
        s,p,q,proposal,g=two_packets()
        with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True):
            o=invoke(s,proposal,g,addresses((p,42),(q,44)))
        i=o['gb2_integration']
        self.assertEqual(i['authenticated_qualified_count'],2)
        self.assertNotIn('next_action_code',i)
        self.assertEqual([w['status'] for w in i['construction_worksheets']],['AUTHENTICATED_CANDIDATE_AWAITING_LOCAL_TERMS']*2)
        self.assertTrue(all(w['proposal_template'] is not None for w in i['construction_worksheets']))
        self.assertFalse(o['execution_authorized'])

if __name__=='__main__':unittest.main()
