import copy
import unittest

import investigation as inv


class InputSchemaFeedback(unittest.TestCase):
    def test_all_bad_roles_and_null_are_identified_without_mutation(self):
        # Controlled model shape based on captured backflow patch failures.
        model={'inputs':[{'name':'price_per_device','role':None,'low':250,'high':350},
                         {'name':'acquisition_cost','role':'overhead','low':0,'high':50},
                         {'name':'travel_cost','role':'overhead','low':5,'high':10}]}
        before=copy.deepcopy(model)
        errors=inv.patch_input_schema_errors(model,None)
        self.assertEqual([e['name'] for e in errors],
                         ['price_per_device','acquisition_cost','travel_cost'])
        self.assertEqual(model,before)
        with self.assertRaises(ValueError):
            inv.compute(model,[])

    def test_only_same_compute_identity_rules(self):
        model={'inputs':[{'name':'a_price','role':'revenue'},
                         {'name':'A_PRICE','role':'rate_of_revenue'},
                         {'name':'conversion_2','role':'quantity'},
                         {'name':'valid_cost','role':'cost'},
                         {'name':'x','role':[]}, None]}
        errors=inv.patch_input_schema_errors(model,None)
        self.assertEqual([e['index'] for e in errors],[1,2,4,4,5])
        self.assertIn('duplicate',errors[0]['problem'])
        self.assertNotIn(3,[e['index'] for e in errors])

    def test_valid_unknown_and_alias_are_not_reclassified(self):
        model={'inputs':[{'name':'unknown_cost','role':'cost','low':None,'high':None},
                         {'name':'payment_rate','role':'rate_of_revenue'}]}
        self.assertEqual(inv.patch_input_schema_errors(model,None),[])

    def test_prompt_explicit_on_omission_and_non_evidence(self):
        for standing in (True,False):
            prompt=inv.patch_instruction(standing)
            self.assertIn('cpu_input_schema_errors',prompt)
            self.assertIn('overhead is not a role',prompt)
            self.assertIn('omit unchanged fields',prompt)
            self.assertIn('do not restore unsupported figures',prompt)
