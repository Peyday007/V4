"""Controlled representation tests; actual captured replay is separate."""
import copy
import unittest
import investigation as inv

class ExplicitUnknownCoverage(unittest.TestCase):
    def setUp(self):
        self.model = {
            'revenue': 'booking_price',
            'direct_costs': 'booking_price * payment_processing_fee_pct + acquisition_cost_per_booking + overhead_per_booking',
            'contribution': '(booking_price) - (booking_price * payment_processing_fee_pct + acquisition_cost_per_booking + overhead_per_booking)',
            'inputs': [
                {'name':'booking_price','role':'revenue','low':None,'high':None,'finding_ids':[]},
                {'name':'payment_processing_fee_pct','role':'rate','low':None,'high':None,'finding_ids':[]},
                {'name':'acquisition_cost_per_booking','role':'cost','low':None,'high':None,'finding_ids':[]},
                {'name':'overhead_per_booking','role':'cost','low':None,'high':None,'finding_ids':[]},
            ],
            'covers': {
                'acquisition': {'reason':'Acquisition cost per booking not quantified; no supporting cost evidence','finding_ids':[]},
                'payment': {'reason':'Payment processing fee percentage not disclosed; no supporting evidence','finding_ids':[]},
                'overhead': {'reason':'Overhead allocation per booking not documented; no supporting evidence','finding_ids':[]},
            },
        }

    def repair(self, model=None):
        model = self.model if model is None else model
        original = copy.deepcopy(model)
        fixed, receipts = inv.normalize_explicit_unknown_coverage(model)
        self.assertEqual(model, original)
        self.assertEqual({k:v for k,v in fixed.items() if k != 'covers'},
                         {k:v for k,v in original.items() if k != 'covers'})
        return fixed, receipts

    def test_exact_unknown_rebind_preserves_arithmetic_and_prose_receipt(self):
        fixed, receipts = self.repair()
        self.assertEqual(fixed['covers']['acquisition'], ['acquisition_cost_per_booking'])
        self.assertEqual(fixed['covers']['payment'], ['payment_processing_fee_pct'])
        self.assertEqual(fixed['covers']['overhead'], self.model['covers']['overhead'])
        self.assertEqual({r['category'] for r in receipts}, {'acquisition','payment'})
        for r in receipts:
            self.assertEqual(r['original'], self.model['covers'][r['category']])
            self.assertEqual(r['authority'], 'EXPLICIT_UNKNOWN_COST_REFERENCE_NOT_EVIDENCE')
        self.assertEqual(inv.compute(self.model, []), inv.compute(fixed, []))
        self.assertIsNone(inv.compute(fixed, []).get('middle'))
        self.assertEqual(inv.normalize_explicit_unknown_coverage(fixed), (fixed, []))

    def test_unknown_bounds_and_empty_source_explicit(self):
        for change in ({'low':0}, {'high':0}, {'role':'assumption'}, {'role':'revenue'},
                       {'finding_ids':['source']}, {'finding_ids':None}, {'name':'Acquisition_cost_per_booking'}):
            with self.subTest(change=change):
                m = copy.deepcopy(self.model)
                m['inputs'][2].update(change)
                fixed,_ = self.repair(m)
                self.assertEqual(fixed['covers']['acquisition'], m['covers']['acquisition'])
        for missing in ('low','high','finding_ids'):
            m = copy.deepcopy(self.model)
            del m['inputs'][2][missing]
            self.assertEqual(self.repair(m)[0]['covers']['acquisition'], m['covers']['acquisition'])

    def test_no_cross_category_or_waiver_interpretation(self):
        for reason in ('Payment processing fee percentage not disclosed; no supporting evidence',
                       'Acquisition cost per booking not applicable; no supporting cost evidence',
                       'Acquisition cost per booking not quantified; no fee expected',
                       'Acquisition cost per booking not quantified; no supporting cost evidence; waived'):
            m = copy.deepcopy(self.model)
            m['covers']['acquisition']['reason'] = reason
            self.assertEqual(self.repair(m)[0]['covers']['acquisition'], m['covers']['acquisition'])
        m = copy.deepcopy(self.model)
        m['covers']['acquisition']['finding_ids']=['source']
        self.assertEqual(self.repair(m)[0]['covers']['acquisition'], m['covers']['acquisition'])

    def test_formula_membership_duplicates_or_conflicting_cover_do_not_rebind(self):
        for mut in (
            lambda m: m.update(direct_costs='booking_price * payment_processing_fee_pct'),
            lambda m: m.update(revenue='booking_price + acquisition_cost_per_booking'),
            lambda m: m['inputs'].append(dict(m['inputs'][2])),
            lambda m: m['inputs'].append(dict(m['inputs'][2], name='ACQUISITION_COST_PER_BOOKING')),
            lambda m: m['covers'].update(fulfillment=['acquisition_cost_per_booking']),
            lambda m: m.update(direct_costs='broken('),
        ):
            m=copy.deepcopy(self.model);mut(m)
            self.assertEqual(self.repair(m)[0]['covers']['acquisition'],m['covers']['acquisition'])

    def test_reason_with_extra_fields_or_list_is_not_reinterpreted(self):
        for replacement in ([self.model['covers']['acquisition']],
                            dict(self.model['covers']['acquisition'],waiver=True)):
            m=copy.deepcopy(self.model)
            m['covers']['acquisition']=replacement
            self.assertEqual(self.repair(m)[0]['covers']['acquisition'],replacement)

if __name__=='__main__':unittest.main()
