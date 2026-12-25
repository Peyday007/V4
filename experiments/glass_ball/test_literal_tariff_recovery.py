"""Exact retained quote from run 51836815409 calls 143/151 plus synthetic controls."""
import copy
import unittest
import investigation as inv

# Verbatim retained page passage and requested decision quantity, not current
# advertised availability, actual cleared payment or a commercial conclusion.
QUOTE='Minimum charge: $30.00 includes up to 4 filters. Each additional filter: $3.75 Includes free inspection, labor and materials.'
TEXT='Service Specials HVAC filter changeout service: '+QUOTE+' Pleated filter Specials'
PAGE={'url':'https://www.commercialfilterservice.com/specials.html','kind':'web','title':'Codex identified public source'}
NEEDS=['Compare direct 12-filter all-inclusive changeout competitor versus a recurring multi-site coordination/fulfillment strategy. The advertised $30 minimum for four plus $3.75 each additional yields $60 for 12 only if exact filters and eligibility match.']
ACTUAL={'what':'price for 12-filter changeout service','quote':QUOTE,'low':60,'high':60,
        'unit':'per service visit (12 filters)','scope':'Quarterly replacement of twelve 20×20×2‑in commercial HVAC filters for a single site',
        'basis':'observed','supports':'economics',
        'commercial_dimensions':['unit_margin','operating_costs','fulfillment','supplier_access']}


class Source:
    def __init__(self,text): self.text=text
    def read(self,page,parse): return self.text


class LiteralTariffRecovery(unittest.TestCase):
    def test_actual_retained_failure_retyped_without_retry(self):
        original=copy.deepcopy(ACTUAL)
        calls=[]
        def ask(*args):
            calls.append(args)
            self.assertEqual(len(calls),1,'the exactly recoverable tariff should not trigger the bounded model retry')
            return {'findings':[original]}
        note,kept,refused=inv.read_page(ask,Source(TEXT),None,PAGE,{'job':'twelve filters'},NEEDS)
        self.assertEqual(len(calls),1)
        self.assertEqual(sorted(f['low'] for f in kept),[3.75,4,30])
        self.assertEqual([r['why'] for r in refused],['the quote does not state the figure'])
        self.assertEqual(original,ACTUAL)
        self.assertTrue(all(f['quote'] in TEXT and 'eligibility not established' in f['scope'] for f in kept))
        # Original call 151's exact two quote identities are reproduced.
        retry_rows=[dict(ACTUAL,quote='Minimum charge: $30.00 includes up to 4 filters.',low=30,high=30),
                    dict(ACTUAL,quote='Each additional filter: $3.75 Includes free inspection, labor and materials.',low=3.75,high=3.75)]
        retry,_=inv.admit(retry_rows,PAGE,TEXT)
        self.assertEqual(len(retry),2)
        self.assertLessEqual({f['id'] for f in retry},{f['id'] for f in kept})
        receipt=note['literal_tariff_recovery']
        self.assertEqual(receipt['conditional_total_USD'],'60.00')
        self.assertEqual(receipt['quantity_from_question_not_observation'],12)
        self.assertIn('NOT_MATCHED_PRICE_OR_PAYMENT',receipt['authority'])
        self.assertEqual(receipt['original_refused_output'],ACTUAL)
        self.assertTrue(all(f['low']!=60 and f['high']!=60 for f in kept))

    def test_ordinary_admission_not_relaxed(self):
        kept,refused=inv.admit([ACTUAL],PAGE,TEXT)
        self.assertEqual(kept,[])
        self.assertEqual(refused[0]['why'],'the quote does not state the figure')
        literal=dict(ACTUAL,low=30,high=30)
        self.assertEqual(len(inv.admit([literal],PAGE,TEXT)[0]),1)

    def test_wrong_amount_scope_or_question_retains_regular_retry(self):
        for row,needs in [(dict(ACTUAL,low=61,high=61),NEEDS),
                          (dict(ACTUAL,unit='per service visit (13 filters)'),NEEDS),
                          (ACTUAL,['Investigate pricing and service eligibility.']),
                          (dict(ACTUAL,basis='projection'),NEEDS)]:
            with self.subTest(row=row,needs=needs):
                calls=[]
                def ask(*args):
                    calls.append(args)
                    return {'findings':[row]} if len(calls)==1 else {'findings':[]}
                note,kept,refused=inv.read_page(ask,Source(TEXT),None,PAGE,{},needs)
                self.assertEqual(len(calls),2)
                self.assertFalse(kept)
                self.assertTrue(refused)
                self.assertNotIn('literal_tariff_recovery',note)

    def test_no_fuzzy_or_mixed_tariff_decomposition(self):
        variants=[
            ('Service Specials '+QUOTE.replace('free inspection','regular inspection'),ACTUAL),
            ('For example: '+QUOTE,ACTUAL),
            (TEXT.replace('Each additional filter','Each additional item'),
             dict(ACTUAL,quote=QUOTE.replace('Each additional filter','Each additional item'))),
            (TEXT.replace('Includes free inspection','For members only. Includes free inspection'),
             dict(ACTUAL,quote=QUOTE.replace('Includes free inspection','For members only. Includes free inspection'))),
        ]
        for text,row in variants:
            with self.subTest(text=text):
                kept,refused=inv.admit([row],PAGE,text)
                self.assertFalse(kept)
                self.assertEqual(inv.recover_literal_tariff([row],refused,PAGE,text,NEEDS),([],None))

    def test_synthetic_other_mechanism_preserves_exact_quantity_and_units(self):
        # A deliberately distinct fixture. No assumed business or provider.
        text='Minimum charge: $50 includes up to 2 widgets. Each additional widget: $3.50'
        page={'url':'https://example.com/tariff','kind':'web','title':'Fixture'}
        row=dict(ACTUAL,what='price for 5-widget bundle',unit='per bundle (5 widgets)',quote=text,low=60.5,high=60.5)
        kept,refused=inv.admit([row],page,text)
        self.assertFalse(kept)
        recovered,receipt=inv.recover_literal_tariff([row],refused,page,text,['Compare the 5-widget bundle.'])
        self.assertEqual(sorted(f['low'] for f in recovered),[2,3.5,50])
        self.assertEqual(receipt['conditional_total_USD'],'60.50')
        self.assertEqual(receipt['quantity_unit'],'widgets')
        self.assertTrue(all(f['quote'] in text for f in recovered))
