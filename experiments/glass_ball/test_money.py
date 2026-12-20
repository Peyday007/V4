import unittest, copy, tempfile, json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import baseline, runtime

QUOTE="Instant Bank Payments deliver instant confirmation, faster settlement, protection from common ACH failures, and accelerated checkout."
STMT="Instant Bank Payments provide faster payment confirmation compared to ACH Direct Debit."
REVIEW={"method":"separate_model_invocation_same_model","supported":True,"relevant":True,"implication":"Faster payment confirmation improves the payment timeline.","condition":"Payment eligibility and settlement timing remain to verify.","reason":"Quote states instant confirmation directly.","condition_status":"not_independently_verified","implication_status":"analysis_not_source_evidence","provider_independence":"not established"}
def claim(q=QUOTE,s=STMT,id='source-new'):
    return {"id":id,"url":"https://docs.stripe.com/payments/link/instant-bank-payments.md","quote":q,"statement":s,"scope":"source_statement","uses":[],"retrieved_text":q,"value":None,"semantic_review":copy.deepcopy(REVIEW)}
def cycle(c,kind='money'):
    return {"id":"new","retrieved_at":"now","claims":[c],"research_kind":kind,"research_question":"What changes payment confirmation timing?"}
def state():
    return {"claims":{"old":{"id":"old","statement":"previous evidence"}},"cycles":[]}
