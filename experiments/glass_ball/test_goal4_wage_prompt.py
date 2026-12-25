import copy
import unittest

import investigation as inv

class WagePrompt(unittest.TestCase):
    def setUp(self):
        self.findings=[
        {'id':'w','source_kind':'wage','what':'hourly wage: Electricians','low':25,'high':30,'unit':'dollars per hour'},
        {'id':'w2','source_kind':'wage','what':'hourly wage: Janitors','low':17,'high':18,'unit':'dollars per hour'},
        {'id':'g','source_kind':'guide','what':'hourly electrician rate','low':75,'high':150,'unit':'dollars per hour'}]
        self.m={'inputs':[{'name':'hired_wage','low':75,'high':150,'finding_ids':['g'],'role':'cost'},
                          {'name':'helper_wage','low':15,'high':25,'finding_ids':[],'role':'cost'}],
                'direct_costs':'hired_wage * payroll_burden + helper_wage * payroll_burden'}
    def test_lists_only_actual_bls_options_not_unproven_occupation_assignment(self):
        old=copy.deepcopy(self.m)
        report=inv.wage_prompt_evidence(self.m,self.findings)
        self.assertEqual([x['id'] for x in report['retained_wage_options']],['w','w2'])
        self.assertEqual(report['retained_wage_options'][0]['low'],25)
        self.assertEqual({x['name'] for x in report['charged_wages_without_bls_citation']},{'hired_wage','helper_wage'})
        self.assertEqual(self.m,old)
        self.assertIn('NOT_OCCUPATION_MATCH',report['authority'])
    def test_does_not_label_unknown_or_unused_wage_as_a_refusal(self):
        self.m['inputs'][0].update(low=None,high=None)
        self.m['direct_costs']='hired_wage * payroll_burden'
        self.assertEqual(inv.wage_prompt_evidence(self.m,self.findings)['charged_wages_without_bls_citation'],[])
    def test_valid_wage_source_still_requires_judgment_and_preserves_all_options(self):
        self.m['inputs'][0]['finding_ids']=['w2']
        r=inv.wage_prompt_evidence(self.m,self.findings)
        self.assertEqual([x['name'] for x in r['charged_wages_without_bls_citation']],['helper_wage'])
        self.assertEqual(len(r['retained_wage_options']),2)
    def test_no_retained_wages_false_or_retrieval_unknown(self):
        r=inv.wage_prompt_evidence(self.m,[self.findings[-1]])
        self.assertEqual(r['retained_wage_options'],[])
        self.assertEqual(len(r['charged_wages_without_bls_citation']),2)
        self.assertIn('leave',inv.patch_instruction(True).lower())
        self.assertNotIn('cpu_wage_evidence',inv.patch_instruction(False))
