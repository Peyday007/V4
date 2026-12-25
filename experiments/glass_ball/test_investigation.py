import copy,json,unittest
from types import SimpleNamespace
import gpu_session,investigation as inv,market_sources,self_hosted,unit_economics

PAGE='Striping a lot costs $4 to $7 per stall for standard paint in 2026. Crews of two finish 60 stalls in an hour on open lots. '*1
def finding(i,quote,low,high):return {'id':i,'url':'https://a.com/x','source_kind':'guide','quote':quote,'low':low,'high':high,'what':'w','unit':'u','scope':'s','basis':'observed','supports':'economics'}
F=[finding('f1','Striping a lot costs $4 to $7 per stall for standard paint',4,7),finding('f2','painters earn a median $23.75 and mean $26.64 per hour',23.75,26.64),finding('f3','crews finish 50 to 60 stalls in an hour',50,60),finding('f4','Owners completed and paid for 100 striping jobs last year; buyers are won by referrals, pay a deposit and the rest on completion; a city permit is rarely required',None,None)]
def model(**over):
    m={'unit':'one stall','inputs':[{'name':'price','role':'revenue','low':4,'high':7,'finding_ids':['f1'],'meaning':'per stall'},{'name':'wage','role':'cost','low':23.75,'high':26.64,'finding_ids':['f2'],'meaning':'per hour'},
        {'name':'stalls_per_hour','role':'quantity','low':50,'high':60,'finding_ids':['f3'],'meaning':'measured pace'},{'name':'crew','role':'choice','low':2,'high':2,'finding_ids':[],'meaning':'two people per crew'}],
       'contribution':'price - crew * wage / stalls_per_hour','support':{t:{'established':True,'finding_ids':['f1','f4'],'reads':'x'} for t in inv.TOPICS},'blocker':None}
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

STAND={'version':inv.VERSION,'costs':{k:list(v) for k,_,_,v in inv.STANDING},'leads':inv.LEADS[2]}
W=dict(finding('w1','national hourly wage, median $20.00, mean $22.00',20,22),source_kind='wage')
G=[finding('g1','clearing a lot costs $900 to $1,500 on average',900,1500),W,finding('g2','the crew needs 10 to 14 hours in total',10,14),finding('g3',"Let's say you charge $500 for 5 hours of work",5,5)]
def job(**over):
    m={'unit':'one lot','inputs':[{'name':'price','role':'revenue','low':900,'high':1500,'finding_ids':['g1'],'meaning':'per lot'},{'name':'hired_wage','role':'cost','low':20,'high':22,'finding_ids':['w1'],'meaning':'per hour'},{'name':'hours','role':'quantity','low':10,'high':14,'finding_ids':['g2'],'meaning':'person-hours'}],
       'revenue':'price','direct_costs':'hours * hired_wage * payroll_burden','lead_trade':'Landscaping','support':{}}
    m.update(over);return m

