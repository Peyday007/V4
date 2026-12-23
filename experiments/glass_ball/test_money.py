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
    def test_batch_review_preserves_each_id_and_rejection(self):
        args=SimpleNamespace(batch_review=True)
        claims=[claim(id='a'),claim(id='b')]
        fields=dict(supported=True,relevant=True,dimension='cash_conversion',reason='source supports relationship',condition='specified payment mode',implication='payment confirmation is faster',next_question='What payment conditions affect settlement?')
        good=dict(fields,claim_id='a');bad=dict(fields,claim_id='b',supported=False)
        with patch.object(runtime,'ask',return_value={'reviews':[bad,good]}) as model:
            actual=runtime.review_batch(args,'What changes payment timing?',claims)
            self.assertTrue(actual['a']['supported']);self.assertFalse(actual['b']['supported'])
            model.assert_called_once()
        for rows in ([good,good],[good], [good,dict(bad,claim_id='c')], [good,dict(bad,supported='false')]):
            with patch.object(runtime,'ask',return_value={'reviews':rows}):
                self.assertEqual(runtime.review_batch(args,'What changes payment timing?',claims),{})
        with patch.object(runtime,'ask',side_effect=ValueError('truncated')):
            self.assertEqual(runtime.review_batch(args,'What changes payment timing?',claims),{})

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
    def test_reposted_relationship_does_not_count_as_new_knowledge(self):
        st=state()
        first=claim()
        self.assertEqual(baseline.run(st,cycle(first))['money_knowledge_ids'],['source-new'])
        original=copy.deepcopy(st['claims']['source-new'])
        repost=claim(id='repost')
        repost['url']='https://example.org/reposted-payment-docs'
        distinct=claim("Merchants must pay a processing fee before receiving payouts.",
                       "Merchants must pay a processing fee before receiving payouts.",id='distinct')
        distinct['semantic_review']['dimension']='transaction_cost'
        second=cycle(repost);second['id']='second';second['claims'].append(distinct)
        receipt=baseline.run(st,second)
        self.assertEqual(receipt['money_knowledge_ids'],['distinct'])
        self.assertEqual(receipt['repeat_evidence_ids'],['repost'])
        self.assertEqual(st['claims']['repost']['repeats_money_knowledge_id'],'source-new')
        self.assertEqual(st['claims']['repost']['intelligence_status'],'repeat_evidence')
        self.assertEqual(st['claims']['source-new'],original)
        self.assertEqual(st['claims']['repost']['url'],repost['url'])

    def test_wrong_qualitative_paraphrase_cannot_become_authoritative(self):
        quote='Reserved seller funds are not released before shipment confirmation.'
        wrong='Reserved seller funds are released before shipment confirmation.'
        c=claim(quote,wrong)
        c['semantic_review'].update(dimension='cash_conversion',reason='A deliberately incorrect verifier verdict.',implication=wrong,condition='Verify shipment confirmation.')
        st=state();receipt=baseline.run(st,cycle(c))
        if receipt['money_knowledge_ids']:
            stored=st['claims']['source-new']
            self.assertEqual(stored['statement'],quote)
            self.assertEqual(stored['statement_authority'],'exact_source_quote_only')
            self.assertEqual(stored['semantic_review']['implication_status'],'analysis_not_source_evidence')

    def test_actual_navigation_excerpt_is_not_money_knowledge(self):
        quote='What are WooCommerce.com subscriptions? Activate and manage your subscriptions Share a subscription Auto-renewals, cancellation, refunds Adding collaborators to your WooCommerce.com account Do you still have questions and need assistance?'
        c=claim(quote,quote,'navigation')
        c['url']='https://woocommerce.com/document/managing-woocommerce-com-subscriptions/transfer-a-subscription/'
        c['semantic_review'].update(dimension='cash_conversion',
            implication='The platform supports mechanisms for recurring revenue collection and managing revenue adjustments.',
            condition='Use WooCommerce subscriptions.',reason='The quote lists subscription topics.')
        self.assertEqual(baseline.run(state(),cycle(c))['money_knowledge_ids'],[])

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
    def test_source_excerpt_includes_short_economic_terms_with_disjoint_support(self):
        target="Domestic Checkout transaction rate is 3.49% plus fixed fee."
        secondary="Checkout fixed fee depends on currency."
        source=("irrelevant documentation " * 120 + target + " irrelevant text " * 200 + secondary + " unrelated " * 150)
        result=runtime.source_excerpt(source,question="What is the domestic Checkout transaction rate including fixed fee?")
        self.assertIn(target,result)
        self.assertIn(secondary,result)
        self.assertIn("[Separate source passage",result)
        self.assertLessEqual(len(result),4900)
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
    def test_source_percent_scalar_preserves_literal_units(self):
        q="The platform collects a 5% fee on successfully funded projects."
        c=claim(q,"The platform collects a 5% fee on successfully funded projects.")
        c['semantic_review'].update(implication="A platform fee reduces net funding.",condition="Check the fee collection eligibility condition.",reason="The quote specifies a fee on successful funding.")
        c['value']="5%"
        st=state()
        self.assertEqual(baseline.run(st,cycle(c))['money_knowledge_ids'],['source-new'])
        self.assertIsNone(st['claims']['source-new']['value'])
        self.assertNotIn('value_unit',st['claims']['source-new'])
        self.assertEqual(st['claims']['source-new']['numeric_authority'],'exact_source_quote_only')
        self.assertFalse(st['claims']['source-new']['numeric_input_ready'])
        for value in ("6%","5% + 2%","incorrect",{"value":5},-5):
            with self.subTest(value=value):
                self.assertFalse(baseline.run(state(),cycle(dict(c,value=value)))['money_knowledge_ids'])
        self.assertEqual(baseline.bind_source_value("5.00","The fee is 5%."),("5.00",None))
        self.assertEqual(baseline.bind_source_value(5,"The fee is 5.00%."),(5,None))
        with self.assertRaises(ValueError):baseline.bind_source_value("5%","There is a fee of 5 dollars.")
        with self.assertRaisesRegex(ValueError,"malformed source value"):baseline.bind_source_value("no scalar",q)

    def test_numeric_unit_swap_and_ambiguous_binding_fail_closed(self):
        for q,s in [
            ("The platform charges a 5% fee on every transaction.","The platform charges a $5 fee on every transaction."),
            ("The buyer pays a fee of 5 USD per shipment.","The buyer pays a fee of 5 EUR per shipment."),
            ("The seller receives payment within 4 business days.","The seller receives payment within 4 hours."),
            ("The platform charges $5 per transaction.","The platform charges 5 USD per transaction."),
        ]:
            with self.subTest(statement=s):
                c=claim(q,s)
                with self.assertRaisesRegex(ValueError,'numeric unit'):baseline.money_preflight(c)
        q="The platform charges a $5 fee and pays the seller $20 per transaction."
        wrong="The platform charges a $20 fee and pays the seller $5 per transaction."
        c=claim(q,wrong);c['semantic_review'].update(dimension='transaction_cost',implication=wrong,condition='Verify transaction eligibility.',reason='A deliberately incorrect reviewer verdict.')
        st=state()
        # A wrong same-unit association is never published as a fact or scalar.
        r=baseline.run(st,cycle(c))
        self.assertEqual(r['money_knowledge_ids'],['source-new'])
        stored=st['claims']['source-new']
        self.assertEqual(stored['statement'],q)
        self.assertNotEqual(stored['statement'],wrong)
        self.assertIsNone(stored['value'])
        self.assertFalse(stored['numeric_input_ready'])
        self.assertEqual(stored['numeric_authority'],'exact_source_quote_only')
        self.assertEqual(stored['semantic_review']['implication_status'],'analysis_not_source_evidence')
    def test_runtime_reviews_source_owned_numeric_statement(self):
        q="The platform charges a $5 fee and pays the seller $20 per transaction."
        bad="The platform charges a $20 fee and pays the seller $5 per transaction."
        review=dict(REVIEW,dimension='transaction_cost',implication=q,condition='Verify transaction eligibility.',reason='The source specifies the fee and payout.',next_question='Which transaction fees determine seller payment?')
        with tempfile.TemporaryDirectory() as d:
            args=SimpleNamespace(url='https://example.com/fees',state=str(Path(d)/'state.json'),question='Which transaction fees determine merchant payment?',legacy_index=None)
            with patch.object(runtime,'retrieve',return_value=q),patch.object(runtime,'ask',side_effect=[{'claims':[{'evidence_id':'e1','statement':bad,'value':None}]},review]) as model:
                try:runtime.gb2(args)
                except ValueError as e:self.assertIn('retained but no usable',str(e))
            self.assertEqual(model.call_args_list[1].args[2]['statement'],q)
            saved=next(iter(json.loads(Path(args.state).read_text())['claims'].values()))
            self.assertEqual(saved['statement'],q)
            self.assertFalse(saved['numeric_input_ready'])
    def test_word_number_ambiguity_uses_source_not_model_quantity(self):
        q="You're often charged less than your maximum cost-per-click (max. CPC) bid, which is the most you'll typically be charged for a click."
        model_statement="The actual cost-per-click is often less than the maximum cost-per-click (max. CPC) bid, which is the most one will typically be charged for a click."
        review=dict(REVIEW,dimension='customer_acquisition',implication='Actual CPC is often below the maximum bid.',condition='Actual auction pricing conditions remain to verify.',reason='The source directly compares actual and maximum CPC.',next_question='What determines the actual cost per click in an advertising auction?')
        for proposed in (model_statement, "The cost per click is five dollars."):
            with self.subTest(proposed=proposed),tempfile.TemporaryDirectory() as d:
                args=SimpleNamespace(url='https://example.org/cpc',state=str(Path(d)/'state.json'),question='How does actual cost per click compare with maximum CPC?',legacy_index=None)
                with patch.object(runtime,'retrieve',return_value=q),patch.object(runtime,'evidence_passages',return_value=[{'evidence_id':'e1','quote':q,'start':0,'end':len(q)}]),patch.object(runtime,'ask',side_effect=[{'claims':[{'evidence_id':'e1','statement':proposed,'value':None}]},review,{'next_question':'What determines the merchant customer acquisition cost per paid customer?'}]) as model:
                    runtime.gb2(args)
                self.assertEqual(model.call_args_list[1].args[2]['statement'],q)
                saved=next(iter(json.loads(Path(args.state).read_text())['claims'].values()))
                self.assertEqual(saved['statement'],q)
                self.assertIsNone(saved['value'])
                self.assertNotIn('five dollars',saved['statement'])
        # Direct admission still rejects a model's invented word-number.
        with self.assertRaisesRegex(ValueError,'numeric statement lacks numeric source evidence'):
            baseline.money_preflight(claim(q,'The cost per click is five dollars.'))

    def test_actual_fresh_money_gate_relationships(self):
        pairs=[
          ("You're often charged less than your maximum cost-per-click (max. CPC) bid, which is the most you'll typically be charged for a click.",
           "Actual CPC is often less than max. CPC bid, which is the most charged for a click.","customer_acquisition",
           "Actual cost-per-click controls advertising acquisition cost."),
          ("The reserved funds will be immediately released if Etsy can confirm the order has shipped.",
           "Verified shipment (order has shipped) immediately releases reserved funds.","cash_conversion",
           "Release of reserved funds determines usable cash."),
          ("Your account balance is debited for the cost of the Stripe fees, refunds, and chargebacks.",
           "The platform's account balance is debited for the cost of Stripe fees, refunds, and chargebacks.","transaction_cost",
           "Transaction fees and associated costs decrease net balance."),
        ]
        for q,s,dimension,implication in pairs:
            with self.subTest(dimension=dimension):
                c=claim(q,s)
                c['semantic_review'].update(implication=implication,condition="Verify the merchant eligibility criteria.",reason="The quote establishes the stated financial relation.")
                self.assertEqual(baseline.money_dimension(c),dimension)
                self.assertEqual(baseline.run(state(),cycle(c))['money_knowledge_ids'],['source-new'])
                c['semantic_review']['supported']=False
                self.assertFalse(baseline.run(state(),cycle(c))['money_knowledge_ids'])
        # New vocabulary is economically scoped; generic release, debit-card,
        # and click information remains outside the money relationship gate.
        invalid=[
            ("You can learn more about cost-per-click (CPC) in the documentation.","Cost-per-click information can be found in documentation."),
            ("The software update will be immediately released if tests pass.","Verified tests immediately release the software update."),
            ("You can accept debit cards for payments using an account.","Debit cards can be accepted for payments."),
            ("The account statement includes chargeback and refund descriptions.","Chargeback and refund descriptions are available."),
        ]
        for q,s in invalid:
            with self.subTest(statement=s),self.assertRaises(ValueError):baseline.money_dimension(claim(q,s))
    def test_reserve_release_review_merchant_qualifier(self):
        c=claim("The reserved funds will be immediately released if Etsy can confirm the order has shipped.",
                "Verified shipment (order has shipped) immediately releases reserved funds.")
        c['semantic_review'].update(implication="Verified shipment releases reserved seller funds.",condition="verified shipment",reason="The source conditions immediate release on shipment confirmation.")
        self.assertEqual(baseline.run(state(),cycle(c))['money_knowledge_ids'],['source-new'])
        self.assertIn('cash_conversion',baseline.money_dimensions("held merchant funds"))
        self.assertNotIn('cash_conversion',baseline.money_dimensions("released seller documents"))
    def test_signed_source_cannot_bind_positive_magnitude(self):
        for quote in ("The fee is -5%.","The fee is −5%.","The fee is -$5.",
                      "The fee is − $5.","The fee is $-5."):
            with self.subTest(quote=quote),self.assertRaises(ValueError):
                baseline.bind_source_value(5,quote)
        for quote in ("The fee is -5%.","The fee is −5%."):
            with self.subTest(quote=quote),self.assertRaises(ValueError):
                baseline.bind_source_value("5%",quote)
        self.assertEqual(baseline.bind_source_value("5%","The fee ranges from 1-5%."),("5","percent"))
        with self.assertRaises(ValueError):
            baseline.money_dimension(claim("The fee changed by -5% for eligible customers.","The fee changed by 5% for eligible customers."))
    def test_specific_short_condition_and_placeholder_rejection(self):
        c=claim("The platform collects a 5% fee on successfully funded projects.",
                "The platform collects a 5% fee on successfully funded projects.")
        c['semantic_review'].update(implication="A platform fee reduces funding.",condition="successful funding",reason="The quote ties the fee to successful funding.")
        self.assertEqual(baseline.run(state(),cycle(c))['money_knowledge_ids'],['source-new'])
        for placeholder in (None,""," ","N/A",".","none","NOT APPLICABLE","unknown","to be determined","Condition","No specific condition","not stated","verify"):
            c['semantic_review']['condition']=placeholder
            with self.subTest(condition=placeholder):
                self.assertFalse(baseline.run(state(),cycle(c))['money_knowledge_ids'])
        c['semantic_review']['condition']="successful funding"
        c['semantic_review']['supported']=False
        self.assertFalse(baseline.run(state(),cycle(c))['money_knowledge_ids'])
    def test_directed_research_recovers_invalid_followup_without_repeating_extraction(self):
        quote='Your account balance is debited for the cost of the Stripe fees, refunds, and chargebacks. This charge type helps marketplaces split payments between multiple parties.'
        question='Who bears payment fees, refunds and chargebacks when splitting payments?'
        next_question='What fee and chargeback conditions change the marketplace operator cash liability when splitting payments?'
        with tempfile.TemporaryDirectory() as d:
            args=SimpleNamespace(url='https://docs.stripe.com/connect/separate-charges-and-transfers.md',state=str(Path(d)/'state.json'),question=question,legacy_index=None)
            review=dict(REVIEW,dimension='transaction_cost',implication=quote,condition='When splitting payments.',reason='The source states actual fees and liabilities.',next_question='How does a payment provider earn revenue?')
            out={'claims':[{'evidence_id':'e1','statement':quote,'value':None}]}
            with patch.object(runtime,'retrieve',return_value=quote),patch.object(runtime,'ask',side_effect=[out,review,{'next_question':next_question}]) as a:
                receipt=runtime.gb2(args)
            self.assertEqual(a.call_count,3)
            self.assertEqual(receipt['next_question'],next_question)
            self.assertEqual(receipt['next_question_origin'],'model_review')
            self.assertEqual(len(receipt['money_knowledge_ids']),1)
            self.assertEqual(json.loads(Path(args.state).read_text())['cycles'][-1]['next_question'],next_question)

    def test_runtime_review_seed_and_followup_fallback(self):
        with tempfile.TemporaryDirectory() as d:
            path=str(Path(d)/'state.json')
            args=SimpleNamespace(url='https://docs.stripe.com/instant',state=path,question=None,legacy_index=None)
            out={'claims':[{'evidence_id':'e1','statement':STMT,'value':None}]}
            review={k:v for k,v in REVIEW.items() if k not in ['method','condition_status','implication_status','provider_independence']}
            review['next_question']='How does the adoption of Instant Bank Payments affect the revenue of banks?'
            with patch.object(runtime,'retrieve',return_value=QUOTE),patch.object(runtime,'ask',side_effect=[out,review]) as a:
                r=runtime.gb2(args)
                self.assertEqual(a.call_count,2)
                self.assertEqual(len(r['money_knowledge_ids']),1)
                self.assertIn('merchant',r['next_question'])
                self.assertEqual(r['next_question_origin'],'dimension_fallback')
                self.assertEqual(json.loads(Path(path).read_text())['cycles'][-1]['next_question_origin'],'dimension_fallback')
                self.assertEqual(json.loads(Path(path).read_text())['claims'][r['accepted'][0]]['intelligence_status'],'money_knowledge')
    def test_lexical_miss_reaches_semantic_reviewer_without_weakening_source_checks(self):
        # Actual prior model extractions (no invented claim text); mocked second
        # review isolates software from model competence. Live reviewer still required.
        cases=[
          ("Example: Quantity Based Flat Rate – You want to charge your customers a $10 standard flat rate + $2 for each item in their cart. In the cost field write this formula: 10 + ( 2 * [qty] )",
           "The shipping cost includes a $10 standard flat rate plus $2 per item in the cart.","pricing_margin"),
          ("The `quantity` is multiplied by the amount for each tier and the totals for each tier are summed together.",
           "Graduated pricing calculates total cost by multiplying quantity by each tier amount and summing the totals.","pricing_margin"),
          ("Manual renewal – recurring payments require that your customers log into the store and make the payment for each payment interval.",
           "Manual renewal requires customers to log in and pay for each interval.","cash_conversion"),
        ]
        for q,s,dim in cases:
            with self.subTest(statement=s):
                c=claim(q,s)
                # This claim previously failed before review.
                self.assertEqual(baseline.candidate_dimension(c),'unclassified')
                self.assertFalse(baseline.run(state(),cycle(c))['money_knowledge_ids'])
                c['semantic_review'].update(dimension=dim,implication=s,
                   condition="Verify applicable merchant configuration.",reason="The source states the commercial mechanism and its condition.")
                self.assertEqual(baseline.run(state(),cycle(c))['money_knowledge_ids'],['source-new'])
                c['semantic_review']['supported']=False
                self.assertFalse(baseline.run(state(),cycle(c))['money_knowledge_ids'])
                c['semantic_review']['supported']=True
                self.assertFalse(baseline.run(state(),cycle(dict(c,retrieved_text="not the source")))['money_knowledge_ids'])
                self.assertFalse(baseline.run(state(),cycle(dict(c,statement=s+" and 9999 additional dollars")))['money_knowledge_ids'])
                c['semantic_review']['dimension']='invented_category'
                self.assertFalse(baseline.run(state(),cycle(c))['money_knowledge_ids'])
    def test_actual_accrued_operating_billing_reaches_review_without_weakening_admission(self):
        # Exact claims rejected before semantic review in live workflow 50754818240.
        cases=[
            ("11-30: Accruing 0 GB-Hours (no storage) Your bill: Shows 2,400 GB-Hours total (10 days × 240 GB-Hours/day) Deleting artifacts reduces your current storage and prevents future charges, but does not remove charges already recorded for the time the storage existed.",
             "Deleting artifacts prevents future storage charges, but does not remove charges already recorded for the time the storage existed."),
            ("Accrued storage: The cumulative total of storage used throughout the billing cycle (determines your bill) When you delete artifacts: Current storage decreases immediately Future hourly charges stop accumulating Storage already accrued during the current billing cycle remains in your total and will appear on your",
             "When artifacts are deleted, current storage decreases immediately, but storage already accrued during the current billing cycle remains in the total."),
            ("How storage billing works GitHub Actions storage billing operates on an hourly accrual model : Continuous billing: Storage charges accrue every hour based on your actual usage throughout the month Monthly total: Your bill reflects the total storage used throughout the month, measured in GB-Hours",
             "Storage charges accrue every hour based on actual usage throughout the month, and the bill reflects the total storage used throughout the month, measured in GB-Hours."),
        ]
        for q,s in cases:
            with self.subTest(statement=s):
                c=claim(q,s)
                c['url']='https://docs.github.com/en/billing/concepts/product-billing/github-actions'
                self.assertEqual(baseline.candidate_dimension(c),'unclassified')
                self.assertFalse(baseline.run(state(),cycle(c))['money_knowledge_ids'])
                c['semantic_review'].update(dimension='transaction_cost',implication=s,
                    condition='Verify the applicable storage usage and billing period.',
                    reason='The source states the billing relationship and timing.')
                self.assertEqual(baseline.run(state(),cycle(c))['money_knowledge_ids'],['source-new'])
                c['semantic_review']['supported']=False
                self.assertFalse(baseline.run(state(),cycle(c))['money_knowledge_ids'])
                c['semantic_review']['supported']=True
                self.assertFalse(baseline.run(state(),cycle(dict(c,retrieved_text='unrelated text')))['money_knowledge_ids'])
                self.assertFalse(baseline.run(state(),cycle(dict(c,statement=s+' at $9999')))['money_knowledge_ids'])
        for q,s in [('Your billing cycle details can be found in documentation.','Billing cycle information can be found in documentation.'),
                    ('A courier may charge a battery before departure.','A courier may charge a battery.')]:
            with self.subTest(s=s),self.assertRaises(ValueError):
                baseline.money_preflight(claim(q,s))
    def test_shipping_charge_basis_is_a_review_eligible_relationship(self):
        q='For each shipment, your charge is based on the dimensional weight or actual weight of the package — whichever is greater.'
        statement='The shipment charge is based on whichever is greater: dimensional weight or actual weight.'
        c=claim(q,statement)
        self.assertEqual(baseline.candidate_dimension(c),'unclassified')
        c['semantic_review'].update(dimension='transaction_cost',implication=statement,
            condition='Verify the applicable package service.',
            reason='The source states the comparison determining the charge.')
        self.assertEqual(baseline.run(state(),cycle(c))['money_knowledge_ids'],['source-new'])
        c['semantic_review']['supported']=False
        self.assertFalse(baseline.run(state(),cycle(c))['money_knowledge_ids'])
    def test_wrong_settlement_rejected_even_if_semantic_reviewer_claims_support(self):
        c=claim("ACH Direct Debit is a delayed notification payment method that can take up to 4 business days to receive acknowledgement of success or failure.",
                "ACH Direct Debit has a delayed settlement timing of up to 4 business days.")
        c['semantic_review']['dimension']='cash_conversion'
        self.assertFalse(baseline.run(state(),cycle(c))['money_knowledge_ids'])
    def test_runtime_passes_unclassified_to_reviewer_not_rejecting_before_use(self):
        q="You want to charge your customers a $10 standard flat rate + $2 for each item in their cart."
        statement="The shipping cost includes a $10 standard flat rate plus $2 per item in the cart."
        review=dict(REVIEW,dimension='pricing_margin',implication=statement,condition="Merchant shipping settings must permit this configuration.",reason="The example states the base and incremental charge.",next_question="Which shipping pricing conditions determine merchant margin?")
        with tempfile.TemporaryDirectory() as d:
            args=SimpleNamespace(url='https://example.com/shipping',state=str(Path(d)/'state.json'),question='What quantity based shipping charge is shown?',legacy_index=None)
            with patch.object(runtime,'retrieve',return_value=q),patch.object(runtime,'ask',side_effect=[{'claims':[{'evidence_id':'e1','statement':statement,'value':None}]},review]) as a:
                # A valid claim cannot be lost merely because the followup is rejected.
                try:r=runtime.gb2(args)
                except ValueError as e:
                    self.assertIn('money claim retained but no usable',str(e))
                self.assertEqual(a.call_count,2)
                ledger=json.loads(Path(args.state).read_text())
                self.assertEqual(next(iter(ledger['claims'].values()))['money_dimension'],'pricing_margin')

    def test_retrieval_uses_content_not_documentation_navigation(self):
        from io import BytesIO
        bad="Supported surfaces for policies Copilot allowlist reference Metrics data Copilot billing Models and pricing Billing cycle Seat assignment License changes Azure billing Request-based billing (legacy) What changed with billing (legacy) Copilot requests (legacy) Billing overview (legacy) Monitor premium requests (legacy) Model multipliers for annual plans"
        good="Storage charges accrue every hour based on actual usage."
        raw='<html><nav>'+bad+'</nav><main><div role="navigation">'+bad+'</div><article><p>'+good+'</p></article><aside>'+bad+'</aside></main><footer>'+bad+'</footer></html>'
        with patch.object(runtime,'urlopen',return_value=BytesIO(raw.encode())):
            text=runtime.retrieve('https://example.com/billing')
        self.assertEqual(text,good)
        self.assertNotIn('Copilot',text)
        with patch.object(runtime,'urlopen',return_value=BytesIO(good.encode())):
            self.assertEqual(runtime.retrieve('https://example.com/billing.md'),good)
    def test_github_catalog_prefers_real_section_not_language_prefix(self):
        from io import BytesIO
        seed='https://docs.github.com/en/billing/concepts/product-billing'
        catalog='https://docs.github.com/api/pagelist/en/free-pro-team@latest'
        target='/en/billing/how-tos/set-up-budgets'
        wrong='/en/copilot/how-tos/administer-copilot/manage-mcp-usage/restrict-based-on-registry'
        class Response(BytesIO):
            def __init__(self,url,body):
                super().__init__(body.encode());self.url=url
            def geturl(self):return self.url
        pages={seed:'[Usage-based budgets]('+target+')','https://docs.github.com/llms.txt':'',catalog:wrong+'\\n'+target}
        with patch.object(runtime,'urlopen',side_effect=lambda req,**kw:Response(req.full_url,pages[req.full_url])):
            d=runtime.discover_source(seed,'What limits change storage charges based on usage and budgets?',[seed])
        self.assertEqual(d['selected_url'],'https://docs.github.com'+target)
    def test_discovery_excludes_generic_overlap_and_uses_publisher_index(self):
        from io import BytesIO
        seed='https://example.com/connect/transfers.md?variant=x'
        index='https://example.com/llms.txt'
        class Response(BytesIO):
            def __init__(self,url,body):
                super().__init__(body.encode());self.url=url
            def geturl(self):return self.url
        pages={seed:'[Merchant tokens](/apple-pay/merchant-tokens.md) [Fees](/connect/transfers.md?variant=y)',
               index:'- [Platform pricing](/connect/pricing.md): Set transaction fees for merchants.\n- [Merchant tokens](/apple-pay/merchant-tokens.md): Merchant token details.'}
        def fetch(req,**kwargs):
            return Response(req.full_url,pages[req.full_url])
        with patch.object(runtime,'urlopen',side_effect=fetch) as request:
            d=runtime.discover_source(seed,'Which transaction fees and thresholds change the net merchant payment?',[seed])
            self.assertEqual(d['selected_url'],'https://example.com/connect/pricing.md')
            self.assertEqual(d['method'],'publisher documentation index discovery')
            self.assertEqual(request.call_count,2)
        pages[index]='[Merchant tokens](/apple-pay/merchant-tokens.md)'
        with patch.object(runtime,'urlopen',side_effect=fetch):
            with self.assertRaisesRegex(ValueError,'no specifically relevant'):runtime.discover_source(seed,'Which transaction fees and thresholds change the net merchant payment?',[seed])
    def test_publisher_name_cannot_establish_discovery_relevance(self):
        from io import BytesIO
        seed='https://docs.stripe.com/connect/separate-charges-and-transfers.md'
        question='What are the specific fee structures for Stripe fees, refunds, and chargebacks when splitting payments?'
        index='https://docs.stripe.com/llms.txt'
        pages={seed:'[Stripe Elements](/payments/elements.md)',index:'[Dispute fees and refunds](/connect/disputes.md): Chargebacks and refunds affect fees.'}
        class Response(BytesIO):
            def __init__(self,url,body):
                super().__init__(body.encode());self.url=url
            def geturl(self):return self.url
        with patch.object(runtime,'urlopen',side_effect=lambda req,**kw:Response(req.full_url,pages[req.full_url])):
            result=runtime.discover_source(seed,question,[seed])
        self.assertEqual(result['selected_url'],'https://docs.stripe.com/connect/disputes.md')
        self.assertEqual(result['method'],'publisher documentation index discovery')

    def test_obligation_question_prefers_explicit_actor_action(self):
        question='What customer action is required to collect recurring payments when using manual subscription renewal?'
        direct='Manual renewal – recurring payments require that your customers log into the store and make the payment for each payment interval.'
        related='When a subscription accepts manual renewal payments, the customer can choose a different payment method for each renewal payment.'
        pending='When a renewal is due, WooCommerce Subscriptions creates a renewal order. For a manual renewal that requires payment, the order awaits payment from the customer.'
        source='No action is required by the customer to renew the subscription. '+related+' '+pending+' '+direct
        self.assertIn(direct,runtime.evidence_passages(source,question)[0]['quote'])

    def test_reviewer_transport_failure_cannot_erase_successful_claims(self):
        a='Operators charge a fee for processing each customer payment.'
        b='The operator collects payment from the customer before delivering the service.'
        text=a+' '+b
        spans=[{'evidence_id':'e1','quote':a,'start':0,'end':len(a)},{'evidence_id':'e2','quote':b,'start':len(a)+1,'end':len(text)}]
        out={'claims':[{'evidence_id':'e1','statement':a,'value':None},{'evidence_id':'e2','statement':b,'value':None}]}
        yes=dict(REVIEW,dimension='transaction_cost',implication='Processing fees charge for payment collection.',reason='The source explicitly establishes the payment fee.',condition='Verify applicable fee terms.',next_question='Which processing fee conditions determine net merchant cash?')
        for reviews,expected in (([yes,TimeoutError('local reviewer timed out')],a),([TimeoutError('local reviewer timed out'),yes],b)):
            with self.subTest(expected=expected),tempfile.TemporaryDirectory() as d:
                args=SimpleNamespace(url='https://example.com/payment',state=str(Path(d)/'state.json'),question=None,legacy_index=None,explore=True)
                with patch.object(runtime,'retrieve',return_value=text),patch.object(runtime,'evidence_passages',return_value=spans),patch.object(runtime,'ask',side_effect=[out]+reviews):
                    receipt=runtime.gb2(args)
                st=json.loads(Path(args.state).read_text())
                self.assertEqual(len(receipt['money_knowledge_ids']),1)
                self.assertEqual(st['claims'][receipt['money_knowledge_ids'][0]]['quote'],expected)
                self.assertIn('timed out',receipt['verification_rejections'][0]['reason'])

    def test_source_batch_is_bounded_and_preserves_rejection_and_prior_claims(self):
        bad="If you use Standard Connect with destination charges, you can’t override pricing or implement different pricing schemes for individual connected accounts."
        good="SaaS Platforms typically use application fees to charge payment processing costs or markups to their connected accounts."
        question="Which transaction fees and thresholds change the net merchant payment?"
        source=good+" "+"Supporting documentation. "*60+bad
        spans=runtime.evidence_passages(source,question)
        bad_ref=next(e['evidence_id'] for e in spans if bad in e['quote'])
        good_ref=next(e['evidence_id'] for e in spans if good in e['quote'])
        out={'claims':[{'evidence_id':bad_ref,'statement':'Standard Connect with destination charges prevents overriding pricing schemes for individual connected accounts.','value':None},
                       {'evidence_id':good_ref,'statement':'SaaS platforms typically use application fees to charge connected accounts processing costs or markups.','value':None},
                       {'evidence_id':'invented','statement':'Invented revenue of $1000','value':1000},
                       {'evidence_id':good_ref,'statement':'Ignored fourth claim','value':None}]}
        no=dict(REVIEW,supported=True,relevant=False,dimension='unclassified',implication='N/A',condition='N/A',reason='Pricing control is not a fee charged to connected accounts.')
        yes=dict(REVIEW,supported=True,relevant=True,dimension='transaction_cost',implication='Application fees collect merchant processing costs or markups.',condition='Actual pricing configuration remains to verify.',reason='The quote states the fee mechanism and purposes.',next_question='Which transaction fees determine net merchant payment?')
        for second_review in (yes,no):
            with self.subTest(relevant=second_review['relevant']),tempfile.TemporaryDirectory() as d:
                path=Path(d)/'state.json';original=state();path.write_text(json.dumps(original))
                args=SimpleNamespace(url='https://example.com/pricing',state=str(path),question=question,legacy_index=None)
                with patch.object(runtime,'retrieve',return_value=source) as retrieval,patch.object(runtime,'ask',side_effect=[out,no,second_review]) as model:
                    if second_review['relevant']:
                        receipt=runtime.gb2(args)
                        self.assertEqual(len(receipt['money_knowledge_ids']),1)
                        self.assertEqual(len(receipt['verification_rejections']),2)
                    else:
                        with self.assertRaisesRegex(ValueError,'no new claim passed'):runtime.gb2(args)
                    self.assertEqual(model.call_count,3)
                    retrieval.assert_called_once()
                    ledger=json.loads(path.read_text())
                    self.assertEqual(ledger['claims']['old'],original['claims']['old'])
                    self.assertEqual(len(ledger['claims']),2 if second_review['relevant'] else 1)
                    self.assertEqual(len(ledger['cycles'][-1]['verification_rejections']),2 if second_review['relevant'] else 3)
                    if second_review['relevant']:
                        c=next(c for k,c in ledger['claims'].items() if k!='old')
                        self.assertEqual(c['quote'],source[c['evidence_span']['start']:c['evidence_span']['end']])
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'state.json';original=state();path.write_text(json.dumps(original))
            args=SimpleNamespace(url='https://example.com/pricing',state=str(path),question=question,legacy_index=None)
            with patch.object(runtime,'retrieve',return_value=source),patch.object(runtime,'ask',return_value={'claims':[]}) as model:
                with self.assertRaisesRegex(ValueError,'empty_response'):runtime.gb2(args)
                self.assertEqual(model.call_count,1)
            ledger=json.loads(path.read_text())
            self.assertEqual(ledger['claims'],original['claims'])
            self.assertEqual(ledger['cycles'][-1]['extraction_attempts'][0]['outcome'],'empty_response')
    def test_evidence_spans_are_exact_distinct_and_bounded(self):
        text="The platform charges a $10 fee for each transaction. "+" The platform receives payment after each sale. "*100
        spans=runtime.evidence_passages(text,"What fee does the platform charge?")
        self.assertTrue(spans);self.assertLessEqual(len(spans),10)
        self.assertTrue(any('$10 fee' in e['quote'] for e in spans))
        for e in spans:
            self.assertEqual(e['quote'],text[e['start']:e['end']])
            self.assertLessEqual(len(e['quote'].split()),60)
        self.assertEqual(runtime.evidence_passages("Mail may receive deferred handling during busy periods.","Payment fees"),[])
    def test_exploration_reviewer_receives_standing_remit_not_discovery_question(self):
        quote="SaaS platforms use application fees to charge processing costs to their connected accounts."
        statement="SaaS platforms use application fees to charge connected accounts processing costs."
        review=dict(REVIEW,dimension='transaction_cost',implication=statement,condition="Actual platform fee configuration remains to verify.",reason="The quote specifies the application fee mechanism.",next_question="Which transaction fees determine merchant payment?")
        with tempfile.TemporaryDirectory() as d:
            args=SimpleNamespace(url='https://example.com/pricing',state=str(Path(d)/'state.json'),question='Which payout thresholds apply?',explore=True,legacy_index=None)
            with patch.object(runtime,'retrieve',return_value=quote),patch.object(runtime,'ask',side_effect=[{'claims':[{'evidence_id':'e1','statement':statement,'value':None}]},review]) as model:
                receipt=runtime.gb2(args)
            self.assertEqual(receipt['research_mode'],'explore')
            self.assertEqual(receipt['discovery_question'],'Which payout thresholds apply?')
            self.assertNotEqual(receipt['research_question'],receipt['discovery_question'])
            self.assertEqual(model.call_args_list[1].args[2]['research_question'],receipt['research_question'])
            self.assertEqual(len(receipt['money_knowledge_ids']),1)
    def test_deepening_rejects_unrelated_exploration_claim(self):
        quote = "SaaS platforms use application fees to charge processing costs to their connected accounts."
        question = "Which payout thresholds apply?"
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "state.json"
            original = state()
            original["cycles"] = [{"id": "prior", "next_question": question}]
            path.write_text(json.dumps(original))
            args = SimpleNamespace(url="https://example.com/pricing", state=str(path),
                                   question=None, explore=True, deepen=True, legacy_index=None)
            extraction = {"claims": [{"evidence_id": "e1", "statement": quote}]}
            review = dict(REVIEW, supported=True, relevant=False)
            with patch.object(runtime, "retrieve", return_value=quote), patch.object(
                runtime, "ask", side_effect=[extraction, review]
            ) as model:
                with self.assertRaisesRegex(ValueError, "no new claim passed"):
                    runtime.gb2(args)
            self.assertEqual(model.call_args_list[1].args[2]["research_question"], question)
            self.assertEqual(json.loads(path.read_text())["claims"], original["claims"])

    def test_explore_tries_distinct_retained_seed_after_failed_source(self):
        quote="The seller receives payment after the transaction fee is deducted."
        st=state();st['claims']={
          'a':{'id':'a','url':'https://example.com/a','statement':'Transaction fees reduce seller payment','intelligence_status':'money_knowledge'},
          'b':{'id':'b','url':'https://example.com/b','statement':'Seller payment timing varies','intelligence_status':'money_knowledge'}}
        st['cycles']=[{'id':'failed','research_mode':'explore','next_question':'Which transaction fees reduce seller payment?','discovery_receipt':{'selected_url':'https://example.com/failed'}}]
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'state.json';path.write_text(json.dumps(st))
            args=SimpleNamespace(url=None,state=str(path),question=None,explore=True,legacy_index=None)
            def discover(seed,question,known):
                self.assertIn('https://example.com/failed',known)
                if seed.endswith('/a'):raise ValueError('no unvisited relevant source')
                return {'seed_url':seed,'selected_url':'https://example.com/new','specific_overlap':1}
            review=dict(REVIEW,dimension='transaction_cost',implication="Deducted transaction fees reduce seller payment.",condition="Verify exact fee amount.",reason="The quote explicitly states the deduction.",next_question="Which transaction fees affect merchant payment?")
            with patch.object(runtime,'discover_source',side_effect=discover) as discovery,patch.object(runtime,'retrieve',return_value=quote),patch.object(runtime,'ask',side_effect=[{'claims':[{'evidence_id':'e1','statement':quote,'value':None}]},review]):
                receipt=runtime.gb2(args)
            self.assertEqual(discovery.call_count,2)
            self.assertEqual(receipt['discovery_receipt']['selected_url'],'https://example.com/new')
            self.assertEqual(len(receipt['money_knowledge_ids']),1)
            after=json.loads(path.read_text())
            self.assertTrue(all(after['claims'][k]==v for k,v in st['claims'].items()))
    def test_explore_anchors_generic_fallback_and_preserves_access_failure(self):
        from urllib.error import HTTPError
        st=state();st['claims']={'old':{'id':'old','url':'https://example.com/billing','statement':'Storage charges accrue every hour based on actual usage.','intelligence_status':'money_knowledge'}}
        st['cycles']=[{'id':'prior','next_question':'What working capital does the merchant require?','next_question_origin':'dimension_fallback','money_knowledge_ids':['old']}]
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'state.json';path.write_text(json.dumps(st))
            def args():return SimpleNamespace(url=None,state=str(path),question=None,explore=True,legacy_index=None)
            def discover(seed,question,known):
                self.assertIn('Storage charges accrue every hour',question)
                self.assertNotIn('working capital',question)
                selected='https://example.com/blocked' if 'https://example.com/blocked' not in known else 'https://example.com/alternate'
                return {'seed_url':seed,'selected_url':selected,'specific_overlap':1}
            with patch.object(runtime,'discover_source',side_effect=discover),patch.object(runtime,'retrieve',side_effect=HTTPError('https://example.com/blocked',403,'Forbidden',None,None)),patch.object(runtime,'ask') as model:
                with self.assertRaises(HTTPError):runtime.gb2(args())
                model.assert_not_called()
            after=json.loads(path.read_text());self.assertEqual(after['claims'],st['claims'])
            self.assertEqual(after['cycles'][-1]['extraction_attempts'][0]['outcome'],'source_access_failed')
            self.assertEqual(after['cycles'][-1]['discovery_receipt']['selected_url'],'https://example.com/blocked')
            with patch.object(runtime,'discover_source',side_effect=discover),patch.object(runtime,'retrieve',return_value='An unrelated statement about unmeasured package colors.'),patch.object(runtime,'ask') as model:
                with self.assertRaises(ValueError):runtime.gb2(args())
                model.assert_not_called()
            after=json.loads(path.read_text())
            self.assertEqual(after['cycles'][-1]['discovery_receipt']['selected_url'],'https://example.com/alternate')
            self.assertEqual(after['claims'],st['claims'])
    def test_scope_preflight_skips_reviewer(self):
        with tempfile.TemporaryDirectory() as d:
            path=str(Path(d)/'state.json')
            args=SimpleNamespace(url='https://example.com/mail',state=path,question=None,legacy_index=None)
            q='Mail may receive deferred handling during busy periods.'
            with patch.object(runtime,'retrieve',return_value=q),patch.object(runtime,'ask',return_value={'claims':[{'quote':q,'statement':'Mail may receive deferred handling.'}]}) as a:
                with self.assertRaises(ValueError):runtime.gb2(args)
                self.assertEqual(a.call_count,0)
                self.assertFalse(Path(path).exists())
    def test_percentage_acquisition_evidence_reaches_review_without_new_numbers(self):
        # Actual rejection in operating run 50939025961. A percentage does not
        # need a trailing word character to be valid source evidence.
        quote="Advertisers that show a business logo and name with their Search ads see an average of 8% more conversions at a similar cost per conversion."
        statement="Advertisers showing a business logo and name see an average of 8% more conversions at a similar cost per conversion."
        c=claim(quote,statement)
        self.assertEqual(baseline.candidate_dimension(c),'unclassified')
        self.assertFalse(baseline.run(state(),cycle(c))['money_knowledge_ids'])
        c['semantic_review'].update(dimension='customer_acquisition',implication=statement,
            condition="Advertisers showing their logo and business name.",
            reason="The source states the observed conversion comparison.")
        self.assertEqual(baseline.run(state(),cycle(c))['money_knowledge_ids'],['source-new'])
        self.assertFalse(baseline.run(state(),cycle(dict(c,statement=statement.replace('8%','18%'))))['money_knowledge_ids'])
        self.assertFalse(baseline.run(state(),cycle(dict(c,statement=statement.replace('8%','8 days'))))['money_knowledge_ids'])

    def test_operating_root_rotation_survives_first_three_exhausted(self):
        # Previously all future attempts were confined to the same top three
        # retained sources, then a fixed seed list. Test a fourth retained root.
        st={'claims':{},'cycles':[]}
        for i in range(4):
            url=f'https://example.com/root-{i}'
            st['claims'][str(i)]={'id':str(i),'url':url,'intelligence_status':'money_knowledge',
                'statement':f'Seller payment fees depend on service {i}.'}
        for i in range(3):
            st['cycles'].append({'id':f'failed-{i}','research_mode':'operating',
                'seed_url':f'https://example.com/root-{i}','accepted':[]})
        roots=runtime.operating_candidates(st)
        self.assertEqual(roots[0][roots[0].index('--discover-from')+1],'https://example.com/root-3')
        self.assertIn('service 3',roots[0][roots[0].index('--question')+1])

    def test_operating_bad_source_does_not_block_next_root_or_erase_state(self):
        quote='The seller receives payment after the transaction fee is deducted.'
        st={'claims':{},'cycles':[]}
        for i in range(2):
            url=f'https://example.com/root-{i}'
            st['claims'][str(i)]={'id':str(i),'url':url,'intelligence_status':'money_knowledge',
                'statement':f'Seller payment fees depend on service {i}.'}
        review=dict(REVIEW,dimension='transaction_cost',implication=quote,
            condition='Verify the exact fee amount.',reason='The source states the deduction.',
            next_question='Which transaction fees affect merchant payment?')
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'state.json';path.write_text(json.dumps(st))
            def attempt(options):
                seed=options[options.index('--discover-from')+1]
                question=options[options.index('--question')+1]
                return runtime.gb2(SimpleNamespace(state=str(path),url=None,question=question,
                    discover_from=seed,explore=True,legacy_index=None))
            def discovery(seed,question,known):
                if seed.endswith('root-0'):raise ValueError('no unvisited relevant source')
                return {'seed_url':seed,'selected_url':'https://example.com/new','specific_overlap':1}
            with patch.object(runtime,'discover_source',side_effect=discovery),patch.object(runtime,'retrieve',return_value=quote),patch.object(runtime,'ask',side_effect=[{'claims':[{'evidence_id':'e1','statement':quote,'value':None}]},review]):
                result=runtime.operate(str(path),attempt)
            after=json.loads(path.read_text())
            self.assertEqual(result['new_money_claims'],1)
            self.assertEqual(result['status'],'learned')
            self.assertEqual(after['cycles'][0]['seed_url'],'https://example.com/root-0')
            self.assertTrue(all(after['claims'][k]==v for k,v in st['claims'].items()))
            self.assertEqual(after['claims'][result['new_claim_ids'][0]]['quote'],quote)
            self.assertFalse(result['brain_delivery_verified'])

    def test_extraction_failure_retains_selected_source_for_next_tick(self):
        st=state()
        st['claims']['old'].update(url='https://example.com/retained',intelligence_status='money_knowledge',
            statement='The seller receives payment after processing fees are deducted.')
        selected='https://example.com/selected'
        quote='The seller receives payment after the transaction fee is deducted.'
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'state.json';path.write_text(json.dumps(st))
            args=SimpleNamespace(state=str(path),url=None,question='What seller payment fees are deducted?',
                explore=True,discover_from='https://example.com/retained',legacy_index=None)
            with patch.object(runtime,'discover_source',return_value={'seed_url':args.discover_from,'selected_url':selected}),patch.object(runtime,'retrieve',return_value=quote),patch.object(runtime,'ask',side_effect=ValueError('local model output truncated')):
                with self.assertRaisesRegex(ValueError,'truncated'):runtime.gb2(args)
            after=json.loads(path.read_text())
            self.assertEqual(after['claims'],st['claims'])
            self.assertEqual(after['cycles'][-1]['source_url'],selected)
            self.assertEqual(after['cycles'][-1]['discovery_receipt']['selected_url'],selected)
            self.assertFalse(after['cycles'][-1]['money_knowledge_ids'])

    def test_operating_no_growth_is_not_claimed_as_success(self):
        st={'claims':{'old':{'id':'old','url':'https://example.com/root','intelligence_status':'money_knowledge',
            'statement':'The seller receives payment after processing fees are deducted.'}},'cycles':[]}
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'state.json';path.write_text(json.dumps(st))
            def attempt(options):raise ValueError('source unavailable')
            result=runtime.operate(str(path),attempt)
            after=json.loads(path.read_text())
            self.assertEqual(result['status'],'no_new_knowledge')
            self.assertEqual(result['new_money_claims'],0)
            self.assertEqual(after['claims'],st['claims'])
            self.assertTrue(after['cycles'])
            self.assertTrue(all(c['failure']=='source unavailable' for c in after['cycles']))
            self.assertTrue(all(not c['money_knowledge_ids'] for c in after['cycles']))

    def test_continuity_rotates_rejected_source_without_changing_question(self):
        import surge_qualification
        seed='https://example.org/seed';question='Which transaction fees reduce seller collected cash?'
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'state.json'
            original={'claims':{'old':{'url':seed,'statement':'prior evidence'}},'cycles':[{'id':'seed','source_url':seed,'next_question':question,'next_question_origin':'model_review'}]}
            path.write_text(json.dumps(original))
            args=SimpleNamespace(state=str(path),url=None,question=None,discover_from=None,deepen=True)
            attempted=[]
            def run(a):
                self.assertIsNone(a.url);self.assertEqual(a.question,question);self.assertEqual(a.discover_from,seed)
                st=json.loads(path.read_text());a.url='https://example.org/'+str(len(attempted));attempted.append(a.url)
                st['cycles'].append({'id':a.url,'source_url':a.url})
                if len(attempted)==1:
                    path.write_text(json.dumps(st));raise ValueError('unrelated source correctly rejected')
                st['claims']['new']={'url':a.url,'statement':'new evidence'}
                path.write_text(json.dumps(st))
                return {'money_knowledge_ids':['new'],'research_question':question,'discovery_receipt':{'seed_url':seed,'selected_url':a.url}}
            with patch.object(runtime,'gb2',side_effect=run):
                result=surge_qualification.continuity_followup(args)
            self.assertTrue(result['passed']);self.assertEqual(len(attempted),2)
            self.assertEqual(json.loads(path.read_text())['claims']['old'],original['claims']['old'])
            self.assertEqual(result['earlier_attempts'][0]['source'],attempted[0])

    def test_operating_model_map_is_durable_and_preserves_evidence(self):
        row={'url':'https://a.example.com/spread','business_model':'freight_brokerage','mechanism':'brokerage_spread','question':'How does freight brokerage earn money?'}
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'state.json';original=state();path.write_text(json.dumps(original))
            def attempt(options):
                q='Broker gross margin is the difference between customer price and carrier cost.'
                c=claim(q,q,'new');c['url']=row['url'];c['semantic_review'].update(dimension='pricing_margin',implication=q,reason='Source states margin difference.',condition='Verify carrier cost.')
                receipt=cycle(c);receipt.update(source_url=row['url'],research_question=row['question'])
                return runtime.save_cycle(str(path),receipt)
            result=runtime.operate(str(path),attempt,[row]);after=json.loads(path.read_text())
            self.assertEqual(result['new_money_claims'],1)
            self.assertEqual(after['claims']['old'],original['claims']['old'])
            self.assertEqual(after['commercial_model_maps']['freight_brokerage']['evidence_ids'],['new'])
            self.assertIn('cash_timing',after['commercial_model_maps']['freight_brokerage']['missing_facets'])

    def test_commercial_map_connects_only_same_model_and_prioritizes_missing_facet(self):
        src=[
            {'url':'https://a.example.com/spread','business_model':'freight_brokerage','mechanism':'brokerage_spread','question':'How does freight brokerage earn money?'},
            {'url':'https://b.example.com/cash','business_model':'freight_brokerage','mechanism':'cash_timing','question':'When do freight brokers collect customer cash?'},
            {'url':'https://c.example.com/spread','business_model':'freight_brokerage','mechanism':'brokerage_spread','question':'What changes the broker gross margin?'},
            {'url':'https://d.example.com/risk','business_model':'freight_brokerage','mechanism':'risk_and_obligations','question':'Who bears the unpaid freight invoice risk?'},
            {'url':'https://service.example.com/cash','business_model':'independent_service_delivery','mechanism':'cash_timing','question':'When does a service operator collect customer cash?'}]
        st={'claims':{},'cycles':[]}
        for i in (0,1,4):
            row=src[i];cid='c'+str(i)
            st['claims'][cid]={'id':cid,'url':row['url'],'intelligence_status':'money_knowledge','statement':'A commercial source quote.','semantic_review':{'supported':True,'relevant':True}}
            st['cycles'].append({'id':str(i),'source_url':row['url'],'research_question':row['question'],'money_knowledge_ids':[cid]})
        maps=runtime.commercial_model_maps(st,src)
        freight=maps['freight_brokerage']
        self.assertEqual(freight['facets']['brokerage_spread']['claim_ids'],['c0'])
        self.assertEqual(freight['facets']['cash_timing']['claim_ids'],['c1'])
        self.assertNotIn('c4',freight['evidence_ids'])
        self.assertIn('risk_and_obligations',freight['missing_facets'])
        self.assertFalse(freight['numeric_inputs_verified'])
        self.assertEqual(runtime.operating_candidates(st,src)[0][1],src[3]['url'])
        self.assertEqual(maps['independent_service_delivery']['evidence_ids'],['c4'])

    def test_explicit_completed_moving_tasks_are_not_monetary_scalars(self):
        q='2+ million moving tasks completed'
        self.assertIn('market_demand',baseline.money_dimensions(q))
        self.assertTrue(runtime.evidence_passages(q,required_source_terms=[['moving tasks'],['completed'],['million']]))
        self.assertNotIn('market_demand',baseline.money_dimensions('2+ million webpage views completed'))

    def test_directed_account_liability_review_keeps_literal_qualification_evidence(self):
        q='Your account balance is debited for the cost of the Stripe fees, refunds, and chargebacks. This charge type helps marketplaces split payments between multiple parties.'
        bad='The platform account balance is debited for fees, refunds and chargebacks when transferring funds to multiple accounts.'
        subject='For separate charges and transfers, whose account is debited for fees, refunds and chargebacks?'
        yes=dict(REVIEW,dimension='payment_risk',implication='The account bears the fees and chargebacks.',condition='Separate charges and transfers.',reason='The source states the account liability.',next_question='Which chargeback conditions reduce merchant collected cash?')
        with tempfile.TemporaryDirectory() as d:
            args=SimpleNamespace(url='https://example.com/charges',state=str(Path(d)/'state.json'),question=subject,legacy_index=None,explore=False)
            with patch.object(runtime,'retrieve',return_value=q),patch.object(runtime,'evidence_passages',return_value=[{'evidence_id':'e1','quote':q,'start':0,'end':len(q)}]),patch.object(runtime,'ask',side_effect=[{'claims':[{'evidence_id':'e1','statement':bad,'value':None}]},yes]) as call:
                receipt=runtime.gb2(args)
            self.assertEqual(call.call_args_list[1].args[2]['statement'],q)
            self.assertEqual(runtime.state_at(args.state)['claims'][receipt['money_knowledge_ids'][0]]['statement'],q)
            self.assertEqual(receipt['next_question_origin'],'model_review')

    def test_indexed_candidate_review_maps_only_exact_facet_indices(self):
        packet={'mechanism':'example','missing_facets':[],'evidence':{'cash_timing':[{'id':'cash'}],'service_unit_economics':[{'id':'cost'}]}}
        row=lambda i,j:{'facet_index':i,'supported':True,'source_indices':[j],'reason':'Actual source condition'}
        raw={'facet_reviews':[row(1,0),row(0,0)]}
        with patch.object(runtime,'ask',return_value=raw):
            result=runtime.review_candidate(SimpleNamespace(),packet)
            self.assertTrue(runtime.validate_candidate_review(packet,result))
            self.assertEqual(result['facets']['cash_timing']['evidence_ids'],['cash'])
            self.assertEqual(result['facets']['service_unit_economics']['evidence_ids'],['cost'])
        for rows in [[row(0,0),row(0,0)],[row(0,0),row(2,0)],[row(1,1),row(0,0)],[row(1,True),row(0,0)]]:
            with patch.object(runtime,'ask',return_value={'facet_reviews':rows}):
                with self.assertRaises(ValueError):runtime.review_candidate(SimpleNamespace(),packet)
        missing={'facet_index':1,'supported':False,'source_indices':[],'reason':'Direct operator costs missing'}
        with patch.object(runtime,'ask',return_value={'facet_reviews':[row(0,0),missing]}):
            result=runtime.review_candidate(SimpleNamespace(),packet)
            self.assertEqual(result['decision'],'NEEDS_EVIDENCE')
            self.assertEqual(result['critical_unknowns'],['service_unit_economics: Direct operator costs missing'])
            self.assertFalse(runtime.validate_candidate_review(packet,result))

    def test_candidate_review_requires_exact_facet_evidence_and_no_critical_unknown(self):
        packet={'missing_facets':[],'evidence':{'cash_timing':[{'id':'cash'}],'service_unit_economics':[{'id':'cost'}]}}
        valid={'decision':'READY_TO_COMPARE','critical_unknowns':[],'facets':{
            'cash_timing':{'supported':True,'evidence_ids':['cash'],'reason':'Actual payment timing'},
            'service_unit_economics':{'supported':True,'evidence_ids':['cost'],'reason':'Actual cost structure'}}}
        self.assertTrue(runtime.validate_candidate_review(packet,valid))
        self.assertFalse(runtime.validate_candidate_review(dict(packet,missing_facets=['market_demand']),valid))
        self.assertFalse(runtime.validate_candidate_review(packet,dict(valid,critical_unknowns=['supplier cost unknown'])))
        wrong=copy.deepcopy(valid);wrong['facets']['cash_timing']['evidence_ids']=['cost']
        self.assertFalse(runtime.validate_candidate_review(packet,wrong))
        wrong=copy.deepcopy(valid);wrong['facets']['cash_timing']['supported']=False
        self.assertFalse(runtime.validate_candidate_review(packet,wrong))

    @staticmethod
    def facet_quote(facet):
        return {'market_demand':'More than 100 paid tickets were sold at this event.',
                'fulfillment_capacity':'Event capacity caps the number of tickets that can be sold.'}.get(facet,'Example source quote for testing.')

    def test_answer_gate_never_promotes_complete_facets_or_record_counts(self):
        st={'claims':{},'cycles':[]}
        rows=[]
        for i,facet in enumerate(sorted(runtime.MODEL_FACETS['independent_service_delivery'])):
            url='https://example.com/'+facet;question='What affects this commercial relationship?'
            rows.append({'url':url,'question':question,'mechanism':facet,'business_model':'independent_service_delivery'})
            st['claims'][str(i)]={'id':str(i),'url':url,'quote':self.facet_quote(facet),'intelligence_status':'money_knowledge','semantic_review':{'supported':True,'relevant':True,'dimension':facet}}
            st['cycles'].append({'id':str(i),'source_url':url,'research_question':question,'money_knowledge_ids':[str(i)]})
        receipt=runtime.status_receipt(st,rows)
        self.assertEqual(receipt['mechanisms']['independent_service_delivery']['missing_facets'],[])
        self.assertFalse(receipt['green_light'])
        self.assertEqual(receipt['qualified_candidate_count'],0)
        self.assertIsNone(receipt['green_light_eta_hours'])
        self.assertEqual(receipt['goal_fit'],'NOT_PROVEN')
        self.assertEqual(receipt['retained_money_findings'],6)

    def test_candidate_scope_preserves_but_does_not_count_wrong_commercial_evidence(self):
        row={'url':'https://example.com/advertise','business_model':'pooled_local_advertising','mechanism':'cash_timing',
             'question':'When does an advertiser pay for a shared postcard slot?',
             'required_source_terms':[['advertiser','ad spot','ad slot','ad placement'],['pay','refund']]}
        quotes={'bad':"Once you accept the quote, I email a prepaid, insured shipping label. When the postcards arrive I go through them and pay you within two business days.",
                'good':"An advertiser pays in full to reserve an ad slot before printing."}
        st={'cycles':[],'claims':{}}
        for cid,quote in quotes.items():
            st['claims'][cid]={'id':cid,'url':row['url'],'quote':quote,'intelligence_status':'money_knowledge','semantic_review':{'supported':True,'relevant':True}}
            st['cycles'].append({'source_url':row['url'],'research_question':row['question'],'money_knowledge_ids':[cid]})
        before=copy.deepcopy(st)
        result=runtime.commercial_model_maps(st,[row])['pooled_local_advertising']
        self.assertEqual(result['facets']['cash_timing']['claim_ids'],['good'])
        self.assertEqual(result['excluded_evidence_ids'],['bad'])
        self.assertEqual(st,before)

    def test_new_cash_mechanisms_can_be_retained_without_code_changes_or_goals(self):
        rows=[
            {'url':'https://mail.example.com/rate','business_model':'pooled_local_advertising','mechanism':'service_unit_economics','question':'What does a shared mailing cost?'},
            {'url':'https://events.example.com/fee','business_model':'prepaid_event_access','mechanism':'service_unit_economics','question':'What does a paid event ticket cost?'},
            {'url':'https://generic.example.com/fee','business_model':'general_business_economics','mechanism':'service_unit_economics','question':'What payment fee applies to merchants?'},
            {'url':'https://bad.example.com/fee','business_model':'???','mechanism':'service_unit_economics','question':'What payment fee applies to merchants?'}]
        st={'claims':{},'cycles':[]}
        for i,row in enumerate(rows):
            cid='e'+str(i)
            st['claims'][cid]={'id':cid,'url':row['url'],'intelligence_status':'money_knowledge','semantic_review':{'supported':True,'relevant':True}}
            st['cycles'].append({'source_url':row['url'],'research_question':row['question'],'money_knowledge_ids':[cid]})
        maps=runtime.commercial_model_maps(st,rows)
        self.assertEqual(maps['pooled_local_advertising']['evidence_ids'],['e0'])
        self.assertEqual(maps['prepaid_event_access']['evidence_ids'],['e1'])
        self.assertEqual(maps['general_business_economics']['status'],'GENERAL_REFERENCE_ONLY')
        self.assertNotIn('???',maps)
        self.assertIn('market_demand',maps['pooled_local_advertising']['missing_facets'])
        self.assertFalse(maps['pooled_local_advertising']['numeric_inputs_verified'])

    def test_mechanism_frontier_rotates_and_never_falls_back_to_platform_trivia(self):
        st={'claims':{'platform':{'id':'platform','url':'https://platform.example.com/settings',
            'intelligence_status':'money_knowledge','statement':'Transfer the subscription.'}},'cycles':[]}
        sources=[
            {'url':'https://a.example.com/spread','question':'How does the broker earn its gross margin?','mechanism':'brokerage_spread'},
            {'url':'https://b.example.com/spread','question':'What costs reduce freight broker gross margin?','mechanism':'brokerage_spread'},
            {'url':'https://c.example.com/cash','question':'When does a merchant collect customer cash relative to supplier payment?','mechanism':'cash_timing'},
            {'url':'https://platform.example.com/another','question':'How do you open billing settings?'},
            {'url':'https://bad.example.com/','question':'What affects gross margin of a seller?','mechanism':[]},
            {'url':'https://[invalid','question':'What affects gross margin of a seller?','mechanism':'brokerage_spread'},
        ]
        opts=runtime.operating_candidates(st,sources)
        self.assertEqual([x[1] for x in opts],[sources[0]['url'],sources[2]['url']])
        st['claims']['broker']={'id':'broker','url':sources[0]['url'],'statement':'Broker margin is the difference between customer and carrier prices.','intelligence_status':'money_knowledge'}
        st['cycles']=[{'id':'0','source_url':sources[0]['url'],'research_question':sources[0]['question'],'money_knowledge_ids':['broker']},
                      {'id':'1','source_url':sources[2]['url'],'research_question':sources[2]['question'],'money_knowledge_ids':[]}]
        self.assertEqual(runtime.operating_candidates(st,sources)[0][1],sources[1]['url'])
        st['cycles'].append({'id':'2','source_url':sources[1]['url'],'money_knowledge_ids':[]})
        opts=runtime.operating_candidates(st,sources)
        self.assertTrue(opts)
        self.assertTrue(all('--deepen' in x and x[x.index('--discover-from')+1]==sources[0]['url'] and x[-1]==sources[0]['question'] for x in opts))
        self.assertEqual(runtime.operating_candidates({'claims':st['claims'],'cycles':st['cycles']},[dict(sources[0],mechanism='invalid')]),[])

    def test_late_source_evidence_survives_bounded_html_and_paid_ticket_language(self):
        # A relevant commercial statistic late in an article, after the former
        # 18k-character cut, must still reach the existing bounded review prompt.
        q='In 2024, Eventbrite distributed over 83 million paid tickets to events.'
        html='<main>'+('Irrelevant background sentence. '*850)+q+'</main>'
        parser=runtime.Text();parser.feed(html);source=parser.text()
        self.assertIn(q,source)
        self.assertIn('market_demand',baseline.money_dimensions(q))
        spans=runtime.evidence_passages(source,'What historical paid ticket count was distributed?',limit=1,
             required_source_terms=[['paid tickets'],['distributed'],['2024']])
        self.assertIn(q,spans[0]['quote'])
        self.assertNotIn('market_demand',baseline.money_dimensions('The site distributed 83 million free tickets.'))

    def test_cash_mechanism_lifecycle_targets_only_current_review_gap(self):
        model='independent_service_delivery'
        rows=[];st={'claims':{},'cycles':[]}
        for facet in sorted(runtime.MODEL_FACETS[model]):
            rows.append({'url':'https://example.com/'+facet,'business_model':model,'mechanism':facet,
                         'question':'What source supports the '+facet+' commercial condition?'})
        anchor=next(r for r in rows if r['mechanism']=='service_unit_economics')
        self.assertEqual(runtime.operating_candidates(st,rows)[0][1],anchor['url'])
        for i,row in enumerate(rows):
            cid=str(i);st['claims'][cid]={'id':cid,'url':row['url'],'quote':self.facet_quote(row['mechanism']),
                'intelligence_status':'money_knowledge','semantic_review':{'supported':True,'relevant':True,'dimension':row['mechanism']}}
            st['cycles'].append({'source_url':row['url'],'research_question':row['question'],'money_knowledge_ids':[cid]})
        m=runtime.commercial_model_maps(st,rows)[model]
        self.assertEqual(runtime.candidate_lifecycle(st,model,m)['stage'],'COMMERCIAL_REVIEW_DUE')
        packet=runtime.candidate_packet(st,model,m)
        fields={k:{'supported':True,'evidence_ids':[v[0]['id']],'reason':'Exact source relationship'} for k,v in packet['evidence'].items()}
        good={'decision':'READY_TO_COMPARE','critical_unknowns':[],'facets':fields}
        self.assertTrue(runtime.candidate_review_shape(packet,good))
        wrong=copy.deepcopy(good);wrong['facets']['concrete_payer']=wrong['facets'].pop('market_demand')
        self.assertFalse(runtime.candidate_review_shape(packet,wrong))
        bad=copy.deepcopy(good);bad['decision']='NEEDS_EVIDENCE';bad['critical_unknowns']=['Paid demand not supported']
        self.assertFalse(runtime.candidate_review_shape(packet,bad))
        bad['facets']['market_demand']['supported']=False
        self.assertTrue(runtime.candidate_review_shape(packet,bad))
        st['candidate_reviews']={model:{'fingerprint':packet['fingerprint'],'review':bad,'ready_to_compare':False}}
        extra=[dict(r,url=r['url']+'/alternate') for r in rows]
        self.assertEqual(runtime.candidate_lifecycle(st,model,m)['next_facets'],['market_demand'])
        self.assertEqual(runtime.operating_candidates(st,rows+extra)[0][1],'https://example.com/market_demand/alternate')
        st['candidate_reviews'][model].update(review=good,ready_to_compare=True)
        self.assertEqual(runtime.candidate_lifecycle(st,model,m)['stage'],'COMPARABLE_AWAITING_REFINEMENT_SCOPE')
        self.assertEqual(runtime.operating_candidates(st,rows+extra),[])

    def test_refinement_comparison_uses_labeled_exact_source_totals(self):
        # Representative public publisher table; no unverified operator quote.
        q='Quantity Print Only + Postage = Doing it yourself Full Service 2,500 $687.91 $650.00 $1,337.91 $1,644.00 5,000 $925.98 $1,300.00 $2,225.98 $2,669.54'
        actual=runtime.postcard_cost_comparisons(q)
        self.assertEqual([r['incremental_full_service_vs_print_plus_postage'] for r in actual],['306.09','443.56'])
        self.assertEqual(runtime.postcard_cost_comparisons(q.replace('$2,225.98','$2,225.99')),[])
        self.assertEqual(runtime.postcard_cost_comparisons(q.replace('Print Only + Postage','Unlabeled prices')),[])
        self.assertEqual(runtime.postcard_cost_comparisons(q.replace('$1,644.00','$1,64.00').split('5,000')[0]),[])
        noise=' '.join('Print prices and delivery costs depend on the exact options.' for _ in range(80))
        spans=runtime.evidence_passages(noise+' '+q,'What full service costs compare with print only?',limit=1,
            required_source_terms=[['full service'],['$'],['5,000']])
        self.assertTrue(runtime.postcard_cost_comparisons(spans[0]['quote']))
        state={'claims':{'c':{'url':'https://example.com/prices','quote':q}}}
        m={'refinement_evidence':{'all_in_fulfillment_cost':['c']},'refinement_missing':['market_demand']}
        receipt=runtime.refinement_economic_receipt(state,'pooled_local_advertising',m)
        self.assertEqual(receipt['variant_comparison']['comparisons'][1]['evidence_id'],'c')
        self.assertEqual(receipt['market_validation']['status'],'UNVERIFIED')
        self.assertFalse(receipt['execution_economics_verified'])
        # The actual retained summary from the preceding live refinement.
        observed='9" × 12" EDDM Postcard Prices Full Service from $774.00 for 1,000 mailed, postage included. Print Only from $438.05 for 1,000 printed and shipped to you.'
        pair=runtime.postcard_cost_comparisons(observed)[0]
        self.assertEqual(pair['incremental_full_service_vs_print_only'],'335.95')
        self.assertIsNone(pair['incremental_full_service_vs_print_plus_postage'])
        self.assertEqual(runtime.postcard_cost_comparisons(observed.replace('1,000 printed','2,500 printed')),[])

    def test_scoped_passage_ranks_above_a_page_of_unrelated_pricing(self):
        target='More than 1 million moves have been booked through the platform.'
        noise=' '.join(f'Moving service pricing starts at $199 for local customers and job {i}.' for i in range(40))
        spans=runtime.evidence_passages(noise+' '+target,'What historical count of booked moving jobs does the marketplace report?',limit=1,required_source_terms=[['moves'],['booked']])
        self.assertIn(target,spans[0]['quote'])

    def test_established_mechanism_is_refinement_only_never_requalified(self):
        established={'business_model':'pooled_local_advertising','mechanism':'service_unit_economics',
            'url':'https://old.example.com/ads','question':'What price applies to shared advertising?'}
        refine=dict(established,url='https://print.example.com/price',
            question='What price applies to a specified print batch?',refinement_variable='print_batch_cost',
            required_source_terms=[['printing'],['$']])
        fresh={'business_model':'independent_service_delivery','mechanism':'market_demand',
            'url':'https://new.example.com/market','question':'How many paid service jobs were booked?'}
        sources=[established,refine,fresh]
        s={'claims':{},'cycles':[],'candidate_reviews':{'pooled_local_advertising':{'review':{'decision':'NEEDS_EVIDENCE','critical_unknowns':['old suitability question']}}}}
        self.assertEqual(runtime.operating_candidates(s,sources),[['--url',fresh['url'],'--question',fresh['question']]])
        self.assertEqual(runtime.refinement_candidates(s,sources),[['--url',refine['url'],'--question',refine['question']]])
        self.assertEqual(runtime.operating_candidates(s,[established,refine]),[])
        self.assertEqual(runtime.refinement_candidates(s,[established]),[])
        status=runtime.status_receipt(s,sources)
        self.assertIn('pooled_local_advertising',status['established_mechanisms'])
        self.assertNotIn('pooled_local_advertising',status['candidate_review_unknowns'])
        self.assertEqual(status['qualified_candidate_count'],0)
        self.assertFalse(status['green_light'])
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'state.json'
            path.write_text(json.dumps(s))
            args=SimpleNamespace(state=str(path),model='local')
            with patch.object(runtime,'review_candidate') as model:
                runtime.review_due_candidate(args,sources)
                model.assert_not_called()
            def attempt(options):
                self.assertEqual(options[1],refine['url'])
                quote='Printing costs $500 for the specified postcard batch.'
                c=claim(quote,quote,'new');c['url']=refine['url']
                c['semantic_review'].update(dimension='pricing_margin',implication=quote,condition='Specified postcard batch only.',reason='Source states printing cost.')
                receipt=cycle(c);receipt.update(source_url=refine['url'],research_question=refine['question'])
                runtime.save_cycle(str(path),receipt)
            result=runtime.operate(str(path),attempt,sources,refinement=True)
            self.assertEqual(result['new_money_claims'],1)
            after=runtime.state_at(path)
            self.assertEqual(after['candidate_reviews'],s['candidate_reviews'])
            status=runtime.status_receipt(after,sources)
            detail=status['established_mechanisms']['pooled_local_advertising']
            self.assertEqual(detail['refinement_evidence']['print_batch_cost'],['new'])
            self.assertFalse(detail['execution_economics_verified'])
            self.assertEqual(runtime.refinement_candidates(after,sources),[])

    def test_candidate_transport_failure_gets_one_retry_unchanged_evidence(self):
        m={'status':'FACETS_PRESENT_NOT_COMMERCIALLY_VALIDATED','missing_facets':[],
           'facets':{'cash_timing':{'claim_ids':['a']}}}
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'state.json'
            path.write_text(json.dumps({'claims':{'a':claim()},'cycles':[]}))
            args=SimpleNamespace(state=str(path),model='local')
            with patch.object(runtime,'commercial_model_maps',return_value={'test':m}),patch.object(runtime,'review_candidate',side_effect=ValueError('local model output truncated')) as model:
                for _ in range(3):runtime.review_due_candidate(args,[])
                self.assertEqual(model.call_count,2)
                self.assertEqual(runtime.state_at(path)['candidate_reviews']['test']['attempts'],2)
            self.assertFalse(runtime.state_at(path)['candidate_reviews']['test']['ready_to_compare'])

    def test_activity_and_capacity_evidence_is_literal_not_scalar(self):
        for quote,dimension in [
            ('Over 1,000,000 moves have been booked through our marketplace of 1,700+ vetted Helpers.','market_demand'),
            ('A total event capacity is used to cap the total number of tickets that can be sold across all ticket types.','fulfillment_capacity'),
            ('79M paid tickets in 2025','market_demand')]:
            self.assertTrue(runtime.evidence_passages(quote))
            c=claim(quote,quote)
            c['semantic_review']['dimension']=dimension
            self.assertEqual(baseline.validate_money_claim(c),dimension)
            c['value']=123
            with self.assertRaises(ValueError):baseline.validate_money_claim(c)
        self.assertEqual(runtime.evidence_passages('Our website received 1,000 visitors last year.'),[])
        c=claim()
        c['semantic_review']['dimension']='market_demand'
        with self.assertRaises(ValueError):baseline.validate_money_claim(c)

    def test_exact_scoped_source_skips_extraction_but_requires_review(self):
        q='Over 1,000,000 moves have been booked through our marketplace of 1,700+ vetted Helpers.'
        url='https://market.example.com/moves'
        subject='What historical count of booked moving jobs does the marketplace report?'
        row={'business_model':'independent_service_delivery','mechanism':'market_demand','url':url,
             'question':subject,'required_source_terms':[['moves'],['booked']]}
        for supported in (True,False):
            with tempfile.TemporaryDirectory() as d:
                catalog=Path(d)/'sources.json';catalog.write_text(json.dumps({'sources':[row]}))
                args=SimpleNamespace(url=url,state=str(Path(d)/'state.json'),question=subject,
                                     legacy_index=None,explore=False,sources_file=str(catalog))
                review=dict(REVIEW,supported=supported,dimension='market_demand',next_question=None)
                with patch.object(runtime,'retrieve',return_value=q),patch.object(runtime,'ask',return_value=review) as model:
                    if supported:
                        self.assertEqual(len(runtime.gb2(args)['money_knowledge_ids']),1)
                    else:
                        with self.assertRaises(ValueError):runtime.gb2(args)
                    model.assert_called_once()
                st=runtime.state_at(args.state)
                self.assertEqual(st['cycles'][-1]['extraction_attempts'][0]['selection'],'exact_scope_match')
                self.assertEqual(len(st['claims']),int(supported))

    def test_missing_facet_frontier_beats_repeat_pricing_and_caps_root(self):
        pricing={'business_model':'independent_service_delivery','mechanism':'service_unit_economics',
                 'url':'https://pricing.example.com/cost','question':'What direct costs determine the operator margin?'}
        demand={'business_model':'independent_service_delivery','mechanism':'market_demand',
                'url':'https://market.example.com/jobs','question':'What historical moving jobs have been completed?'}
        rows=[pricing,demand]
        st={'claims':{},'cycles':[]}
        for i,r in enumerate(rows):
            cid=str(i)
            st['claims'][cid]={'id':cid,'url':r['url'],'intelligence_status':'money_knowledge',
                              'semantic_review':{'supported':True,'relevant':True}}
            st['cycles'].append({'source_url':r['url'],'research_question':r['question'],'money_knowledge_ids':[cid]})
        # A retained market observation has not yet met its required scope.
        demand['required_source_terms']=[['completed moves']]
        self.assertEqual(runtime.operating_candidates(st,rows)[0][3],demand['url'])
        for i in range(2):
            st['cycles'].append({'seed_url':pricing['url'],'source_url':f'https://pricing.example.com/city{i}',
                                 'money_knowledge_ids':['0']})
        self.assertEqual([x[3] for x in runtime.operating_candidates(st,rows)],[demand['url']])

    def test_operating_prioritizes_unvisited_public_publisher(self):
        st={'claims':{},'cycles':[]}
        for i in range(4):
            st['claims'][str(i)]={'id':str(i),'url':f'https://shop.example.com/{i}',
                'intelligence_status':'money_knowledge','statement':'Transaction fees reduce seller payment.'}
        st['cycles']=[{'id':'last','next_question_origin':'model_review','next_question':'What changes fee timing?','money_knowledge_ids':['0']}]
        sources=[{'url':'https://freight.example.com/charges','question':'When does a carrier collect waiting charges?'}]
        opts=runtime.operating_candidates(st,sources)
        self.assertEqual(opts[0],['--url','https://freight.example.com/charges','--question','When does a carrier collect waiting charges?'])
        st['cycles'].append({'id':'attempt','source_url':sources[0]['url']})
        self.assertNotIn(opts[0],runtime.operating_candidates(st,sources))

    def test_operating_prefers_underrepresented_retained_publisher(self):
        st={'claims':{},'cycles':[]}
        for url in ['https://shop.example.com/a','https://shop.example.com/b','https://freight.example.com/a']:
            st['claims'][url]={'id':url,'url':url,'intelligence_status':'money_knowledge','statement':'Transaction fees reduce seller payment.'}
        opts=runtime.operating_candidates(st)
        self.assertEqual(opts[0][opts[0].index('--discover-from')+1],'https://freight.example.com/a')

    def test_overlapping_source_passage_is_retained_without_claiming_novelty(self):
        shared='Reference Transactions allow you to automatically receive subsequent payments of your PayPal customers without them having to approve the transaction.'
        first=claim('PayPal Reference Transactions for Subscriptions. '+shared,shared,'first')
        second=claim(shared+' Reference Transactions are required to charge a customer with a Billing Agreement.',shared,'second')
        for c in (first,second):
            c['semantic_review'].update(dimension='cash_conversion',implication=shared,
                condition='PayPal Reference Transactions enabled.',reason='Source states automated subsequent collections.')
        st=state()
        self.assertEqual(baseline.run(st,cycle(first))['money_knowledge_ids'],['first'])
        second_cycle=cycle(second);second_cycle['id']='second-cycle'
        receipt=baseline.run(st,second_cycle)
        self.assertEqual(receipt['money_knowledge_ids'],[])
        self.assertEqual(receipt['repeat_evidence_ids'],['second'])
        self.assertEqual(st['claims']['second']['repeats_money_knowledge_id'],'first')
        self.assertEqual(st['claims']['second']['quote'],second['quote'])

    def test_shared_freight_margin_assertion_with_context_is_repeat_evidence(self):
        shared = 'This data-driven approach to freight quotes improves win rates while protecting margins.'
        first_quote = 'The shipper spot rate eliminates much of this guesswork by providing real market data for pricing decisions. ' + shared
        context = 'Brokers can enter sales conversations with confidence, knowing their pricing reflects actual market conditions rather than assumptions.'
        for tail, is_repeat in (
            (context, True),
            ('Brokers pay carriers a detention fee after the contract waiting period.', False),
        ):
            with self.subTest(tail=tail):
                second_quote = shared + ' ' + tail
                first = claim(first_quote, first_quote, 'freight-first')
                second = claim(second_quote, second_quote, 'freight-second')
                for item in (first, second):
                    item['url'] = 'https://www.dat.com/blog/the-missing-link-in-freight-pricing-introducing-shipper-spot-rates-in-dat-iq'
                    item['semantic_review'].update(dimension='pricing_margin')
                ledger = state()
                self.assertEqual(baseline.run(ledger, cycle(first))['money_knowledge_ids'], ['freight-first'])
                result = baseline.run(ledger, dict(cycle(second), id='freight-follow-up'))
                self.assertEqual(result['repeat_evidence_ids'], ['freight-second'] if is_repeat else [])
                self.assertEqual(result['money_knowledge_ids'], [] if is_repeat else ['freight-second'])
                self.assertEqual(ledger['claims']['freight-second']['quote'], second_quote)

    def test_repeated_publisher_passages_do_not_count_as_learning(self):
        pairs=json.loads("[[{\"quote\":\"Payment schedules and progress invoicing 11 min read Updated December 2, 2026 Overview Payment schedules break a job into multiple progress invoices, from a simple deposit to a schedule of payments tied to project milestones, so you get paid incrementally as work is completed.\",\"url\":\"https://help.getjobber.com/en/articles/progress-invoicing/\",\"semantic_review\":{\"method\":\"separate_model_invocation_same_model\",\"supported\":true,\"relevant\":true,\"dimension\":\"cash_conversion\",\"implication\":\"Payment is received incrementally as work is completed according to project milestones.\",\"condition\":\"Payment schedules are tied to project milestones.\",\"reason\":\"The statement is an exact repetition of the quote, describing how payment schedules break a job into multiple progress invoices tied to project milestones, allowing incremental payment as work is completed. This directly addresses how payment timing is structured.\",\"condition_status\":\"not_independently_verified\",\"implication_status\":\"analysis_not_source_evidence\",\"provider_independence\":\"not established\"}},{\"quote\":\"so you can keep accu… 9 min read Payment schedules and progress invoicing Payment schedules break a job into multiple progress invoices, from a simple deposit to a schedule of payments tied to project milestones, s… 11 min read Set invoice payment terms Payment terms\",\"url\":\"https://help.getjobber.com/en/topics/work/\",\"semantic_review\":{\"method\":\"separate_model_invocation_same_model\",\"supported\":true,\"relevant\":true,\"dimension\":\"distribution_intermediation\",\"implication\":\"Payment schedules allow for multiple progress invoices, from a simple deposit to a schedule of payments tied to project milestones, which affects how money is collected.\",\"condition\":\"The relationship applies when setting invoice payment terms and using payment schedules for a job.\",\"reason\":\"The statement is an exact repetition of the quote, which describes how payment schedules break a job into multiple progress invoices tied to project milestones and how payment terms can be set. This relates to how money is collected.\",\"condition_status\":\"not_independently_verified\",\"implication_status\":\"analysis_not_source_evidence\",\"provider_independence\":\"not established\"}}],[{\"quote\":\"Combining rates at checkout When a cart matches more than one rate, your customers are charged the rates added together. When a cart matches more than one rate within a shipping option, your customers are charged the price of the highest rate.\",\"url\":\"https://help.shopify.com/en/manual/fulfillment/setup/shipping-options/whats-changing-with-shipping\",\"semantic_review\":{\"method\":\"separate_model_invocation_same_model\",\"supported\":true,\"relevant\":true,\"dimension\":\"pricing_margin\",\"implication\":\"Customers are charged the sum of multiple rates when a cart matches more than one rate, or the highest rate when matching multiple rates within a shipping option.\",\"condition\":\"Cart matches more than one rate or multiple rates within a shipping option\",\"reason\":\"The statement is an exact quote from the source.\",\"condition_status\":\"not_independently_verified\",\"implication_status\":\"analysis_not_source_evidence\",\"provider_independence\":\"not established\"}},{\"quote\":\"When a cart matches more than one rate within a shipping option, your customers are charged the price of the highest rate. When a cart matches more than one shipping option, your customers are charged the prices of the options added together.\",\"url\":\"https://help.shopify.com/en/manual/fulfillment/setup/shipping-options/whats-changing-with-shipping\",\"semantic_review\":{\"method\":\"separate_model_invocation_same_model\",\"supported\":true,\"relevant\":true,\"dimension\":\"pricing_margin\",\"implication\":\"Customers are charged the highest rate when multiple rates match within a shipping option, and the sum of prices when multiple shipping options are added.\",\"condition\":\"Cart matching multiple rates within a shipping option or multiple shipping options\",\"reason\":\"The statement exactly matches the quote regarding how prices are charged when a cart matches multiple rates within a shipping option (highest rate) and when a cart matches multiple shipping options (prices added together).\",\"condition_status\":\"not_independently_verified\",\"implication_status\":\"analysis_not_source_evidence\",\"provider_independence\":\"not established\"}}]]")
        for a,b in pairs:
            with self.subTest(source=a['url']):
                st=state()
                first=claim(a['quote'],a['quote'],'first')
                second=claim(b['quote'],b['quote'],'second')
                for c,source in ((first,a),(second,b)):
                    c['url']=source['url']
                    c['semantic_review']=source['semantic_review']
                self.assertEqual(baseline.run(st,cycle(first))['money_knowledge_ids'],['first'])
                second_cycle=cycle(second);second_cycle['id']='second-cycle'
                receipt=baseline.run(st,second_cycle)
                self.assertEqual(receipt['money_knowledge_ids'],[])
                self.assertEqual(receipt['repeat_evidence_ids'],['second'])
                self.assertEqual(st['claims']['second']['quote'],second['quote'])
                self.assertEqual(st['claims']['second']['url'],second['url'])

    def test_rapid_fresh_sources_get_multiple_attempts_before_incumbent(self):
        st={'claims':{'old':{'id':'old','url':'https://old.example.com/fees',
            'intelligence_status':'money_knowledge','statement':'Seller payment fees depend on service.'}},'cycles':[]}
        sources=[{'url':f'https://new-{i}.example.com/fees','question':'What transaction fees reduce seller payments?'} for i in range(3)]
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'state.json';path.write_text(json.dumps(st))
            attempted=[]
            def attempt(options):
                url=options[options.index('--url')+1] if '--url' in options else options[options.index('--discover-from')+1]
                attempted.append(url)
                if url==sources[0]['url']:raise ValueError('inaccessible source')
                q='The merchant pays a processing fee before collecting seller payments.' if url==sources[1]['url'] else 'The seller receives a payment only after the transaction fee is deducted.'
                c=claim(q,q,id='fresh-'+str(len(attempted)))
                c['url']=url;c['semantic_review'].update(dimension='transaction_cost',implication=q,
                    condition='Verify the applicable processing fee.',reason='Source states the fee relationship.')
                receipt=cycle(c);receipt['id']='fixture-'+str(len(attempted));receipt['source_url']=url
                return runtime.save_cycle(str(path),receipt)
            result=runtime.operate(str(path),attempt,sources)
            self.assertEqual(attempted[:2],[sources[0]['url'],sources[1]['url']])
            self.assertNotIn('https://old.example.com/fees',attempted)
            self.assertGreaterEqual(result['new_money_claims'],1)
            self.assertEqual(json.loads(path.read_text())['claims']['old'],st['claims']['old'])

    def test_rapid_multiple_fresh_successes_share_operating_tick(self):
        sources=[{'url':f'https://new-{i}.example.com/fees','question':'What transaction fees apply?'} for i in range(2)]
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'state.json';path.write_text(json.dumps({'claims':{},'cycles':[]}))
            def attempt(options):
                url=options[options.index('--url')+1]
                q=('The merchant pays a processing fee before collection.' if url==sources[0]['url'] else 'The seller receives payment after deduction of transaction fees.')
                c=claim(q,q,id=url);c['url']=url;c['semantic_review'].update(dimension='transaction_cost',implication=q,condition='Verify fee terms.',reason='The source states the fee relationship.')
                receipt=cycle(c);receipt['id']=url;receipt['source_url']=url
                return runtime.save_cycle(str(path),receipt)
            result=runtime.operate(str(path),attempt,sources)
            self.assertEqual(result['new_money_claims'],2)

    def test_forged_review_and_evidence_span_fail_closed(self):
        q='The merchant receives payment after the processing fee is deducted.'
        c=claim(q,q);c['semantic_review'].update(dimension='transaction_cost',
            implication=q,condition='Verify the applicable fee.',reason='The source states the deduction.')
        for span in ({'start':1,'end':len(q)}, {'start':0,'end':len(q)+1}, {'start':True,'end':len(q)}, {'start':0,'end':-1}):
            with self.subTest(span=span):
                self.assertFalse(baseline.run(state(),cycle(dict(c,evidence_span=span)))['money_knowledge_ids'])
        forged=copy.deepcopy(c);forged['semantic_review']['provider_independence']='verified'
        self.assertFalse(baseline.run(state(),cycle(forged))['money_knowledge_ids'])
        st=state();r=baseline.run(st,cycle(dict(c,evidence_span={'start':0,'end':len(q)},numeric_input_ready=True,numeric_authority='independent')))
        self.assertEqual(r['money_knowledge_ids'],['source-new'])
        self.assertFalse(st['claims']['source-new'].get('numeric_input_ready',False))
        self.assertNotEqual(st['claims']['source-new'].get('numeric_authority'),'independent')

    def test_multiple_currencies_does_not_answer_split_payment_fee_question(self):
        from io import BytesIO
        seed='https://docs.stripe.com/connect/separate-charges-and-transfers.md'
        index='https://docs.stripe.com/llms.txt'
        question='What are the specific fee structures for Stripe fees, refunds, and chargebacks when splitting payments between multiple parties?'
        pages={seed:'[working with multiple currencies](/connect/currencies.md)',
            index:'[Understand how charges work in a Connect integration](/connect/charges.md): Learn about types of charges used in Connect integrations.\n[Add funds to your Stripe balance](/get-started/account/add-funds.md): Cover increased refunds and chargebacks by adding funds to your balance.'}
        class Response(BytesIO):
            def __init__(self,url,body):
                super().__init__(body.encode());self.url=url
            def geturl(self):return self.url
        with patch.object(runtime,'urlopen',side_effect=lambda req,**kw:Response(req.full_url,pages[req.full_url])):
            result=runtime.discover_source(seed,question,[seed])
        self.assertEqual(result['selected_url'],'https://docs.stripe.com/connect/charges.md')
        self.assertEqual(result['method'],'publisher documentation index discovery')

    def test_directed_discovery_skips_prior_rejected_source(self):
        st={'claims':{'old':{'id':'old','url':'https://example.com/fees','statement':'The seller pays a fee per transaction.','intelligence_status':'money_knowledge'}},
            'cycles':[{'id':'previous','next_question':'What processing fees affect merchant collections?','next_question_origin':'model_review','money_knowledge_ids':['old']},
            {'id':'rejected','source_url':'https://example.com/irrelevant','research_mode':'deepen','money_knowledge_ids':[]}]}
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'state.json';path.write_text(json.dumps(st))
            args=SimpleNamespace(state=str(path),question=None,url=None,deepen=True,legacy_index=None)
            def discover(seed,question,known):
                self.assertIn('https://example.com/irrelevant',known)
                return {'seed_url':seed,'selected_url':'https://example.com/new'}
            with patch.object(runtime,'discover_source',side_effect=discover),patch.object(runtime,'retrieve',side_effect=OSError('not reachable')):
                with self.assertRaises(OSError):runtime.gb2(args)
            after=json.loads(path.read_text())
            self.assertEqual(after['claims'],st['claims'])
            self.assertEqual(after['cycles'][-1]['discovery_receipt']['selected_url'],'https://example.com/new')

    def test_ranked_funnel_100_leads_five_active_and_evergreen_reserve(self):
        rows=[];st={'claims':{},'cycles':[]}
        for i in range(100):
            n=f'model_{i:03d}'
            anchor={'business_model':n,'mechanism':'service_unit_economics','url':f'https://a{i}.example.com/unit','question':'What payer exchanges money for this service?'}
            rows.append(anchor)
            if i<10:
                cid=f'c{i}'
                st['claims'][cid]={'id':cid,'url':anchor['url'],'quote':'The customer pays a service charge.','intelligence_status':'money_knowledge','semantic_review':{'supported':True,'relevant':True}}
                st['cycles'].append({'source_url':anchor['url'],'research_question':anchor['question'],'money_knowledge_ids':[cid]})
                rows.append({'business_model':n,'mechanism':'cash_timing','url':f'https://b{i}.example.com/cash','question':'When does the customer cash actually clear?'})
        with patch.object(runtime,'ask',side_effect=AssertionError('screen must not use model')),patch.object(runtime,'retrieve',side_effect=AssertionError('screen must not fetch')):
            q=runtime.research_frontier(st,rows)
            self.assertEqual(len(q['screened']),100)
            self.assertEqual(len(q['active']),5)
            self.assertEqual(len(q['reserve']),5)
            self.assertEqual(len(q['scout_reserve']),90)
            self.assertEqual(q['rank_authority'],'research_priority_only_not_profit_or_qualification')
            self.assertTrue(q['next_options'][0][1].startswith('https://b'))
            # Explicit fit hypothesis is a scheduling signal, not numerical proof.
            challenger=q['reserve'][-1]
            r=next(r for r in rows if r['business_model']==challenger)
            r['intake_assessment']={'capital_exposure':{'direction':'favorable','reason':'Hypothesis: no owned inventory.'}}
            promoted=runtime.research_frontier(st,rows)
            self.assertIn(challenger,promoted['active'])
            self.assertEqual(len(promoted['active']),5)
            self.assertEqual(runtime.status_receipt(st,rows)['qualified_candidate_count'],0)
            self.assertEqual(len(st['claims']),10)
            self.assertEqual(len(st['cycles']),10)

    def test_parked_candidate_reopens_after_new_lead_and_scout_cadence(self):
        rows=[{'business_model':f'model_{i}','mechanism':'service_unit_economics','url':f'https://a{i}.example.com/unit','question':'What payer exchanges money for this service?'} for i in range(3)]
        st={'claims':{},'cycles':[{'source_url':rows[0]['url'],'research_question':rows[0]['question'],'money_knowledge_ids':[]}]}
        q=runtime.research_frontier(st,rows)
        self.assertIn('model_0',q['parked'])
        rows.append(dict(rows[0],url='https://new.example.com/unit'))
        q=runtime.research_frontier(st,rows)
        self.assertNotIn('model_0',q['parked'])
        self.assertIn('model_0',q['scout_reserve'])
        self.assertEqual(q['screened']['model_0']['screen'],'WHITE')
        self.assertFalse(q['screened']['model_0']['verified_anchor'])

    def test_scope_screen_archives_without_rejecting_or_deleting_unknowns(self):
        rows=[{'business_model':f'candidate_{i:03d}','mechanism':'service_unit_economics','url':f'https://m{i}.example.com/price','question':'What payer exchanges cash for the service?'} for i in range(100)]
        for row in rows[:60]:row['intake_exclusion']={'category':'incompatible_capital_requirement','reason':'Intake hypothesis requires unaffordable owned equipment.'}
        st={'claims':{},'cycles':[]}
        q=runtime.research_frontier(st,rows)
        self.assertEqual(len(q['parked']),60)
        self.assertEqual(len(q['scout_reserve']),40)
        self.assertEqual(len(q['screened']),100)
        self.assertTrue(all(int(x[1].split('m')[1].split('.')[0])>=60 for x in q['next_options']))
        # A distinct unexcluded lead reopens the mechanism automatically.
        alternative=dict(rows[0],url='https://new.example.com/price')
        del alternative['intake_exclusion']
        q=runtime.research_frontier(st,rows+[alternative])
        self.assertEqual(len(q['parked']),59)
        self.assertEqual(len(q['scout_reserve']),41)

    def test_decision_gate_rejects_actual_mislabeled_freight_evidence(self):
        # Historical retained source statements from the Dec 23 operating ledger.
        wrong=[
            ('market_demand','Carriers price each lane differently, and shippers consider more than price when selecting carriers.','distribution_intermediation'),
            ('fulfillment_capacity','The shipper spot rate eliminates much of this guesswork by providing real market data for pricing decisions.','pricing_margin')]
        st={'claims':{},'cycles':[]};rows=[]
        for i,(facet,quote,dimension) in enumerate(wrong):
            r={'business_model':'freight_brokerage','mechanism':facet,'url':f'https://example.com/{i}',
               'question':'What operating evidence establishes this facet?'}
            rows.append(r);cid=str(i)
            st['claims'][cid]={'id':cid,'url':r['url'],'quote':quote,'statement':quote,
                'intelligence_status':'money_knowledge','semantic_review':{'supported':True,'relevant':True,'dimension':dimension}}
            st['cycles'].append({'source_url':r['url'],'research_question':r['question'],'money_knowledge_ids':[cid]})
        before=copy.deepcopy(st)
        m=runtime.commercial_model_maps(st,rows)['freight_brokerage']
        self.assertEqual(set(m['excluded_evidence_ids']),{'0','1'})
        self.assertTrue({'market_demand','fulfillment_capacity'}<=set(m['missing_facets']))
        self.assertEqual(st,before)
        # Even a mislabeled positive model verdict cannot replace literal evidence.
        for r in rows:
            c=next(c for c in st['claims'].values() if c['url']==r['url'])
            c['semantic_review']['dimension']=r['mechanism']
            self.assertFalse(runtime.candidate_facet_matches(r,c))

    def test_targeted_dimension_is_filtered_before_model_budget(self):
        demand='Our broker completed 2,500 loads during the prior year.'
        noise=' '.join(f'Freight brokers charge a rate of ${100+i} per shipment.' for i in range(70))
        actual=runtime.evidence_passages(noise+' '+demand,'What freight loads did brokers complete?',limit=1,required_dimension='market_demand')
        self.assertIn(demand,actual[0]['quote'])
        self.assertEqual(runtime.evidence_passages(noise,'What freight loads did brokers complete?',required_dimension='market_demand'),[])
        self.assertIn('fulfillment_capacity',baseline.money_dimensions('We accept a maximum 10 items per appointment.'))
        self.assertNotIn('market_demand',baseline.money_dimensions('The marketplace reports 1,056,000 active users.'))
        self.assertNotIn('fulfillment_capacity',baseline.money_dimensions('Changing carrier capacity affects spot rates and broker margins.'))

    def test_research_completion_beats_hypothetical_fit_and_stalled_candidates(self):
        rows=[];st={'claims':{},'cycles':[]}
        for name,facets in [('near',['service_unit_economics','cash_timing','acquisition','market_demand','risk_and_obligations']),
                            ('speculative',['service_unit_economics']),('stalled',['service_unit_economics'])]:
            for facet in facets:
                url=f'https://{name}.example.com/{facet}';q='What payment relationship explains this commercial gate?'
                r={'business_model':name,'mechanism':facet,'url':url,'question':q};rows.append(r)
                cid=f'{name}-{facet}'
                st['claims'][cid]={'id':cid,'url':url,'quote':self.facet_quote(facet),'intelligence_status':'money_knowledge',
                                   'semantic_review':{'supported':True,'relevant':True,'dimension':facet}}
                st['cycles'].append({'source_url':url,'research_question':q,'money_knowledge_ids':[cid]})
            if name!='stalled':
                row={'business_model':name,'mechanism':'fulfillment_capacity','url':f'https://{name}-new.example.com/limits',
                     'question':'What capacity limit constrains paid orders?'}
                if name=='speculative':
                    row['intake_assessment']={f:{'direction':'favorable','reason':'Unverified curator assumption'} for f in runtime.FIT_FACTORS}
                rows.append(row)
        f=runtime.research_frontier(st,rows)
        self.assertEqual(f['active'][0],'near')
        self.assertNotIn('stalled',f['active'])
        self.assertIn('stalled',f['needs_leads'])
        self.assertEqual(f['next_decisions'][0]['business_model'],'near')
        self.assertTrue(any(r['business_model']=='stalled' and r['facet']=='market_demand' for r in f['lead_requests']))

    def test_structured_round_replans_after_actual_facet_advancement(self):
        st={'claims':{},'cycles':[]}
        rows=[]
        for facet in ['service_unit_economics','cash_timing','acquisition','market_demand','risk_and_obligations']:
            r={'business_model':'near','mechanism':facet,'url':f'https://old.example.com/{facet}',
               'question':'What is the observed commercial relationship?'}
            rows.append(r);cid='old-'+facet
            st['claims'][cid]={'id':cid,'url':r['url'],'quote':self.facet_quote(facet),'intelligence_status':'money_knowledge',
                               'semantic_review':{'supported':True,'relevant':True,'dimension':facet}}
            st['cycles'].append({'source_url':r['url'],'research_question':r['question'],'money_knowledge_ids':[cid]})
        rows.extend({'business_model':'near','mechanism':'fulfillment_capacity','url':f'https://{h}.example.com/limit',
                     'question':'What capacity limits how many orders are accepted?'} for h in ('a','b'))
        self.assertEqual(len(runtime.research_frontier(st,rows)['next_options']),2)
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'state.json';path.write_text(json.dumps(st));calls=[]
            def attempt(options):
                url=options[1];calls.append(url);state=runtime.state_at(str(path))
                cid='new-capacity'
                state['claims'][cid]={'id':cid,'url':url,'quote':self.facet_quote('fulfillment_capacity'),
                    'intelligence_status':'money_knowledge','semantic_review':{'supported':True,'relevant':True,'dimension':'fulfillment_capacity'}}
                state['cycles'].append({'source_url':url,'research_question':options[3],'money_knowledge_ids':[cid]})
                path.write_text(json.dumps(state))
            receipt=runtime.operate(str(path),attempt,rows)
            self.assertEqual(calls,['https://a.example.com/limit'])
            self.assertEqual(len(receipt['research_decisions']),1)
            self.assertEqual(runtime.status_receipt(runtime.state_at(str(path)),rows)['mechanisms']['near']['lifecycle']['stage'],'COMMERCIAL_REVIEW_DUE')

    def test_candidate_review_recovery_uses_a_distinct_compact_contract(self):
        packet={'mechanism':'example','missing_facets':[],'evidence':{'cash_timing':[{'id':'cash'}]}}
        with patch.object(runtime,'ask',return_value={'results':[[0,False,[],'Settlement terms still missing']]}) as ask:
            review=runtime.review_candidate(SimpleNamespace(),packet,recovery=True)
            self.assertIn('result is [facet_index',ask.call_args.args[1])
            self.assertEqual(review['decision'],'NEEDS_EVIDENCE')
            self.assertEqual(review['critical_unknowns'],['cash_timing: Settlement terms still missing'])


if __name__=='__main__':unittest.main()



