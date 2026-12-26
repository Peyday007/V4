"""Controlled adversarial replay of actual published excerpts, not paid orders.
Handoff issue #2 comment 8080996188, exact G1 head 86c81c5.
Sources: Roadie terms lines 185/265/267/372; July 11 2024 retailer release
lines 13/18; UPS 2024 10-K p40 and goodwill disclosure.
The adverse labels intentionally misstate scope; no actual case is promoted.
"""
import unittest
import copy
import investigation as inv
import qualification as qual
import commercial_screen
from test_investigation import finding
TERMS = 'https://www.roadie.com/terms'
RETAILER = 'https://www.roadie.com/press-releases/blains-farm-fleet-improves-customer-experience-and-sales-with-roadie-same-day-delivery'
FILING = 'https://investors.ups.com/sec-filings/all-sec-filings/content/0001090727-25-000019/ups-20241231.htm'

def source(name, url, quote, topic, number=None, unit=''):
    # The snippet is an exact source excerpt; labels deliberately adversarial.
    admitted, refused = inv.admit([{'quote':quote,'what':name,'supports':topic,
                'basis':'observed','scope':'claimed current entrant transaction',
                'low':number,'high':number,'unit':unit}], {'url':url,'kind':'web'}, quote)
    assert not refused and len(admitted)==1, refused
    return admitted[0]

def data():
    return {
     'demand': source('paid demand',TERMS,'agreed upon BEFORE being paid.','demand'),
     'acquisition': source('acquisition',TERMS,'contractually bound under these T&Cs','acquisition'),
     'obligations': source('obligations',TERMS,'to the extent permitted by Applicable Law','obligations'),
     'cash_timing': source('cash timing',TERMS,'due to Helpers and/or Personnel','cash_timing'),
     'adoption':source('paid demand',RETAILER,"Blain’s Farm & Fleet has partnered with Roadie",'demand'),
     'growth':source('own rate',RETAILER,'378% year-over-year increase in revenue','economics',3.78,'fraction'),
     'price':source('earnings per gig',FILING,'revenue increased $163 million, driven','economics',163_000_000,'dollars per gig'),
     'cost':source('cost per gig',FILING,'goodwill impairment charges of $56 million','economics',56_000_000,'dollars per gig'),
    }

def adverse_model(rows):
    return {'unit':'one delegated gig','revenue':'price','direct_costs':'cost',
        'contribution':'price - cost','inputs':[
        {'name':'price','meaning':'entrant fee per gig','role':'revenue','low':163_000_000,'high':163_000_000,'finding_ids':[rows['price']['id']]},
        {'name':'cost','meaning':'entrant cost per gig','role':'cost','low':56_000_000,'high':56_000_000,'finding_ids':[rows['cost']['id']]}],
        'covers':{k:['cost'] for k in inv.GENERAL_PARTS},
        'support':{k:{'established':True,'finding_ids':[rows[k]['id']],'reads':'Adversarial claim of established entrant scope.'} for k in inv.TOPICS},
        'blocker':None}