class SharedCosts(unittest.TestCase):
    def test_every_candidate_carries_the_same_measured_overheads(self):
        r=inv.compute(job(),G,standing=STAND);o=inv.overheads(STAND,'Landscaping')
        want=1200-12*21/.7-(1200*.0295+.2)-40*.76-(2.5+26)/2-sum(o['over_winning_the_customer'][:2])/2
        self.assertAlmostEqual(r['middle'],want,1);self.assertGreater(r['worst'],0);self.assertEqual(set(r['overheads']),set(inv.OVERHEADS)|{'payroll_burden'})
        with self.assertRaisesRegex(ValueError,'payroll'):inv.compute(job(direct_costs='hours * hired_wage'),G,standing=STAND)
        with self.assertRaisesRegex(ValueError,'job size'):inv.compute(job(revenue='price * (100 + 24) / 100'),G,standing=STAND)
        own=job();own['inputs'].append({'name':'over_travel','role':'cost','low':0,'high':0,'finding_ids':[]});self.assertEqual(inv.compute(own,G,standing=STAND)['middle'],r['middle'])
    def test_a_worked_example_measures_nothing(self):
        m=job();m['inputs'][2].update(low=5,high=5,finding_ids=['g3']);self.assertEqual(inv.compute(m,G,standing=STAND)['assumed'],['hours'])
        m=job();m['inputs'][0].update(low=500,high=500,finding_ids=['g3']);self.assertIn('worked example',inv.compute(m,G,standing=STAND)['dropped']['price'])
        kept,_=inv.admit([{'quote':"Let's say you got 100 leads and 20 of them became customers",'low':100,'high':100,'basis':'observed'}],{'url':'u','kind':'web'},"Let's say you got 100 leads and 20 of them became customers.");self.assertEqual(kept[0]['basis'],'projection')
    def test_a_published_range_is_used_whole(self):
        m=job();m['inputs'][0].update(low=1000,high=1400);x=inv.compute(m,G,standing=STAND)
        self.assertEqual(x['known']['price'],[900,1500]);self.assertEqual(x['widened'],{'price':[1000,1400]})
        m['inputs'][0].update(low=1000,high=1900);self.assertEqual(inv.compute(m,G,standing=STAND)['unknown'],['price'])
    def test_a_billed_rate_is_not_a_wage(self):
        m=job();m['inputs'][1].update(low=900,high=1500,finding_ids=['g1'])
        with self.assertRaisesRegex(ValueError,'BLS wage'):inv.compute(m,G,standing=STAND)
    def test_an_unpriced_material_is_assumed_by_name_and_never_free(self):
        m=job(direct_costs='hours * hired_wage * payroll_burden + bags');m['inputs'].append({'name':'bags','role':'cost','low':10,'high':30,'finding_ids':[]})
        x=inv.compute(m,G,standing=STAND);self.assertEqual(x['assumed'],['bags']);self.assertAlmostEqual(x['middle'],inv.compute(job(),G,standing=STAND)['middle']-20,1)
    def test_a_sum_competitors_would_not_allow_is_asked_about(self):
        self.assertIsNone(inv.implausible({'middle':300,'price_middle':1200}));self.assertIn('too few person-hours',inv.implausible({'middle':900,'price_middle':1200}));self.assertIn('crew twice',inv.implausible({'middle':-900,'price_middle':1200}))
    def test_an_earlier_sum_is_reckoned_again_by_todays_rules(self):
        d={'model':job(),'result':{'middle':1},'finished_at':'t','challenge':{'errors':[{'concerns':'hours','low':1,'high':2,'what_is_wrong':'x'}]}};bad={'model':job(direct_costs='hours * hired_wage'),'result':{'middle':9}}
        held={f['id']:f for f in G};b=inv.best_earlier([d,bad],held,STAND);self.assertEqual(b['result']['middle'],inv.compute(job(),G,standing=STAND)['middle']);self.assertEqual(b['objections'][0]['concerns'],'hours');self.assertIsNone(inv.best_earlier([bad],held,STAND))
    def test_the_price_including_something_does_not_make_it_free(self):
        none='nothing of the kind is used up';full={'labour':['Hours','hired_wage'],'materials':none,'equipment':none,'disposal':none,'permit':'no permit is needed for clearing'}
        self.assertIsNone(inv.uncovered(job(covers=full),None))
        self.assertIn('out of that price',inv.uncovered(job(covers=dict(full,materials='the hardware is included in the price per door')),None))
        self.assertIn('does not use',inv.uncovered(job(covers=dict(full,materials=['foam'])),None));self.assertEqual(inv.uncovered(job(),None).count('does not say what pays'),5)
    def test_a_profit_competitors_would_not_allow_is_not_worth_a_check(self):
        r={'best':900,'middle':700,'worst':500,'price_middle':1000,'unknown':[],'assumed':['hours'],'turns_on':None};s={t:{'established':True} for t in inv.TOPICS};c={'errors':[{'concerns':'hours','kind':'wrong_value'}],'fatal':False};st={'middle':650,'best':800,'worst':400,'unknown':[],'disputed':[]}
        self.assertEqual(inv.verdict(r,s,c,None,G,st)[0],'OPEN');self.assertEqual(inv.verdict(dict(r,price_middle=2000),s,c,None,G,st)[0],'WORTH_A_CHECK')
    def test_a_price_nobody_published_is_sent_back(self):
        m=job();m['inputs'][0].update(low=600,high=800,finding_ids=[]);self.assertIn('never one of your own',inv.unpriced(m,inv.compute(m,G,standing=STAND),G));self.assertIsNone(inv.unpriced(job(),inv.compute(job(),G,standing=STAND),G))
    def test_a_homeowners_price_is_not_a_landlords(self):
        own=[dict(f,scope='') for f in G];self.assertTrue(inv.anothers_price(job(),own,'property managers'));self.assertFalse(inv.anothers_price(job(),own,'homeowners'))
        self.assertFalse(inv.anothers_price(job(),[dict(own[0],quote='Landlords with several units paid $900 to $1,500 to clear a lot.')]+own[1:],'property managers'))
        r={'best':900,'middle':300,'worst':100,'price_middle':1000,'unknown':[],'assumed':['hours'],'turns_on':None};s={t:{'established':True} for t in inv.TOPICS};c={'errors':[],'fatal':False}
        self.assertEqual([inv.verdict(r,s,c,None,G,None,1,w)[0] for w in (False,True)],['WORTH_A_CHECK','OPEN'])
    def test_a_kind_challenger_proves_nothing(self):
        c={'errors':[{'concerns':'price','kind':'wrong_value','low':3000,'high':4000},{'concerns':'hours','kind':'wrong_value','low':30,'high':40}]}
        x=inv.stress(job(),G,c,STAND);only=inv.stress(job(),G,{'errors':c['errors'][1:]},STAND);self.assertGreater(x['middle'],0);self.assertEqual(x['middle_at_its_objections_only'],only['middle']);self.assertLess(only['middle'],x['middle'])
    def test_a_profit_with_a_cost_left_out_is_only_a_ceiling(self):
        m=job();m['inputs'].append({'name':'permit','role':'cost','low':None,'high':None,'finding_ids':[]});m['direct_costs']+=' + permit'
        full=inv.compute(job(),G,standing=STAND)['middle'];r=inv.compute(m,G,standing=STAND);self.assertIsNone(r['middle']);self.assertEqual(r['ceiling_before_unknown_costs'],full);self.assertNotIn('orders_needed_per_customer',r)
        s={t:{'established':True} for t in inv.TOPICS};self.assertEqual(inv.verdict(r,s,{'errors':[],'fatal':False},None,G,inv.stress(m,G,{'errors':[]},STAND))[0],'OPEN')
        self.assertEqual(inv.without_unknown_costs({'unknown':['x'],'middle':-5})['middle'],-5)
    def test_a_v5_loss_stays_settled_and_a_v5_hope_does_not(self):
        self.assertEqual([len(inv.current([{'version':v,'verdict':w}])) for v,w in (('investigation-v5','ABANDONED'),('investigation-v5','OPEN'),('investigation-v4','ABANDONED'),(inv.VERSION,'OPEN'))],[1,0,0,1])
    def test_a_small_job_lives_only_on_repeat_orders(self):
        g=[finding('g1','a visit costs $300 to $400',300,400),W,finding('g2','the crew needs 4 to 6 hours in total',4,6)];m=job();m['inputs'][0].update(low=300,high=400);m['inputs'][2].update(low=4,high=6)
        r=inv.compute(m,g,standing=STAND);self.assertLessEqual(r['middle'],0);self.assertEqual(r['orders_needed_per_customer'],2)
        c={'errors':[],'fatal':False};st=inv.stress(m,g,c,STAND);s=inv.support_of(m,g)
        self.assertEqual(inv.verdict(r,s,c,None,g,st,1)[0],'OPEN');self.assertIn('orders at least 2 times',inv.verdict(r,s,c,None,g,st,1)[1]);self.assertEqual(inv.verdict(r,s,c,None,g,st,2)[0],'ABANDONED')
    def test_an_objection_too_small_to_matter_does_not_block(self):
        g=G+[finding('g5','stakes cost $1 to $2 each lot',1,2)];m=job(direct_costs='hours * hired_wage * payroll_burden + stakes');m['inputs'].append({'name':'stakes','role':'cost','low':1,'high':2,'finding_ids':['g5']})
        st=inv.stress(m,g,{'errors':[{'concerns':'stakes','kind':'not_evidence'},{'concerns':'hours','kind':'not_evidence'}]},STAND);self.assertEqual((st['too_small_to_matter'],st['disputed']),(['stakes'],['hours']))
    def test_a_payment_fee_does_not_show_when_the_buyer_pays(self):
        f=[finding('p1','cards cost 2.9 percent plus $0.30 per online payment',.029,.029)];s=inv.support_of({'support':{'cash_timing':{'established':True,'finding_ids':['p1']}}},f);self.assertFalse(s['cash_timing']['established'])
    def test_standing_costs_are_read_by_pattern_and_say_when_they_are_stale(self):
        class S:
            def read(self,item,parse):
                if 'irs' in item['url']:return 'Self-employed and business: 80 cents/mile'
                raise OSError('down')
        s=inv.standing_costs(S(),str);self.assertEqual(s['costs']['mile'],[80.0]);self.assertIn('payment',s['stale']);self.assertEqual(s['costs']['payment'],[2.6,3.3,.1,.3])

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
        self.assertEqual(got['priced_outlay_subtotal'],{'low':700,'high':2000})
        self.assertEqual((got['low'],got['high']),(None,None))
        self.assertNotIn('jobs_to_recover',got)
        self.assertEqual(got['unresolved_declarations'][0]['declaration_index'],1)
    def test_a_loss_at_the_best_published_figures_ends_it(self):
        self.assertEqual(inv.verdict({'best':-1,'worst':-3,'unknown':[]},{},None,None,F)[0],'ABANDONED')
    def test_a_blocker_needs_evidence_and_the_challenge(self):
        r=inv.compute(model(),F);s=inv.support_of(model(),F);b={'finding_ids':['f1'],'reason':'x'}
        self.assertEqual(inv.verdict(r,s,{'errors':[],'fatal':True},b,F)[0],'ABANDONED')
        self.assertNotEqual(inv.verdict(r,s,{'errors':[],'fatal':True},{'finding_ids':['nope'],'reason':'x'},F)[0],'ABANDONED')

