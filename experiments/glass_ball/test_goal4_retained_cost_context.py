"""CPU citation diagnostics: controlled scope/role tests, not market admission."""
import copy
import unittest
import investigation as inv
from goal4_retained_cost_context import retained_cost_context

MODEL={'direct_costs':'truck_rental_per_day * job_days + fuel_per_job','inputs':[
    {'name':'truck_rental_per_day','role':'cost','low':20,'high':30,'finding_ids':['wrong'],'meaning':'10-ft truck rental in Kansas City'},
    {'name':'job_days','role':'choice','low':1,'high':1,'finding_ids':[]},
    {'name':'fuel_per_job','role':'cost','low':5,'high':10,'finding_ids':[]}]}
RESULT={'dropped':{'truck_rental_per_day':'no cited finding states 20'},'unknown':['truck_rental_per_day']}
WRONG={'id':'wrong','what':'full truckload customer price','quote':'Full truck load $555 - $740','low':555,'high':740,'unit':'per full truckload','scope':'Kansas City','basis':'observed','source_kind':'guide','supports':'economics','url':'https://example.invalid/quote'}
ALT={'id':'alt','what':'daily rental cost for 10-ft truck','quote':'$20 - $130 average rental cost per day (local)','low':20,'high':130,'unit':'per day','scope':'local moves, unspecified geography','basis':'observed','source_kind':'guide','supports':'economics','url':'https://example.invalid/guide'}

class RetainedCostContext(unittest.TestCase):
    def context(self,model=MODEL,result=RESULT,findings=None):
        held=copy.deepcopy(findings or [WRONG,ALT]); before=copy.deepcopy((model,result,held))
        out=retained_cost_context(model,result,held,states=inv.unit_economics.states,example=inv.EXAMPLE)
        self.assertEqual(before,(model,result,held))
        return out
    def test_exact_original_failed_quote_and_alternative_full_range_then_scope_check(self):
        note=self.context()[0]
        self.assertEqual(note['input'],'truck_rental_per_day')
        self.assertEqual(note['cited_findings'],[WRONG])
        self.assertEqual(note['alternatives'][0]['finding'],ALT)
        self.assertEqual(note['alternatives'][0]['bound_relation'],'DIFFERENT_SOURCE_RANGE')
        self.assertFalse(note['scope_verified']); self.assertFalse(note['search_may_be_skipped'])
        self.assertIn('unknown',note['next_action'])
    def test_wrong_role_unit_projection_unquoted_or_unrelated_not_highlighted(self):
        for fields in ({'what':'retail truckload customer price','unit':'per day'},
                       {'unit':'per load'},{'basis':'projection'},{'supports':'demand'},
                       {'quote':'$20 rental cost per day'},{'what':'daily forklift rental'}):
            with self.subTest(fields=fields):
                alt=dict(ALT,**fields)
                self.assertEqual(self.context(findings=[WRONG,alt])[0]['alternatives'],[])
    def test_same_range_wrong_geography_still_not_scope_proof_or_search_skip(self):
        alt=dict(ALT,low=20,high=30,quote='$20 - $30 average rental cost per day',scope='London, United Kingdom')
        note=self.context(findings=[WRONG,alt])[0]
        self.assertEqual(note['alternatives'][0]['bound_relation'],'EXACT_PROPOSED_BOUNDS')
        self.assertFalse(note['scope_verified']);self.assertFalse(note['search_may_be_skipped'])
    def test_stale_or_unused_drop_not_reused(self):
        self.assertEqual(self.context(result={'unknown':[],'dropped':RESULT['dropped']}),[])
        self.assertEqual(self.context(model=dict(MODEL,direct_costs='fuel_per_job')),[])
        bad=copy.deepcopy(MODEL);bad['inputs'][0]['role']='revenue'
        self.assertEqual(self.context(model=bad),[])

    def test_packet_routes_in_existing_call_and_recomputes_current_base(self):
        from goal4_retained_cost_context import route_packet
        thin={k:ALT[k] for k in ('id','what','quote','low','high','unit','scope','url')}
        data={'previous_model':MODEL,'previous_result':{'dropped':{},'unknown':[]},
              'new_findings':[],'retained_cited_findings':[WRONG],
              'other_retained_evidence':[thin]}
        held={f['id']:f for f in [WRONG,ALT]}
        seen=[]
        def compute(model,findings,*,standing):
            seen.append((model,findings,standing)); return RESULT
        routed=route_packet(data,held,compute=compute,standing={'fixture':True},
                            states=inv.unit_economics.states,example=inv.EXAMPLE,brief=inv.brief)
        self.assertEqual(len(seen),1)
        self.assertEqual(routed['previous_model'],MODEL)
        self.assertEqual(routed['other_retained_evidence'],[ALT])
        self.assertEqual(data['other_retained_evidence'],[thin])
        note=routed['dropped_cost_review']['items'][0]
        self.assertEqual(note['alternative_context'],[{'id':'alt','bound_relation':'DIFFERENT_SOURCE_RANGE'}])
        self.assertFalse(note['search_may_be_skipped'])
        # A genuinely changed base is never routed from an obsolete stored result.
        stale=route_packet(data,held,compute=lambda *a,**k:{'dropped':{},'unknown':[]},
                            standing={'fixture':True},states=inv.unit_economics.states,example=inv.EXAMPLE,brief=inv.brief)
        self.assertEqual(stale,data)
