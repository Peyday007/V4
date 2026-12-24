import copy,json,unittest
from types import SimpleNamespace
import gpu_session,investigation as inv,market_sources,self_hosted,unit_economics

PAGE='Striping a lot costs $4 to $7 per stall for standard paint in 2026. Crews of two finish 60 stalls in an hour on open lots. '*1
def finding(i,quote,low,high):return {'id':i,'url':'https://a.com/x','source_kind':'guide','quote':quote,'low':low,'high':high,'what':'w','unit':'u','scope':'s','basis':'observed','supports':'economics'}
F=[finding('f1','Striping a lot costs $4 to $7 per stall for standard paint',4,7),finding('f2','painters earn a median $23.75 and mean $26.64 per hour',23.75,26.64),finding('f3','crews finish 50 to 60 stalls in an hour',50,60)]
def model(**over):
    m={'unit':'one stall','inputs':[{'name':'price','role':'revenue','low':4,'high':7,'finding_ids':['f1'],'meaning':'per stall'},{'name':'wage','role':'cost','low':23.75,'high':26.64,'finding_ids':['f2'],'meaning':'per hour'},
        {'name':'stalls_per_hour','role':'quantity','low':50,'high':60,'finding_ids':['f3'],'meaning':'measured pace'},{'name':'crew','role':'choice','low':2,'high':2,'finding_ids':[],'meaning':'two people per crew'}],
       'contribution':'price - crew * wage / stalls_per_hour','support':{t:{'established':True,'finding_ids':['f1'],'reads':'x'} for t in inv.TOPICS},'blocker':None}
    m.update(over);return m

class Arithmetic(unittest.TestCase):
    def test_ranges_are_computed_at_their_worst_and_best_ends(self):
        r=inv.compute(model(),F)
        self.assertEqual(r['worst'],round(4-2*26.64/50,2));self.assertEqual(r['best'],round(7-2*23.75/60,2));self.assertEqual(r['turns_on']['input'],'price')
    def test_a_number_the_quote_does_not_state_is_refused(self):
        m=model();m['inputs'][0]['high']=9
        x=inv.compute(m,F);self.assertEqual(x['unknown'],['price']);self.assertIn('states 9',x['dropped']['price']);self.assertIsNone(x['best'])
        with self.assertRaisesRegex(ValueError,'literal numbers'):inv.compute(model(contribution='price * 3 - crew * wage / stalls_per_hour'),F)
        self.assertEqual(inv.compute(model(contribution='price - crew * wage * 60 / (stalls_per_hour * 60)'),F)['worst'],round(4-2*26.64/50,2))
    def test_a_market_fact_cannot_be_passed_off_as_a_choice(self):
        m=model();m['inputs'][3].update(meaning='estimated crew needed',low=2,high=3)
        r=inv.compute(m,F);self.assertEqual(r['assumed'],['crew']);self.assertEqual(inv.verdict(r,inv.support_of(m,F),{'errors':[],'fatal':False},None,F)[0],'WORTH_A_CHECK')
        m['inputs'][3].update(name='crew_wage');m['contribution']=m['contribution'].replace('crew ','crew_wage ')
        r=inv.compute(m,F);self.assertEqual(r['unknown'],['crew_wage']);self.assertIn('never assumed',r['dropped']['crew_wage'])
    def test_the_operators_own_asking_price_is_not_a_published_one(self):
        m=model();m['inputs'][0].update(role='choice',finding_ids=[]);r=inv.compute(m,F)
        self.assertIn('price',r['unknown']);self.assertIsNone(r['best'])
    def test_a_share_kept_is_income_and_a_share_paid_is_not(self):
        f=[finding('g1','stores keep 40% to 50% of the sale price of $30 to $60',.4,.5),finding('g2','the sale price of $30 to $60',30,60)]
        m={'inputs':[{'name':'price','role':'revenue','low':30,'high':60,'finding_ids':['g2']},{'name':'kept','role':'rate','low':.4,'high':.5,'finding_ids':['g1']},{'name':'labour','role':'cost','low':None,'high':None}],'contribution':'price * kept - labour'}
        r=inv.compute(m,f);self.assertEqual(r['best'],30);self.assertEqual(r['unknown_must_stay_below']['labour'],30)
    def test_an_unknown_cost_leaves_no_worst_case_and_gets_a_pass_mark(self):
        m=model();m['inputs'].append({'name':'paint','role':'cost','low':None,'high':None,'finding_ids':[],'meaning':'paint'});m['contribution']+=' - paint'
        r=inv.compute(m,F);self.assertIsNone(r['worst']);self.assertAlmostEqual(r['unknown_must_stay_below']['paint'],7-2*23.75/60,2)
        self.assertEqual(inv.verdict(r,inv.support_of(m,F),{'errors':[],'fatal':False},None,F)[0],'OPEN')
    def test_a_cost_with_the_wrong_sign_is_refused(self):
        with self.assertRaisesRegex(ValueError,'wrong way'):inv.compute(model(contribution='price + crew * wage / stalls_per_hour'),F)
    def test_a_percent_range_states_both_ends(self):
        self.assertTrue(unit_economics.states('margins run 13-15% in freight',.13));self.assertTrue(unit_economics.states('a fee of 25% – 50% of the sale',.5));self.assertFalse(unit_economics.states('13 trucks and 15% margin',.13))

