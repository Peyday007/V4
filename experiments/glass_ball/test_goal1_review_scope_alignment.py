"""Controlled G1 status / G2 review-reference alignment, with no real approvals."""
import copy
import importlib.util
import unittest
from unittest.mock import patch

import qualification
import review_authority
import runtime
from test_preflight_qualification import healthy_dossier


def state_fixture(*, two=False):
    state={'claims':{},'cycles':[],**healthy_dossier()}
    if two:
        book=state['investigations']
        book['candidates']['second_freight']=copy.deepcopy(book['candidates']['freight'])
        book['dossiers']['second_freight']=copy.deepcopy(book['dossiers']['freight'])
    return state


def response(packet,decision):
    # Synthetic body with existing protocol shape; this is not commercial proof.
    checks={k:{'supported':True,'finding_ids':[i],'reason':'Controlled fixture scope check only'}
            for k,i in [('economics','price'),('demand','demand'),('acquisition','acquisition_gate'),
                        ('cash_timing','cash_timing'),('obligations','obligation_gate'),
                        ('startup_and_capacity','fulfillment')]}
    if decision!='PASS':
        checks['demand']['supported']=False
    return {'fingerprint':packet['fingerprint'],'decision':decision,'checks':checks,
            'cheapest_real_world_test':'Controlled test fixture, no real customer contact.'}


def fake_transport(rows):
    def get(comment_id,*,issue_number):
        # Mock exactly the trusted network boundary; no credentials or real comments.
        return rows[comment_id],{'comment_id':comment_id,'issue_number':issue_number,
            'reviewer_id':7,'created_at':'2026-12-25T14:00:00Z'}
    return get


