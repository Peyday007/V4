"""Regression for the coverage representation failures in V5 run 51680324762."""
import copy
import unittest

import investigation


class PatchRepresentation(unittest.TestCase):
    standing = {'costs': {'payment': [2.6, 3.3, 0.1, 0.3]}}
    model = {'revenue':'price','inputs': [{'name': 'hours', 'role': 'quantity'}], 'direct_costs': 'hours * wage',
             'covers': {'materials': ['material_cost']}}

    def normalize(self, patch, standing=True):
        return investigation.normalize_home_service_patch(
            self.model, patch, self.standing if standing else None)

    def test_automatic_metadata_is_redundant_and_no_other_change(self):
        patch = {'cover_updates': {'labour': ['hours'], 'overheads': ['over_insurance','over_payment_rate']},
                 'input_updates': [{'name':'hours','low':4,'high':5}]}
        original = copy.deepcopy(patch)
        fixed, changes = self.normalize(patch)
        self.assertEqual(patch, original)
        self.assertEqual(changes, ['overheads:automatic'])
        self.assertEqual(fixed, dict(patch, cover_updates={'labour':['hours']}))
        self.assertEqual(investigation.apply_model_patch(self.model, fixed)['inputs'][0]['low'], 4)

    def test_conflict_mixed_or_distinct_costs_remain_for_normal_refusal(self):
        for cov in ({'labor':['hours'], 'labour':['wage']}, {'insurance':['warranty_insurance']},
                    {'overheads':['over_insurance','licence_cost']}, {'travel':[]},
                    {'direct_costs':['hours']}, {'travel':'travel is free'}):
            with self.subTest(cov=cov):
                p = {'cover_updates':cov}
                self.assertEqual(self.normalize(p), (p, []))
                with self.assertRaises(ValueError):
                    investigation.apply_model_patch(self.model,p)

    def test_ambiguous_automatic_cost_is_not_dropped(self):
        p = {'cover_updates': {'insurance':['over_insurance']},
             'set': {'direct_costs':'hours * wage + over_insurance * units'}}
        self.assertEqual(self.normalize(p),(p,[]))
        with self.assertRaisesRegex(ValueError,'ambiguous'):
            investigation.normalize_automatic_charges('price',p['set']['direct_costs'])

    def test_exact_duplicate_automatic_charges(self):
        direct, removed = investigation.normalize_automatic_charges(
            'revenue_per_sqft * sqft',
            '(person_hours * wage) + revenue_per_sqft * (sqft * over_payment_rate) + over_payment_fixed + over_travel + over_insurance + over_winning_the_customer + materials')
        self.assertEqual(direct,'person_hours * wage + materials')
        self.assertEqual(len(removed),5)
        self.assertEqual(investigation.normalize_automatic_charges('price','hours * wage + materials'),
                         ('hours * wage + materials',[]))
        for gross, cost in (('price','hours * wage - over_travel'),
                            ('price','hours * wage + over_payment_rate * net'),
                            ('price + over_travel','hours * wage'),
                            ('price','over_payment_fixed')):
            with self.subTest(cost=cost):
                with self.assertRaises(ValueError):
                    investigation.normalize_automatic_charges(gross,cost)

    def test_alias_does_not_invent_missing_coverage(self):
        p = {'cover_updates': {'labor':['hours'], 'permit':[]}}
        fixed, changes = self.normalize(p)
        self.assertEqual(changes,['labor->labour'])
        self.assertEqual(fixed['cover_updates']['permit'],[])
        changed=investigation.apply_model_patch(self.model,fixed)
        self.assertIn('permit',investigation.uncovered(changed,{}))
        self.assertNotIn('labor',changed['covers'])

    def test_general_profile_not_normalized(self):
        p = {'cover_updates': {'insurance':['over_insurance']}}
        self.assertEqual(self.normalize(p,False),(p,[]))
        self.assertIn('No automatic overheads',investigation.patch_instruction(False))
        self.assertIn('labour (British spelling)',investigation.patch_instruction(True))


if __name__ == '__main__':
    unittest.main()