class Loop(unittest.TestCase):
    def test_an_earlier_sum_without_its_cost_list_is_put_right(self):
        old=job();steps=[];whole=dict({p:'none is needed because the crew brings its own' for p in inv.PARTS},labour=['hours','hired_wage'])
        first={'version':inv.VERSION,'findings':G,'model':old,'frame':{'business':'b','customer':'homeowners','job':'one lot'},'result':inv.compute(old,G,standing=STAND),'verdict':'OPEN','reason':'r','finished_at':'t','rounds':[]}
        def ask(step,ins,data,n):
            steps.append(step)
            if step=='patch':self.assertIn('covers',str(data['validation_error']));return {'cover_updates':whole}
            return {'errors':[],'fatal':False} if step=='challenge' else {'searches':[],'pages':[],'findings':[]}
        class S:
            def search(self,q):return []
            def read(self,p,parse):return ''
        d=inv.investigate({'name':'x'},[first],ask,S(),str,standing=STAND);self.assertEqual(d['model']['covers'],whole);self.assertNotIn('Unresolved model validation',d['reason']);self.assertIn('patch',steps)
    def test_one_whole_investigation(self):
        steps=[]
        class S:
            def search(self,s):return [{'kind':'guide','url':'https://a.com/x','title':'striping cost','snippet':''}]
            def read(self,item,parse):return ' '.join(f['quote']+'.' for f in F)
        def ask(step,instruction,data,max_tokens):
            steps.append(step)
            if step=='frame':return {'business':'b','searches':[{'kind':'web','phrase':'parking lot striping cost?','to_learn':'price'}]}
            if step=='pick':return {'pages':[{'id':'p1'},{'id':'nope'}]}
            if step=='read':return {'findings':[{k:f[k] for k in ('what','quote','low','high','supports','basis')} for f in F]}
            if step=='model':
                ids={f['quote']:f['id'] for f in data['findings']};m=json.loads(json.dumps(model()));back={f['id']:ids[f['quote']] for f in F}
                for r in m['inputs']:r['finding_ids']=[back[i] for i in r['finding_ids']]
                for r in m['support'].values():r['finding_ids']=[back[i] for i in r['finding_ids']]
                return m
            return {'errors':[],'fatal':False}
        d=inv.investigate({'name':'striping'},[],ask,S(),str)
        self.assertEqual(steps,['frame','pick','read','model','challenge']);self.assertEqual(d['verdict'],'READY_TO_COMPARE');self.assertEqual(len(d['findings']),4)
        again=inv.investigate({'name':'striping'},[d],ask,S(),str) # same page, same search: nothing new to buy with a second look
        self.assertEqual(again['findings'],[])
    def test_a_second_look_that_learns_less_keeps_the_earlier_sum(self):
        none='nothing of the kind is used up';old=job(covers={'labour':['hours','hired_wage'],'materials':none,'equipment':none,'disposal':none,'permit':none})
        first={'version':inv.VERSION,'findings':G,'model':old,'result':inv.compute(old,G,standing=STAND),'verdict':'OPEN','reason':'r','finished_at':'t'};seen=[]
        class S:
            def search(self,s):return [{'kind':'wage','url':'https://bls/x','title':'BLS hourly wage: Janitors','snippet':'','text':'Janitors: national hourly wage, median $17.00, mean $18.00; 9 employed. This is pay before taxes.'}] if s['kind']=='wage' else [{'kind':'web','url':'https://a.com/new','title':'t','snippet':''}]
            def read(self,item,parse):return 'nothing useful here'
        def ask(step,ins,data,n):
            if step=='patch':
                seen.append(data);return {'input_updates':[{'name':'price','low':None,'high':None,'finding_ids':[]}]}
            return {'frame':{'searches':[{'kind':'web','phrase':'brush clearing cost'}]},'pick':{'pages':[{'id':'p1'}]},'read':{'findings':[]}}.get(step,{'errors':[],'fatal':False})
        d=inv.investigate({'name':'x'},[first],ask,S(),str,standing=STAND)
        self.assertTrue(d['kept_the_earlier_sum']);self.assertEqual(d['result']['middle'],first['result']['middle']);self.assertEqual(seen[0]['previous_model']['revenue'],'price')
        self.assertIn(17.0,[f['low'] for f in seen[0]['new_findings']])
    def test_choice_never_returns_a_settled_candidate(self):
        led={'investigations':{'candidates':{'a_gone':{'price_page':'https://a.com/1'},'b_open':{'price_page':'https://a.com/2'},'c_nobodys_price':{}},'dossiers':{'a_gone':[{'verdict':'ABANDONED','reason':'r'}]},'decisions':[]}}
        self.assertEqual(inv.choose(led,lambda *a:{'chosen':[{'name':'a_gone'},{'name':'c_nobodys_price'},{'name':'b_open'}]},3),['b_open'])

    def test_an_older_reckoning_does_not_settle_a_candidate(self):
        seen={};book={'candidates':{'old':{'price_page':'https://a.com/1'},'spent':{'price_page':'https://a.com/2'}},'dossiers':{'old':[{'version':'investigation-v3','verdict':'ABANDONED','reason':'r'}]*3,'spent':[{'version':inv.VERSION,'verdict':'OPEN','reason':'r'}]*2},'decisions':[]}
        def ask(step,ins,data,n):seen.update(data);return {'chosen':[{'name':'old'},{'name':'spent'}]}
        self.assertEqual(inv.choose({'investigations':book},ask,2,facts={'https://a.com/1':{'price':'$900','labour':''}}),['old']);self.assertEqual(seen['candidates'][0]['price_page_says']['price'],'$900')