class Evidence(unittest.TestCase):
    page={'url':'https://a.com/x','kind':'guide'}
    def test_only_what_the_page_says_is_kept(self):
        good={'what':'price','quote':'Striping a lot costs $4 to $7 per stall for standard paint','low':4,'high':7,'supports':'economics'}
        kept,refused=inv.admit([good,dict(good,quote='Striping a lot costs $5 to $9 per stall'),dict(good,high=8),dict(good,low=None)],self.page,PAGE)
        self.assertEqual([k['low'] for k in kept],[4]);self.assertEqual([r['why'] for r in refused],['the page does not contain the quote','the quote does not state the figure','only one bound was given'])
    def test_a_near_copy_keeps_the_pages_own_words(self):
        page='Rates vary. A $1 million policy costs around $300 to $1,000 per year for most firms. Ask an agent.'
        kept,refused=inv.admit([{'quote':'A $1 million policy costs $300 to $1,000 per year.','low':300,'high':1000},{'quote':'A $1 million policy costs $400 to $1,000 per month for nobody','low':400,'high':1000}],self.page,page)
        self.assertEqual(len(kept),1);self.assertIn('costs around $300 to $1,000 per year',kept[0]['quote']);self.assertEqual(len(refused),1)
    def test_searches_lose_the_words_no_page_title_has(self):
        self.assertEqual([x['phrase'] for x in inv.tidy_searches([{'kind':'web','phrase':'average liability insurance cost for equipment rental'}],set(),5)],['liability insurance cost equipment rental'])
    def test_curly_typography_is_the_same_quote(self):
        kept,_=inv.admit([{'quote':"Owners' prices are $20 - $30 per hour today",'low':20,'high':30}],self.page,'Owners\u2019 prices  are $20 \u2013 $30 per\nhour today')
        self.assertEqual(len(kept),1)

