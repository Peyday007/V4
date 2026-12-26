"""Actual captured model replay plus controlled dimension negative controls."""
import copy,json,unittest
from pathlib import Path
import investigation as inv

CASES=json.loads(Path(__file__).with_name('goal4_entry_capital_actual.json').read_text())['cases']

class EntryCapital(unittest.TestCase):
    def setUp(self):
        self.m=copy.deepcopy(CASES[1]['model'])
        self.f=copy.deepcopy(CASES[1]['findings'])

    def test_actual_captured_schema_refusal_repaired_only_in_arithmetic(self):
        original=copy.deepcopy(self.m)
        row=inv.nontransaction_startup_input(self.m,self.f)
        self.assertEqual(row['name'],'startup_capital')
        baseline=copy.deepcopy(self.m)
        baseline['inputs']=[r for r in baseline['inputs'] if r['name']!='startup_capital']
        self.assertEqual(inv.compute(self.m,self.f),inv.compute(baseline,self.f))
        self.assertEqual(self.m,original)
        self.assertIsNone(inv.compute(self.m,self.f).get('middle'))
        self.assertEqual(inv.startup_of(self.m,self.f,None), inv.startup_of(baseline,self.f,None))
        self.assertEqual(inv.startup_of(self.m,self.f,None)['high'],27209)
        self.assertIsNone(inv.uncovered_general(self.m,self.f))
        self.assertEqual(inv.verdict(inv.compute(self.m,self.f),inv.support_of(self.m,self.f),None,None,self.f)[0],'OPEN')

    def test_no_relaxation_for_earlier_real_coverage_refusal(self):
        earlier=CASES[0]
        self.assertTrue(inv.uncovered_general(earlier['model'],earlier['findings']))

    def test_reject_capital_in_transaction_or_ambiguous_source(self):
        for mut in (
          lambda m,f: m.update(revenue=m['revenue']+' + startup_capital'),
          lambda m,f: m.update(direct_costs=m['direct_costs']+' + startup_capital'),
          lambda m,f: m.update(contribution=m['contribution']+' + startup_capital'),
          lambda m,f: m['covers'].update(fulfillment=['startup_capital']),
          lambda m,f: m['startup'].clear(),
          lambda m,f: m['startup'].append(copy.deepcopy(m['startup'][0])),
          lambda m,f: m['startup'][0].update(high=27210),
          lambda m,f: m['startup'][0].update(finding_ids=[]),
          lambda m,f: m['inputs'].append(copy.deepcopy(next(x for x in m['inputs'] if x['name']=='startup_capital'))),
          lambda m,f: next(x for x in f if x['id']=='fb66be24ed4').update(unit='dollars per sale'),
          lambda m,f: next(x for x in f if x['id']=='fb66be24ed4').update(basis='projection'),
          lambda m,f: next(x for x in f if x['id']=='fb66be24ed4').update(quote='startup cost is unknown'),
          lambda m,f: f.append(copy.deepcopy(next(x for x in f if x['id']=='fb66be24ed4'))),
        ):
            m,f=copy.deepcopy(self.m),copy.deepcopy(self.f);mut(m,f)
            self.assertIsNone(inv.nontransaction_startup_input(m,f))
            with self.assertRaises(ValueError): inv.compute(m,f)

    def test_challenged_capital_never_silently_ignored(self):
        with self.assertRaises(ValueError): inv.compute(self.m,self.f,{'startup_capital':(1,2)})
        got=inv.stress(self.m,self.f,{'errors':[{'concerns':'startup_capital','kind':'wrong_value','low':1,'high':2}]})
        self.assertIsNone(got['middle'])
        self.assertIn('error',got)

if __name__=='__main__': unittest.main()