class SourcesAndTransport(unittest.TestCase):
    def test_a_popular_page_is_not_an_answer(self):
        rss=b'<rss><channel>'+b''.join(b'<item><title>%s</title><link>%s</link><description>%s</description></item>'%x for x in ((b'Disney+ | Stream Movies',b'https://www.disneyplus.com/',b'Sign up'),(b'Concrete | Britannica',b'https://www.britannica.com/technology/concrete',b'Concrete is a building material'),(b'Paver patio unit price bids',b'https://example.com/a',b'concrete paver bid')))+b'</channel></rss>'
        self.assertEqual([r['url'] for r in market_sources.web_search('concrete paver unit price bid',lambda u:rss)],['https://example.com/a'])
    def test_a_phrase_with_the_buyer_in_it_still_finds_the_job(self):
        xml=b'<urlset><url><loc>https://homeguide.com/costs/paver-walkway-cost</loc></url><url><loc>https://homeguide.com/costs/roof-cost</loc></url></urlset>'
        i=market_sources.Index(lambda *a,**k:xml,['https://homeguide.com/s.xml']);self.assertEqual([r['url'] for r in i.search('Homebuilders paver walkway installation installed cost per sf contract rates')],['https://homeguide.com/costs/paver-walkway-cost'])
    def test_what_the_broken_search_shelved_is_looked_at_again(self):
        self.assertEqual([len(inv.current([{'version':'investigation-v7','verdict':w}])) for w in ('PARKED','OPEN','ABANDONED')],[0,0,1])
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
    def test_jobs_are_offered_with_their_figures(self):
        f=market_sources.job_facts('Get free estimates now. Brush clearing costs $900 to $3,000 per acre on average. A crew of two takes 6 to 10 hours to clear an acre. Labor costs $40 to $60 per hour.')
        self.assertIn('$900 to $3,000',f['price']);self.assertIn('6 to 10 hours',f['labour']);self.assertIn('$40',f['labour'])
        pages=[(f'https://homeguide.com/costs/{n}',frozenset()) for n in ('brush-clearing-cost','key-copying-cost','odd-job-cost')]
        told={pages[0][0]:f,pages[1][0]:{'price':'A key costs $3 to $9 to copy.','labour':''},pages[2][0]:{'price':'It costs $400.','labour':''}}
        self.assertEqual([r['url'] for r in market_sources.priced_jobs(SimpleNamespace(pages=pages),facts=told)],[pages[0][0]]) # its page says how much work it is; the odd job's does not
        told[pages[2][0]]['price']='It costs $900.'
        self.assertEqual([r['url'] for r in market_sources.priced_jobs(SimpleNamespace(pages=pages),skip={pages[0][0]},facts=told)],[pages[2][0]])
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
