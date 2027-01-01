"""Adversarial tests for action allocation, discovery and scoped knowledge reuse.
All synthetic evidence below is test data, not commercial findings."""
import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import research_policy as policy
import public_discovery as discovery
import runtime
from test_money import REVIEW

def action(kind,model,facet='market_demand',**kw):
    return dict(kind=kind,model=model,facet=facet,root=None,anchored=True,missing_count=4,**kw)

def evidence(cid,url,quote,dimension):
    return dict(id=cid,url=url,quote=quote,statement=quote,intelligence_status='money_knowledge',money_dimension=dimension,
                semantic_review=dict(REVIEW,supported=True,relevant=True,dimension=dimension),value=None)

def fixture(name='equipment_rental_intermediation'):
    row={'business_model':name,'mechanism':'service_unit_economics','url':'https://supplier.example.org/price',
         'question':'What price and direct costs determine rental operator margin?'}
    c=evidence('a',row['url'],'Equipment rental pricing includes a service fee and equipment cost.','pricing_margin')
    return {'claims':{'a':c},'cycles':[{'id':'old','source_url':row['url'],'research_question':row['question'],'money_knowledge_ids':['a']}]},[row]

class ResearchPolicyTest(unittest.TestCase):
    def test_award_question_uses_its_own_inline_snapshot(self):
        import market_sources as market
        import research_preflight as preflight

        def post(url, payload):
            phrase = payload['filters']['keywords'][0]
            amount = 150 if changed and phrase == 'warehouse floors' else 100
            return {'results': [{'generated_internal_id': 'C1', 'Award Amount': amount,
                                 'Awarding Agency': 'Agency', 'Recipient Name': 'Supplier',
                                 'Description': 'industrial cleaning services for warehouse floors',
                                 'Award ID': 'C1', 'Start Date': '2026-01-01'}]}

        for changed in (False, True):
            for reverse in (False, True):
                with self.subTest(changed=changed, reverse=reverse):
                    phrases = ['industrial cleaning', 'warehouse floors']
                    if reverse:
                        phrases.reverse()
                    queries = [dict(kind='contracts', phrase=p, candidates=[p], decision_target='rate')
                               for p in phrases]
                    plan = dict(queries=queries, candidates=[dict(name=q['phrase'], queries=[q]) for q in queries])
                    bundle = preflight.collect(plan, market.Sources(post=post), None)
                    hits = [row['hits'][0] for row in bundle['search_cache']]
                    self.assertEqual(hits[0]['url'], hits[1]['url'])
                    hashes = [hashlib.sha256(h['text'].encode()).hexdigest() for h in hits]
                    self.assertEqual(len(bundle['pages']), 2 if changed else 1)
                    receipts = {r['phrase']: r for r in bundle['question_screen_receipts']}
                    self.assertEqual([receipts[p]['text_sha256'] for p in phrases], hashes)
                    loaded = market.Sources(prepared=bundle)
                    self.assertIsNone(loaded.prepared_page(dict(kind='contracts', url=hits[0]['url'])))
                    for q, hit in zip(queries, hits):
                        self.assertEqual(loaded.read(loaded.search(q)[0], None), hit['text'])

                    # Exercise the real validator, including a saved pre-fix bundle
                    # that wrongly attributed the first snapshot to both questions.
                    second = receipts[phrases[1]]
                    def validate(i):
                        decision = dict(second, text_sha256=hashes[i], quote=hits[i]['text'],
                                        decision='ANSWERS_QUESTION', reason='Controlled source binding test only')
                        response = dict(protocol='gb2_decision_preflight_review_v1',
                                        bundle_fingerprint=preflight.fingerprint(bundle), decisions=[decision])
                        return preflight.validate_decision_readiness(bundle, response)
                    self.assertEqual(validate(1), 1)
                    if changed:
                        with self.assertRaises(ValueError):
                            validate(0)
                        second['text_sha256'] = hashes[0]
                        bundle['pages'] = [p for p in bundle['pages'] if p['text_sha256'] == hashes[0]]
                        with self.assertRaises(ValueError):
                            validate(0)

    def test_last_decision_gate_outranks_routine_candidate_rank(self):
        a=action('direct_deep','incumbent',commercial_signal=2);a['missing_count']=5
        b=action('direct_probe','challenger');b['missing_count']=1
        picked,_=policy.select([a,b],[],1)
        self.assertEqual(picked[0]['model'],'challenger')
        self.assertIn('relative_cost',picked[0]['decision_components'])

    def test_method_feedback_rewards_scope_progress_not_volume(self):
        a=action('direct_probe','a');b=action('linked_probe','b')
        history=[]
        for _ in range(8):
            history.append(dict(a,elapsed_seconds=10,outcome={'new_claim_ids':['x','y','z'],'facet_progress':False}))
            history.append(dict(b,elapsed_seconds=10,outcome={'new_claim_ids':['one'],'facet_progress':True}))
        ranked=policy.rank([a,b],history)
        self.assertEqual(ranked[0]['model'],'b')
        self.assertGreater(ranked[0]['decision_components']['facet_observations'],0)

    def test_observed_cost_changes_choice(self):
        a=action('direct_probe','a');b=action('linked_probe','b')
        hist=[dict(a,elapsed_seconds=120,outcome={'facet_progress':True}) for _ in range(8)]+[dict(b,elapsed_seconds=5,outcome={'facet_progress':True}) for _ in range(8)]
        rank=policy.rank([a,b],hist)
        self.assertEqual(rank[0]['model'],'b')
        self.assertTrue(rank[0]['decision_components']['cost_is_observed'])

    def test_search_churn_cannot_starve_evidence(self):
        search=action('source_search','a');search['missing_count']=1;search['correction']=True
        probe=action('direct_probe','b');probe['missing_count']=6
        hist=[dict(search,outcome={'new_lead_ids':['x']},elapsed_seconds=1) for _ in range(3)]
        chosen,_=policy.select([search,probe],hist,1)
        self.assertEqual(chosen[0]['model'],'b')
        self.assertEqual(chosen[0]['selection_reason'],'prevent discovery-only churn')

    def test_breadth_debt_can_displace_incumbent(self):
        deep=action('direct_deep','incumbent');h=action('hypothesis','__breadth__')
        history=[dict(deep,elapsed_seconds=20,outcome={'facet_progress':True}) for _ in range(12)]
        chosen,_=policy.select([deep,h],history,1)
        self.assertEqual(chosen[0]['kind'],'hypothesis')

    def test_exhausted_scoped_catalog_creates_search_actions_without_inventing_evidence(self):
        st,rows=fixture();st['cycles'].extend({'id':f'failed-{f}','seed_url':rows[0]['url'],
                  'research_question':runtime.gap_question('equipment_rental_intermediation',f),'money_knowledge_ids':[]}
                  for f in ['acquisition','cash_timing','fulfillment_capacity','market_demand','risk_and_obligations'])
        self.assertEqual(runtime.mechanism_candidates(st,rows),[])
        _,f=runtime.mechanism_frontier(st,rows,autonomous=True)
        self.assertGreater(f['action_kind_counts']['source_search'],0)
        self.assertFalse(runtime.status_receipt(st,rows)['green_light'])

    def test_public_search_leads_are_unverified_then_real_scope_admission(self):
        name='equipment_rental_intermediation';st,rows=fixture(name)
        quote='The equipment rental platform completed 20,000 paid orders in 2025.'
        url='https://operator.example.org/paid-orders'
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'state.json';path.write_text(json.dumps(st))
            catalog=Path(d)/'catalog.json';catalog.write_text(json.dumps({'sources':rows}))
            args=SimpleNamespace(state=str(path),url=url,question=runtime.gap_question(name,'market_demand'),sources_file=str(catalog),legacy_index=None)
            response={'query':'equipment rental paid orders','leads':[{'url':url,'title':'Equipment rental paid orders','provider':'duckduckgo_html','overlap':3}],'provider_errors':[]}
            with patch.object(discovery,'find_leads',return_value=response):
                ids=runtime.search_public_action(args,name,'market_demand',0,rows)
            self.assertEqual(len(ids),1)
            after=runtime.state_at(path)
            self.assertEqual(after['claims'],st['claims'])
            self.assertIn('market_demand',runtime.commercial_model_maps(after,rows)[name]['missing_facets'])
            review=dict(REVIEW,dimension='market_demand',supported=True,relevant=True,next_question=None)
            with patch.object(discovery,'fetch',return_value=quote.encode()),patch.object(runtime,'ask',return_value=review):
                runtime.gb2(args)
            after=runtime.state_at(path)
            self.assertIn('market_demand',runtime.commercial_model_maps(after,rows)[name]['facets'])
            self.assertEqual(after['claims']['a'],st['claims']['a'])
            self.assertFalse(runtime.status_receipt(after,rows)['green_light'])

    def test_scope_reuse_rejects_generic_overlap_and_wrong_industry(self):
        usps=evidence('x','https://usps.com/price','Access YouTube Player. Postcards cost $0.26.','pricing_margin')
        freight=evidence('y','https://source.example.org/broker','Freight brokerage earns the difference between shipper price and carrier cost.','pricing_margin')
        self.assertFalse(runtime.reuse_eligible('prepaid_event_access','service_unit_economics',usps))
        self.assertFalse(runtime.reuse_eligible('franchise_brokerage','brokerage_spread',freight))
        self.assertFalse(runtime.reuse_eligible('equipment_rental_intermediation','market_demand',freight))

    def test_scoped_reference_can_be_reused_without_duplicating_claim(self):
        name='equipment_rental_intermediation';st,rows=fixture(name)
        cid='ref';st['claims'][cid]=evidence(cid,'https://provider.example.org/payout','Equipment rental operators receive cleared rental payouts after delivery.','cash_conversion')
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'s.json';path.write_text(json.dumps(st));args=SimpleNamespace(state=str(path))
            self.assertTrue(runtime.reuse_eligible(name,'cash_timing',st['claims'][cid]))
            with patch.object(runtime,'ask',return_value={'supported':True,'relevant':True,'reason':'Explicit equipment rental payout terms'}):
                self.assertTrue(runtime.reuse_scope(args,name,'cash_timing',cid,rows))
            after=runtime.state_at(path)
            self.assertEqual(after['claims'],st['claims'])
            self.assertEqual(runtime.commercial_model_maps(after,rows)[name]['facets']['cash_timing']['claim_ids'],[cid])
            self.assertFalse(runtime.status_receipt(after,rows)['green_light'])
            # Altered quote invalidates the scope receipt.
            after['claims'][cid]['quote']='Equipment rental operators receive cash before delivery.'
            self.assertNotIn('cash_timing',runtime.commercial_model_maps(after,rows)[name]['facets'])

    def test_public_result_parser_filters_private_and_known(self):
        raw=b'<rss version="2.0"><channel><item><title>Rental operator prices and costs</title><link>https://operator.example.org/prices</link></item><item><title>Rental operator costs</title><link>https://127.0.0.1/</link></item></channel></rss>'
        result=discovery.find_leads('rental operator prices costs',set(),fetcher=lambda u:raw)
        self.assertEqual([x['url'] for x in result['leads']],['https://operator.example.org/prices'])
        self.assertFalse(discovery.public_url('https://localhost/'))
        self.assertFalse(discovery.public_url('https://user:pass@operator.example.org/'))
        self.assertFalse(discovery.public_url('https://169.254.169.254/'))
        self.assertEqual(discovery.find_leads('rental operator prices costs',{('operator.example.org','/prices','')},fetcher=lambda u:raw)['leads'],[])
        def unavailable(u):raise OSError('provider denied')
        res=discovery.find_leads('rental operator prices costs',set(),fetcher=unavailable,filings=('rental',))
        self.assertEqual(len(res['provider_errors']),2);self.assertEqual(res['leads'],[])

    def test_sitemap_location_does_not_prove_a_complete_response(self):
        import market_sources as market
        good = b'<urlset><url><loc>https://example.org/coffee</loc></url></urlset>'
        other = good.replace(b'/coffee', b'/coffee-beans')
        rss = b'<rss><channel><item><title>coffee</title><link>https://example.org/coffee2</link></item></channel></rss>'
        for name, raw, partial in (
            ('encoding', b'<?xml version="1.0" encoding="x-user-defined"?>' + other, False),
            ('truncated', other[:-9], True),
            ('gateway', other.replace(b'urlset', b'html'), False),
            ('invalid address', other.replace(b'example.org', b'[bad'), False),
            ('missing address', other.replace(b'https://example.org/coffee-beans', b''), False),
            ('invalid port', other.replace(b'example.org', b'example.org:bad'), False),
            ('corrupt gzip', b'\x1f\x8b\x08\x00' + bytes(6) + b'\x07' + bytes(12), False),
        ):
            with self.subTest(name=name):
                def fetch(url, **kwargs):
                    return {'bad': raw, 'good': good}.get(url, rss)
                index = market.Index(fetch, ['bad', 'good'])
                sources = market.Sources(index=index, fetch=fetch)
                query = {'kind': 'web', 'phrase': 'coffee'}
                urls = {r['url'] for r in sources.search_preflight(query)}
                self.assertEqual([e['sitemap'] for e in index.errors], ['bad'])
                self.assertEqual(index.retry_attempts, 0)
                expected = {'https://example.org/coffee', 'https://example.org/coffee2'}
                if partial:
                    expected.add('https://example.org/coffee-beans')
                self.assertEqual(urls, expected)
                receipt = sources.web_search_observation(query)
                self.assertEqual(receipt['status'], 'INCOMPLETE')
                self.assertEqual(receipt['providers'], {'publisher_index': 'FAILED', 'public_web': 'RETURNED'})
                self.assertNotIn(('web', 'coffee'), sources.cache)

    def test_sitemap_reads_declared_text_and_ignores_extension_locations(self):
        import market_sources as market
        raw = ('<s:urlset xmlns:s="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:image="urn:image">'
               '<s:url><s:loc>https://example.org/coffee?a=1&amp;b=2</s:loc>'
               '<image:image><image:loc>https://example.org/photo</image:loc></image:image>'
               '</s:url></s:urlset>').encode('utf-16')
        index = market.Index(lambda *a, **kw: raw, ['good'])
        self.assertEqual(index.errors, [])
        self.assertEqual([url for url, _ in index.pages], ['https://example.org/coffee?a=1&b=2'])

    def test_unrecognized_sitemap_encoding_keeps_other_publishers_and_web(self):
        import market_sources as market
        def fetch(url, **kwargs):
            if url == 'bad':
                return b'<?xml version="1.0" encoding="x-user-defined"?><html/>'
            if url == 'good':
                return b'<urlset><url><loc>https://example.org/coffee</loc></url></urlset>'
            self.assertTrue(url.startswith('https://www.bing.com/search?'))
            return b'<rss><channel><item><title>coffee</title><link>https://example.org/coffee2</link></item></channel></rss>'
        index = market.Index(fetch, ['bad', 'good'])
        self.assertEqual([e['sitemap'] for e in index.errors], ['bad'])
        self.assertEqual(index.retry_attempts, 0)
        sources = market.Sources(index=index, fetch=fetch)
        query = {'kind': 'web', 'phrase': 'coffee'}
        self.assertEqual([r['url'] for r in sources.search_preflight(query)],
                         ['https://example.org/coffee', 'https://example.org/coffee2'])
        receipt = sources.web_search_observation(query)
        self.assertEqual(receipt['status'], 'INCOMPLETE')
        self.assertEqual(receipt['providers'], {'publisher_index': 'FAILED', 'public_web': 'RETURNED'})
        self.assertNotIn(('web', 'coffee'), sources.cache)

    def test_unrecognized_rss_encoding_preserves_publisher_leads(self):
        import market_sources as market
        raw = b'<?xml version="1.0" encoding="x-user-defined"?><rss><channel/></rss>'
        def fetch(url, **kwargs):
            if url == 'good':
                return b'<urlset><url><loc>https://example.org/coffee</loc></url></urlset>'
            self.assertTrue(url.startswith('https://www.bing.com/search?'))
            return raw
        sources = market.Sources(index=market.Index(fetch, ['good']), fetch=fetch)
        query = {'kind': 'web', 'phrase': 'coffee'}
        self.assertEqual([r['url'] for r in sources.search_preflight(query)],
                         ['https://example.org/coffee'])
        receipt = sources.web_search_observation(query)
        self.assertEqual(receipt['status'], 'INCOMPLETE')
        self.assertEqual(receipt['providers'], {'publisher_index': 'RETURNED', 'public_web': 'FAILED'})
        self.assertNotIn(('web', 'coffee'), sources.cache)
        result = discovery.find_leads('coffee prices', set(), fetcher=fetch)
        self.assertEqual([e['provider'] for e in result['provider_errors']], ['bing_rss'])

    def test_missing_rss_channel_is_provider_error_not_empty_success(self):
        raw=b'<rss><item><title>Rental operator prices and costs</title><link>https://operator.example.org/prices</link></item></rss>'
        result=discovery.find_leads('rental operator prices costs',set(),fetcher=lambda u:raw)
        self.assertEqual(result['leads'],[])
        self.assertEqual(len(result['provider_errors']),1)
        self.assertEqual(result['provider_errors'][0]['provider'],'bing_rss')
        self.assertIn('RSS channel',result['provider_errors'][0]['error'])
        valid=discovery.find_leads('rental operator prices costs',set(),fetcher=lambda u:b'<rss version="2.0"><channel/></rss>')
        self.assertEqual(valid['leads'],[])
        self.assertEqual(valid['provider_errors'],[])

    @staticmethod
    def proposal():
        return {'name':'specialty_tool_repair','payer':'contractor','value':'repair of failed construction tools','collector':'repair operator','anchor':'service_unit_economics','cash_capture':'customer repair fee less technician labor','direct_cost':'technician labor and parts','cash_sequence':'deposit versus purchase of parts','falsifier':'Do contractors pay a repair fee above technician and parts costs?','advantage':'avoided work interruption compared with buying replacement equipment','access':'contact contractors through existing repair intake channels','test_terms':'tool downtime repair fees','basis':[]}

    @staticmethod
    def screen(**kw):
        return dict({'index':0,'independent':True,'advantage':True,'testable':True,'distinct':True,'reason':'A concrete value exchange with a testable cost condition.'},**kw)

    def test_skeptical_screen_can_reject_plausible_but_generic_idea(self):
        st,rows=fixture()
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'s.json';path.write_text(json.dumps(st));args=SimpleNamespace(state=str(path))
            with patch.object(runtime,'ask',side_effect=[{'hypotheses':[self.proposal()]},{'reviews':[self.screen(distinct=False)]}]):
                runtime.generate_hypotheses(args,rows)
            after=runtime.state_at(path)
            self.assertEqual(after['research_hypotheses'],{})
            self.assertFalse(after['discovery_batches'][0]['reviews'][0]['distinct'])
            self.assertEqual(after['claims'],st['claims'])

    def test_recombination_requires_real_distinct_scoped_relationships(self):
        st,rows=fixture();context=[{'index':0,'id':'a','scope':'rental','facet':'service_unit_economics','quote':'A direct price and cost.'},{'index':1,'id':'b','scope':'storage','facet':'cash_timing','quote':'A deposit term.'}]
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'s.json';path.write_text(json.dumps(st));args=SimpleNamespace(state=str(path))
            bad=dict(self.proposal(),basis=[{'index':0,'link':'Potential transfer'},{'index':9,'link':'Invented source'}])
            with patch.object(runtime,'discovery_inputs',return_value=(context,{},'recombination',{})),patch.object(runtime,'ask',return_value={'hypotheses':[bad]}) as ask:
                runtime.generate_hypotheses(args,rows)
                self.assertEqual(ask.call_count,1)
            self.assertFalse(runtime.state_at(path)['research_hypotheses'])
            good=dict(self.proposal(),basis=[{'index':0,'link':'Possible comparable fee structure'},{'index':1,'link':'Potential deposit terms'}])
            with patch.object(runtime,'discovery_inputs',return_value=(context,{},'recombination',{})),patch.object(runtime,'ask',side_effect=[{'hypotheses':[good]},{'reviews':[self.screen()]}]):
                runtime.generate_hypotheses(args,rows)
            after=runtime.state_at(path)
            self.assertEqual(after['research_hypotheses']['specialty_tool_repair']['basis_claim_ids'],['a','b'])
            self.assertEqual(after['claims'],st['claims'])

    def test_delayed_strategy_feedback_rewards_verified_anchors_and_depth(self):
        st={'research_hypotheses':{},'discovery_batches':[],'search_receipts':{}}
        for method in policy.DISCOVERY_METHODS:
            name=method+'_candidate'
            st['research_hypotheses'][name]={'discovery_method':method,'anchor':'brokerage_spread'}
            st['discovery_batches'].append({'method':method,'admitted':[name],'elapsed_seconds':1})
        maps={'imbalance_candidate':{'facets':{'brokerage_spread':{},'market_demand':{},'cash_timing':{}}},'friction_candidate':{'facets':{'acquisition':{}}}}
        for v in range(3):
            st['search_receipts'][runtime.search_receipt_key('cash_structure_candidate','brokerage_spread',v)]={'provider_errors':['access blocked'],'lead_ids':[]}
        stats=policy.discovery_feedback(st,maps,{'imbalance_candidate'},runtime.search_receipt_key)
        self.assertEqual(stats['imbalance']['anchored'],1)
        self.assertEqual(stats['imbalance']['deepened'],1)
        self.assertEqual(stats['imbalance']['comparable'],1)
        self.assertEqual(stats['friction']['anchored'],0)
        self.assertEqual(stats['cash_structure']['unresolved'],1)
        self.assertEqual(stats['cash_structure']['exhausted'],0)
        context=[{'scope':'a'},{'scope':'b'}]
        self.assertEqual(policy.choose_discovery_method(context,stats)[0],'imbalance')

    def test_cold_start_composition_does_not_displace_candidate_review(self):
        a=action('candidate_review','existing')
        h=action('hypothesis','__breadth__',first_generation_trial=True)
        chosen,_=policy.select([a,h],[],2)
        self.assertEqual([x['kind'] for x in chosen],['candidate_review','hypothesis'])
        self.assertEqual(policy.select([a,h],[],1)[0][0]['kind'],'candidate_review')

    def test_condition_context_uses_current_scoped_ids_and_prefers_problem_signal(self):
        st={'claims':{'generic':{'quote':'The fee is based on the amount.'},'urgent':{'quote':'Urgent downtime causes delays and expensive refunds.'},'unscoped':{'quote':'An urgent shortage causes heavy loss.'}}}
        maps={'a':{'facets':{'cash_timing':{'claim_ids':['urgent','generic']}}}}
        packet=policy.discovery_context(st,maps)
        self.assertEqual([x['id'] for x in packet],['urgent'])

    def test_live_candidate_queries_use_market_language_not_invented_labels(self):
        real=[
            ('consignment_risk_transfer','consignment resale clothing','Consignment clothing commission rates','What is the intermediary’s liability if the item is damaged before sale?'),
            ('perishable_local_produce_distribution','local farm surplus','Farmers sell surplus harvest','What is the marginal cost of coordinating a small-batch delivery versus the value of preventing spoilage?'),
            ('underutilized_specialized_equipment_sharing','niche industrial tool sharing','Equipment rental and hire rates','How is the insurance liability managed and priced for micro-usage events?'),
            ('tool_sharing_with_guaranteed_payment_for_logistics','heavy machinery rental coordination','Equipment rental rates and terms','Is the broker’s fee structure transparently separated from the tool rental fee?'),
            ('data_licensing_with_guaranteed_fulfillment_and_payment','niche operational log data licensing','Dataset license pricing','What is the verifiable metric for successful delivery that triggers payment?'),
        ]
        for i,(name,test,title,q) in enumerate(real):
            h={'test_terms':test,'anchor':'brokerage_spread','falsifier':q,'discovery_protocol':policy.DISCOVERY_VERSION}
            topic,groups=discovery.transaction_topic(name,h)
            self.assertTrue(discovery.lead_matches_scope('https://operator.example.org/market',title,groups),name)
            queries=discovery.query_variants(name,'brokerage_spread',hypothesis=h)
            self.assertFalse(any('guaranteed' in v or 'underutilized' in v for v in queries))
            self.assertTrue(all(len(v.split())<=7 for v in queries))
            state={'research_hypotheses':{name:h}}
            self.assertEqual(runtime.discovery_question(state,name,'brokerage_spread')==q,i==1)
            self.assertFalse(discovery.lead_matches_scope('https://dictionary.cambridge.org/us/dictionary/english/customer',title,groups))
        self.assertIn(discovery.HYPOTHESIS_SEARCH_PROTOCOL,runtime.search_receipt_key(real[0][0],'brokerage_spread',0))
        self.assertIn(discovery.SEARCH_PROTOCOL,runtime.search_receipt_key('freight_brokerage','brokerage_spread',0))

    def test_falsifier_drives_first_same_scope_search(self):
        st,rows=fixture();h=dict(self.proposal(),discovery_protocol=policy.DISCOVERY_VERSION)
        name=h['name'];st['research_hypotheses']={name:h}
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'s.json';path.write_text(json.dumps(st));args=SimpleNamespace(state=str(path))
            hit={'url':'https://repair.example.org/tool-repair-costs','title':'Construction specialty tool repair costs','provider':'duckduckgo_html'}
            with patch.object(discovery,'find_leads',return_value={'leads':[hit],'query':'tool repair prices','provider_errors':[]}) as search:
                ids=runtime.search_public_action(args,name,h['anchor'],0,rows)
            self.assertIn('tool repair pricing fees',search.call_args.args[0])
            self.assertEqual(len(ids),1)
            after=runtime.state_at(path)
            self.assertEqual(after['public_discovery_leads'][ids[0]]['row']['question'],h['falsifier'])
            self.assertEqual(after['claims'],st['claims'])

    def test_hypotheses_never_create_candidate_evidence(self):
        st,rows=fixture()
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'s.json';path.write_text(json.dumps(st));args=SimpleNamespace(state=str(path))
            models={'hypotheses':[self.proposal()]}
            with patch.object(runtime,'ask',side_effect=[models,{'reviews':[self.screen()]}]):runtime.generate_hypotheses(args,rows)
            after=runtime.state_at(path)
            self.assertEqual(after['claims'],st['claims'])
            self.assertIn('specialty_tool_repair',after['research_hypotheses'])
            self.assertEqual(after['discovery_batches'][0]['admitted'],['specialty_tool_repair'])
            self.assertNotIn('specialty_tool_repair',runtime.commercial_model_maps(after,rows))
            _,f=runtime.mechanism_frontier(after,rows,autonomous=True)
            self.assertGreater(f['action_kind_counts']['source_search'],0)

    def test_actual_live_bad_search_results_fail_transaction_scope(self):
        # Actual erroneous titles/URLs from the first live marginal-value run.
        bad=[
            ('prepaid_event_access','Payroll & Workers Comp for Small Businesses | Hourly','https://www.hourly.io/'),
            ('independent_service_delivery','Logging in to the Booking.com Extranet','https://partner.booking.com/en-us/help/account-and-log/settings/logging-bookingcom-extranet'),
            ('print_on_demand_merchandise','pays - Wiktionary, the free dictionary','https://en.wiktionary.org/wiki/pays'),
            ('recurring_residential_cleaning','CUSTOMER | definition in the Cambridge English Dictionary','https://dictionary.cambridge.org/us/dictionary/english/customer'),
            ('freight_brokerage','Factor Menus and Plans - Prepared Meal Delivery Service','https://www.factor75.com/about/menus-and-plans')]
        for name,title,url in bad:
            _,groups=discovery.transaction_topic(name)
            self.assertFalse(discovery.lead_matches_scope(url,title,groups),title)
        _,groups=discovery.transaction_topic('independent_service_delivery')
        self.assertTrue(discovery.lead_matches_scope('https://operator.example.org/moving-labor','Moving labor crew booking terms',groups))
        queries=discovery.query_variants('freight_brokerage','market_demand','What factors besides price make a shipper choose a transport provider?')
        self.assertTrue(all('freight broker loads' in q and not q.startswith('What') for q in queries))
        queries=discovery.query_variants('specialized_industrial_component_sourcing','brokerage_spread',hypothesis={'value':'Sourcing and quality verification of rare or obsolete industrial components'})
        self.assertTrue(all('component' in q and 'quality' in q for q in queries))

    def test_actual_dictionary_claims_cannot_advance_cleaning_candidate(self):
        name='recurring_residential_cleaning'
        row={'business_model':name,'mechanism':'service_unit_economics','url':'https://cleaner.example.org/prices','question':'What prices and costs determine residential cleaning margin?'}
        st={'claims':{},'cycles':[],'public_discovery_leads':{}}
        quote='customer Stores were lowering prices to attract more customers.'
        for facet,url,cid in [('service_unit_economics','https://dictionary.cambridge.org/us/dictionary/english/customer','source-b9274c5b4a738971'),
                              ('acquisition','https://dictionary.cambridge.org/us/thesaurus/buyer','source-1f4d7e171356d63b')]:
            q=runtime.gap_question(name,facet)
            st['public_discovery_leads'][cid]={'row':{'business_model':name,'mechanism':facet,'url':url,'question':q},
                'query':'residential cleaning pricing','title':'CUSTOMER definition','authority':'UNVERIFIED_DISCOVERY_METADATA_ONLY','provider':'duckduckgo_html'}
            st['claims'][cid]=evidence(cid,url,quote,'pricing_margin')
            st['cycles'].append({'source_url':url,'research_question':q,'money_knowledge_ids':[cid]})
        before=copy.deepcopy(st)
        candidate=runtime.commercial_model_maps(st,[row])[name]
        self.assertEqual(set(candidate['excluded_evidence_ids']),set(st['claims']))
        self.assertIn('service_unit_economics',candidate['missing_facets'])
        self.assertIn('acquisition',candidate['missing_facets'])
        self.assertEqual(st,before)
        options,_=runtime.mechanism_frontier(st,[row],autonomous=True)
        self.assertFalse(any('dictionary.cambridge.org' in str(o) for o in options))

    def test_discovered_source_filter_runs_before_model_budget(self):
        _,groups=discovery.transaction_topic('recurring_residential_cleaning')
        wrong='Stores were lowering prices to attract more customers.'
        right='Residential cleaning services charge $120 per visit for a two bedroom home.'
        self.assertFalse(runtime.evidence_passages(wrong,'What is service pricing?',topic_groups=groups))
        spans=runtime.evidence_passages((wrong+' ')*65+right,'What is service pricing?',limit=1,topic_groups=groups)
        self.assertIn(right,spans[0]['quote'])

    def test_candidate_rejection_reports_actual_proposal_and_reason(self):
        st,rows=fixture()
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'s.json';path.write_text(json.dumps(st));args=SimpleNamespace(state=str(path))
            stub=dict(self.proposal(),cash_capture='fee/revenue')
            with patch.object(runtime,'ask',return_value={'hypotheses':[stub]}) as ask:
                runtime.generate_hypotheses(args,rows)
                self.assertEqual(ask.call_count,1)
            after=runtime.state_at(path)
            self.assertEqual(after['research_hypotheses'],{})
            self.assertEqual(after['discovery_batches'][0]['schema_rejections'][0]['reason'],'missing_or_placeholder_economics')
            self.assertEqual(after['discovery_batches'][0]['schema_rejections'][0]['proposal'],stub)
            self.assertEqual(after['claims'],st['claims'])

    def test_hypothesis_requires_explicit_operator_cash_capture_and_falsifier(self):
        st,rows=fixture()
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'s.json';path.write_text(json.dumps(st));args=SimpleNamespace(state=str(path))
            incomplete={'name':'specialty_tool_repair','payer':'contractor','value':'repair tool','collector':'supplier','anchor':'service_unit_economics'}
            with patch.object(runtime,'ask',return_value={'hypotheses':[incomplete]}):runtime.generate_hypotheses(args,rows)
            after=runtime.state_at(path)
            self.assertEqual(after['research_hypotheses'],{})
            self.assertEqual(after['claims'],st['claims'])

if __name__=='__main__':unittest.main()
