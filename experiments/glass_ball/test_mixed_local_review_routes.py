"""Real historical aggregate with controlled reviewed/pending alternatives."""
import copy
import unittest
from unittest.mock import patch
import qualification
import plan_integration as integration
from test_candidate_review_bridge import verified
from test_protected_plan_review_bridge import invoke
from test_whole_plan_recovery import complete_fixture, case, ACTUAL_AGGREGATE
from test_candidate_review_set_alignment import two_packets, addresses


class MixedLocalReviewRoutes(unittest.TestCase):
    def test_actual_aggregate_review_hold_and_distinct_pending_fit_not_reconstruction(self):
        fixture=complete_fixture()
        run,manifest=case(fixture,ACTUAL_AGGREGATE,all_receipts=True)
        alternative=dict(fixture[1],contacts_per_day=21)
        out=run(manifest,alternatives=[alternative],whole_request=True,whole_task=True)
        current=out['current_result'];i=current['gb2_integration']
        a,b=[p['gb2_binding'] for p in current['proposals']]
        route=a['plan_review_resolution'];target=b['protected_plan_review_request']
        w=i['construction_worksheets'][0]
        self.assertEqual(route['receipt_byte_binding']['acquisition_cohort_arithmetic']['status'],'HOLD_NO_MATCHED_TYPED_COHORT')
        self.assertEqual(i['next_action_code'],'AUTHENTICATE_CURRENT_LOCAL_REVIEW')
        self.assertEqual(w['status'],'AUTHENTICATED_CANDIDATE_CURRENT_LOCAL_REVIEW_MIXED')
        self.assertIsNone(w['proposal_template'])
        self.assertEqual(w['current_local_review_routes'][0]['review_receipt_fingerprint'],route['review_receipt_fingerprint'])
        self.assertEqual(w['current_local_review_routes'][0]['preparation_status'],'HOLD_DETERMINISTIC_RECONCILIATION')
        self.assertEqual(w['current_local_review_requests'][0]['protected_request_fingerprint'],target['fingerprint'])
        self.assertEqual(i['next_action_review_requests'],w['current_local_review_requests'])
        self.assertEqual(w['fingerprint'],integration.fingerprint({k:v for k,v in w.items() if k!='fingerprint'}))
        self.assertIsNone(out['whole_review_request']);self.assertIsNone(out['whole_review_task'])
        self.assertIsNone(i['selected_plan']);self.assertFalse(out['execution_authorized'])

    def test_reviewed_and_unconstructed_path_retains_only_needed_construction(self):
        fixture=complete_fixture()
        run,manifest=case(fixture,ACTUAL_AGGREGATE,all_receipts=True)
        alternative={k:v for k,v in fixture[1].items() if k in integration.FRAME_FIELDS or k=='gb2_binding'}
        out=run(manifest,alternatives=[alternative])
        i=out['gb2_integration'];w=i['construction_worksheets'][0]
        self.assertIsNotNone(w['proposal_template'])
        self.assertEqual(w['unresolved_local_alternative_indices'],[1])
        self.assertEqual(w['current_local_review_routes'][0]['preparation_status'],'HOLD_DETERMINISTIC_RECONCILIATION')
        self.assertFalse(out['execution_authorized'])

    def test_unrepresented_candidate_does_not_reopen_exact_existing_fit_request(self):
        state,proposal,goal,_,_,_=complete_fixture()
        book=state['investigations']
        book['candidates']['second_freight']=copy.deepcopy(book['candidates']['freight'])
        book['dossiers']['second_freight']=copy.deepcopy(book['dossiers']['freight'])
        first,second=qualification.review_packets(state)
        with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True):
            out=invoke(state,proposal,goal,addresses((first,42),(second,44)))
        i=out['gb2_integration'];first_w,second_w=i['construction_worksheets']
        self.assertEqual(first_w['status'],'AUTHENTICATED_CANDIDATE_CURRENT_LOCAL_REVIEW_REQUEST_READY')
        self.assertIsNone(first_w['proposal_template'])
        self.assertEqual(first_w['current_local_review_requests'][0]['protected_request_fingerprint'],
                         out['proposals'][0]['gb2_binding']['protected_plan_review_request']['fingerprint'])
        self.assertEqual(second_w['status'],'AUTHENTICATED_CANDIDATE_AWAITING_LOCAL_TERMS')
        self.assertIsNotNone(second_w['proposal_template'])
        self.assertFalse(out['execution_authorized'])


if __name__=='__main__':unittest.main()
