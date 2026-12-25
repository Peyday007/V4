"""Narrow economic-input negative controls; all invented cases are fixtures."""
import copy
import json
from pathlib import Path
import unittest
import investigation as inv


def f(id,quote,low,high=None,unit='dollars per booking',basis='observed',scope='same operator fixture'):
    return {'id':id,'quote':quote,'low':low,'high':low if high is None else high,
            'unit':unit,'basis':basis,'scope':scope,'source_kind':'web','url':'https://example.com/'+id}


def row(name,kind,value,ids,meaning='same operator fixture'):
    return {'name':name,'role':kind,'low':value,'high':value,'finding_ids':ids,'meaning':meaning}


class ScopeArithmetic(unittest.TestCase):
    def setup_case(self):
        findings=[f('p','The published booking price is $80 per booking.',80),
                  f('m','Our marketplace fee is 15% of customer payment.',.15,unit='fraction of total payment'),
                  f('c','The cost of supplies is $20 per booking.',20)]
        model={'inputs':[row('price','revenue',80,['p']),
                         row('marketplace_fee_rate','cost',.15,['m'],'fraction of payment'),
                         row('supplies','cost',20,['c'])],
               'contribution':'price * (1 - marketplace_fee_rate) - supplies'}
        return model,findings

    def test_matched_fraction_and_cash_cost_compute_without_claiming_qualification(self):
        m,fs=self.setup_case()
        self.assertEqual(inv.compute(m,fs)['middle'],48)
        m['contribution']='price - (price * marketplace_fee_rate + supplies)'
        self.assertEqual(inv.compute(m,fs)['middle'],48)
        # Hourly cash rate is not a percentage merely because of its name.
        m['inputs'][1]=row('cash_rate','cost',15,['d'],'hourly cost')
        m['contribution']='price - cash_rate - supplies'
        fs.append(f('d','Hourly cost is $15 per hour.',15,unit='dollars per hour'))
        self.assertEqual(inv.compute(m,fs)['middle'],45)

    def test_bare_fraction_even_unknown_is_a_scope_hold_not_a_money_amount(self):
        m,fs=self.setup_case()
        m['contribution']='price - marketplace_fee_rate - supplies'
        got=inv.compute(m,fs)
        self.assertIsNone(got['best'])
        self.assertIn('fraction must be combined',got['scope_issues']['marketplace_fee_rate'])
        m['inputs'][1].update(low=None,high=None,finding_ids=[])
        got=inv.compute(m,fs)
        self.assertIsNone(got['best'])
        self.assertIn('marketplace_fee_rate',got['scope_issues'])
        self.assertEqual(inv.verdict(got,{},None,{'finding_ids':['p']},fs)[0],'OPEN')

    def test_percent_points_do_not_become_fraction(self):
        m,fs=self.setup_case()
        m['inputs'][1].update(low=15,high=15)
        got=inv.compute(m,fs)
        self.assertIsNone(got['best'])
        self.assertIn('percent-point',got['scope_issues']['marketplace_fee_rate'])
        self.assertIsNone(inv.compute(m,fs,overrides={'marketplace_fee_rate':(.15,.15)})['best'])

    def test_explicit_proxy_and_projected_scenario_hold_even_if_precise(self):
        m,fs=self.setup_case()
        m['inputs'][0]['meaning']='a different provider used as proxy for this operator'
        fs[2]['basis']='projection'
        original=copy.deepcopy([m,fs])
        got=inv.compute(m,fs)
        self.assertIsNone(got['middle'])
        self.assertIsNone(got['best'])
        self.assertNotIn('ceiling_before_unknown_costs',got)
        self.assertEqual(set(got['scope_issues']),{'price','supplies'})
        self.assertEqual([m,fs],original)
        self.assertEqual(inv.verdict(got,{}, {'fatal':True},{'finding_ids':['p']},fs)[0],'OPEN')

    def test_projected_bounds_cannot_borrow_credibility_from_other_source(self):
        m,fs=self.setup_case()
        fs[2]['basis']='projection'
        fs.append(f('x','Actual supplies cost $12 per booking.',12))
        m['inputs'][2]['finding_ids'].append('x')
        self.assertIsNone(inv.compute(m,fs)['best'])
        fs[-1].update(quote='Actual supplies cost $20 per booking.',low=20,high=20)
        self.assertEqual(inv.compute(m,fs)['middle'],48)
        # With no explicit conflict established, leave ambiguous economics
        # as unknown instead of fabricating an observed cost or deciding viability.
        m['inputs'][2].update(low=None,high=None,finding_ids=[])
        got=inv.compute(m,fs)
        self.assertIn('supplies',got['unknown'])
        self.assertIsNone(got['middle'])
        self.assertEqual(got['ceiling_before_unknown_costs'],68)

    def test_actual_retained_inputs_remain_held_without_rewriting_history(self):
        import gpu_session
        ledger=json.loads(Path(gpu_session.LEDGER).read_text())
        for candidate, input_name in [('independent_service_delivery','price_per_hour'),
                                      ('freight_brokerage','payroll_overhead_per_load')]:
            findings={}
            checked=0
            for dossier in ledger['investigations']['dossiers'][candidate]:
                findings.update((f['id'],f) for f in dossier.get('findings') or [])
                model=dossier.get('model') or {}
                used=next((r for r in model.get('inputs',[]) if r.get('name')==input_name),None)
                if not dossier.get('result') or not model.get('contribution') or not used:
                    continue
                # Target only the actual historical conflict (later corrected
                # dossiers must not be artificially required to fail).
                if candidate=='independent_service_delivery':
                    conflict=inv.EXPLICIT_PRICE_PROXY.search(str(used.get('meaning','')))
                else:
                    refs=[findings[i] for i in used.get('finding_ids',[]) if i in findings]
                    conflict=refs and all(ref.get('basis')=='projection' for ref in refs)
                if not conflict:
                    continue
                got=inv.compute(model,list(findings.values()))
                self.assertIn(input_name,got['scope_issues'])
                self.assertIsNone(got['best'])
                self.assertIsNone(got['middle'])
                checked+=1
            self.assertGreater(checked,0,'actual retained conflict fixture missing')

    def test_actual_latest_summary_cannot_expose_old_unsupported_ceiling(self):
        import gpu_session
        ledger=json.loads(Path(gpu_session.LEDGER).read_text())
        book=ledger['investigations']
        for name in ('independent_service_delivery','freight_brokerage'):
            prior=book['dossiers'][name]
            # Re-evaluate retained known historical cases; do not require a
            # future dossier to retain the obsolete model or verdict.
            historical=[d for d in prior if d.get('finished_at','') <= '2026-12-25T19:53:46.176475+00:00']
            if not historical:
                continue
            before=json.dumps(historical,sort_keys=True)
            shown=inv.summary(name,book['candidates'][name],historical)
            self.assertIn('scope_hold',shown)
            self.assertEqual(shown['verdict'],'OPEN')
            self.assertIsNone(shown['computed']['best'])
            self.assertIsNone(shown['computed']['middle'])
            self.assertIsNone(shown['at_the_challengers_figures'])
            self.assertEqual(before,json.dumps(historical,sort_keys=True))
