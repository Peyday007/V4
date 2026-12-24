import copy
import unittest
import investigation as inv
import research_preflight as pre
from test_decision_search import apartment, ledger

def hits():
    return [{'kind':'web','url':f'https://source{i}.example/painting','title':'Property managers apartment painting contract rates','snippet':'Apartment turnover pricing'} for i in range(1,7)]

class EvidencePipeline(unittest.TestCase):
    def test_real_empty_selection_pattern_gets_one_recovery_not_infinite_retries(self):
        c,d=apartment('PARKED')
        q=pre.prepare_plan(ledger(c,[d]))['queries'][0]
        old=copy.deepcopy(d);old['rounds']=[{'searches':[q],'pool':8,'pages':[],'unchanged_evidence':True}]
        self.assertEqual(pre.prepare_plan(ledger(c,[d,old]))['queries'][0]['phrase'],q['phrase'])
        recovered=copy.deepcopy(old);recovered['rounds'][0]['source_pipeline']={'status':'NO_RELEVANT_EVIDENCE'}
        self.assertEqual(pre.prepare_plan(ledger(c,[d,old,recovered]))['queries'],[])

    def test_empty_or_invalid_model_selection_still_reads_and_admits_only_real_quotes(self):
        c,d=apartment(); pages=hits(); read=[]
        quote='Property managers pay $1,800 per vacant apartment for interior repainting.'
        class S:
            def search(self,q):return pages
            def read(self,p,parse):
                read.append(p['url'])
                return quote if p['url']==pages[1]['url'] else 'No relevant price is published here.'
        def ask(step,ins,data,n):
            if step=='pick':return {'pages':[{'id':'not-a-page'}]}
            if step=='read':
                if data['page']['url']==pages[1]['url']:
                    return {'findings':[{'what':'property management contract price','quote':quote,'low':1800,'high':1800,'scope':'Property managers vacant apartment','unit':'USD per apartment','basis':'observed'}]}
                return {'findings':[{'quote':'Property managers pay $3,000 per apartment for repainting.','low':3000,'high':3000}]}
            if step=='challenge':return {'errors':[],'fatal':False}
            return {}
        out=inv.investigate(c,[d],ask,S(),str,max_rounds=1)
        self.assertGreaterEqual(len(read),2)
        self.assertEqual([f['low'] for f in out['findings']],[1800])
        self.assertTrue(out['rounds'][0]['source_pipeline']['read_count']>=2)
        self.assertTrue(out['rounds'][0]['refused'])

    def test_recovery_has_priority_over_unrelated_new_work(self):
        c,d=apartment('PARKED')
        q=pre.prepare_plan(ledger(c,[d]))['queries'][0]
        d['rounds']=[{'searches':[q],'pool':8,'pages':[]}]
        state=ledger(c,[d]); state['investigations']['candidates']['other']={'price_page':'https://other.example/price'}
        chosen=inv.choose(state,lambda *a:{'chosen':[{'name':'other'}]},1)
        self.assertEqual(chosen,[c['name']])
        self.assertEqual(pre.prepare_plan(state)['queries'][0]['phrase'],q['phrase'])

    def test_extraction_error_is_not_a_negative_market_finding(self):
        c,d=apartment(); pages=hits()
        class S:
            def search(self,q):return pages
            def read(self,p,parse):return 'This page contains readable source material, but the extraction call fails.'
        def ask(step,*args):
            if step=='read':return {'bad_schema':True}
            if step=='challenge':return {'errors':[],'fatal':False}
            return {}
        out=inv.investigate(c,[d],ask,S(),str,max_rounds=1)
        r=out['rounds'][0]['source_pipeline']
        self.assertEqual(r['status'],'EXTRACTION_FAILED')
        self.assertEqual(r['extraction_failures'],r['read_count'])
        self.assertEqual(out['findings'],[])
        self.assertIn('Source evidence unavailable',out['reason'])

    def test_unreadable_and_empty_sources_have_distinct_receipts_and_fallback(self):
        c,d=apartment(); pages=hits();read=[]
        class S:
            def search(self,q):return pages
            def read(self,p,parse):
                read.append(p['url'])
                if p['url'] in {x['url'] for x in pages[:3]}:raise OSError('unavailable')
                return 'This page has only an unrelated advertisement and no commercial figures.'
        def ask(step,*args):
            if step=='pick':return {'pages':[]}
            if step=='read':return {'findings':[]}
            if step=='challenge':return {'errors':[],'fatal':False}
            return {}
        out=inv.investigate(c,[d],ask,S(),str,max_rounds=1)
        r=out['rounds'][0]['source_pipeline']
        self.assertGreater(r['read_count'],0)
        self.assertGreater(r['retrieval_failures'],0)
        self.assertEqual(r['status'],'NO_RELEVANT_EVIDENCE')
        self.assertEqual(out['findings'],[])

if __name__=='__main__':unittest.main()
