"""Known wrong-buyer arithmetic cannot become a ranking signal."""
import copy
import json
import unittest
from pathlib import Path
import investigation as inv
import research_preflight as pre
import gpu_session
from test_decision_search import apartment, ledger

class BuyerRankHold(unittest.TestCase):
    def test_wrong_buyer_research_remains_eligible_but_arithmetic_is_not_rankable(self):
        c,d=apartment()
        d['result'].update(best=8000,worst=-100,middle=3500,ceiling_before_unknown_costs=4500,
                           orders_needed_per_customer=2,turns_on={'input':'job_price','moves_contribution_by':3000})
        d['stressed']={'middle':2000}
        d['startup']={'items':[],'low':100,'high':100,'jobs_to_recover':[1,1]}
        d['challenge']={'would_you_fund_the_next_step':True}
        d['result']['assumed']=['full_cost']
        state=ledger(c,[d]); original=copy.deepcopy(d)
        seen={}
        def choose(step, prompt, payload, limit):
            seen.update(payload)
            return {'chosen':[{'name':c['name']}]}
        self.assertEqual(inv.choose(state,choose,1),[c['name']])
        row=seen['candidates'][0]
        self.assertTrue(row['buyer_price_hold'])
        for k in ('best','middle','worst','ceiling_before_unknown_costs','orders_needed_per_customer','turns_on'):
            self.assertIsNone(row['computed'].get(k),k)
        self.assertEqual(row['computed']['assumed'],['full_cost'])
        self.assertIsNone(row['at_the_challengers_figures'])
        self.assertIsNone(row['first_check'])
        self.assertNotIn('jobs_to_recover',row['startup'])
        self.assertEqual(row['decision_query']['decision_target'],'job_price')
        self.assertEqual(d,original)

    def test_cpu_preflight_uses_same_buyer_hold_as_chooser(self):
        c,d=apartment()
        d['result'].update(best=8000,worst=2000,middle=3500,
                           turns_on={'input':'job_price','moves_contribution_by':3000})
        d['result']['unknown']=[]
        plan=pre.prepare_plan(ledger(c,[d]))
        row=plan['candidates'][0]
        self.assertTrue(row['buyer_price_hold'])
        for key in ('middle','worst','turns_on'):
            self.assertIsNone(row['stored_economics_for_scheduling_only'][key])
        d['reason']='normal case'
        d['findings'][0]['quote']='Landlords paid $1,200 to $3,600 to paint an apartment.'
        row=pre.prepare_plan(ledger(c,[d]))['candidates'][0]
        self.assertFalse(row.get('buyer_price_hold'))
        self.assertEqual(row['stored_economics_for_scheduling_only']['worst'],2000)

    def test_multiple_revenue_components_keep_missing_as_well_as_wrong_buyer(self):
        c,d=apartment()
        d['model']['inputs'].append({'name':'service_fee','role':'revenue','low':None,'high':None,'finding_ids':[]})
        d['result']['unknown']=['service_fee']
        targets=inv.decision_targets(d['frame'],d['model'],d['result'],d['findings'],d['frame']['customer'],True)
        self.assertEqual(targets[:2],['job_price','service_fee'])

    def test_matched_buyer_computed_arithmetic_is_not_suppressed(self):
        c,d=apartment()
        d['reason']='normal case';d['findings'][0]['quote']='Landlords paid $1,200 to $3,600 to paint an apartment.'
        row=inv.summary(c['name'],c,[d])
        self.assertFalse(row.get('buyer_price_hold'))
        self.assertEqual(row['computed']['middle'],d['result']['middle'])

    def test_actual_retained_solar_wrong_scale_does_not_supply_ceiling_to_chooser(self):
        state=json.loads(Path(gpu_session.LEDGER).read_text())
        book=state['investigations']; name='solar_panel_cleaning'
        ds=[d for d in book['dossiers'][name] if d.get('finished_at','') <= '2026-12-25T19:53:46.176475+00:00']
        self.assertTrue(ds,'historical fixture missing')
        original=copy.deepcopy(ds)
        row=inv.summary(name,book['candidates'][name],ds)
        self.assertTrue(row['buyer_price_hold'])
        self.assertIsNone(row['computed']['best'])
        self.assertIsNone(row['computed'].get('ceiling_before_unknown_costs'))
        self.assertEqual(ds,original)
        # Test pricing-first on an actual still-unsearched buyer price.
        d=ds[-1]
        findings=[f for old in ds for f in old.get('findings',[])]
        targets=inv.decision_targets(d['frame'],d['model'],d['result'],findings,d['frame']['customer'],True)
        self.assertEqual(targets[0],'price_per_panel')

if __name__=='__main__': unittest.main()