class Verdicts(unittest.TestCase):
    ok={'errors':[],'fatal':False}
    def test_ready_needs_every_gate(self):
        r=inv.compute(model(),F);s=inv.support_of(model(),F)
        self.assertEqual(inv.verdict(r,s,self.ok,None,F)[0],'READY_TO_COMPARE')
        self.assertEqual(inv.verdict(r,s,None,None,F)[0],'OPEN')
        self.assertEqual(inv.verdict(r,s,{'errors':[{'concerns':'price'}],'fatal':False},None,F)[0],'OPEN')
        self.assertEqual(inv.verdict(r,inv.support_of(model(support={}),F),self.ok,None,F)[0],'OPEN')
    def judge(self,errors,looks=1,m=None):
        m=m or model();r=inv.compute(m,F);c={'errors':errors,'fatal':False};st=inv.stress(m,F,c)
        return inv.verdict(r,inv.support_of(m,F),c,None,F,st,looks),st
    def test_the_challengers_figures_decide_whether_an_objection_matters(self):
        (word,_),st=self.judge([{'concerns':'crew','kind':'wrong_value','low':3,'high':3}]);self.assertEqual(word,'READY_TO_COMPARE');self.assertGreater(st['worst'],0)
        self.assertEqual(self.judge([{'concerns':'paint','kind':'missing_cost','low':1,'high':3.5}])[0][0],'WORTH_A_CHECK')
        self.assertEqual(self.judge([{'concerns':'paint','kind':'missing_cost','low':3,'high':9}])[0][0],'OPEN')
        self.assertEqual(self.judge([{'concerns':'price','kind':'not_evidence','low':None,'high':None}])[0][0],'OPEN')
        self.assertEqual(self.judge([{'concerns':'crew','kind':'wrong_value'}])[0][0],'OPEN')
        self.assertEqual(self.judge([{'concerns':'demand','kind':'support'}])[0][0],'OPEN')
    def test_an_ordinary_job_that_loses_by_both_reckonings_is_dropped(self):
        m=model();m['inputs'][3].update(low=15,high=15);e=[{'concerns':'crew','kind':'wrong_value','low':14,'high':16}]
        self.assertEqual(self.judge(e,2,m)[0][0],'ABANDONED')
    def test_startup_counts_only_priced_items(self):
        f=F+[finding('f9','a striping machine costs $700 to $2,000 new at dealers',700,2000)]
        got=inv.startup_of({'startup':[{'what':'machine','low':700,'high':2000,'finding_ids':['f9']},{'what':'van','low':9000,'high':9000,'finding_ids':['f9']}]},f,{'middle':10})
        self.assertEqual(got['jobs_to_recover'],[70.0,200.0])
    def test_a_loss_at_the_best_published_figures_ends_it(self):
        self.assertEqual(inv.verdict({'best':-1,'worst':-3,'unknown':[]},{},None,None,F)[0],'ABANDONED')
    def test_a_blocker_needs_evidence_and_the_challenge(self):
        r=inv.compute(model(),F);s=inv.support_of(model(),F);b={'finding_ids':['f1'],'reason':'x'}
        self.assertEqual(inv.verdict(r,s,{'errors':[],'fatal':True},b,F)[0],'ABANDONED')
        self.assertNotEqual(inv.verdict(r,s,{'errors':[],'fatal':True},{'finding_ids':['nope'],'reason':'x'},F)[0],'ABANDONED')

class Loop(unittest.TestCase):
    def test_one_whole_investigation(self):
        steps=[]
        class S:
            def search(self,s):return [{'kind':'guide','url':'https://a.com/x','title':'striping cost','snippet':''}]
            def read(self,item,parse):return ' '.join(f['quote']+'.' for f in F)
        def ask(step,instruction,data,max_tokens):
            steps.append(step)
            if step=='frame':return {'business':'b','searches':[{'kind':'web','phrase':'parking lot striping cost?','to_learn':'price'}]}
            if step=='pick':return {'pages':[{'id':'p1'},{'id':'nope'}]}
            if step=='read':return {'findings':[{k:f[k] for k in ('what','quote','low','high','supports')} for f in F]}
            if step=='model':
                ids={f['quote']:f['id'] for f in data['findings']};m=json.loads(json.dumps(model()));back={f['id']:ids[f['quote']] for f in F}
                for r in m['inputs']:r['finding_ids']=[back[i] for i in r['finding_ids']]
                for r in m['support'].values():r['finding_ids']=[back[i] for i in r['finding_ids']]
                return m
            return {'errors':[],'fatal':False}
        d=inv.investigate({'name':'striping'},[],ask,S(),str)
        self.assertEqual(steps,['frame','pick','read','model','challenge']);self.assertEqual(d['verdict'],'READY_TO_COMPARE');self.assertEqual(len(d['findings']),3)
        again=inv.investigate({'name':'striping'},[d],ask,S(),str) # same page, same search: nothing new to buy with a second look
        self.assertEqual(again['findings'],[])
    def test_choice_never_returns_a_settled_candidate(self):
        led={'investigations':{'candidates':{'a_gone':{'price_page':'https://a.com/1'},'b_open':{'price_page':'https://a.com/2'},'c_nobodys_price':{}},'dossiers':{'a_gone':[{'verdict':'ABANDONED','reason':'r'}]},'decisions':[]}}
        self.assertEqual(inv.choose(led,lambda *a:{'chosen':[{'name':'a_gone'},{'name':'c_nobodys_price'},{'name':'b_open'}]},3),['b_open'])