class RoadieSourceScope(unittest.TestCase):
    def test_actual_terms_context_is_not_observed_paid_demand_or_approved_access(self):
        rows=data();held=list(rows.values());model=adverse_model(rows)
        self.assertFalse(inv.actual_demand(rows['demand']))
        support=inv.support_of(model,held)
        for topic in inv.TOPICS:
            with self.subTest(topic=topic):
                self.assertFalse(support[topic]['established'])
        # Controlled paraphrase for the full conditional role clause:
        # a negated personal-service obligation is not entrant approval.
        conditional=dict(finding('controlled-condition','A contractor is not required to deliver personally but may delegate subject to applicable law.',None,None),url='https://controlled.example/terms-of-use')
        check={'support':{'obligations':{'established':True,'finding_ids':[conditional['id']]}}}
        self.assertFalse(inv.support_of(check,[conditional])['obligations']['established'])
        self.assertFalse(inv.actual_demand(rows['adoption']))
        screen=commercial_screen.assessment({},[{'findings':held}])
        self.assertEqual(screen['dimensions']['paid_demand']['status'],'RETAINED_LEADS_REVIEW_REQUIRED')
    def test_aggregate_growth_and_non_cash_impairment_cannot_price_a_gig(self):
        rows=data();held=list(rows.values());model=adverse_model(rows)
        computed=inv.compute(model,held)
        self.assertIsNone(computed['middle'])
        self.assertIsNone(computed['worst'])
        self.assertEqual(set(computed['unknown']),{'price','cost'})
        self.assertEqual(set(computed['scope_issues']),{'price','cost'})
        frame={'business':'Independent delivery operator using Roadie','customer':'Sender','job':'one delegated gig','reached_by':'platform'}
        dossier={'version':inv.VERSION,'economic_profile':'transaction_specific','frame':frame,'model':model,'findings':held,
            'challenge':{'errors':[],'fatal':False},'verdict':'READY_TO_COMPARE'}
        dossier['challenge_fingerprint']=inv.decision_fingerprint(model,held,frame,None)
        state={'investigations':{'candidates':{'last_mile_delivery_services':{'origin':'existing_ledger'}},
              'dossiers':{'last_mile_delivery_services':[dossier]},'standing':{}}}
        self.assertEqual(qual.review_packets(state),[])
    def test_historical_retail_growth_not_entrant_revenue_multiplier(self):
        rows=data();held=list(rows.values());model=adverse_model(rows)
        # Solely controlled numeric examples to isolate the historical rate.
        p=finding('controlled-price','An operator receives $100 per completed delivery',100,100)
        c=finding('controlled-cost','An operator pays $40 per completed delivery',40,40)
        held.extend([p,c]);model['inputs'][0].update(low=100,high=100,finding_ids=[p['id']])
        model['inputs'][1].update(low=40,high=40,finding_ids=[c['id']])
        model['inputs'].append({'name':'growth_rate','meaning':'claimed entrant income fraction','role':'rate',
                      'low':3.78,'high':3.78,'finding_ids':[rows['growth']['id']]})
        model.update(revenue='price * growth_rate',contribution='price * growth_rate - cost')
        got=inv.compute(model,held)
        self.assertIsNone(got['worst']);self.assertIn('growth_rate',got['scope_issues'])


    def test_controlled_matched_fee_cost_and_demand_reach_review_only(self):
        rows=data();held=list(rows.values());model=adverse_model(rows)
        # Synthetic exact same-unit source controls, no claimed actual entrant.
        held.extend([
          finding('pos-price','The entrant received $120 for one completed delivery',120,120),
          finding('pos-cost','The entrant paid $65 for each completed delivery including fulfillment acquisition payment overhead obligations',65,65),
          finding('pos-demand','The entrant completed and was paid for 12 delivery jobs.',None,None),
          finding('pos-acquisition','The entrant acquired paying customers through direct referrals.',None,None),
          dict(finding('pos-cash','Payment is due within 2 days following an accepted delivery.',None,None),url='https://controlled.example/terms-of-service'),
          dict(finding('pos-obligation','A driver must maintain liability insurance for every delivery.',None,None),url='https://controlled.example/terms-of-service')
        ])
        model['inputs'][0].update(low=120,high=120,finding_ids=['pos-price'])
        model['inputs'][1].update(low=65,high=65,finding_ids=['pos-cost'])
        model['support']={k:{'established':True,'finding_ids':[i],'reads':'Controlled evidence of matched scope.'} for k,i in
                          [('demand','pos-demand'),('acquisition','pos-acquisition'),('cash_timing','pos-cash'),('obligations','pos-obligation')]}
        self.assertEqual(inv.compute(model,held)['worst'],55)
        self.assertTrue(all(v['established'] for v in inv.support_of(model,held).values()))
        frame={'business':'Controlled independent delivery operator','customer':'Sender','job':'one completed delivery','reached_by':'direct referrals'}
        d={'version':inv.VERSION,'economic_profile':'transaction_specific','frame':frame,'model':model,'findings':held,
           'challenge':{'errors':[],'fatal':False},'verdict':'READY_TO_COMPARE'}
        d['challenge_fingerprint']=inv.decision_fingerprint(model,held,frame,None)
        state={'investigations':{'candidates':{'controlled-delivery':{'origin':'existing_ledger'}},'dossiers':{'controlled-delivery':[d]},'standing':{}}}
        packets=qual.review_packets(state)
        self.assertEqual(len(packets),1)
        self.assertEqual(packets[0]['stage'],'INDEPENDENT_REVIEW_DUE')
        self.assertFalse(packets[0]['independently_verified'])


    def test_same_excerpt_retains_separately_stated_fee_and_original_receipt(self):
        rows=data();held=list(rows.values());model=adverse_model(rows)
        mixed=source('controlled matched fee','https://controlled.example/transaction',
                     'Revenue increased $163 million last year. The entrant received $120 for one completed delivery.',
                     'economics',120,'dollars per delivery')
        held.extend([
            mixed,
            finding('mixed-cost','The entrant paid $65 for one completed delivery.',65,65),
            finding('mixed-demand','The entrant completed and was paid for 12 deliveries.',None,None),
            finding('mixed-access','The entrant acquired paying customers through direct referrals.',None,None),
            finding('mixed-cash','Payment is due within 2 days after delivery.',None,None),
            finding('mixed-obligation','The entrant holds the required liability insurance.',None,None)])
        model['inputs'][0].update(low=120,high=120,finding_ids=[mixed['id']])
        model['inputs'][1].update(low=65,high=65,finding_ids=['mixed-cost'])
        model['support']={k:{'established':True,'finding_ids':[i],'reads':'Controlled matched transaction evidence.'} for k,i in
             [('demand','mixed-demand'),('acquisition','mixed-access'),('cash_timing','mixed-cash'),('obligations','mixed-obligation')]}
        before=copy.deepcopy(held)
        self.assertEqual(inv.compute(model,held)['worst'],55)
        frame={'business':'Controlled delivery operator','customer':'Sender','job':'one completed delivery','reached_by':'direct referrals'}
        d={'version':inv.VERSION,'economic_profile':'transaction_specific','frame':frame,'model':model,'findings':held,
           'challenge':{'errors':[],'fatal':False},'verdict':'READY_TO_COMPARE'}
        d['challenge_fingerprint']=inv.decision_fingerprint(model,held,frame,None)
        state={'investigations':{'candidates':{'controlled-delivery':{'origin':'existing_ledger'}},
               'dossiers':{'controlled-delivery':[d]},'standing':{}}}
        packets=qual.review_packets(state)
        self.assertEqual(len(packets),1)
        self.assertFalse(packets[0]['independently_verified'])
        self.assertEqual(next(f for f in packets[0]['findings'] if f['id']==mixed['id'])['quote'],mixed['quote'])
        self.assertEqual(held,before)
        # The contextual amount itself is still not a fee, even though the
        # exact admitted excerpt also contains a genuine separately stated fee.
        model['inputs'][0].update(low=163_000_000,high=163_000_000)
        denied=inv.compute(model,held)
        self.assertIsNone(denied['worst'])
        self.assertIn('price',denied['scope_issues'])

    def test_aggregate_only_noun_order_change_is_not_own_fee(self):
        rows=data();held=list(rows.values());model=adverse_model(rows)
        c=finding('noun-order-cost','The entrant paid $65 for one completed delivery.',65,65)
        held.append(c);model['inputs'][1].update(low=65,high=65,finding_ids=[c['id']])
        for value in (120_000_000,120):
            with self.subTest(value=value):
                bad=source('claimed entrant fee','https://controlled.example/report',
                           'A revenue increase of $120 million was recorded last year.','economics',value,'dollars per delivery')
                model['inputs'][0].update(low=value,high=value,finding_ids=[bad['id']])
                got=inv.compute(model,[*held,bad])
                self.assertIsNone(got['middle'])
                self.assertIn('price',got['scope_issues'])


    def test_contextual_metric_mixed_with_independent_bound_retains_valid_source(self):
        rows=data()
        contextual=dict(rows['growth'],quote='Revenue grew in a controlled case with a 15% increase in revenue.',low=.15,high=.15)
        actual=dict(finding('rate-control','The matched operator receives a 15% share of the actual customer charge.',.15,.15),unit='fraction')
        price=finding('price-control','The operator charged $100 per completed delivery.',100,100)
        cost=finding('cost-control','The operator paid $5 per completed delivery.',5,5)
        model={'unit':'one paid delivery','revenue':'price * share','direct_costs':'cost','contribution':'price * share - cost','inputs':[
           {'name':'price','role':'revenue','low':100,'high':100,'finding_ids':['price-control']},
           {'name':'cost','role':'cost','low':5,'high':5,'finding_ids':['cost-control']},
           {'name':'share','role':'rate','meaning':'fraction of the price','low':.15,'high':.15,'finding_ids':[contextual['id'],actual['id']]}]}
        got=inv.compute(model,[contextual,actual,price,cost])
        self.assertEqual(got['worst'],10)
        self.assertFalse(got.get('scope_issues'))

if __name__=='__main__':unittest.main()