class MoneyTest(unittest.TestCase):
    def test_local_chat_transport_rejects_external_and_wrong_model(self):
        args=SimpleNamespace(local_chat_url='https://example.com/v1/chat/completions',model='candidate')
        with patch.object(runtime,'urlopen') as call:
            with self.assertRaises(ValueError):runtime.ask(args,'system',{})
            call.assert_not_called()
        args.local_chat_url='http://127.0.0.1:8788/v1/chat/completions'
        from io import BytesIO
        class Response(BytesIO):
            def geturl(self):return args.local_chat_url
        with patch.object(runtime,'urlopen',return_value=Response(b'{"model":"unexpected","choices":[]}')):
            with self.assertRaises(ValueError):runtime.ask(args,'system',{})
        with patch.object(runtime,'urlopen',return_value=Response(b'{"model":"candidate","choices":[{"finish_reason":"length","message":{"content":"{}"}}]}')):
            with self.assertRaises(ValueError):runtime.ask(args,'system',{})
        with patch.object(runtime,'urlopen',return_value=Response(b'{"model":"candidate","choices":[{"finish_reason":"stop","message":{"content":"{\\"supported\\":true}"}}]}')):
            self.assertIs(runtime.ask(args,'system',{})['supported'],True)
    def test_admit_and_preserve(self):
        st=state(); prior=copy.deepcopy(st['claims'])
        r=baseline.run(st,cycle(claim()))
        self.assertEqual(r['money_knowledge_ids'],['source-new'])
        self.assertEqual(st['claims']['source-new']['money_dimension'],'cash_conversion')
        self.assertEqual(st['claims']['old'],prior['old'])
    def test_reject_trivia_and_leads(self):
        cases=[
          ("Payment fees can be found in our company directory.","Find payment fees in the company directory."),
          ("This permit record reports $2,500 in estimated contractor cost.","Building permit records report contractor costs."),
          ("Mail may receive deferred handling during busy periods.","Mail may receive deferred handling."),
          ("ACH Direct Debit lets you accept payments from customers with a US bank account.","Stripe allows accepting payments from US bank accounts using ACH Direct Debit."),
          ("The affiliate referral reward allows merchants to earn money.","Affiliate referral rewards provide income."),
          ("This section provides payment information and pricing.","Payment information and pricing are listed."),
        ]
        for q,s in cases:
            with self.subTest(q=q):
                st=state();r=baseline.run(st,cycle(claim(q,s)))
                self.assertFalse(r['money_knowledge_ids'])
                self.assertEqual(list(st['claims']),['old'])
    def test_question_specific_timing_field_excludes_conflicting_confirmation(self):
        source="ACH Direct Debit is a delayed notification payment method that can take up to 4 business days to receive acknowledgement of success or failure. Payment confirmation timing: Delayed Settlement timing: Up to 4 business days (T+4) Pricing: https://example.org/fees"
        self.assertEqual(runtime.source_excerpt(source,question="What is the settlement timing limit for ACH Direct Debit payments?"),"Settlement timing: Up to 4 business days (T+4)")
        wrong=claim("ACH Direct Debit is a delayed notification payment method that can take up to 4 business days to receive acknowledgement of success or failure.","ACH Direct Debit has a delayed settlement timing of up to 4 business days.")
        with self.assertRaises(ValueError):baseline.money_dimension(wrong)
    def test_payout_threshold_paraphrase_preserves_exact_condition(self):
        c=claim("Once your revenue reaches a minimum of 500 US dollars for the month, you'll receive an electronic payment","Electronic payout is triggered when monthly revenue reaches a 500 USD threshold.")
        self.assertEqual(baseline.money_dimension(c),'payment_access')
        with self.assertRaises(ValueError):baseline.money_dimension(dict(c,statement="Electronic payout is triggered when monthly revenue reaches a 600 USD threshold."))
    def test_gemma_conditional_payout_threshold_without_keyword(self):
        # Actual integrated Gemma source/statement, with an explicit mock review:
        # this is a gate regression, not a new live model qualification.
        quote="Once your revenue reaches a minimum of 500 US dollars for the month, you'll receive an electronic payment from {% data variables.product.company_short %} at the end of the following month."
        statement="Electronic payment is received at the end of the following month when revenue reaches 500 US dollars."
        c=claim(quote,statement)
        c['semantic_review'].update(implication="Electronic payment is received after the revenue threshold.",condition="Verify the merchant's monthly electronic payment eligibility.",reason="The exact evidence ties receipt to monthly revenue and next-month timing.")
        self.assertEqual(baseline.money_dimension(c),'payment_access')
        self.assertEqual(baseline.run(state(),cycle(c))['money_knowledge_ids'],['source-new'])
        c['semantic_review']['supported']=False
        self.assertFalse(baseline.run(state(),cycle(c))['money_knowledge_ids'])
        with self.assertRaises(ValueError):baseline.money_dimension(dict(c,statement=statement.replace('500','600')))
        for wrong in (statement.replace("US dollars","euros"),statement.replace("when","unless"),
                      statement.replace("revenue","balance"),statement.replace("reaches","exceeds")):
            with self.subTest(statement=wrong),self.assertRaises(ValueError):
                baseline.money_dimension(dict(c,statement=wrong))
    def test_conditional_payment_requires_shared_threshold_not_unrelated_numbers(self):
        quote="Once revenue reaches $500, the operator receives a payment. The setup fee is $25."
        good=claim(quote,"Electronic payment is received when revenue reaches $500.")
        self.assertEqual(baseline.money_dimension(good),'payment_access')
        with self.assertRaises(ValueError):baseline.money_dimension(dict(good,statement="Electronic payment is received when revenue reaches $25."))
        with self.assertRaises(ValueError):baseline.money_dimension(claim("Payment information for an example with revenue of $500 is available.","Electronic payment is received when revenue reaches $500."))
        with self.assertRaises(ValueError):baseline.money_dimension(claim("Customers receive a payment notification after ordering five items.","Electronic payment is received when revenue reaches $500."))
    def test_confirmation_paraphrase_requires_payment_context(self):
        c=claim("Unlike ACH Direct Debit, Instant Bank Payments deliver instant confirmation, faster settlement, protection from common ACH failures, and accelerated checkout.","Instant Bank Payments provide instant confirmation compared to ACH Direct Debit.")
        self.assertEqual(baseline.money_dimension(c),'cash_conversion')
        with self.assertRaises(ValueError):baseline.money_dimension(claim("Email notifications deliver instant confirmation after subscribing.","Email notifications provide instant confirmation."))
    def test_comparative_source_excerpt_prefers_complete_relation(self):
        source="Instant Bank Payments lets your customers pay with a US bank account using Link. Unlike ACH Direct Debit, Instant Bank Payments deliver instant confirmation, faster settlement, protection from common ACH failures, and accelerated checkout. ## Payment method properties - Payment confirmation Instant."
        result=runtime.source_excerpt(source,question="What instant bank payment mechanism changes payment confirmation timing compared with ACH?")
        self.assertTrue(result.startswith("Unlike ACH Direct Debit, Instant Bank Payments deliver instant confirmation"))
    def test_exact_timing_label_and_value_is_relationship(self):
        c=claim('Settlement timing: Up to 4 business days (T+4).','Settlement takes up to 4 business days.')
        self.assertEqual(baseline.money_dimension(c),'cash_conversion')
        with self.assertRaises(ValueError):baseline.money_dimension(claim('Up to 4 business days.','Settlement takes up to 4 business days.'))
    def test_reject_unquoted_statement_amount(self):
        c=claim(QUOTE,"Instant Bank Payments provide faster payment confirmation in 7 days.")
        r=baseline.run(state(),cycle(c))
        self.assertFalse(r['accepted'])
        self.assertIn('unquoted number',r['rejected'][0]['reason'])
    def test_reject_unreviewed(self):
        c=claim();c.pop('semantic_review')
        self.assertFalse(baseline.run(state(),cycle(c))['accepted'])
    def test_reject_unsupported_review(self):
        c=claim();c['semantic_review']['supported']=False
        self.assertFalse(baseline.run(state(),cycle(c))['accepted'])
    def test_reject_invented_quote(self):
        c=claim();c['retrieved_text']='unrelated'
        self.assertFalse(baseline.run(state(),cycle(c))['accepted'])
    def test_market_observation_kept_separate(self):
        st=state();c=claim("Estimated contractor cost for this permit was $2500.","Permit record reports contractor cost.",id='permit-123')
        r=baseline.run(st,cycle(c,kind=None))
        self.assertEqual(r['accepted'],['permit-123'])
        self.assertEqual(st['claims']['permit-123']['intelligence_status'],'market_observation')
        self.assertNotIn('money_knowledge_ids',r)
    def test_untyped_cannot_masquerade(self):
        st=state();c=claim();c['intelligence_status']='money_knowledge'
        baseline.run(st,cycle(c,kind=None))
        self.assertEqual(st['claims']['source-new']['intelligence_status'],'source_observation')
    def test_bad_next_question(self):
        c=claim()
        self.assertFalse(baseline.money_followup('How does the adoption of Instant Bank Payments affect the revenue of banks?',c))
        self.assertTrue(baseline.money_followup('What settlement conditions change how soon the merchant receives usable cash?',c))
    def test_runtime_review_seed_and_followup_fallback(self):
        with tempfile.TemporaryDirectory() as d:
            path=str(Path(d)/'state.json')
            args=SimpleNamespace(url='https://docs.stripe.com/instant',state=path,question=None,legacy_index=None)
            out={'claims':[{'quote':QUOTE,'statement':STMT,'value':None}]}
            review={k:v for k,v in REVIEW.items() if k not in ['method','condition_status','implication_status','provider_independence']}
            review['next_question']='How does the adoption of Instant Bank Payments affect the revenue of banks?'
            with patch.object(runtime,'retrieve',return_value=QUOTE),patch.object(runtime,'ask',side_effect=[out,review]) as a:
                r=runtime.gb2(args)
                self.assertEqual(a.call_count,2)
                self.assertEqual(len(r['money_knowledge_ids']),1)
                self.assertIn('merchant',r['next_question'])
                self.assertEqual(json.loads(Path(path).read_text())['claims'][r['accepted'][0]]['intelligence_status'],'money_knowledge')
    def test_scope_preflight_skips_reviewer(self):
        with tempfile.TemporaryDirectory() as d:
            path=str(Path(d)/'state.json')
            args=SimpleNamespace(url='https://example.com/mail',state=path,question=None,legacy_index=None)
            q='Mail may receive deferred handling during busy periods.'
            with patch.object(runtime,'retrieve',return_value=q),patch.object(runtime,'ask',return_value={'claims':[{'quote':q,'statement':'Mail may receive deferred handling.'}]}) as a:
                with self.assertRaises(ValueError):runtime.gb2(args)
                self.assertEqual(a.call_count,1)
                self.assertFalse(Path(path).exists())
if __name__=='__main__':unittest.main()
