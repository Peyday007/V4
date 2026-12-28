"""Recorded packet finding dates, kept separate from local cited excerpts."""
import copy,json,os,unittest
from pathlib import Path
from unittest.mock import patch
import investigation,qualification,plan_integration as integration
from test_objective_scope import scoped_case
from test_plan_integration import invoke

def case(stamp):
    s,p,g=scoped_case()
    d=s['investigations']['dossiers']['freight'][-1]
    d['findings'][0]['retrieved_at']=stamp
    d['challenge_fingerprint']=investigation.decision_fingerprint(d['model'],d['findings'],d['frame'],None)
    packet=qualification.review_packets(s)[0]
    p['gb2_binding']['packet_fingerprint']=packet['fingerprint']
    return s,p,g,packet

class ObjectivePacketCutoff(unittest.TestCase):
    def test_explicit_future_finding_holds_worksheet_and_local_review_not_gb2_packet(self):
        s,p,g,packet=case('2026-12-26T00:00:00Z')
        r=invoke(s,[p],g);i=r['gb2_integration']
        self.assertEqual(i['review_packets'][0],packet)
        w=i['construction_worksheets'][0]
        self.assertEqual(w['status'],'HOLD_PACKET_RETRIEVAL_SCOPE')
        self.assertIsNone(w['proposal_template']);self.assertIsNone(w['source_arithmetic_scenario'])
        b=r['proposals'][0]['gb2_binding']
        self.assertEqual(b['status'],'PACKET_RETRIEVAL_SCOPE_INVALID')
        self.assertNotIn('source_to_local_translation_request',b)
        self.assertFalse(b['execution_authorized'])
    def test_malformed_explicit_clock_and_same_day_control(self):
        for stamp in ('bad','2026-12-22T00:00:00'):
            s,p,g,_=case(stamp)
            self.assertEqual(invoke(s,[p],g)['proposals'][0]['gb2_binding']['status'],'PACKET_RETRIEVAL_SCOPE_INVALID')
        s,p,g,_=case('2026-12-24T23:00:00+00:00')
        b=invoke(s,[p],g)['proposals'][0]['gb2_binding']
        self.assertIn('source_to_local_translation_request',b)
        self.assertFalse(b['execution_authorized'])
    def test_controlled_independent_candidate_pass_does_not_bypass_objective_hold(self):
        from test_candidate_review_bridge import invoke as invoke_review,verified
        s,p,g,packet=case('2026-12-26T00:00:00Z')
        with patch.object(qualification,'verify_independent_review',side_effect=verified):
            out=invoke_review(s,p,g,[packet['fingerprint']+':42'])
        i=out['gb2_integration']
        self.assertEqual(i['authenticated_qualified_count'],1) # mock only
        self.assertEqual(i['next_action_code'],'RESOLVE_PACKET_RETRIEVAL_SCOPE')
        w=i['construction_worksheets'][0]
        self.assertTrue(w['candidate_qualification_authenticated'])
        self.assertIsNone(w['proposal_template'])
        self.assertNotIn('protected_plan_review_request',out['proposals'][0]['gb2_binding'])
        self.assertFalse(out['execution_authorized'])
    def test_direct_review_recheck_of_historical_request_cannot_bypass(self):
        s,p,g,packet=case('2026-12-26T00:00:00Z')
        # Model previous coordinator omitting the check; no authentic review.
        with patch.object(integration,'packet_retrieval_errors',return_value=[],create=True):
            q=invoke(s,[p],g)['proposals'][0]['gb2_binding']['source_to_local_translation_request']
        self.assertFalse(integration.exact_review_inputs_match(q,packet))
    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'actual ledger required')
    def test_actual_dated_finding_projection_and_original_ledger_negative(self):
        path=Path(os.environ['GOAL2_REAL_LEDGER']);s=json.loads(path.read_text())
        f=next(f for d in s['investigations']['dossiers']['independent_service_delivery'] for f in d.get('findings',[]) if f['id']=='f3ec16b0d55')
        self.assertEqual(f['retrieved_at'],'2026-12-23T04:12:53.100221+00:00')
        # Exact actual finding projection, not qualified or local-term proof.
        packet={'findings':[f]}
        self.assertTrue(integration.packet_retrieval_errors({'objective_scope':{'as_of':'2026-12-22'}},packet))
        self.assertEqual(integration.packet_retrieval_errors({'objective_scope':{'as_of':'2026-12-23'}},packet),[])
        _,p,g,_=case('2026-12-26T00:00:00Z')
        r=invoke(path,[p],g)
        self.assertEqual(r['gb2_integration']['authenticated_qualified_count'],0)
        self.assertFalse(r['execution_authorized'])

if __name__=='__main__':unittest.main()
