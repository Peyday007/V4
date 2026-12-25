"""Derived standing charge removal is not an edit to the stored economic input list."""
import copy
import unittest
import investigation as inv
from test_investigation import STAND, G, job

class DerivedChargeRemove(unittest.TestCase):
    def setUp(self):
        self.model=job()
        self.result=inv.compute(self.model,G,standing=STAND)
        self.name='over_winning_the_customer'
        low,high=self.result['known'][self.name]
        self.objections=[{'concerns':self.name,'kind':'wrong_value','low':low,'high':high,
                          'what_is_wrong':'The computed cost may overlap another acquisition charge.',
                          'correction':'Remove this from the explicit inputs.'}]
        self.patch={'input_remove':[self.name],'input_updates':[{'name':'hours','low':None,'high':None,'finding_ids':[]}]}
    def project(self,standing=STAND):
        before=copy.deepcopy((self.model,self.patch,self.result,self.objections))
        got=inv.preserve_derived_charge_removal(self.model,self.patch,self.result,self.objections,standing)
        self.assertEqual(before,(self.model,self.patch,self.result,self.objections))
        return got
    def test_unapplied_removal_does_not_remove_acquisition_cost_or_stop_review(self):
        with self.assertRaisesRegex(ValueError,'input_remove'):
            inv.apply_model_patch(self.model,self.patch)
        projected,notes=self.project()
        self.assertEqual(projected,dict(self.patch,input_remove=[]))
        self.assertEqual(notes[0]['unapplied_removal'],self.name)
        self.assertEqual(notes[0]['objection'],self.objections[0])
        m=inv.apply_model_patch(self.model,projected)
        result=inv.compute(m,G,standing=STAND)
        self.assertEqual(result['known'][self.name],self.result['known'][self.name])
        self.assertEqual(result['overheads'][self.name],self.result['overheads'][self.name])
        self.assertIn('hours',result['unknown'])
    def test_real_input_or_nonautomatic_typo_not_projected(self):
        self.patch['input_remove']=['hours']
        self.assertEqual(self.project(),(self.patch,[]))
        self.patch['input_remove']=['over_customer_not_real']
        self.assertEqual(self.project(),(self.patch,[]))
        self.patch['input_remove']=[self.name,'over_customer_not_real']
        self.assertEqual(self.project(),(self.patch,[]))
        self.patch['input_remove']=[self.name]
        self.model['inputs'].append({'name':self.name,'role':'cost','low':0,'high':0})
        self.assertEqual(self.project(),(self.patch,[]))
    def test_changed_standing_basis_or_transaction_specific_not_projected(self):
        self.assertEqual(self.project(None),(self.patch,[]))
        self.result['known'][self.name]=[1,2]
        self.assertEqual(self.project(),(self.patch,[]))
    def test_do_not_silently_drop_other_semantic_changes(self):
        self.patch['set']={'lead_trade':'Painting'}
        self.assertEqual(self.project(),(self.patch,[]))
        self.patch['set']={'direct_costs':'hours * hired_wage * payroll_burden + '+self.name}
        self.assertEqual(self.project(),(self.patch,[]))
        del self.patch['set']
        self.patch['input_updates'].append({'name':self.name,'low':0,'high':0})
        self.assertEqual(self.project(),(self.patch,[]))
    def test_without_exact_unresolved_challenge_do_not_project(self):
        self.objections=[]
        self.assertEqual(self.project(),(self.patch,[]))
        self.objections=[{'concerns':self.name,'kind':'wrong_value','low':0,'high':0}]
        self.assertEqual(self.project(),(self.patch,[]))

if __name__=='__main__':unittest.main()
