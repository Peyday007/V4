import copy
import unittest
import investigation as inv


class ChallengedPriceProxyTests(unittest.TestCase):
    def setUp(self):
        self.customer='Property‑management firms that need reliable clean-outs'
        self.old={'name':'price_per_load','role':'revenue','low':185,'high':370,
                  'finding_ids':['price'],'meaning':'Published homeowner guide price, not the property manager price.'}
        self.m={'inputs':[self.old,{'name':'cost','role':'cost','low':10,'high':10}],
                'revenue':'price_per_load','direct_costs':'cost'}
        self.f=[{'id':'price','what':'Half truckload','quote':'1/2 truckload $185 - $370 for one load',
                 'low':185,'high':370,'basis':'observed','source_kind':'guide','supports':'economics','scope':'Kansas City'}]
        self.delta={'input_updates':[dict(self.old,low=120,high=250,meaning='Adjusted B2B price'),
                                     {'name':'cost','low':20,'high':30}],'set':{'decisive_gap':'actual buyer price'}}
        self.objections=[{'concerns':'price_per_load','kind':'wrong_value','low':120,'high':250,
                          'what_is_wrong':'Homeowner price does not establish this buyer rate.'}]
    def run_repair(self):
        before=copy.deepcopy((self.m,self.delta,self.objections,self.f))
        out,receipts=inv.preserve_challenged_price_proxy(self.m,self.delta,self.objections,self.f,self.customer)
        self.assertEqual(before,(self.m,self.delta,self.objections,self.f))
        return out,receipts
    def test_exact_guess_rejected_prior_proxy_and_scope_retained(self):
        out,receipt=self.run_repair()
        self.assertEqual(out['input_updates'][0],self.old)
        self.assertEqual(out['input_updates'][1],self.delta['input_updates'][1])
        self.assertEqual(receipt[0]['refused_update'],self.delta['input_updates'][0])
        self.assertEqual(receipt[0]['objection'],self.objections[0])
        model=inv.apply_model_patch(self.m,out)
        self.assertTrue(inv.anothers_price(model,self.f,self.customer))
        self.assertFalse(inv.anothers_price(model,self.f,'Individual homeowner'))
        self.assertIn('price',out['set']['decisive_gap'])
    def test_exact_challenger_identified_guide_proxy_with_conflicting_model_label(self):
        self.old['meaning']='National guide covering typical commercial rates.'
        self.objections[0]['what_is_wrong']='The price range $185‑$370 is derived from residential guides. Property managers may pay a different amount.'
        out,receipts=self.run_repair()
        retained=out['input_updates'][0]
        self.assertEqual((retained['low'],retained['high'],retained['finding_ids']),(185,370,['price']))
        self.assertIn('buyer scope not established',retained['meaning'])
        self.assertEqual(receipts[0]['prior_proxy'],self.old)
        self.assertEqual(receipts[0]['refused_update'],self.delta['input_updates'][0])
        self.assertTrue(inv.anothers_price(inv.apply_model_patch(self.m,out),self.f,self.customer))
        # Another bounded correction must not reintroduce the same unsupported amount.
        self.m=inv.apply_model_patch(self.m,out)
        self.assertEqual(self.run_repair()[0]['input_updates'][0],retained)
    def test_challenger_text_cannot_mint_scope_or_overwrite_real_candidate_source(self):
        self.old['meaning']='National guide covering typical commercial rates.'
        for text in ('The price range $186-$370 is derived from residential guides.',
                     'The price range $185-$370 is not derived from residential guides.',
                     'Residential prices are different.',
                     'The price range $185-$370 is derived from residential guides. The price range $185-$370 is derived from residential guides.'):
            self.objections[0]['what_is_wrong']=text
            with self.subTest(text=text):self.assertEqual(self.run_repair(),(self.delta,[]))
        self.objections[0]['what_is_wrong']='The price range $185-$370 is derived from residential guides.'
        self.f.append(dict(self.f[0],id='other',low=120,high=250,quote='Property managers pay $120 to $250 per load.'))
        self.assertEqual(self.run_repair(),(self.delta,[]))
        self.f.pop()
        self.old['meaning']='Direct supplier contract.'
        self.assertEqual(self.run_repair(),(self.delta,[]))
    def test_distinct_source_not_overwritten(self):
        self.delta['input_updates'][0]['finding_ids']=['new']
        self.assertEqual(self.run_repair(),(self.delta,[]))
    def test_other_retained_candidate_price_not_silently_discarded(self):
        self.f.append(dict(self.f[0],id='new',low=120,high=250,quote='Property managers pay $120 to $250 per load.'))
        self.assertEqual(self.run_repair(),(self.delta,[]))
    def test_no_challenge_or_changed_transaction_not_repaired(self):
        self.objections[0]['kind']='not_evidence'
        self.assertEqual(self.run_repair(),(self.delta,[]))
        self.objections[0]['kind']='wrong_value'
        self.delta['set']['revenue']='price_per_load*2'
        self.assertEqual(self.run_repair(),(self.delta,[]))
    def test_not_a_wrong_buyer_proxy_or_projected_prior_not_repaired(self):
        self.customer='Individual homeowner'
        self.assertEqual(self.run_repair(),(self.delta,[]))
        self.customer='Property‑management firms'
        self.f[0]['basis']='projection'
        self.assertEqual(self.run_repair(),(self.delta,[]))
    def test_uncertain_or_duplicate_source_not_repaired(self):
        self.f.append(dict(self.f[0]))
        self.assertEqual(self.run_repair(),(self.delta,[]))
        self.f.pop()
        self.delta['input_updates'][0]['finding_ids']=[]
        self.assertEqual(self.run_repair(),(self.delta,[]))

if __name__=='__main__':unittest.main()
