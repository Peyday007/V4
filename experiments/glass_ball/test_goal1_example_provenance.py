"""Negative controls for explicitly identified financial model examples."""
import copy,json,unittest
from pathlib import Path
import investigation as inv
import research_preflight as pre
import gpu_session
from test_investigation import job, G, STAND
from test_scope_arithmetic import f,row

class ExampleProvenance(unittest.TestCase):
    def actual(self):
        return json.loads(Path(gpu_session.LEDGER).read_text())['investigations']

    def test_actual_permitting_rate_is_not_a_market_rate(self):
        book=self.actual();n='regulatory_compliance_documentation_verification'
        ds=[d for d in book['dossiers'][n] if d.get('finished_at','') <= '2026-12-25T19:53:46.176475+00:00']
        self.assertTrue(ds)
        before=copy.deepcopy(ds);d=ds[-1];fs={f['id']:f for old in ds for f in old.get('findings',[])}
        self.assertIn('fafe9e54ed4',fs)
        actual=inv.compute(d['model'],list(fs.values()))
        self.assertIn('revenue_rate',actual['scope_issues'])
        self.assertIsNone(actual['best'])
        self.assertIsNone(actual['middle'])
        compatible=inv.compatible_dossiers(book['candidates'][n],ds)
        self.assertNotIn('fafe9e54ed4',{f['id'] for old in compatible for f in old.get('findings',[])})
        shown=inv.summary(n,book['candidates'][n],compatible,source_history=ds)
        self.assertIn('revenue_rate',shown['scope_hold'])
        self.assertIsNone(shown['computed']['best'])
        target=inv.prior_decision_query(dict(book['candidates'][n],name=n),compatible,source_history=ds)
        self.assertEqual(target['decision_target'],'revenue_rate')
        self.assertEqual(ds,before)

    def test_actual_kiosk_example_cannot_prove_sale_or_payment(self):
        book=self.actual();fs={f['id']:f for d in book['dossiers']['kiosk_touch_screen_installation'] for f in d.get('findings',[])}
        source=fs['f1e8a6f6e82'];self.assertEqual(source['basis'],'observed')
        self.assertFalse(inv.actual_demand(source))
        for fid in ('faf40c5f6c8','f4a001f9181','fceb0ca7037'):
            source=fs[fid]
            # Controlled claim linking an actual retained source: it cannot
            # certify payment or permits solely because it exists in a template.
            claimed={'support':{k:{'established':True,'finding_ids':[fid]} for k in inv.TOPICS}}
            got=inv.support_of(claimed,[source])
            self.assertFalse(any(v['established'] for v in got.values()))
        source=fs['fff9efe9144'];page={'url':source['url'],'kind':source['source_kind']}
        kept,refused=inv.admit([source],page,source['quote'])
        self.assertFalse(refused)
        self.assertEqual(kept[0]['basis'],'projection')
        self.assertEqual(kept[0]['quote'],source['quote'])
        self.assertEqual(source['basis'],'observed')

    def test_same_number_without_primary_quote_cannot_rank_even_for_standing_profile(self):
        m=job();fs=copy.deepcopy(G)
        fs[0]['url']='https://example.com/guides/landscaping-financial-model-example'
        got=inv.compute(m,fs,standing=STAND)
        self.assertIsNone(got['best'])
        self.assertIn('price',got['scope_issues'])
        self.assertEqual(inv.verdict(got,{},None,None,fs)[0],'OPEN')
        # An ordinary primary source with both same numeric bounds can support
        # arithmetic, without elevating the example or claiming qualification.
        actual=copy.deepcopy(G[0]);actual['id']='actual'
        m['inputs'][0]['finding_ids'].append('actual');fs.append(actual)
        self.assertEqual(inv.compute(m,fs,standing=STAND)['middle'],inv.compute(job(),G,standing=STAND)['middle'])

    def test_actual_mixed_freight_change_is_not_absolute_duration(self):
        fs={f['id']:f for d in self.actual()['dossiers']['freight_brokerage'] for f in d.get('findings',[])}
        pair=[fs['fb1c5686ec1'],fs['ffccd2e470a']]
        self.assertEqual(inv.example_bound_sources(pair,30,30),[])

    def test_only_explicit_document_context_not_publisher_or_query_string(self):
        m={'inputs':[row('price','revenue',80,['p']),row('supplies','cost',20,['c'])],'contribution':'price-supplies'}
        p=f('p','Actual customer receipts show $80 per booking.',80)
        cost=f('c','Supplies cost $20 per booking.',20)
        p['url']='https://example.com/financial-model-example-notes?next=other-financial-model-example'
        self.assertEqual(inv.compute(m,[p,cost])['middle'],60)

if __name__=='__main__': unittest.main()
