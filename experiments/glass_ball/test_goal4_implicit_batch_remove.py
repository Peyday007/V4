"""Controlled checks for multiple read-only standing charge removals."""
import copy
import unittest
import investigation as inv
from test_investigation import STAND,G,job

class ImplicitBatchRemove(unittest.TestCase):
    def setUp(self):
        self.m=job()
        self.r=inv.compute(self.m,G,standing=STAND)
        self.p={'input_remove':['over_travel','over_insurance'],
                'input_updates':[{'name':'hours','low':None,'high':None,'finding_ids':[]}]}
        self.o=[{'concerns':'over_travel','kind':'not_evidence','low':None,'high':None,
                'what_is_wrong':'Distance remains unverified.','correction':'Obtain exact travel distance.'}]
    def call(self,standing=STAND):
        before=copy.deepcopy((self.m,self.p,self.r,self.o))
        result=inv.preserve_derived_charge_removal(self.m,self.p,self.r,self.o,standing)
        self.assertEqual(before,(self.m,self.p,self.r,self.o))
        return result
    def test_two_readonly_charges_retained_and_proposal_preserved(self):
        with self.assertRaisesRegex(ValueError,'input_remove'):
            inv.apply_model_patch(self.m,self.p)
        fixed,notes=self.call()
        self.assertEqual(fixed,dict(self.p,input_remove=[]))
        self.assertEqual([n['unapplied_removal'] for n in notes],self.p['input_remove'])
        self.assertEqual(notes[0]['objection'],self.o[0])
        self.assertIsNone(notes[1]['objection'])
        self.assertFalse(notes[1]['objection_resolved'])
        result=inv.compute(inv.apply_model_patch(self.m,fixed),G,standing=STAND)
        for n in self.p['input_remove']:
            self.assertEqual(result['known'][n],self.r['known'][n])
            self.assertEqual(result['overheads'][n],self.r['overheads'][n])
    def test_any_real_typo_mixed_or_stale_bound_keeps_atomic_refusal(self):
        for removal in [['over_travel','hours'],['over_travel','over_insurance','typo'],['over_travel','over_travel']]:
            self.p['input_remove']=removal
            self.assertEqual(self.call(),(self.p,[]))
        self.p['input_remove']=['over_travel','over_insurance']
        self.r['known']['over_insurance']=[0,0]
        self.assertEqual(self.call(),(self.p,[]))
    def test_no_challenge_no_projection_and_no_changes_to_basis(self):
        self.o=[]
        self.assertEqual(self.call(),(self.p,[]))
        self.setUp()
        self.p['set']={'lead_trade':'different'}
        self.assertEqual(self.call(),(self.p,[]))
        self.setUp()
        self.p['input_updates'].append({'name':'over_insurance','low':0,'high':0})
        self.assertEqual(self.call(),(self.p,[]))
        self.setUp()
        self.assertEqual(self.call(None),(self.p,[]))
