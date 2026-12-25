"""Controlled capacity checks, independent of actual captured replay."""
import unittest
import investigation as inv

def model(n):
    inputs=[{'name':'revenue_price','role':'revenue','low':None,'high':None,'finding_ids':[]}]
    inputs += [{'name':f'cost_{i}','role':'cost','low':None,'high':None,'finding_ids':[]} for i in range(n-1)]
    direct=' + '.join(r['name'] for r in inputs[1:])
    return {'inputs':inputs,'revenue':'revenue_price','direct_costs':direct,'contribution':f'revenue_price - ({direct})'}

class Capacity(unittest.TestCase):
    def test_15_and_16_distinct_costs_preserved(self):
        for n in (15,16):
            m=model(n)
            out=inv.compute(m,[])
            self.assertEqual(set(out['unknown']),{r['name'] for r in m['inputs']})
            self.assertIsNone(out['best'])
            self.assertIsNone(out['worst'])
    def test_bounded_max_and_invalid_inputs_still_refused(self):
        with self.assertRaisesRegex(ValueError,'give 2 to 16 inputs'):inv.compute(model(17),[])
        bad=model(15);bad['inputs'][-1]=dict(bad['inputs'][1])
        with self.assertRaisesRegex(ValueError,'invalid or repeated input'):inv.compute(bad,[])
    def test_home_service_bound_unchanged(self):
        from test_investigation import STAND
        with self.assertRaisesRegex(ValueError,'give 2 to 14 inputs'):inv.compute(model(15),[],standing=STAND)
