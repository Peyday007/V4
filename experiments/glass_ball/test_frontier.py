"""Allocation regressions; fixtures are synthetic, not commercial proof."""
import copy, json, tempfile, unittest
from pathlib import Path
import runtime

def sample(n=40):
    state={'claims':{},'cycles':[]}
    sources=[]
    for i in range(n):
        name=f'model_{i:02}'
        for facet in ('service_unit_economics','cash_timing','market_demand'):
            row={'business_model':name,'mechanism':facet,'url':f'https://source{i}.example/{facet}',
                 'question':f'What source establishes the {name} {facet} commercial condition?'}
            sources.append(row)
            if facet=='service_unit_economics':
                cid=f'anchor-{i}'
                state['claims'][cid]={'id':cid,'url':row['url'],'quote':'Published operator fee and service cost terms.',
                                      'intelligence_status':'money_knowledge','semantic_review':{'supported':True,'relevant':True,'dimension':'pricing_margin'}}
                state['cycles'].append({'id':cid,'source_url':row['url'],'research_question':row['question'],'money_knowledge_ids':[cid]})
    return state,sources

class FrontierTest(unittest.TestCase):
    def test_100_mechanism_funnel_archive_and_bounded_focus(self):
        st,rows=sample()
        for i in range(60):
            rows.append({'business_model':f'rejected_{i:02}','mechanism':'brokerage_spread',
                         'url':f'https://affiliate.example/{i}','question':'What affiliate reward does the program pay?'})
        options,frontier=runtime.mechanism_frontier(st,rows)
        self.assertEqual(len(frontier['candidates']),40)
        self.assertEqual(sum(v['disposition']=='OUT_OF_SCOPE_OR_INVALID' for v in frontier['catalog_leads'].values()),60)
        self.assertEqual(sum(v['state']=='WHITE_RESERVE' for v in frontier['candidates'].values()),40)
        self.assertEqual([r['lane'] for r in frontier['selected']],['PROBE','PROBE'])
        self.assertEqual(frontier['actionable_count'],80)
        self.assertEqual(len(options),2)
        self.assertTrue(all('affiliate' not in x[1] for x in options))

    def test_reserve_promotes_with_new_evidence_linked_assessment(self):
        st,rows=sample()
        first=runtime.mechanism_frontier(st,rows)[1]
        name='model_39'
        self.assertNotIn(name,[a['model'] for a in first['selected']])
        m=runtime.commercial_model_maps(st,rows)[name]
        pkt=runtime.priority_packet(st,name,m)
        screen={k:{'assessment':'UNKNOWN','evidence_ids':[],'reason':'No scoped evidence yet'} for k in runtime.PRIORITY_DIMENSIONS}
        screen['unit_economics']={'assessment':'FAVORABLE','evidence_ids':['anchor-39'],'reason':'Fixture indicates favorable unit terms'}
        self.assertTrue(runtime.validate_priority_screen(pkt,screen))
        st['priority_screens']={name:{'fingerprint':pkt['fingerprint'],'screen':screen}}
        current=runtime.mechanism_frontier(st,rows)[1]
        self.assertIn(name,[a['model'] for a in current['selected']])
        self.assertEqual(len(current['selected']),2)
        self.assertEqual(current['candidates'][name]['rank'],1)
        screen['unit_economics']['evidence_ids']=['anchor-0']
        self.assertFalse(runtime.validate_priority_screen(pkt,screen))
        self.assertNotIn(name,[a['model'] for a in runtime.mechanism_frontier(st,rows)[1]['selected']])

    def test_no_fixed_round_split_and_batch_diversity(self):
        st,rows=sample(8)
        for rnd,lanes in ((0,['PROBE','PROBE']),(1,['PROBE','PROBE']),(2,['PROBE','PROBE']),(3,['PROBE','PROBE'])):
            st['research_frontier']={'completed_rounds':rnd}
            f=runtime.mechanism_frontier(st,rows)[1]
            self.assertEqual([r['lane'] for r in f['selected']],lanes)
            self.assertEqual(len({r['model'] for r in f['selected']}),2)

    def test_ever_seen_retains_removed_lead_and_excludes_url_alias(self):
        st,rows=sample(8);before=copy.deepcopy(st)
        removed=rows[-1]
        runtime.retain_frontier(st,rows,before)
        old=copy.deepcopy(st)
        alias=dict(rows[0],url=rows[0]['url']+'/#section')
        runtime.retain_frontier(st,rows[:-1]+[alias],old)
        f=st['research_frontier']
        self.assertTrue(any(v['row']==removed and v['disposition']=='RETIRED_FROM_CURRENT_CATALOG' for v in f['catalog_leads'].values()))
        self.assertTrue(all(alias['url'] not in x for x in runtime.mechanism_candidates(st,rows+[alias])))
        self.assertEqual(st['claims'],before['claims']);self.assertEqual(st['cycles'],before['cycles'])

    def test_operate_uses_cheap_probe_and_preserves_ledger(self):
        st,rows=sample(8)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'state.json';path.write_text(json.dumps(st))
            called=[]
            def attempt(options):
                called.append(options)
                raise ValueError('fixture unavailable')
            result=runtime.operate(str(path),attempt,rows)
            self.assertEqual(len(called),2)
            self.assertIn('--probe',called[0]);self.assertIn('--probe',called[1])
            self.assertEqual(len(runtime.state_at(path)['research_decisions']),2)
            after=runtime.state_at(path)
            self.assertEqual(after['claims'],st['claims'])
            self.assertEqual(after['cycles'][:len(st['cycles'])],st['cycles'])
            self.assertEqual(after['research_frontier']['completed_rounds'],1)
            self.assertEqual(result['new_money_claims'],0)
            self.assertEqual(after['cycles'][-1]['research_lane'],'PROBE')
            self.assertFalse(runtime.status_receipt(after,rows)['green_light'])

    def test_single_anchor_expands_gap_via_existing_discovery_and_remembers_failure(self):
        st,rows=sample(1);rows=rows[:1]
        options,frontier=runtime.mechanism_frontier(st,rows)
        self.assertIn('--frontier-facet',options[0])
        facet=options[0][options[0].index('--frontier-facet')+1]
        q=options[0][options[0].index('--question')+1]
        st['cycles'].append({'id':'failed','seed_url':rows[0]['url'],'research_question':q,'money_knowledge_ids':[]})
        next_options,_=runtime.mechanism_frontier(st,rows)
        self.assertNotEqual(next_options[0][next_options[0].index('--frontier-facet')+1],facet)
        # A source-linked verified result is mapped to its NEW facet, not the seed's anchor.
        new={'business_model':'model_00','mechanism':facet,'url':'https://source0.example/new-facet','question':q}
        st['claims']['new']={'id':'new','url':new['url'],'quote':'Example new economic condition','intelligence_status':'money_knowledge','semantic_review':{'supported':True,'relevant':True,'dimension':sorted(runtime.FACET_DIMENSIONS[facet])[0]}}
        st['cycles'].append({'id':'success','source_url':new['url'],'research_question':q,'money_knowledge_ids':['new'],
            'discovery_receipt':{'seed_url':rows[0]['url'],'selected_url':new['url']},'frontier_source':new})
        m=runtime.commercial_model_maps(st,rows)['model_00']
        self.assertEqual(m['facets'][facet]['claim_ids'],['new'])
        self.assertEqual(m['facets']['service_unit_economics']['claim_ids'],['anchor-0'])
