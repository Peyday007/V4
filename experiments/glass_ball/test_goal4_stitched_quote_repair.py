"""Controlled repair-prompt routing. No new admissions or model inference."""
import unittest
import investigation as inv

PAGE={'url':'https://example.invalid/terms','kind':'web','title':'Fixture'}
BODY=("The customer pays the operator after each completed service. The operator is billed 30% of last week's completed services. "
      "There is no upfront payment or subscription fee. " + " Other separate policy terms apply."*25 +
      "After twelve months this customer no longer incurs an acquisition fee.")
QUOTE=("The customer pays the operator after each completed service. The operator is billed 30% of last week's completed services. "
       "… After twelve months this customer no longer incurs an acquisition fee.")
def row(quote=QUOTE,low=.3,high=.3):
    return {'what':'fee claim', 'quote':quote,'low':low,'high':high,'basis':'observed','unit':'fraction per service',
            'scope':'fixture service', 'supports':'cash_timing'}

class StitchedQuoteRepair(unittest.TestCase):
    def test_refused_stitch_gets_literal_separate_spans_not_admitted(self):
        calls=[]
        first={'findings':[row()]}
        def ask(step,instruction,packet,tokens):
            calls.append((instruction,packet,tokens))
            # Same faulty retry remains refused; prove routing not admission.
            return first
        class Src:
            def read(self,p,parse):return BODY
        note,kept,refused=inv.read_page(ask,Src(),None,PAGE,{'job':'service'},['fee timing'])
        self.assertEqual(len(calls),2)
        self.assertEqual(calls[1][2],1400)
        self.assertTrue(refused);self.assertEqual(kept,[])
        repair=calls[1][1]['literal_repair_spans']
        self.assertEqual(repair[0]['refused_quote_index'],0)
        self.assertTrue(any('30%' in x for x in repair[0]['spans']))
        self.assertTrue(all(x in inv.flat(BODY) for x in repair[0]['spans']))
        self.assertTrue(all('…' not in x for x in repair[0]['spans']))
        self.assertIn('not finding',calls[1][0].lower())

    def test_only_actual_literal_fragments_no_contiguity_or_semantic_bypass(self):
        refused=[{'why':'the page does not contain the quote','quote':
                 'Fabricated fee is 99% of all services … '+QUOTE.split('…')[1]}]
        a=inv.literal_repair_spans(refused,BODY,BODY)
        self.assertEqual(a[0]['spans'],['After twelve months this customer no longer incurs an acquisition fee.'])
        self.assertEqual(inv.literal_repair_spans(refused,BODY,'Fabricated fee is 99% of all services'),[])
        self.assertEqual(inv.literal_repair_spans([dict(refused[0],why='the quote does not state the figure')],BODY,BODY),[])
        self.assertEqual(inv.literal_repair_spans([dict(refused[0],quote='Exact words do not include an ellipsis')],BODY,BODY),[])
        self.assertEqual(inv.literal_repair_spans([dict(refused[0],quote='Fabricated fee is 99% of all services … no fee')],BODY,BODY),[])

    def test_valid_original_and_empty_result_never_get_repair(self):
        # Exact positive, then valid empty extraction: one request each.
        exact="The operator is billed 30% of last week's completed services."
        for reply in ({'findings':[row(exact)]},{'findings':[]}):
            calls=[]
            def ask(step,ins,p,t):calls.append(p);return reply
            class Src:
                def read(self,p,parse):return BODY
            _,kept,refused=inv.read_page(ask,Src(),None,PAGE,{'job':'service'},['fee'])
            self.assertEqual(len(calls),1);self.assertNotIn('literal_repair_spans',calls[0])
            self.assertEqual(refused,[])
            self.assertEqual(len(kept),len(reply['findings']))
