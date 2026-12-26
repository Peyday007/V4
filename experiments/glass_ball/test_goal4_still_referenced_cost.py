"""Controlled regression of omitted but still additive unknown costs."""
import copy
import unittest
import investigation as inv

class StillReferencedCost(unittest.TestCase):
    def setUp(self):
        self.model={'inputs':[
            {'name':'revenue','role':'revenue','low':None,'high':None,'finding_ids':[]},
            {'name':'delivery_cost','role':'cost','low':None,'high':None,'finding_ids':[]},
            {'name':'disposal_cost','role':'assumption','low':30,'high':60,'finding_ids':[],'meaning':'Unverified disposal estimate.'}],
            'revenue':'revenue','direct_costs':'delivery_cost + disposal_cost',
            'covers':{'disposal':['disposal_cost'],'fulfillment':['delivery_cost']}}
        self.delta={'input_remove':['disposal_cost'],'cover_updates':{'disposal':'included in labour'},
                    'input_updates':[{'name':'delivery_cost','meaning':'Revised delivery scope'}]}
    def project(self, standing=True):
        before=copy.deepcopy((self.model,self.delta))
        merged=inv.apply_model_patch(self.model,self.delta)
        corrected,receipts=inv.preserve_still_referenced_cost(self.model,self.delta,merged,standing)
        self.assertEqual(before,(self.model,self.delta))
        return merged,corrected,receipts
    def test_explicit_unpriced_term_and_other_updates(self):
        merged,fixed,notes=self.project()
        self.assertEqual(len(notes),1)
        self.assertEqual(fixed['covers']['disposal'],['disposal_cost'])
        self.assertEqual(fixed['inputs'][-1]['name'],'disposal_cost')
        self.assertIsNone(fixed['inputs'][-1]['low'])
        self.assertIsNone(fixed['inputs'][-1]['high'])
        self.assertEqual(fixed['inputs'][-1]['finding_ids'],[])
        self.assertEqual(notes[0]['prior_input']['low'],30)
        self.assertEqual(notes[0]['proposed_coverage'],'included in labour')
        self.assertFalse(notes[0]['scope_verified'])
        self.assertEqual(fixed['inputs'][:-1],merged['inputs'])
        self.assertEqual(fixed['direct_costs'],merged['direct_costs'])
    def test_unsupported_role_or_citation_not_rewritten(self):
        for role,ids in [('quantity',[]),('rate',[]),('cost',['actual-finding']),('choice',[])]:
            self.model['inputs'][-1].update(role=role,finding_ids=ids)
            a,b,n=self.project()
            self.assertEqual((a,[]),(b,n))
    def test_changed_formula_and_replacement_not_rewritten(self):
        for fields in [{'direct_costs':'delivery_cost'}, {'direct_costs':'delivery_cost - disposal_cost'},{'revenue':'revenue + disposal_cost'}]:
            self.delta['set']=fields
            a,b,n=self.project()
            self.assertEqual((a,[]),(b,n))
        self.delta.pop('set')
        self.delta['input_updates'].append({'name':'disposal_cost','low':0,'high':0,'role':'cost'})
        a,b,n=self.project()
        self.assertEqual((a,[]),(b,n))
    def test_other_coverage_changes_and_ambiguous_term_not_rewritten(self):
        self.delta['cover_updates']['disposal']=['delivery_cost']
        a,b,n=self.project()
        self.assertEqual((a,[]),(b,n))
        self.delta['cover_updates']['disposal']='included in labour'
        self.model['direct_costs']='delivery_cost + disposal_cost * revenue'
        a,b,n=self.project()
        self.assertEqual((a,[]),(b,n))
    def test_capacity_limit_preserved(self):
        self.model['inputs'] += [{'name':f'other_{i}','role':'cost','low':None,'high':None,'finding_ids':[]} for i in range(12)]
        a,b,n=self.project()
        self.assertEqual((a,[]),(b,n))
