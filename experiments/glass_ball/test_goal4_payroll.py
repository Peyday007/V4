"""Regression controls for payroll-correction failures in paid run 51680324762."""
import copy
import unittest

import investigation as inv
from test_investigation import G, STAND, job, finding


class PayrollReplayRegression(unittest.TestCase):
    def test_unused_retained_wage_does_not_invalidate_subcontract_cost(self):
        facts = G + [finding('sub','the subcontractor charge is $400 to $500 per job',400,500)]
        subcontract = {'name':'subcontract','role':'cost','low':400,'high':500,
                       'finding_ids':['sub'],'meaning':'per-job subcontract quote'}
        model = job(direct_costs='subcontract')
        model['inputs'].append(subcontract)
        without_unused = dict(model,inputs=[row for row in model['inputs'] if row['name'] != 'hired_wage'])
        self.assertEqual(inv.compute(model,facts,standing=STAND),
                         inv.compute(without_unused,facts,standing=STAND))
        self.assertEqual(len(model['inputs']),4)  # retain context, not a deletion

    def test_exact_payroll_factor_is_code_work_not_model_repair(self):
        source = job(direct_costs='hours * hired_wage',covers={'labour':['hours','hired_wage']})
        original = copy.deepcopy(source)
        fixed, changes = inv.normalize_payroll_charge(source,G)
        self.assertEqual(source,original)
        self.assertEqual(changes,['hired_wage'])
        self.assertEqual(inv.compute(fixed,G,standing=STAND),inv.compute(job(),G,standing=STAND))
        self.assertEqual(inv.normalize_payroll_charge(fixed,G),(fixed,[]))
        # Compute remains fail-closed on a raw unnormalized formula.
        with self.assertRaisesRegex(ValueError,'payroll'):
            inv.compute(source,G,standing=STAND)

    def test_no_repair_on_ambiguous_cost_or_non_wage(self):
        for expression in ('hours / hired_wage', 'hours * (hired_wage + price)',
                           'hours*hired_wage - price','hours*hired_wage*payroll_burden',
                           'hours*hired_wage*hired_wage','hired_wage'):
            model = job(direct_costs=expression,covers={'labour':['hired_wage','hours']})
            with self.subTest(expression=expression):
                self.assertEqual(inv.normalize_payroll_charge(model,G),(model,[]))
        model = job(direct_costs='hours * hired_wage',covers={'labour':['hours','hired_wage']})
        model['inputs'][1]['finding_ids']=['g1']
        self.assertEqual(inv.normalize_payroll_charge(model,G),(model,[]))
        model=job(direct_costs='hours * hired_wage',covers={'labour':'none of our cost'})
        self.assertEqual(inv.normalize_payroll_charge(model,G),(model,[]))

    def test_does_not_load_only_one_of_multiple_wages(self):
        model = job(direct_costs='hours * hired_wage + price',covers={'labour':['hours','hired_wage']})
        model['inputs'].append(dict(model['inputs'][1],name='second_wage'))
        model['direct_costs']='hours * hired_wage + hours / second_wage'
        self.assertEqual(inv.normalize_payroll_charge(model,G),(model,[]))
