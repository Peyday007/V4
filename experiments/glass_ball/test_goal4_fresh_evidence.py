import copy
import unittest
from test_investigation import model, F, finding
import investigation as inv


class NewEvidenceFallback(unittest.TestCase):
    def setUp(self):
        self.prior = model()
        self.prior['inputs'].append({'name':'permit','role':'cost','low':None,'high':None,'finding_ids':[]})
        self.prior['contribution'] += ' - permit'
        # A loss at an earlier buyer price can have a numeric middle even with
        # an unknown cost, whereas a positive ceiling has no middle.
        self.prior['inputs'][0].update(low=0.4,high=0.7,finding_ids=['old_price'])
        self.old_facts = F + [finding('old_price','costs $0.4 to $0.7 per stall',.4,.7)]
        self.fresh = finding('new_price','costs $6 to $8 per stall',6,8)
        self.held = self.old_facts + [self.fresh]
        self.result = inv.compute(self.prior,self.held)
        self.base = {'model':self.prior,'result':self.result,'finished_at':'old'}
        self.next = copy.deepcopy(self.prior)
        self.next['inputs'][0].update(low=6,high=8,finding_ids=['new_price'])
        self.next_result = inv.compute(self.next,self.held)

    def test_preserve_source_linked_numeric_change_not_stale_loss(self):
        self.assertLess(self.result['middle'],0)
        self.assertIsNone(self.next_result['middle'])
        self.assertEqual(self.next_result['unknown'],['permit'])
        proof = inv.fresh_numeric_update(self.base,self.next,self.next_result,self.held,{'new_price'})
        self.assertEqual(proof,[{'input':'price','previous':[.4,.7],'current':[6.0,8.0],'finding_ids':['new_price']}])

    def test_unrelated_evidence_and_uncited_or_already_seen_price_do_not_override(self):
        self.assertEqual(inv.fresh_numeric_update(self.base,self.next,self.next_result,self.held,set()),[])
        self.assertEqual(inv.fresh_numeric_update(self.base,self.next,self.next_result,self.old_facts,{'new_price'}),[])
        self.assertEqual(inv.fresh_numeric_update(self.base,self.prior,self.result,self.held,{'new_price'}),[])
        self.assertEqual(inv.fresh_numeric_update(self.base,self.next,None,self.held,{'new_price'}),[])

    def test_actual_fallback_boundary_and_negative_control(self):
        m,r,receipt=inv.round_result(self.base,self.next,self.next_result,self.held,{'new_price'})
        self.assertEqual((m,r),(self.next,self.next_result))
        self.assertIn('preserved_new_evidence',receipt)
        m,r,receipt=inv.round_result(self.base,self.next,self.next_result,self.held,set())
        self.assertEqual((m,r),(self.prior,self.result))
        self.assertEqual(receipt,{'kept_the_earlier_sum':True})

    def test_dropped_or_assumed_input_is_not_a_verified_numeric_update(self):
        invalid=copy.deepcopy(self.next);invalid['inputs'][0]['high']=99
        failed=inv.compute(invalid,self.held)
        self.assertIn('price',failed['unknown'])
        self.assertEqual(inv.fresh_numeric_update(self.base,invalid,failed,self.held,{'new_price'}),[])
        assumed=copy.deepcopy(self.next_result);assumed['assumed'].append('price')
        self.assertEqual(inv.fresh_numeric_update(self.base,self.next,assumed,self.held,{'new_price'}),[])

    def test_revisit_preserves_recorded_update_only_if_still_supported(self):
        previous={'model':self.prior,'result':self.result,'finished_at':'old'}
        later={'model':self.next,'result':self.next_result,'finished_at':'new','findings':[self.fresh],
               'preserved_new_evidence':inv.fresh_numeric_update(self.base,self.next,self.next_result,self.held,{'new_price'})}
        indexed={f['id']:f for f in self.held}
        self.assertEqual(inv.best_earlier([previous,later],indexed,None)['finished_at'],'new')
        invalid=copy.deepcopy(later);invalid['preserved_new_evidence'][0]['current']=[2,3]
        self.assertEqual(inv.best_earlier([previous,invalid],indexed,None)['finished_at'],'old')

if __name__ == '__main__':
    unittest.main()