class ReviewScopeAlignment(unittest.TestCase):
    def test_contradictory_same_packet_reviews_never_report_qualification(self):
        state=state_fixture();packet=qualification.review_packets(state)[0]
        for decision in ('REJECT','NEEDS_EVIDENCE'):
            for order in ([42,43],[43,42]):
                with self.subTest(decision=decision, order=order):
                    rows={42:response(packet,'PASS'),43:response(packet,decision)}
                    with patch.object(review_authority,'authenticated_response',side_effect=fake_transport(rows)):
                        with self.assertRaisesRegex(ValueError,'duplicate or conflicting.*packet'):
                            runtime.status_receipt(state,[],review_comment_ids=order)

    def test_same_packet_two_agreeing_comments_are_ambiguous_for_handoff(self):
        state=state_fixture();packet=qualification.review_packets(state)[0]
        rows={42:response(packet,'PASS'),43:response(packet,'PASS')}
        with patch.object(review_authority,'authenticated_response',side_effect=fake_transport(rows)):
            with self.assertRaisesRegex(ValueError,'duplicate or conflicting.*packet'):
                runtime.status_receipt(state,[],review_comment_ids=[42,43])

    def test_duplicate_comment_or_wrong_issue_is_refused_before_fetch(self):
        state=state_fixture();packet=qualification.review_packets(state)[0]
        rows={i:response(packet,'PASS') for i in range(1,66)}
        for ids,issue in (([42,42],2),([42],3),([42],True),(list(range(1,66)),2)):
            with self.subTest(ids=ids,issue=issue),patch.object(review_authority,'authenticated_response',side_effect=fake_transport(rows)) as get:
                with self.assertRaisesRegex(ValueError,'review reference|shared issue'):
                    runtime.status_receipt(state,[],review_comment_ids=ids,review_issue=issue)
                get.assert_not_called()

    def test_disjoint_current_packet_reviews_remain_valid_no_fit_or_execution(self):
        state=state_fixture(two=True);packets=qualification.review_packets(state)
        self.assertEqual(len(packets),2)
        for second in ('PASS','NEEDS_EVIDENCE','REJECT'):
            rows={42:response(packets[0],'PASS'),43:response(packets[1],second)}
            with self.subTest(second=second),patch.object(review_authority,'authenticated_response',side_effect=fake_transport(rows)):
                g1=runtime.status_receipt(state,[],review_comment_ids=[42,43])
                expected={p['candidate'] for p,i in zip(packets,[42,43]) if rows[i]['decision']=='PASS'}
                self.assertEqual(set(g1['independently_qualified_candidates']),expected)
                self.assertFalse(g1['green_light']);self.assertEqual(g1['goal_fit'],'NOT_PROVEN')

    def test_single_current_review_only_qualification_and_stale_packet_never_used(self):
        state=state_fixture();packet=qualification.review_packets(state)[0]
        rows={42:response(packet,'PASS')}
        with patch.object(review_authority,'authenticated_response',side_effect=fake_transport(rows)):
            status=runtime.status_receipt(state,[],review_comment_ids=[42])
            self.assertEqual(status['qualified_candidate_count'],1)
            self.assertFalse(status['green_light']);self.assertEqual(status['goal_fit'],'NOT_PROVEN')
        stale=response(packet,'PASS');stale['fingerprint']='a'*64
        with patch.object(review_authority,'authenticated_response',side_effect=fake_transport({42:stale})):
            with self.assertRaisesRegex(ValueError,'exact current candidate packet'):
                runtime.status_receipt(state,[],review_comment_ids=[42])

    @unittest.skipUnless(importlib.util.find_spec('plan_integration'),'G2 peer composition only')
    def test_peer_handoff_matches_current_status_for_valid_and_conflicting_refs(self):
        import plan_integration
        state=state_fixture(two=True);packets=qualification.review_packets(state)
        refs=[p['fingerprint']+':'+str(i) for p,i in zip(packets,[42,43])]
        for second in ('PASS','NEEDS_EVIDENCE','REJECT'):
            rows={42:response(packets[0],'PASS'),43:response(packets[1],second)}
            with self.subTest(second=second),patch.object(review_authority,'authenticated_response',side_effect=fake_transport(rows)):
                g1=runtime.status_receipt(state,[],review_comment_ids=[42,43])
                _,g2=plan_integration.candidate_review_receipts(packets,refs)
                self.assertEqual(set(g1['independently_qualified_candidates']),{r['candidate'] for r in g2.values()})
        rows={42:response(packets[0],'PASS'),43:response(packets[0],'REJECT')}
        with patch.object(review_authority,'authenticated_response',side_effect=fake_transport(rows)) as get:
            conflict=[packets[0]['fingerprint']+':42',packets[0]['fingerprint']+':43']
            records,qualified=plan_integration.candidate_review_receipts(packets,conflict)
            self.assertEqual(records[0]['status'],'DUPLICATE_OR_CONFLICTING_REVIEW_REFERENCE')
            self.assertEqual(qualified,{})
            get.assert_not_called()
            with self.assertRaisesRegex(ValueError,'duplicate or conflicting.*packet'):
                runtime.status_receipt(state,[],review_comment_ids=[42,43])

    def test_malformed_identity_refused_like_gb1_even_for_current_packet(self):
        state=state_fixture();packet=qualification.review_packets(state)[0]
        body=response(packet,'PASS')
        good={'comment_id':42,'issue_number':2,'reviewer_id':7,'created_at':'2026-12-25T14:00:00Z'}
        invalid=[None,{},dict(good,comment_id=43),dict(good,comment_id=True),
                 dict(good,issue_number=3),dict(good,issue_number=True),
                 dict(good,reviewer_id=None),dict(good,reviewer_id=True),dict(good,reviewer_id=0),
                 dict(good,created_at=''),dict(good,created_at=42)]
        for identity in invalid:
            with self.subTest(identity=identity),patch.object(review_authority,'authenticated_response',return_value=(body,identity)):
                with self.assertRaisesRegex(ValueError,'review comment identity or issue mismatch'):
                    runtime.status_receipt(state,[],review_comment_ids=[42])
        with patch.object(review_authority,'authenticated_response',return_value=(body,good)):
            status=runtime.status_receipt(state,[],review_comment_ids=[42])
            self.assertEqual(status['qualified_candidate_count'],1)
            self.assertFalse(status['green_light']);self.assertEqual(status['goal_fit'],'NOT_PROVEN')
