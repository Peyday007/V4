"""Controlled diagnostic: input values, labels and evidence must not silently diverge."""
import unittest
import investigation

class RateMeaningTests(unittest.TestCase):
    def setUp(self):
        self.old={'name':'commission_rate','role':'rate','low':.15,'high':.15,
                  'meaning':'15% on first-time bookings under program A','finding_ids':['a']}
        self.model={'inputs':[self.old],'support':{}}
        self.delta={'input_updates':[{'name':'commission_rate','low':.10,'high':.10,'finding_ids':['b']}]}
    def test_changed_rate_and_evidence_cannot_inherit_contradictory_rate_label(self):
        with self.assertRaisesRegex(ValueError,'commission_rate.*stale percentage'):
            investigation.apply_model_patch(self.model,self.delta)
        self.assertEqual(self.model['inputs'][0],self.old)
    def test_correct_new_label_and_unrelated_inputs_allowed(self):
        self.delta['input_updates'][0]['meaning']='10% on bookings under program B'
        result=investigation.apply_model_patch(self.model,self.delta)
        self.assertEqual(result['inputs'][0]['meaning'],'10% on bookings under program B')
        self.assertEqual(result['inputs'][0]['low'],.10)
    def test_ambiguous_label_or_unchanged_rate_is_not_automatically_refused(self):
        for meaning in ('commission on referrals','15% before 10% discount','15% or other amount'):
            with self.subTest(meaning=meaning):
                model={'inputs':[dict(self.old,meaning=meaning)]}
                # Multiple explicit percentages are ambiguous; a single old value
                # with a qualification is still stale and needs correction.
                if meaning=='15% or other amount':
                    with self.assertRaises(ValueError):investigation.apply_model_patch(model,self.delta)
                else:self.assertEqual(investigation.apply_model_patch(model,self.delta)['inputs'][0]['low'],.10)
        update={'input_updates':[{'name':'commission_rate','finding_ids':['b']}]}
        self.assertEqual(investigation.apply_model_patch(self.model,update)['inputs'][0]['low'],.15)
    def test_unknowns_and_actual_non_rate_changes_still_follow_existing_path(self):
        update={'input_updates':[{'name':'commission_rate','low':None,'high':None,'finding_ids':[]}]}
        self.assertIsNone(investigation.apply_model_patch(self.model,update)['inputs'][0]['low'])
        model={'inputs':[dict(self.old,role='cost',meaning='15% reserve stated separately')]}
        self.assertEqual(investigation.apply_model_patch(model,self.delta)['inputs'][0]['low'],.10)
if __name__=='__main__':unittest.main()