class SourcesAndTransport(unittest.TestCase):
    def test_the_index_matches_the_subject_not_the_word_cost(self):
        xml=b'<urlset><url><loc>https://homeguide.com/costs/junk-removal-prices</loc></url><url><loc><![CDATA[https://homeguide.com/costs/deck-cost]]></loc></url><url><loc>https://homeguide.com/costs/roof-cost</loc></url></urlset>'
        i=market_sources.Index(lambda *a,**k:xml,['https://homeguide.com/s.xml'])
        self.assertEqual([r['url'] for r in i.search('junk removal cost')],['https://homeguide.com/costs/junk-removal-prices']);self.assertEqual(i.search('average cost'),[])
    def test_proposals_come_from_pages_that_state_a_price(self):
        pages=[(f'https://homeguide.com/costs/{n}',frozenset()) for n in ('snake-removal-cost','lawyer-cost','cost-of-snake-removal','sandblasting-cost')]
        jobs=lambda skip,turn:market_sources.priced_jobs(SimpleNamespace(pages=pages),skip,turn)
        self.assertEqual(len(jobs((),0)),2)
        led={};row=lambda n,j:{'name':n,'job_id':j,'business':'a property manager pays for one job done by a hired crew'}
        self.assertEqual(inv.propose(led,lambda *a:{'proposals':[row('first_job','j1'),row('same_page','j1'),row('no_page','j9')]},3,jobs),['first_job'])
        self.assertTrue(led['investigations']['candidates']['first_job']['price_page'].startswith('https://homeguide.com/costs/'));self.assertEqual(len(jobs({led['investigations']['candidates']['first_job']['price_page']},0)),1)
    def test_a_refusing_site_is_not_read(self):
        s=market_sources.Sources(index=SimpleNamespace(search=lambda p:[]),fetch=lambda url,**k:b'User-agent: *\nDisallow: /' if url.endswith('robots.txt') else b'x'*900)
        with self.assertRaisesRegex(ValueError,'automated readers'):s.read({'url':'https://a.com/x'},str)
    def test_a_loop_is_recognised_and_ordinary_text_is_not(self):
        self.assertTrue(self_hosted.looping("Now we need to ensure that the inputs array includes gross_margin_percent? Omit.\n\n"*200))
        self.assertFalse(self_hosted.looping(' '.join(str(i*7919) for i in range(3000))))
    def test_sessions_that_diverged_keep_both_dossiers(self):
        a={'claims':{},'cycles':[],'investigations':{'candidates':{'x':{}},'dossiers':{'x':[{'n':1}]},'decisions':[1]}};b=copy.deepcopy(a);b['investigations']['dossiers']={'x':[{'n':1},{'n':2}],'y':[{'n':3}]}
        a['investigations']['dossiers']['x'].append({'n':9});m=gpu_session.merge_ledgers(a,b)['investigations']['dossiers']
        self.assertEqual(m,{'x':[{'n':1},{'n':9},{'n':2}],'y':[{'n':3}]});self.assertFalse(gpu_session.extends(b,a))

if __name__=='__main__':unittest.main()
