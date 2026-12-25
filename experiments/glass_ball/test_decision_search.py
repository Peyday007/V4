import copy
import unittest
import investigation as inv
import research_preflight as pre
from test_investigation import finding


def apartment(verdict='OPEN'):
    candidate={'name':'apartment_painting','origin':'proposed','price_page':'https://example.com/homeowner-price'}
    facts=[finding('price','Homeowners pay $1,200 to $3,600 to paint an apartment.',1200,3600),
           finding('cost','The full job costs $1,500 in materials and labour.',1500,1500)]
    model={'unit':'one vacant apartment turnover','contribution':'job_price - full_cost',
           'inputs':[{'name':'job_price','role':'revenue','low':1200,'high':3600,'finding_ids':['price'],'meaning':'price paid by customer'},
                     {'name':'full_cost','role':'cost','low':1500,'high':1500,'finding_ids':['cost'],'meaning':'total job cost'}],
           'decisive_gap':'paint disposal cost',
           'next_searches':[{'kind':'web','phrase':'paint waste disposal fee gallon','to_learn':'disposal fee'},
                            {'kind':'web','phrase':'equipment depreciation painting ladders','to_learn':'equipment depreciation'}]}
    d={'version':inv.VERSION,'candidate':candidate,'frame':{'business':'Apartment painting','customer':'property managers or landlords who need quick turnover','job':'one vacant unit'},
       'model':model,'result':inv.compute(model,facts),'findings':facts,'rounds':[],
       'reason':'the price is what a homeowner pays, not what this buyer pays','verdict':verdict,'finished_at':'test'}
    return candidate,d


def ledger(candidate,dossiers):
    return {'investigations':{'candidates':{candidate['name']:candidate},'dossiers':{candidate['name']:dossiers},'decisions':[]}}


class DecisionSearch(unittest.TestCase):
    def test_preflight_researches_actual_buyer_price_before_disposal(self):
        c,d=apartment()
        q=pre.prepare_plan(ledger(c,[d]))['queries'][0]
        self.assertIn('property managers',q['phrase'].lower())
        self.assertIn('apartment painting',q['phrase'].lower())
        self.assertRegex(q['phrase'],r'price|rate|contract')
        self.assertNotIn('disposal',q['phrase'])

    def test_parked_wrong_buyer_can_get_one_new_decisive_check_but_not_repeat_it(self):
        c,d=apartment('PARKED'); state=ledger(c,[d]); plan=pre.prepare_plan(state)
        self.assertEqual(len(plan['candidates']),1)
        q=plan['queries'][0]; self.assertIn('property managers',q['phrase'].lower())
        chooser=lambda *args: {'chosen':[{'name':c['name']} ]}
        self.assertEqual(inv.choose(state,chooser,1),[c['name']])
        later=copy.deepcopy(d); later['rounds']=[{'searches':[q],'pages':[]}]
        state=ledger(c,[d,later]);self.assertEqual(pre.prepare_plan(state)['candidates'],[])
        self.assertEqual(inv.choose(state,chooser,1),[])

    def test_live_investigation_executes_the_same_decisive_query_before_secondary_work(self):
        c,d=apartment(); observed=[]
        class Offline:
            def search(self,q):observed.append(q);return []
        inv.investigate(c,[d],lambda *args:{},Offline(),str,time_left=lambda:300 if not observed else 0,max_rounds=1)
        self.assertTrue(observed)
        self.assertIn('property managers',observed[0]['phrase'].lower())
        self.assertIn('apartment painting',observed[0]['phrase'].lower())
        self.assertNotIn('disposal',observed[0]['phrase'])

    def test_mixed_buyer_query_keeps_the_volume_buyer_instead_of_homeowners(self):
        c,d=apartment();c['name']='water_heater_installation'
        d['frame']['customer']='Homeowners or small-scale landlords of single-family residences'
        d['model']['inputs'][0].update(name='labor_charge',meaning='installation labour charge')
        d['model']['contribution']='labor_charge - full_cost';d['result']['turns_on']['input']='labor_charge'
        q=pre.prepare_plan(ledger(c,[d]))['queries'][0]
        self.assertIn('landlords',q['phrase'].lower())
        self.assertNotIn('homeowners',q['phrase'].lower())
        self.assertIn('labor charge',q['phrase'].lower())

    def test_decisive_query_survives_source_adapter_length_limit(self):
        c,d=apartment();c['name']='regulatory_compliance_documentation_verification'
        d['frame']['customer']='Small Manufacturing Firm Owner';d['reason']='cost drives margin'
        d['model']['inputs'][1].update(name='insurance_annual',meaning='annual insurance');d['result']['turns_on']['input']='insurance_annual'
        d['result'].update(worst=-100,best=100)
        q=pre.prepare_plan(ledger(c,[d]))['queries'][0]
        self.assertLessEqual(len(q['phrase']),80)
        self.assertIn('insurance annual',q['phrase'].lower())
        self.assertIn('regulatory compliance',q['phrase'].lower()) # a cost is the same whoever buys: the job stays, the buyer goes
        self.assertIn('whoever buys',q['to_learn'])

    def test_costs_are_settled_at_the_ceiling_before_a_volume_price_is_sought(self):
        inputs=[{'name':'price','role':'revenue','low':100,'high':200},{'name':'person_hours','role':'assumption','low':2,'high':6},
                {'name':'area_sqft','role':'quantity','low':400,'high':400},{'name':'permit_fee','role':'assumption','low':0,'high':0},{'name':'disposal_fee','role':'cost','low':5,'high':9}]
        frame={'customer':'HOA boards','job':'one fence'};result={'best':90,'worst':-10,'unknown':[],'assumed':['person_hours','area_sqft','permit_fee','disposal_fee'],'turns_on':{'input':'price'}}
        done,order=set(),[]
        while q:=inv.decision_query({'name':'fence_repair'},frame,{'inputs':inputs},result,[],done,wrong_buyer=True):
            order.append(q['decision_target']);done.add((q['kind'],q['phrase'].lower()))
        self.assertEqual(order,['person_hours','disposal_fee','price']) # never the size of the job, nor a cost of nothing
        dead=dict(result,best=-5,assumed=[])
        self.assertIsNone(inv.decision_query({'name':'fence_repair'},frame,{'inputs':inputs},dead,[],set(),wrong_buyer=True))

    def test_price_is_not_always_highest_priority_when_a_cost_drives_uncertainty(self):
        c,d=apartment();c['name']='air_duct_cleaning';d['frame']={'business':'Air duct cleaning','customer':'Homeowners','job':'one home'}
        d['model']['inputs'][0].update(finding_ids=['price'],meaning='revenue')
        d['model']['inputs'][1].update(name='permit_fee',meaning='permit fee');d['model']['contribution']='job_price - permit_fee'
        d['result'].update(turns_on={'input':'permit_fee','moves_contribution_by':650},worst=-300,best=350)
        d['reason']='profit hinges on the permit cost'
        q=pre.prepare_plan(ledger(c,[d]))['queries'][0]
        self.assertIn('permit fee',q['phrase'].lower());self.assertIn('duct cleaning',q['phrase'].lower())
        self.assertNotIn('disposal',q['phrase'])

if __name__=='__main__':unittest.main()
