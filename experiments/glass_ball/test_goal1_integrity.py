import copy
import hashlib
import json
import os
import unittest
from unittest.mock import patch

import investigation as inv
import market_sources as market
import research_preflight as pre
import review_authority as auth
import gpu_session

class Integrity(unittest.TestCase):
    def test_mismatched_buyer_does_not_reject_or_qualify(self):
        frame='property managers'
        m={'inputs':[{'name':'unit_rate','role':'revenue','finding_ids':['f']}]}
        for body,kind in [('Homeowners pay $300 per installation.','guide'),('County government awarded a contractor $300.','contracts')]:
            f={'id':'f','quote':body,'scope':'property managers','source_kind':kind}
            self.assertTrue(inv.anothers_price(m,[f],frame))
            support={t:{'established':True} for t in inv.TOPICS}
            self.assertEqual(inv.verdict({'best':-3,'middle':-5,'worst':-7},support,None,None,[f],wrong_buyer=True)[0],'OPEN')
        self.assertFalse(inv.anothers_price(m,[dict(id='f',quote='Property managers paid $300 per installation.')],frame))

    def test_demand_distinguishes_prices_commitments_and_actual_orders(self):
        for quote,kind in [('Our advertised price is $15 per unit.','guide'),('The buyer could purchase 100 units.','guide'),('County awarded a contract; not verified payment.','contracts')]:
            self.assertFalse(inv.actual_demand(dict(quote=quote,basis='observed',source_kind=kind)))
        self.assertTrue(inv.actual_demand(dict(quote='The firm completed and was paid for 12 inspections.',basis='observed')))

    def test_public_awards_attributed_one_to_one(self):
        rows=[{'Award ID':f'A{i}','generated_internal_id':f'CONT_{i}','Award Amount':100+i,'Awarding Agency':'County','Recipient Name':f'Business {i}','Description':f'Service {i}'} for i in range(2)]
        rows.append(dict(rows[0],generated_internal_id=None))
        found=market.contracts('inspection',post=lambda *_:{'results':rows},today='2026-12-24')
        self.assertEqual(len(found),2)
        self.assertTrue(found[0]['url'].endswith('CONT_0'))
        self.assertNotIn('Business 1',found[0]['text'])
        self.assertIn('not verified payment',found[0]['text'])

    def test_failed_transport_retried_once_not_forever(self):
        q={'kind':'web','phrase':'property managers fence rates','decision_target':'price'}
        def d(status):return {'version':inv.VERSION,'rounds':[{'searches':[q],'source_pipeline':{'status':status}}]}
        self.assertFalse(inv.completed_search_keys([d('EXTRACTION_FAILED')]))
        self.assertTrue(inv.source_recovery_due([d('EXTRACTION_FAILED')]))
        self.assertIn(('web',q['phrase']),inv.completed_search_keys([d('EXTRACTION_FAILED'),d('RETRIEVAL_FAILED')]))
        self.assertFalse(inv.source_recovery_due([d('EXTRACTION_FAILED'),d('RETRIEVAL_FAILED')]))
        self.assertIn(('web',q['phrase']),inv.completed_search_keys([d('NO_RELEVANT_EVIDENCE')]))

    def test_decision_target_requires_actual_input_and_correct_buyer(self):
        model={'inputs':[{'name':'rate','role':'revenue','finding_ids':['f']}]}
        frame={'customer':'property managers'}
        finding={'id':'f','quote':'Property managers completed a purchase for $300.'}
        self.assertFalse(inv.decision_target_resolved('rate',model,{'assumed':['rate']},[finding],frame))
        self.assertFalse(inv.decision_target_resolved('rate',model,{},[dict(finding,quote='Homeowner price $300')],frame))
        self.assertTrue(inv.decision_target_resolved('rate',model,{'assumed':[],'unknown':[]},[finding],frame))

    def bundle(self):
        body='Property managers paid $300 for completed installation.'
        k={'candidate':'installation','kind':'web','phrase':'property managers installation rates','decision_target':'price','url':'https://example.com/one','text_sha256':hashlib.sha256(body.encode()).hexdigest()}
        b={'pages':[{'url':k['url'],'text':body,'text_sha256':k['text_sha256']}],'candidate_pages':{'installation':[k['url']]},'question_screen_receipts':[dict(k,own_question=True,status='NO_LEXICAL_MATCH')]}
        r={'protocol':'gb2_decision_preflight_review_v1','bundle_fingerprint':pre.fingerprint(b),'decisions':[dict(k,decision='ANSWERS_QUESTION',quote=body,reason='Matches the exact target buyer.')]}
        return b,r

    def test_preflight_authentic_review_must_bind_real_question_quote_and_bundle(self):
        b,r=self.bundle()
        self.assertEqual(pre.validate_decision_readiness(b,r),1) # lexical miss not a rejection
        for field,value in [('candidate','other'),('decision_target','cost'),('quote','made up quote for payment'),('text_sha256','fake')]:
            fake=copy.deepcopy(r);fake['decisions'][0][field]=value
            with self.assertRaises(ValueError):pre.validate_decision_readiness(b,fake)
        changed=copy.deepcopy(b);changed['pages'][0]['text']+=' modified'
        with self.assertRaises(ValueError):pre.validate_decision_readiness(changed,r)
        with self.assertRaises(ValueError):pre.require_decision_readiness(b,1)
        with self.assertRaises(ValueError):pre.require_decision_readiness(b,2,r)

    def test_independence_from_actual_authenticated_account_not_claimed_name(self):
        env={'GB2_APPROVED_REVIEWER_IDS':'11','GB2_REVIEW_PRODUCER_ID':'22'}
        row={'id':5,'issue_url':'https://api.github.com/repos/Peyday007/V4/issues/2','user':{'id':11},'created_at':'2026-12-24T00:00:00Z','updated_at':'2026-12-24T00:00:00Z','body':json.dumps({'reviewer':'irrelevant-name'})}
        with patch.dict(os.environ,env,clear=True):
            self.assertEqual(auth.authenticated_response(5,issue_number=2,fetch=lambda _:row)[1]['reviewer_id'],11)
            for bad in [dict(row,user={'id':22}),dict(row,user={'id':55}),dict(row,updated_at='modified'),dict(row,issue_url='wrong'),dict(row,id=6)]:
                with self.assertRaises(ValueError):auth.authenticated_response(5,issue_number=2,fetch=lambda _:bad)
        with patch.dict(os.environ,{},clear=True):
            with self.assertRaises(ValueError):auth.authenticated_response(5,issue_number=2,fetch=lambda _:row)

    def test_no_new_discovery_when_not_enough_existing_session_time(self):
        with patch.object(gpu_session,'remaining',return_value=600),patch.object(gpu_session.runtime,'generate_hypotheses') as generate:
            self.assertEqual(gpu_session.bounded_discovery(None,None,None,None)['status'],'DEFERRED_FOR_EXISTING_DECISIVE_WORK')
            generate.assert_not_called()

if __name__=='__main__':unittest.main()
