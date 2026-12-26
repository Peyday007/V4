"""Synthetic source-policy fixtures, not market or legal evidence."""
import copy
import hashlib
import unittest
from unittest.mock import patch
import native_positive_consumer as c
import native_review_outcomes as outcomes
import runtime
from reviewed_source_priority import fingerprint
import test_native_review_outcomes as fixture_review

class PositiveConsumerTests(unittest.TestCase):
    def setUp(self):
        f=fixture_review.ReviewOutcomeTests();f.setUp();self.f=f
        # Explicit synthetic conditional requirement; preserve modal and list logic.
        f.make_positive('A special use permit may be required if your event: Expects more than 150 participants Requests donations')
        self.work=f.get_positive_work();self.item=self.work['tasks'][0]
        self.origin=self.item['origin']
        # Controlled legacy scheduling receipt generated from the exact
        # original fixture binding. No synthetic proof is treated as evidence.
        row={'protocol':outcomes.PROTOCOL,'authority':outcomes.AUTHORITY,
             'scope_sha256':self.item['scope_sha256'],
             'question_id':self.item['source']['question_id'],
             'source_sha256':self.item['source']['source_sha256'],
             'task_sha256':fingerprint(f.task),
             'request_sha256':self.work['source_request_fingerprint'],
             'response_sha256':self.work['source_response_fingerprint'],
             'summary_sha256':self.work['source_summary_fingerprint'],
             'ledger_sha256':fingerprint(f.state),'catalog_sha256':fingerprint(f.catalog),
             'disposition':'REVIEWED_CONSTRAINT_CONTEXT','reviewed_at':f.f['source_summary']['reviewer_identity']['created_at'],
             'origin':self.origin}
        self.state=copy.deepcopy(f.state)
        self.state['native_source_receipt_history']={fingerprint(row):row}

    def consume(self,state=None,work=None,origin=None):
        f=self.f
        with patch.object(runtime,'mechanism_frontier',return_value=([],{'selected':[f.task]})),patch.object(runtime,'decisive_source_request',return_value=f.native_request):
            return c.consume(state or self.state,f.catalog,work or self.work,origin or self.origin)

    def test_literal_conditional_no_inferred_commercial_or_permission(self):
        updated,private=self.consume()
        self.assertEqual({k:v for k,v in updated.items() if k!=c.HISTORY},self.state)
        r=private['results'][0]['literal_reference']
        self.assertEqual(r['modal'],'may be required');self.assertEqual(r['condition_logic'],'UNSPECIFIED')
        self.assertEqual(r['literal_thresholds'],[{'comparison':'more than','count':150,'unit':'participants'}])
        value=next(iter(updated[c.HISTORY].values()))
        self.assertEqual(value['disposition'],'SOURCE_PROPOSITION_EXTRACTED_APPLICABILITY_OPEN')
        self.assertIn('matched_buyer_paid_demand',value['unresolved'])
        self.assertNotIn(self.item['source']['quote'],str(updated[c.HISTORY]))
        self.assertFalse(value['commercial_qualification'])
        self.assertEqual(value['paid_ready'],0)

    def test_tamper_and_wrong_origin_rejected(self):
        work=copy.deepcopy(self.work);work['tasks'][0]['source']['quote']+=' changed'
        work['work_fingerprint']=fingerprint({k:v for k,v in work.items() if k!='work_fingerprint'})
        with self.assertRaises(ValueError):self.consume(work=work)
        origin=dict(self.origin,review_comment_id=999)
        with self.assertRaises(ValueError):self.consume(origin=origin)
        with self.assertRaises(ValueError):self.consume(state=self.f.state)

    def test_idempotent_exact_durable_receipt_and_tamper_rejection(self):
        updated,private=self.consume()
        again,again_private=self.consume(state=updated)
        self.assertEqual(again,updated);self.assertEqual(again_private,private)
        self.assertEqual(len(updated[c.HISTORY]),1)
        pins={k:'a'*64 for k in ('ledger_sha256','work_sha256','origin_sha256',
                                'updated_sha256','private_result_sha256')}
        r=c.public_receipt(self.state,updated,self.work,private,**pins)
        rerun_state,rerun_result=self.consume()
        self.assertEqual(r,c.public_receipt(self.state,rerun_state,self.work,rerun_result,**pins))
        self.assertEqual(r['accepted_count'],1)
        self.assertEqual(r['records'][0]['question_id'],self.item['source']['question_id'])
        self.assertEqual(r['records'][0]['quote_sha256'],self.item['source']['quote_sha256'])
        self.assertEqual(r['records'][0]['original_source_origin'],self.origin)
        self.assertNotIn(self.item['source']['quote'],str(r))
        self.assertNotIn(self.item['source']['source_url'],str(r))
        self.assertFalse(r['commercial_qualification']);self.assertFalse(r['rental_authorized'])
        self.assertEqual(r['paid_ready'],0)
        broken=copy.deepcopy(updated);broken['claims']['changed']='invalid'
        with self.assertRaises(ValueError):c.public_receipt(self.state,broken,self.work,private,**pins)
        bad=copy.deepcopy(self.state);key=next(iter(bad['native_source_receipt_history']))
        bad['native_source_receipt_history'][key]['task_sha256']='b'*64
        with self.assertRaises(ValueError):self.consume(state=bad)
        broken=copy.deepcopy(updated);key=next(iter(broken[c.HISTORY]))
        broken[c.HISTORY][key]['disposition']='HOLD_EXACT_SCOPE_OR_EXTRACTION'
        with self.assertRaises(ValueError):self.consume(state=broken)

    def test_unsupported_literal_is_explicit_hold(self):
        with patch.object(c,'literal',return_value=None):
            updated,private=self.consume()
        self.assertEqual(next(iter(updated[c.HISTORY].values()))['disposition'],'HOLD_EXACT_SCOPE_OR_EXTRACTION')
        self.assertIsNone(private['results'][0]['literal_reference'])

    def test_no_demand_or_cost_inference_from_conditional(self):
        source=copy.deepcopy(self.item['source'])
        source['source_review_decision']='CONTRADICTS_ASSUMPTION'
        self.assertIsNone(c.literal(source))
        source['source_review_decision']='ANSWERS_QUESTION'
        source['quote']='The hypothetical operator will qualify and earn $2,000.'
        self.assertIsNone(c.literal(source))

if __name__=='__main__':unittest.main()
