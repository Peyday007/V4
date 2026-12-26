"""Synthetic categorical price fixtures; real retained replay is separate."""
import copy
import unittest
import investigation as inv


TABLE = 'Days of the Week Hours Fee Monday - Thursday Half Day $70 Monday - Thursday Full Day $100 Friday - Sunday Half Day $145 Friday - Sunday Full Day $200'


def fixture(quote=TABLE, meaning='Facility full-day rental fee (Friday-Sunday rates)', low=100, high=200):
    findings=[{'id':'r','quote':'Attendee pays $500 for one event.', 'low':500,'high':500,'what':'ticket revenue','unit':'USD per event','scope':'event','basis':'observed','source_kind':'web'},
              {'id':'c','quote':quote,'low':low,'high':high,'what':'facility rental','unit':'USD per event','scope':'published rate table','basis':'observed','source_kind':'web'}]
    model={'unit':'one event','inputs':[{'name':'revenue','role':'revenue','low':500,'high':500,'finding_ids':['r'],'meaning':'ticket revenue'},
                    {'name':'facility','role':'cost','low':low,'high':high,'finding_ids':['c'],'meaning':meaning}],
           'contribution':'revenue - facility'}
    return model,findings


class DaySlotCategoryTests(unittest.TestCase):
    def test_other_day_bound_is_hold_not_rejection(self):
        m,f=fixture();before=copy.deepcopy((m,f));r=inv.compute(m,f)
        self.assertIn('facility',r['scope_issues']);self.assertIn('200',r['scope_issues']['facility'])
        self.assertIn('facility',r['unknown']);self.assertNotIn('facility',r['known']);self.assertIsNone(r['best']);self.assertIsNone(r['worst']);self.assertEqual((m,f),before)

    def test_explicit_match_and_broad_scope_not_held(self):
        for meaning,lo,hi in (('Facility full-day rental fee for Saturday',200,200),('Facility half-day rental fee for Thursday',70,70),('Facility full-day rental fee for Monday-Sunday',100,200),('Facility full-day rental fee',100,200)):
            with self.subTest(meaning=meaning):
                m,f=fixture(meaning=meaning,low=lo,high=hi);r=inv.compute(m,f)
                self.assertFalse(r.get('scope_issues'));self.assertEqual(r['known']['facility'],[lo,hi])

    def test_alternate_table_nonalphabetic_order_and_single_day(self):
        t='Days of the Week Hours Fee Saturday Full Day $325 Sunday Full Day $300 Saturday Half Day $180 Sunday Half Day $160'
        m,f=fixture(t,meaning='Saturday full day rental fee',low=180,high=325);r=inv.compute(m,f)
        self.assertIn('facility',r['scope_issues']);self.assertIn('325',r['scope_issues']['facility'])

    def test_distinct_explicit_matching_category_support_is_not_discarded(self):
        m,f=fixture()
        alternative=dict(f[-1],id='c2',quote=TABLE.replace('Friday - Sunday Full Day $200','Friday - Sunday Full Day $100'))
        f.append(alternative);m['inputs'][-1]['finding_ids'].append('c2')
        r=inv.compute(m,f)
        self.assertFalse(r.get('scope_issues'))
        self.assertEqual(r['known']['facility'],[100,200])

    def test_unknown_selectors_and_partial_ambiguous_tables_no_specific_diagnosis(self):
        for t,meaning in ((TABLE,'Facility full-day rental fee for Friday or Monday'),(TABLE+' Example elsewhere $100','Saturday full-day rental fee'),(TABLE.replace('Friday - Sunday Full Day $200','Friday - Sunday Full Day $200 Friday Full Day $100'),'Saturday full-day rental fee')):
            with self.subTest(quote=t,meaning=meaning):
                m,f=fixture(t,meaning=meaning);r=inv.compute(m,f)
                self.assertFalse(r.get('scope_issues'))

    def test_unrelated_arithmetic_error_does_not_hide_categorical_summary_hold(self):
        m,f=fixture();m['contribution']='revenue - facility / 365'
        m['inputs'].append({'name':'other_cost','role':'cost','low':None,'high':None,'finding_ids':[],'meaning':'unpriced independent cost'})
        m['contribution']+=' - other_cost'
        d={'frame':{'customer':'attendee','job':'Saturday full-day event'},'model':m,'economic_profile':'transaction_specific','findings':f,'result':None,'reason':'no arithmetic','verdict':'OPEN'}
        with self.assertRaises(ValueError): inv.compute(m,f)
        r=inv.summary('fixture',{'buyer':'attendee'},[d])
        self.assertEqual(r['verdict'],'OPEN');self.assertIn('facility',r['scope_hold']);self.assertIn('other_cost',r['computed']['unknown']);self.assertIsNone(r['computed']['best'])

if __name__=='__main__':unittest.main()
