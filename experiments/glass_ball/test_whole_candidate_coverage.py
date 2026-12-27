"""Current whole-objective route: controlled receipts, no market qualification."""
import copy
import unittest
from unittest.mock import patch
import qualification
from test_candidate_review_bridge import verified
from test_protected_plan_review_bridge import invoke
from test_whole_plan_ready import complete_inputs
from test_whole_plan_recovery import case
from test_acquisition_event_lineage import encode
import plan_integration as integration

def two_current_candidates():
    f,doc,source,raw=complete_inputs()
    s,p,g,refs,t,key=f
    # Reuse the established controlled packet clone, separate exact ID and
    # fingerprint. Neither candidate is a genuinely reviewed opportunity.
    b=s['investigations']
    b['candidates']['second_freight']=copy.deepcopy(b['candidates']['freight'])
    b['dossiers']['second_freight']=copy.deepcopy(b['dossiers']['freight'])
    first,second=qualification.review_packets(s)
    assert first['fingerprint']==p['gb2_binding']['packet_fingerprint']
    refs=[first['fingerprint']+':42',second['fingerprint']+':45']
    with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True):
        t=invoke(s,p,g,refs)['proposals'][0]['gb2_binding']['protected_plan_review_request']
    key=next(k for k,v in t['current_request']['review_response_schema']['checks'].items() if v.get('cohort_term_names'))
    assert doc['cohort_scope']==t['current_request']['review_response_schema']['checks'][key]['cohort_scope']
    run,m=case((s,p,g,refs,t,key),encode(doc),(source,raw),all_receipts=True)
    held={k:v for k,v in p.items() if k in integration.FRAME_FIELDS}
    held['gb2_binding']={'candidate':second['candidate'],'packet_fingerprint':second['fingerprint'],
                        'transaction_unit':second['model']['unit']}
    return run,m,second,held

class WholeCandidateCoverage(unittest.TestCase):
    def test_ready_local_path_does_not_erase_unrepresented_qualified_candidate(self):
        run,m,second,held=two_current_candidates()
        for alternatives in (None,[dict(held,buyer='different buyer')]):
            with self.subTest(alternatives=alternatives):
                o=run(m,alternatives=alternatives,whole_request=True,whole_task=True)
                i=o['current_result']['gb2_integration']
                self.assertEqual(i['authenticated_qualified_count'],2)
                self.assertEqual(i['construction_worksheets'][1]['status'],'AUTHENTICATED_CANDIDATE_AWAITING_LOCAL_TERMS')
                c=i['whole_plan_challenge_manifest']
                self.assertEqual(c['alternatives'][0]['preparation_status'],'INDEPENDENT_WHOLE_PLAN_CHALLENGE_INPUT_ONLY')
                self.assertEqual(c['status'],'HOLD_UNREPRESENTED_AUTHENTICATED_CANDIDATE')
                self.assertEqual(c['unrepresented_qualified_candidates'],[{'candidate':second['candidate'],'packet_fingerprint':second['fingerprint']}])
                self.assertEqual(c['challenge_ready_alternative_indices'],[])
                self.assertEqual(i['next_action_code'],'ACCOUNT_FOR_UNREPRESENTED_QUALIFIED_CANDIDATES')
                self.assertIsNone(o['whole_review_request'])
                self.assertIsNone(o['whole_review_task'])
                self.assertFalse(o['execution_authorized'])
    def test_exact_scope_only_hold_retains_other_candidate_without_inventing_economics(self):
        run,m,second,held=two_current_candidates()
        o=run(m,alternatives=[held],whole_request=True,whole_task=True)
        i=o['current_result']['gb2_integration'];c=i['whole_plan_challenge_manifest']
        self.assertEqual(c['status'],'INDEPENDENT_WHOLE_OBJECTIVE_CHALLENGE_INPUT_ONLY')
        self.assertEqual(c['challenge_ready_alternative_indices'],[0])
        self.assertEqual(c['alternatives'][1]['candidate_packet_fingerprint'],second['fingerprint'])
        self.assertEqual(c['alternatives'][1]['binding_status'],'PROPOSAL_NOT_AUDITABLE')
        self.assertFalse(o['whole_review_request']['alternatives'][1]['ready'])
        self.assertIsNotNone(o['whole_review_task'])
        self.assertIsNone(i['selected_plan'])
        self.assertFalse(o['execution_authorized'])

if __name__=='__main__':unittest.main()
