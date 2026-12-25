import unittest
import investigation as inv

class RangeQuote(unittest.TestCase):
    page={'url':'u','kind':'guide','title':'Gutter guide'}
    body='Comparison: $17 – $25 per linear foot (Gutter Helmet) $20 – $33 per linear foot (LeafGuard) $2,550 – $4,950 average total cost'
    def record(self,quote,low=20,high=33):
        return {'quote':quote,'low':low,'high':high,'what':'installed cost per linear foot','unit':'per linear foot','basis':'observed'}
    def test_actual_shape_verifies_unchanged_literal_source_context(self):
        q=self.record('$20 to $33 per linear foot (LeafGuard)')
        kept,ref=inv.admit([q],self.page,self.body)
        self.assertEqual(ref,[])
        self.assertEqual(kept[0]['quote'],'$20 - $33 per linear foot (LeafGuard)')
        self.assertEqual((kept[0]['low'],kept[0]['high']),(20,33))
    def test_no_changed_scope_or_numeric_value_or_unit(self):
        for q in ['$20 to $33 per linear foot (Gutter Helmet)','$20 to $34 per linear foot (LeafGuard)','$20 to $33 per square foot (LeafGuard)']:
            with self.subTest(quote=q):
                kept,ref=inv.admit([self.record(q)],self.page,self.body)
                self.assertFalse(kept);self.assertTrue(ref)
    def test_identical_repeated_headers_are_safe_but_distinct_spans_are_refused(self):
        q=self.record('$20 to $33 per linear foot (LeafGuard)')
        kept,ref=inv.admit([q],self.page,self.body+' '+self.body)
        self.assertEqual(len(kept),1);self.assertFalse(ref)
        kept,ref=inv.admit([q],self.page,self.body+' $20-$33 per linear foot (LeafGuard)')
        self.assertFalse(kept);self.assertTrue(ref)
    def test_short_out_of_context_snippet_remains_refused(self):
        kept,ref=inv.admit([self.record('$20 to $33')],self.page,self.body)
        self.assertFalse(kept);self.assertTrue(ref)
    def test_new_mechanical_path_does_not_call_repair(self):
        asks=[]
        def ask(step,instruction,data,limit):
            asks.append(data)
            return {'findings':[self.record('$20 to $33 per linear foot (LeafGuard)')]}
        class S:
            def read(self,page,parse):return RangeQuote.body
        note,kept,ref=inv.read_page(ask,S(),str,self.page,{},['gutter installed cost'])
        self.assertEqual(len(asks),1);self.assertEqual(note['findings'],1)
        self.assertEqual(len(kept),1);self.assertEqual(ref,[])
