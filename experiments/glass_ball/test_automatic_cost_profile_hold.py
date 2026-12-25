"""Narrow regression fixtures: explicit operator scope, not invented costs."""
import copy
import unittest

import investigation as inv
import qualification as qual
import research_preflight as pre
from test_investigation import finding, STAND
from test_preflight_qualification import healthy_dossier

def complete_home_case(frame):
    """Controlled source-bound positive structure, not actual commercial proof."""
    f=[finding('price','The customer paid $9000 for the completed service.',9000,9000),
       finding('cost','The contractor charges $500 for one completed service.',500,500),
       finding('d','The operator delivered 100 paid customer services last month.',None,None),
       finding('a','The operator acquired paying customers through customer referrals.',None,None),
       finding('c','Customers pay upon completion.',None,None),
       finding('o','The operator carries the required liability insurance.',None,None)]
    m={'unit':'one completed job','revenue':'price','direct_costs':'supplier_cost',
       'inputs':[{'name':'price','role':'revenue','low':9000,'high':9000,'finding_ids':['price']},
                 {'name':'supplier_cost','role':'cost','low':500,'high':500,'finding_ids':['cost']}],
       'covers':{p:['supplier_cost'] for p in inv.PARTS},'lead_trade':'Electrical',
       'support':{k:{'established':True,'finding_ids':[v]} for k,v in zip(inv.TOPICS,('d','a','c','o'))}}
    r=inv.compute(m,f,standing=STAND)
    d={'version':inv.VERSION,'frame':frame,'model':m,'findings':f,'verdict':'READY_TO_COMPARE',
       'reason':'synthetic fixture only','challenge':{'fatal':False,'errors':[]},
       'result':r,'stressed':r,'startup':{'low':100,'high':100,'jobs_to_recover':[1,1]},
       'finished_at':'fixture','challenge_fingerprint':inv.decision_fingerprint(m,f,frame,STAND)}
    return {'investigations':{'candidates':{'x':{'origin':'proposed','price_page':'https://example.com/x'}},
                              'dossiers':{'x':[d]},'standing':STAND}}

def frame(business,job):return {'business':business,'customer':'independent renter','job':job,'reached_by':'referrals'}

class AutomaticCostProfileHold(unittest.TestCase):
    def test_actual_scope_shapes_held_without_invented_zero_cost(self):
        for b,j in [('A compliance-broker service that schedules cleaning.','Arrange one cleaning event.'),
                    ('A broker-service that coordinates quarterly cleaning.','One unit = arranging the cleaning.'),
                    ('Coordinate licensed inspections, charging a service fee for arranging the inspector.','One unit = arranging one annual inspection.'),
                    ('A licensed filing service prepares the renewal.','Form preparation, electronic filing, receipt verification.')]:
            with self.subTest(b=b):
                s=complete_home_case(frame(b,j));book=s['investigations'];d=book['dossiers']['x'][0]
                # Raw historical computation and every source are unchanged.
                before=copy.deepcopy(s)
                row=inv.summary('x',book['candidates']['x'],[d])
                self.assertTrue(row['automatic_cost_profile_hold'])
                self.assertIsNone(row['computed']['best'])
                self.assertIsNone(row['computed']['middle'])
                self.assertIsNone(row['computed']['worst'])
                self.assertNotIn('turns_on',row['computed'])
                self.assertNotIn('jobs_to_recover',row['startup'])
                self.assertEqual(s,before)
                self.assertEqual(qual.review_packets(s),[])

    def test_ordinary_subcontracted_fulfillment_and_transaction_specific_model_not_blocked(self):
        s=complete_home_case(frame('The operator sells and subcontracts licensed installation work.','Install one device, including wiring and scheduling.'))
        self.assertEqual(len(qual.review_packets(s)),1)
        book=s['investigations'];row=inv.summary('x',book['candidates']['x'],book['dossiers']['x'])
        self.assertNotIn('automatic_cost_profile_hold',row)
        self.assertGreater(row['computed']['worst'],0)
        s=healthy_dossier();d=s['investigations']['dossiers']['freight'][0]
        d['frame']=frame('A broker-service arranging shipments.','Arrange one shipment.')
        d['challenge_fingerprint']=inv.decision_fingerprint(d['model'],d['findings'],d['frame'],None)
        self.assertEqual(len(qual.review_packets(s)),1)

    def test_held_cost_unknowns_and_cpu_queue_preserved(self):
        s=complete_home_case(frame('A compliance-broker service scheduling an inspection.','Arrange one inspection.'))
        book=s['investigations'];d=book['dossiers']['x'][0]
        d['verdict']='OPEN';d['result']['unknown']=['real_insurance'];d['result']['assumed']=['hours']
        row=inv.summary('x',book['candidates']['x'],[d])
        self.assertEqual(row['computed']['assumed'],['hours'])
        self.assertEqual(row['computed']['unknown'],['real_insurance'])
        before=copy.deepcopy(s)
        candidates=pre.prepare_plan(s)['candidates']
        self.assertEqual([r['name'] for r in candidates],['x'])
        self.assertTrue(candidates[0]['automatic_cost_profile_hold'])
        self.assertIsNone(candidates[0]['stored_economics_for_scheduling_only']['worst'])
        self.assertEqual(before,s)

if __name__=='__main__':unittest.main()
