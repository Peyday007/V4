"""Regression cases from run 51836815409, plus explicit cash/expense controls."""
import copy
import unittest
import investigation as inv

LICENSE = {'id':'fab4dc708bf','url':'https://www.servicetitan.com/licensing/septic/alabama','source_kind':'guide',
           'what':'cost to obtain a pumper or basic installer license in Alabama','basis':'observed',
           'quote':'To obtain an installer or pumper license, it costs between $500 to $850, depending on the license level.',
           'low':500,'high':850,'unit':'dollars total'}
BOND = {'id':'f2cdfea8682','url':LICENSE['url'],'source_kind':'guide','basis':'observed',
        'what':'surety bond amount required for a basic installer or pumper license in Alabama',
        'quote':'The bond is $15,000 for a Basic Installer, Pumper, Portable Restroom Operator, or Manufacturer license',
        'low':15000,'high':15000,'unit':'dollars'}
SEPTIC = [
    {'what':'pumper / installer license fee','low':500,'high':850,'finding_ids':[LICENSE['id']],
     'meaning':'Cost to obtain a basic septic-pumper license in Alabama.'},
    {'what':'surety bond for license','low':15000,'high':15000,'finding_ids':[BOND['id']],
     'meaning':'Bond required for a basic installer or pumper license in Alabama.'}]
FREIGHT = [{'what':'initial technology/platform setup','low':None,'high':None,'finding_ids':[],
            'meaning':'One-time cost to launch a brokerage – not quantified in supplied sources'}]
JUNK = [{'what':k,'low':None,'high':None,'finding_ids':[]} for k in
        ('working_capital','startup_vehicle_cost','financing_rate')]


class StartupAuthority(unittest.TestCase):
    def test_actual_septic_face_value_not_cash_expense(self):
        model = {'startup':copy.deepcopy(SEPTIC)}
        old = copy.deepcopy(model)
        x = inv.startup_of(model,[LICENSE,BOND],{'middle':100})
        self.assertEqual(model,old)
        self.assertEqual(x['raw_declarations'],SEPTIC)
        self.assertEqual(x['priced_outlay_subtotal'],{'low':500,'high':850})
        self.assertEqual(x['items'][0]['finding_ids'],[LICENSE['id']])
        self.assertEqual((x['low'],x['high']),(None,None))
        self.assertEqual(x['separate_funding_or_rate_declarations'][0]['kind'],'bond_face_or_security_not_premium_or_collateral')
        self.assertNotIn('jobs_to_recover',x)

    def test_actual_freight_and_junk_unknowns_not_zero(self):
        for d in (FREIGHT,JUNK):
            x = inv.startup_of({'startup':d},[],{'middle':100})
            self.assertEqual(x['raw_declarations'],d)
            self.assertEqual((x['low'],x['high']),(None,None))
            self.assertEqual(x['priced_outlay_subtotal'],{'low':None,'high':None})
            self.assertEqual(len(x['unresolved_declarations']),len(d))
            self.assertNotIn('jobs_to_recover',x)
        kinds = [r['kind'] for r in inv.startup_of({'startup':JUNK},[],{})['separate_funding_or_rate_declarations']]
        self.assertEqual(kinds,['working_capital_not_expense','rate_not_upfront_dollars'])

    def test_missing_empty_and_unpriced_not_zero(self):
        for m in ({}, {'startup':[]}, {'startup':None}):
            x = inv.startup_of(m,[],{'middle':100})
            self.assertEqual(x['authority'],'NO_DECLARED_STARTUP_NOT_PROOF_OF_ZERO')
            self.assertEqual((x['low'],x['high']),(None,None))
            self.assertNotIn('jobs_to_recover',x)

    def test_actual_declared_license_can_preserve_priced_context(self):
        x = inv.startup_of({'startup':SEPTIC[:1]},[LICENSE],{'middle':100})
        self.assertEqual((x['low'],x['high']),(500,850))
        self.assertEqual(x['jobs_to_recover'],[5,8.5])
        self.assertIn('NOT_COMPLETE_FUNDING',x['authority'])

    def test_face_cannot_be_relabelled_premium_but_actual_premium_counts(self):
        d = dict(SEPTIC[1],what='surety bond premium')
        self.assertIsNone(inv.startup_of({'startup':[d]},[BOND],{})['low'])
        premium = dict(BOND,id='premium',what='actual surety bond premium',
                       quote='The annual surety bond premium is $250, paid upfront.',low=250,high=250)
        d.update(low=250,high=250,finding_ids=[BOND['id'],'premium'])
        x = inv.startup_of({'startup':[d]},[BOND,premium],{})
        self.assertEqual(x['low'],250)
        self.assertEqual(x['items'][0]['finding_ids'],['premium'])
        self.assertEqual(x['raw_declarations'][0]['finding_ids'],[BOND['id'],'premium'])

    def test_even_sourced_working_capital_and_rate_not_expense(self):
        cash = dict(LICENSE,id='cash',what='working capital required',quote='Required initial working capital is $500.')
        rate = dict(LICENSE,id='rate',what='financing rate',quote='Financing rate is 10%.')
        x = inv.startup_of({'startup':[dict(JUNK[0],low=500,high=500,finding_ids=['cash']),
                                      dict(JUNK[2],low=.1,high=.1,finding_ids=['rate'])]},[cash,rate],{})
        self.assertEqual(x['items'],[])
        self.assertEqual(len(x['separate_funding_or_rate_declarations']),2)
        self.assertIsNone(x['low'])

    def test_projected_amount_does_not_become_priced_startup(self):
        projection = dict(LICENSE,basis='projection')
        x=inv.startup_of({'startup':SEPTIC[:1]},[projection],{})
        self.assertFalse(x['items'])
        self.assertIsNone(x['low'])

    def test_legacy_summary_recalculates_startup_not_mutating_ledger(self):
        d = {'frame':{'business':'septic'},'model':{'startup':copy.deepcopy(SEPTIC)},
             'findings':[LICENSE,BOND],'verdict':'OPEN','reason':'unresolved',
             'startup':{'items':SEPTIC,'low':15500,'high':15850},
             'result':{'middle':None}}
        original = copy.deepcopy(d)
        shown = inv.summary('septic',{},[d])
        self.assertEqual(d,original)
        self.assertIsNone(shown['startup']['high'])
        self.assertEqual(shown['startup']['priced_outlay_subtotal'],{'low':500,'high':850})
        self.assertEqual(shown['verdict'],'OPEN')
        self.assertIsNone(shown['computed']['middle'])
