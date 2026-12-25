"""Captured run 51836815409 read 106/retry 107; controlled negatives."""
import copy
import unittest
import investigation as inv

PAGE={'url':'https://www.lawnandlandscape.com/product/ll-kap-it-sprinkler-riser/','title':'Captured page','kind':'web'}
QUOTE='Kap-It has a One Year warranty against manufacturer defects.'
ROW={'what':'warranty period','quote':QUOTE,'low':1,'high':1,'unit':'year',
     'scope':'applies to purchasers of the Kap-It riser product','basis':'observed','supports':'liability'}

class Source:
    def __init__(self,text):self.text=text
    def read(self,*args):return self.text

def run(module=inv,rows=None,text=QUOTE):
    calls=[]
    def ask(*args):
        calls.append(args)
        return {'findings':copy.deepcopy(rows if rows is not None else [ROW])} if len(calls)==1 else {'findings':[]}
    note,kept,refused=module.read_page(ask,Source(text),None,PAGE,{},['What warranty is stated?'])
    return calls,note,kept,refused

class WarrantyWord(unittest.TestCase):
    def test_actual_literal_is_retained_without_retry_and_without_financial_number(self):
        self.assertFalse(inv.admit([ROW],PAGE,QUOTE)[0])
        calls,note,kept,refused=run()
        self.assertEqual(len(calls),1)
        self.assertEqual(len(kept),0)
        literal=note['literal_warranty_recovery']['pending_source_context']
        self.assertIsNone(literal['low']);self.assertIsNone(literal['high'])
        self.assertEqual(literal['quote'],QUOTE);self.assertFalse(literal['admitted'])
        self.assertEqual(note['literal_warranty_recovery']['duration'],{'value':1,'unit':'year'})
        self.assertEqual(note['literal_warranty_recovery']['original_refused_output'],ROW)
        self.assertEqual(refused[0]['why'],'the quote does not state the figure')

    def test_nonmatching_terms_and_other_refusals_keep_retry(self):
        for row,text in [
            (dict(ROW,low=2,high=2),QUOTE),(dict(ROW,unit='USD'),QUOTE),
            (dict(ROW,basis='projection'),QUOTE),(dict(ROW,supports='economics'),QUOTE),
            (dict(ROW,quote='Kap-It does not have a One Year warranty against manufacturer defects.'),'Kap-It does not have a One Year warranty against manufacturer defects.'),
            (dict(ROW,quote='Kap-It has up to a One Year warranty against manufacturer defects.'),'Kap-It has up to a One Year warranty against manufacturer defects.'),
            (ROW,'It is not true that '+QUOTE),
            (ROW,QUOTE.replace('manufacturer','material')),
            (ROW,QUOTE+' '+QUOTE),
        ]:
            with self.subTest(row=row,text=text):
                c,n,k,r=run(rows=[row],text=text)
                self.assertEqual(len(c),2);self.assertNotIn('literal_warranty_recovery',n)
        c,n,k,r=run(rows=[ROW,dict(ROW,low=2,high=2)])
        self.assertEqual(len(c),2);self.assertFalse(k)

    def test_other_exact_word_duration_retained_without_unit_conversion(self):
        q='Product-2 has a Two Year warranty against manufacturer defects.'
        # A digit in product name could pass old general gate; use word-only name.
        q=q.replace('Product-2','Product')
        row=dict(ROW,quote=q,low=2,high=2)
        c,n,k,r=run(rows=[row],text=q)
        self.assertEqual(len(c),1);self.assertEqual(n['literal_warranty_recovery']['duration'],{'value':2,'unit':'year'})
        self.assertFalse(k);self.assertEqual(n['literal_warranty_recovery']['quote'],q)

if __name__=='__main__':unittest.main()
