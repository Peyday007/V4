"""Deterministic representation/diagnostic only; no commercial waiver or authority."""
import copy
import unittest
import investigation as inv

class GeneralCoverageShape(unittest.TestCase):
    def setUp(self):
        self.model={'inputs':[{'name':'fee','role':'cost'}],'direct_costs':'fee',
            'covers':{part:['fee'] for part in inv.GENERAL_PARTS}}
        self.findings=[{'id':'exact-source'}]
    def test_singleton_exact_object_is_equivalent_to_direct_object(self):
        reason={'reason':'No separate administrative cost stated','finding_ids':['exact-source']}
        self.model['covers']['obligations']=[reason]
        original=copy.deepcopy(self.model)
        fixed,receipt=inv.normalize_general_coverage_shape(self.model,self.findings)
        self.assertEqual(fixed['covers']['obligations'],reason)
        self.assertEqual(receipt,[{'category':'obligations','original':[reason]}])
        self.assertEqual(self.model,original)
        self.assertIsNone(inv.uncovered_general(fixed,self.findings))
        direct=copy.deepcopy(self.model); direct['covers']['obligations']=reason
        self.assertEqual(fixed,direct)
    def test_ambiguity_and_unadmitted_ids_are_not_unwrapped(self):
        for v in ([{'reason':'not a certain obligation','finding_ids':[]}],
                  [{'reason':'not a certain obligation','finding_ids':['unknown']}],
                  [{'reason':'not a certain obligation','finding_ids':['exact-source']},'fee'],
                  [{'reason':'not a certain obligation','finding_ids':['exact-source'],'extra':True}],
                  [{'reason':'not a certain obligation','finding_ids':[{}]}]):
            with self.subTest(v=v):
                self.model['covers']['obligations']=v
                fixed,receipt=inv.normalize_general_coverage_shape(self.model,self.findings)
                self.assertEqual(fixed,self.model);self.assertFalse(receipt)
                self.assertIn('obligations',inv.uncovered_general(fixed,self.findings))
    def test_all_malformed_categories_diagnosed_not_type_error(self):
        self.model['covers']['acquisition']=[{'reason':'none','finding_ids':[]}]
        self.model['covers']['payment']={'reason':'unknown fees not applicable','finding_ids':[{}]}
        self.model['covers']['overhead']=[[]]
        error=inv.uncovered_general(self.model,self.findings)
        for category in ('acquisition','payment','overhead'):
            self.assertIn(category,error)
        self.assertIn('list of input names',error)
    def test_valid_input_and_direct_reason_unchanged(self):
        self.model['covers']['payment']={'reason':'This fee is absent','finding_ids':['exact-source']}
        fixed,recs=inv.normalize_general_coverage_shape(self.model,self.findings)
        self.assertEqual(fixed,self.model); self.assertFalse(recs)
        self.assertIsNone(inv.uncovered_general(fixed,self.findings))
        self.model['covers']['payment']=['nonexistent']
        self.assertEqual(inv.uncovered_general(self.model,self.findings),'payment: cost inputs must be used in direct_costs')

if __name__=='__main__':unittest.main()
