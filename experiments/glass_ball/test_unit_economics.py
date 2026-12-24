import copy,json,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import public_discovery as discovery, runtime, unit_economics as ue

EV={'a':'Customers pay $40 per order on average.','b':'The platform keeps a 15% service fee.','c':'Washers earn $1.50 per pound.'}
def model(**k):
    m={'operator':'x','unit':'order','inputs':[{'name':'price','role':'revenue','value':40,'evidence_id':'a','meaning':''},
        {'name':'fee','role':'rate_of_revenue','value':.15,'evidence_id':'b','meaning':''},{'name':'labour','role':'cost','value':None,'evidence_id':None,'meaning':''}],
        'contribution':'price - price*fee - labour','decisive_unknown':'labour','question':'What does a laundry worker cost per pickup order?',
        'search_terms':'laundry worker cost per order','why_decisive':'x','strongest_objection':'x'}
    m.update(k);return m

class Economics(unittest.TestCase):
    def test_an_unknown_gives_the_number_that_would_sink_it(self):
        r=ue.assess(model(),EV)
        self.assertEqual((r['verdict'],r['best_possible_contribution'],r['abandon_if_at_least']),('UNRESOLVED',34.0,34.0))
    def test_a_number_its_quote_does_not_state_is_refused(self):
        for change in ({'value':41},{'evidence_id':'b'},{'evidence_id':'zz'}):
            m=model();m['inputs'][0].update(change)
            with self.assertRaises(ValueError):ue.assess(m,EV)
    def test_no_number_hides_in_the_formula_and_no_cost_adds_money(self):
        for bad in ('price - price*fee - labour + 5','price - price*fee + labour','price - labour','__import__("os")','price**fee - labour'):
            with self.assertRaises(ValueError):ue.assess(model(contribution=bad),EV)
    def test_a_loss_before_the_unknown_costs_is_a_loss(self):
        ev=dict(EV,d='A label costs $36.');m=model(contribution='price - price*fee - labour - label')
        m['inputs'].append({'name':'label','role':'cost','value':36,'evidence_id':'d','meaning':''})
        self.assertEqual(ue.assess(m,ev)['verdict'],'LOSES_MONEY_ON_PUBLISHED_FIGURES')
    def test_all_known_is_computed_by_code(self):
        m=model();m['inputs'][2].update(value=1.5,evidence_id='c')
        r=ue.assess(m,EV);self.assertEqual((r['verdict'],r['contribution']),('POSITIVE_ON_PUBLISHED_FIGURES',32.5))
    def test_reading_numbers(self):
        self.assertTrue({1200,.15,15,2.5e6,.07}<=ue.numbers_in('paid $1,200, 15% of $2.5 million, ~7 cents'))

class Search(unittest.TestCase):
    def test_a_filing_is_a_lead_and_one_company_counts_once(self):
        raw=json.dumps({'hits':{'hits':[{'_id':f'0001573221-2{y}-000022:real.htm','_source':{'ciks':['0001573221'],'display_names':['TheRealReal, Inc.  (REAL)  (CIK 0001573221)'],'form':'10-K','file_date':'2023'}} for y in (3,4)]}}).encode()
        r=discovery.find_leads('resale margin',set(),fetcher=lambda u:raw if 'efts' in u else b'<rss/>',topic_groups=(('resale',),),filings=discovery.filing_query('resale goods','"take rate"'))
        self.assertEqual([x['url'] for x in r['leads']],['https://www.sec.gov/Archives/edgar/data/1573221/000157322123000022/real.htm'])
    def test_filings_are_asked_for_the_trade_by_name(self):
        self.assertEqual(discovery.filing_query('print on demand merchandise','x'),('"print on demand" x','"print on demand"'))
        asked=[]
        def none(u):asked.append(u);return b'{}' if 'efts' in u else b'<rss/>'
        self.assertEqual(discovery.find_leads('q',set(),fetcher=none,filings=discovery.filing_query('last mile courier','cost'))['leads'],[])
        self.assertEqual(sum('efts' in u for u in asked),2)
    def test_a_long_document_is_read_where_the_answer_is(self):
        text='cover page boilerplate '*9000+'laundry orders cost $12 and 15% fees '*40+'exhibits index '*9000
        got=runtime.focused_text(text,'What do laundry orders cost?',(('laundry',),))
        self.assertIn('laundry orders cost $12',got);self.assertLessEqual(len(got),runtime.TEXT_LIMIT);self.assertIn(got,text)

class Loop(unittest.TestCase):
    def test_the_decisive_unknown_becomes_the_search_and_a_loss_ends_the_candidate(self):
        name='junk_removal_coordination'
        state=json.loads(Path('public-research-state.json').read_text());sources=json.loads(Path('research-tick.json').read_text())['sources']
        m=runtime.commercial_model_maps(state,sources)[name]
        cid=next(iter(runtime.economics_evidence(state,name,m)))
        state['claims'][cid]['quote']='Junk removal price: customers pay $40 per truck item and a 15% fee applies.'
        mm=model();mm['inputs'][0]['evidence_id']=mm['inputs'][1]['evidence_id']=cid
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'s.json';p.write_text(json.dumps(state));args=SimpleNamespace(state=str(p),model='m',local_chat_url=None)
            bad=copy.deepcopy(mm);bad['inputs'][0]['value']=99
            with patch.object(runtime,'ask',side_effect=[bad,mm]) as ask:self.assertTrue(runtime.model_economics(args,sources,name),runtime.state_at(p)['unit_economics'][name]['error'])
            self.assertIn('does not state',ask.call_args.args[2]['why_it_was_refused'])
            s=runtime.state_at(p);_,plan=runtime.mechanism_frontier(s,sources,autonomous=True)
            self.assertEqual(plan['candidates'][name]['unit_economics']['decisive_unknown'],'labour')
            hit={'url':'https://haul.example.org/junk-removal-labour','title':'Junk removal labour cost','provider':'bing_rss'}
            with patch.object(discovery,'find_leads',return_value={'leads':[hit],'query':'q','provider_errors':[]}):runtime.search_decisive_action(args,name,sources)
            s=runtime.state_at(p)
            import research_policy
            with patch.object(research_policy,'select',wraps=research_policy.select) as sel:runtime.mechanism_frontier(s,sources,autonomous=True)
            acts=[a for a in sel.call_args.args[0] if a['model']==name]
            self.assertTrue(any(a['kind']=='direct_deep' and a['question']==mm['question'] for a in acts))
            s['claims'][cid]['quote']='Junk removal price: customers pay $40 per truck item, a 15% fee applies and disposal costs $36.'
            mm['inputs'].append({'name':'disposal','role':'cost','value':36,'evidence_id':cid,'meaning':''});mm['contribution']+=' - disposal'
            p.write_text(json.dumps(s))
            with patch.object(runtime,'ask',return_value=mm):runtime.model_economics(args,sources,name)
            with patch.object(research_policy,'select',wraps=research_policy.select) as sel:_,plan=runtime.mechanism_frontier(runtime.state_at(p),sources,autonomous=True)
            self.assertEqual(plan['candidates'][name]['state'],'ABANDONED_ON_ECONOMICS')
            self.assertFalse([a for a in sel.call_args.args[0] if a['model']==name])

if __name__=='__main__':unittest.main()
