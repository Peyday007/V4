"""Exact source-pattern regression for retained priced declaration scope."""
import unittest
import investigation as inv

def case(label,quote,low,high,*,what='',scope='',basis='observed',model=None,frame=None):
    row={'what':label,'low':low,'high':high,'finding_ids':['f']}
    f={'id':'f','url':'https://example.org/source','quote':quote,'what':what,'scope':scope,'basis':basis,'source_kind':'guide'}
    m=dict(model or {},startup=[row])
    return inv.startup_of(m,[f],{'middle':100},frame=frame),row,f

class Scope(unittest.TestCase):
    def check_hold(self,*args,**kwargs):
        got,row,f=case(*args,**kwargs)
        self.assertEqual(got['raw_declarations'],[row])
        self.assertFalse(got['items'])
        self.assertEqual((got['low'],got['high']),(None,None))
        self.assertNotIn('jobs_to_recover',got)
        self.assertEqual(got['provisional_source_context'][0]['quote'],f['quote'])
        self.assertEqual(got['provisional_source_context'][0]['finding_id'],'f')
        return got

    def check_known(self,*args,**kwargs):
        got,row,f=case(*args,**kwargs)
        self.assertEqual(got['items'],[row])
        self.assertEqual((got['low'],got['high']),(row['low'],row['high']))
        self.assertFalse(got['provisional_source_context'])
        self.assertIn('NOT_COMPLETE_FUNDING',got['authority'])
        return got

    def test_exact_bound_not_lower_only(self):
        self.check_hold('pest control business license application fee','Expect to budget at least $50 for initial applications.',50,50)
        self.check_known('local business application fee','The initial application fee is $50.',50,50)
        self.check_known('license fee','Allow at least 5 days. The fee is $50.',50,50)

    def test_startup_not_new_renewal_range(self):
        self.check_hold('Residential unlimited contractor license fee','Fees (new / renewal): Unlimited: $350 / $250 Limited: $350 / $250',250,350)
        self.check_known('Residential unlimited contractor license fee','The new application fee ranges from $250 to $350 based on class.',250,350)

    def test_general_startup_not_specific_vehicle_purchase(self):
        self.check_hold('initial cargo van purchase','How much does it cost to start: $100 (?)',100,100,basis='estimate')
        self.check_known('initial cargo van purchase','The cargo van purchase price is $10,000.',10000,10000)

    def test_project_price_time_or_performance_not_equipment(self):
        self.check_hold('energy-audit equipment (blower-door fan, infrared camera, software)','$500 to $1,000 on average 2 to 4 hours',500,1000)
        self.check_hold('hydro-jetting truck purchase','Industrial or municipal $1,000 - $3,000+ 10,000 - 35,000 PSI',1000,3000)
        self.check_known('energy audit equipment purchase','Equipment purchase price $500 to $1,000; setup takes 2 to 4 hours.',500,1000)
        self.check_known('pressure washer purchase','Pressure washer Model 12, 5,000 PSI, $500.',500,500)

    def test_general_startup_estimate_not_itemized(self):
        self.check_hold('startup_cost','The cost to start a dog waste removal business ranges anywhere from 62 to 35,923.',62,35923,basis='estimate',scope='general estimate for starting the business')
        self.check_hold('startup_cost','ranging anywhere from 62 to 35,923.',62,35923,basis='estimate',scope='U.S. solar panel cleaning startups general estimate')
        self.check_known('startup equipment','The required broom and cart cost $62 to $90.',62,90,basis='estimate')

    def test_annual_premium_requires_upfront_payment_context(self):
        self.check_hold('General liability insurance (annual)','$1 million policy costs $300 to $1,000 per year',300,1000)
        self.check_known('Annual liability insurance','The annual policy costs $300 to $1,000 per year, paid upfront.',300,1000)
        self.check_hold('Business license','Typical license fee $50-$400, set locally and varies by jurisdiction.',50,400)
        self.check_known('Business license','The specified local license costs $100 due with application.',100,100)

    def test_used_rental_and_buy_quote_alternative(self):
        quote='A gas-powered snow blower costs $400 to $1,200 to buy or around $75 per day to rent.'
        m={'direct_costs':'equipment_rental','inputs':[{'name':'equipment_rental','finding_ids':['f'],'meaning':'snow blower rental'}]}
        self.check_hold('Commercial snow blower',quote,400,1200,model=m)
        self.check_known('Commercial snow blower',quote,400,1200,model=dict(m,direct_costs='fuel'))

    def test_subcontract_kit_context(self):
        quote='For the price of a patch kit, some glue, and a star roller-about $40 total-you can make an invisible repair'
        self.check_hold('carpet-patch kit',quote,40,40,frame={'business':'Repair performed by a technician subcontracted by the operator.'})
        self.check_known('carpet-patch kit',quote,40,40,frame={'business':'Operator purchases kit for technician subcontract.'})
        self.check_known('carpet-patch kit',quote,40,40,frame={'business':'Operator repairs carpet.'})

    def test_genuine_inventory_quotes_are_context_not_full_funding(self):
        self.check_known('25-lb R-410A cylinder','A sealed 25-pound cylinder of virgin R-410A typically costs $200 to $280',200,280)
        self.check_known('fan inventory purchase','Standard $50 - $300 Basic fan with or without lights',50,300)

    def test_independent_actual_purchase_can_replace_rejected_source(self):
        row={'what':'equipment purchase','low':500,'high':1000,'finding_ids':['a','b']}
        a={'id':'a','url':'https://example.org/project','quote':'$500 to $1,000 on average 2 to 4 hours','source_kind':'guide'}
        b=dict(a,id='b',quote='The equipment purchase costs $500 to $1,000.')
        got=inv.startup_of({'startup':[row]},[a,b],{})
        self.assertEqual(got['raw_declarations'],[row])
        self.assertEqual(got['items'][0]['finding_ids'],['b'])
        self.assertEqual(got['provisional_source_context'][0]['finding_id'],'a')
        self.assertEqual(got['high'],1000)
