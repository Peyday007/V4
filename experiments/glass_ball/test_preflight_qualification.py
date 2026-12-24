import copy
import json
import unittest
from types import SimpleNamespace

import investigation as inv
import market_sources
import runtime
import research_preflight as pre
import qualification as qual
from test_investigation import finding


def healthy_dossier():
    amounts={'price':900,'fulfillment':500,'acquisition':50,'payment':20,'overhead':40,'obligations':10}
    findings=[finding(k,f'The broker {"receives" if k=="price" else "pays"} ${v} per completed shipment for {k}.',v,v)
              for k,v in amounts.items()]
    for k,q in [('demand','The broker completed 500 paid shipments last month.'),('acquisition_gate','Brokers acquire paying shippers through customer referrals and direct sales to procurement managers.'),('cash_timing','Shippers pay invoices net 30; carrier payment is due after delivery.'),('obligation_gate','A broker must maintain a surety bond for its freight brokerage licence.')]:
        findings.append(finding(k,q,None,None))
    support={'demand':'demand','acquisition':'acquisition_gate','cash_timing':'cash_timing','obligations':'obligation_gate'}
    model={'unit':'one completed shipment','revenue':'price','direct_costs':' + '.join(inv.GENERAL_PARTS),
           'contribution':'price - ('+' + '.join(inv.GENERAL_PARTS)+')',
           'inputs':[{'name':k,'role':'revenue' if k=='price' else 'cost','low':v,'high':v,'finding_ids':[k],'meaning':k} for k,v in amounts.items()],
           'covers':{k:[k] for k in inv.GENERAL_PARTS},'support':{k:{'established':True,'finding_ids':[v],'reads':'The quoted scope explicitly supports this gate.'} for k,v in support.items()},
           'blocker':None}
    frame={'business':'freight brokerage','customer':'shipper','job':'one completed shipment','reached_by':'direct outreach'}
    d={'version':inv.VERSION,'economic_profile':'transaction_specific','frame':frame,'model':model,'findings':findings,'verdict':'READY_TO_COMPARE','reason':'hand-checked positive example','challenge':{'errors':[],'fatal':False},'finished_at':'test'}
    d['challenge_fingerprint']=inv.decision_fingerprint(model,findings,frame,None)
    return {'investigations':{'candidates':{'freight':{'origin':'existing_ledger'}},'dossiers':{'freight':[d]},'standing':{}}}


class Preflight(unittest.TestCase):
    def test_saved_questions_dedup_and_settled_candidates_excluded(self):
        q={'kind':'web','phrase':'carrier payout freight brokerage','to_learn':'carrier payment'}
        past={'kind':'web','phrase':'freight broker rates','to_learn':'price'}
        d={'version':inv.VERSION,'verdict':'OPEN','model':{'next_searches':[past,q,q]},'result':{'best':10},'findings':[finding('a','A broker receives $50 per transaction.',50,50)],'rounds':[{'searches':[past],'pages':[]}]}
        state={'investigations':{'candidates':{'x':{'price_page':'https://example.com/x'},'y':{'price_page':'https://example.com/y'}},'dossiers':{'x':[d],'y':[dict(d,verdict='ABANDONED')]}}}
        plan=pre.prepare_plan(state, facts={})
        self.assertEqual([x['name'] for x in plan['candidates']],['x'])
        self.assertEqual([x['phrase'] for x in plan['queries']],['carrier payout freight brokerage'])
        self.assertEqual(plan['candidates'][0]['retained_findings'][0]['id'],'a')
        self.assertEqual(plan['query_count'],1)
        self.assertEqual(plan['prepared_candidate_count'],0) # lead and quote inventory is not fresh source preparation

    def test_prefetched_pages_are_reused_without_model_or_network_retrieval(self):
        q={'kind':'web','phrase':'carrier payout','to_learn':'carrier cost','candidates':['x']}
        page={'kind':'web','url':'https://example.com/fee','title':'Carrier cost','snippet':'fee'}
        body='A carrier receives $500 for one completed shipment. '*20
        class Offline:
            errors=[]
            def search(self,request):return [page]
            def read(self,item,parse):return body
        plan={'candidates':[{'name':'x','price_page':None}],'queries':[q],'ledger_fingerprint':'abc'}
        bundle=pre.collect(plan,Offline(),str,max_queries=2,pages_per_query=1)
        self.assertEqual(bundle['prepared_candidate_count'],1)
        # The real Sources adapter must serve the prepared query and page.
        def bad(*a,**k):self.fail('already prepared data must not be fetched again')
        adapter=market_sources.Sources(index=SimpleNamespace(search=bad),fetch=bad,prepared=bundle)
        self.assertEqual(adapter.search(q),[page])
        self.assertEqual(adapter.read(page,str),body)
        corrupt=copy.deepcopy(bundle);corrupt['pages'][0]['text']='different'
        adapter=market_sources.Sources(index=SimpleNamespace(search=bad),fetch=bad,prepared=corrupt)
        self.assertFalse(adapter.prepared_page(page)) # hash mismatch must fail closed


class Qualification(unittest.TestCase):
    def test_ready_dossier_creates_review_packet_not_qualification(self):
        state=healthy_dossier()
        p=qual.review_packets(state)
        self.assertEqual(len(p),1)
        self.assertEqual(p[0]['candidate'],'freight')
        self.assertEqual(p[0]['computed']['worst'],280)
        self.assertEqual(p[0]['stage'],'INDEPENDENT_REVIEW_DUE')
        self.assertFalse(p[0]['independently_verified'])
        self.assertTrue(p[0]['fingerprint'])
        self.assertEqual(state['investigations']['dossiers']['freight'][0]['verdict'],'READY_TO_COMPARE')

    def test_unknown_cost_or_stale_challenge_never_enters_review(self):
        state=healthy_dossier()
        d=state['investigations']['dossiers']['freight'][0]
        d['model']['inputs'][1].update(low=None,high=None,finding_ids=[])
        self.assertEqual(qual.review_packets(state),[])
        state=healthy_dossier()
        state['investigations']['dossiers']['freight'][0]['challenge_fingerprint']='invalid'
        self.assertEqual(qual.review_packets(state),[])

    def test_formal_status_surfaces_review_due_without_granting_qualification(self):
        state={'claims':{},'cycles':[]}
        state.update(healthy_dossier())
        status=runtime.status_receipt(state,[])
        self.assertEqual(status['qualified_candidate_count'],0)
        self.assertFalse(status['green_light'])
        self.assertEqual(status['dossier_independent_review_due_count'],1)
        self.assertEqual(status['dossier_review_queue'][0]['candidate'],'freight')
        self.assertFalse(status['dossier_review_queue'][0]['independently_verified'])

    def test_preflight_must_match_current_ledger_and_contain_retrieved_pages(self):
        state=healthy_dossier()
        import gpu_session,tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'preflight.json'
            p.write_text(json.dumps({'protocol':'gb2_cpu_preflight_v1','ledger_fingerprint':'old','prepared_candidate_count':12,'pages':[{}]}))
            with self.assertRaisesRegex(ValueError,'ledger'):
                gpu_session.load_prepared(p,state)
            p.write_text(json.dumps({'protocol':'gb2_cpu_preflight_v1','ledger_fingerprint':pre.fingerprint(state),'prepared_candidate_count':0,'pages':[]}))
            with self.assertRaisesRegex(ValueError,'source'):
                gpu_session.load_prepared(p,state)

    def test_review_intake_is_fingerprint_and_evidence_bound_and_not_an_identity_assertion(self):
        p=qual.review_packets(healthy_dossier())[0]
        review={'fingerprint':p['fingerprint'],'decision':'PASS','checks':{
            k:{'supported':True,'finding_ids':[i],'reason':'Scope matches this transaction'}
            for k,i in [('economics','price'),('demand','demand'),('acquisition','acquisition_gate'),('cash_timing','cash_timing'),('obligations','obligation_gate'),('startup_and_capacity','fulfillment')]
        },'cheapest_real_world_test':'Get an actual buyer and matching supplier quote.'}
        result=qual.validate_review_response(p,review)
        self.assertTrue(result['valid_response'])
        self.assertFalse(result['independently_verified'])
        bad=copy.deepcopy(review);bad['fingerprint']='stale'
        self.assertFalse(qual.validate_review_response(p,bad)['valid_response'])
        bad=copy.deepcopy(review);bad['checks']['acquisition']['finding_ids']=['made_up']
        self.assertFalse(qual.validate_review_response(p,bad)['valid_response'])
        bad=copy.deepcopy(review);bad['checks']['economics']['supported']=False
        self.assertFalse(qual.validate_review_response(p,bad)['valid_response'])

    def test_established_model_cannot_be_requalified(self):
        state=healthy_dossier();b=state['investigations'];b['candidates']['pooled_local_advertising']=b['candidates'].pop('freight');b['dossiers']['pooled_local_advertising']=b['dossiers'].pop('freight')
        self.assertEqual(qual.review_packets(state),[])

if __name__=='__main__':unittest.main()
