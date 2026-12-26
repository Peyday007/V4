"""Session-local retrieval reuse does not reuse the semantic model's answer."""
import hashlib
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import market_sources as m

URL='https://example.com/guide'
BODY='A buyer guide states a price of $200. ' * 30
class Sessions(unittest.TestCase):
    def source(self, fetch):
        return m.Sources(index=SimpleNamespace(search=lambda _: []),fetch=fetch)
    def test_concurrent_same_page_one_fetch_independent_questions(self):
        calls=[]
        def fetch(url,**kwargs):
            if url.endswith('/robots.txt'):return b'User-agent: *\nAllow: /'
            calls.append(url); time.sleep(.02); return BODY.encode()
        s=self.source(fetch)
        item={'kind':'guide','url':URL}
        with ThreadPoolExecutor(8) as ex:
            actual=list(ex.map(lambda _:s.read(item,str),range(8)))
        self.assertEqual(actual,[BODY]*8)
        self.assertEqual(calls,[URL])
        self.assertEqual(s.read(item,str),BODY)
        t=s.read_snapshot_metrics()
        self.assertEqual(t['live_fetches'],1)
        self.assertEqual(t['snapshot_hits']+t['coalesced_waits'],8)
        self.assertEqual(t['cached_pages'],1)
        self.assertGreaterEqual(t['source_fetch_seconds'],0)
        # New session does not reuse previous snapshot.
        self.assertEqual(self.source(fetch).read(item,str),BODY)
        self.assertEqual(len(calls),2)
    def test_failed_read_not_cached_and_distinct_parser_not_reused(self):
        n=0
        def fetch(url,**kwargs):
            nonlocal n
            if url.endswith('/robots.txt'):return b'User-agent: *\nAllow: /'
            n+=1
            if n==1:raise OSError('temporary')
            return BODY.encode()
        s=self.source(fetch); item={'kind':'guide','url':URL}
        with self.assertRaises(OSError):s.read(item,str)
        self.assertEqual(s.read(item,str),BODY)
        self.assertEqual(s.read(item,lambda body:body.upper()),BODY.upper())
        self.assertEqual(n,3)
        self.assertEqual(s.read_snapshot_metrics()['failed_fetches'],1)
    def test_new_source_and_inline_data_never_replaced_with_cached_body(self):
        calls=[]
        def fetch(url,**kwargs):
            if url.endswith('/robots.txt'):return b'User-agent: *\nAllow: /'
            calls.append(url); return (BODY+str(len(calls))).encode()
        s=self.source(fetch)
        item={'kind':'guide','url':URL}
        first=s.read(item,str)
        self.assertEqual(s.read(dict(item,text='explicit recent source body'),str),'explicit recent source body')
        self.assertNotEqual(s.read(dict(item,kind='web'),str),first)
        self.assertNotEqual(s.read(dict(item,kind='web'),str),first)
        self.assertNotEqual(s.read(dict(item,url=URL+'?edition=2'),str),first)
        self.assertEqual(len(calls),4)
    def test_prepared_source_precedes_live_snapshot(self):
        def fail(*a,**k):raise AssertionError('must not fetch a verified prepared page')
        s=self.source(fail)
        s.prepared_pages['guide',URL]=BODY
        self.assertEqual(s.read({'kind':'guide','url':URL},str),BODY)
        self.assertEqual(s.read_snapshot_metrics()['prepared_hits'],1)
        self.assertEqual(s.read_snapshot_metrics()['live_fetches'],0)
    def test_short_body_and_denial_not_cached(self):
        calls=[]
        def fetch(url,**kwargs):
            if url.endswith('/robots.txt'):return b'User-agent: *\nAllow: /'
            calls.append(url);return b'too short'
        s=self.source(fetch)
        for _ in range(2):
            with self.assertRaises(ValueError):
                s.read({'kind':'guide','url':URL},str)
        self.assertEqual(len(calls),2)
        self.assertEqual(s.read_snapshot_metrics()['cached_pages'],0)
    def test_parallel_distinct_paths_share_exact_host_rules(self):
        # Representative actual Run21 reviewed URLs, with controlled rules.
        urls=['https://homeguide.com/costs/garage-floor-repair-cost',
              'https://homeguide.com/costs/ac-coil-cleaning-cost']
        calls=[]; start=threading.Barrier(2)
        def fetch(url,**kwargs):
            calls.append(url)
            if url.endswith('/robots.txt'):
                time.sleep(.06)
                return b'User-agent: *\nDisallow: /costs/ac-coil-cleaning-cost'
            return BODY.encode()
        src=self.source(fetch)
        def run(url):
            start.wait()
            try:return src.read({'kind':'guide','url':url},str)
            except ValueError:return 'BLOCKED'
        with ThreadPoolExecutor(2) as ex:
            self.assertEqual(list(ex.map(run,urls)),[BODY,'BLOCKED'])
        self.assertEqual(calls.count('https://homeguide.com/robots.txt'),1)
        self.assertNotIn(urls[1],calls)
        self.assertEqual(src.robots_snapshot_metrics()['rule_fetches'],1)
        self.assertEqual(src.robots_snapshot_metrics()['coalesced_waits'],1)

    def test_transient_robots_error_holds_all_waiters_then_retries(self):
        calls=[]; start=threading.Barrier(2)
        urls=['https://example.com/a','https://example.com/b']
        def fetch(url,**kwargs):
            calls.append(url)
            if url.endswith('/robots.txt'):
                if calls.count(url)==1:
                    time.sleep(.06)
                    raise OSError('controlled timeout obtaining host policy')
                return b'User-agent: *\nAllow: /'
            return BODY.encode()
        src=self.source(fetch)
        def run(url):
            start.wait()
            try:return src.read({'kind':'web','url':url},str)
            except OSError:return 'RETRYABLE'
        with ThreadPoolExecutor(2) as ex:
            self.assertEqual(list(ex.map(run,urls)),['RETRYABLE','RETRYABLE'])
        self.assertEqual(calls,['https://example.com/robots.txt'])
        self.assertEqual(src.robots_snapshot_metrics()['failed_rule_fetches'],1)
        self.assertEqual(src.read({'kind':'web','url':urls[0]},str),BODY)
        self.assertEqual(calls.count('https://example.com/robots.txt'),2)

    def test_http_rule_status_preserves_allow_absent_and_deny_errors(self):
        for code,allowed in [(404,True),(410,True),(403,False),(429,False),(503,False)]:
            with self.subTest(code=code):
                calls=[]
                def fetch(url,**kwargs):
                    calls.append(url)
                    if url.endswith('/robots.txt'):
                        raise m.web.HTTPError(url,code,'control',None,None)
                    return BODY.encode()
                src=self.source(fetch)
                self.assertEqual(src.allowed(URL),allowed)
                self.assertEqual(src.allowed(URL+'?new=1'),allowed)
                self.assertEqual(calls,['https://example.com/robots.txt'])
                self.assertEqual(src.robots_snapshot_metrics()['cache_hits'],1)

    def test_no_rule_reuse_across_hosts_or_sessions(self):
        calls=[]
        def fetch(url,**kwargs):
            calls.append(url)
            return b'User-agent: *\nDisallow: /' if 'restricted.example.com' in url else b'User-agent: *\nAllow: /'
        s=self.source(fetch)
        self.assertTrue(s.allowed(URL))
        self.assertFalse(s.allowed('https://restricted.example.com/a'))
        self.assertTrue(self.source(fetch).allowed(URL))
        self.assertEqual(calls.count('https://example.com/robots.txt'),2)

    def test_preflight_timing_is_not_part_of_review_bundle(self):
        import contextlib, io, json, sys, tempfile
        from pathlib import Path
        from unittest.mock import patch
        import research_preflight as pre
        import gpu_session
        src=self.source(lambda *a,**k: self.fail('no network in CLI control'))
        plan={'queries':[]}
        bundle={'ledger_fingerprint':'exact-control','query_count':0,
                'prepared_candidate_count':0,'question_screened_candidate_count':0,
                'native_source_search_receipts':[]}
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            state=root/'state.json'; state.write_text('{}')
            catalog=root/'catalog.json'; catalog.write_text('{"sources":[]}')
            out=root/'bundle.json'; stdout=io.StringIO()
            with patch.object(sys,'argv',['research_preflight','--state',str(state),
                        '--output',str(out),'--fetch','--transport-only']), \
                 patch.object(gpu_session,'CATALOG',catalog), \
                 patch.object(gpu_session,'starting_ledger',return_value=({},None)), \
                 patch.object(m,'catalogue',return_value={}), \
                 patch.object(m,'Sources',return_value=src), \
                 patch.object(pre,'prepare_plan',return_value=plan), \
                 patch.object(pre,'collect',return_value=bundle) as collect, \
                 contextlib.redirect_stdout(stdout):
                pre.main()
            self.assertEqual(json.loads(out.read_text()),bundle)
            self.assertEqual(pre.fingerprint(json.loads(out.read_text())),pre.fingerprint(bundle))
            collect.assert_called_once()
            summaries=[json.loads(line) for line in stdout.getvalue().splitlines()]
            timing=[r for r in summaries if r.get('protocol')=='gb2_cpu_preflight_transport_timing_v1']
            self.assertEqual(len(timing),1)
            self.assertGreaterEqual(timing[0]['plan_wall_seconds'],0)
            self.assertGreaterEqual(timing[0]['collect_wall_seconds'],0)
            self.assertGreaterEqual(timing[0]['source_init_wall_seconds'],0)
            self.assertEqual(timing[0]['generic_index']['completed_build_sitemap_requests'],0)
            self.assertEqual(timing[0]['robots']['rule_fetches'],0)

class LazyIndex(unittest.TestCase):
    def test_exact_direct_reads_do_not_initialize_unrelated_guide_index(self):
        from unittest.mock import patch
        calls=[]
        def fetch(url,**kwargs):
            calls.append(url)
            if url.endswith('/robots.txt'):return b'User-agent: *\nAllow: /'
            if url in m.SITEMAPS:return b'<urlset/>'
            return BODY.encode()
        with patch.object(m,'web_search',side_effect=AssertionError('unexpected generic search')):
            src=m.Sources(fetch=fetch)
            self.assertEqual(src.read({'kind':'web','url':URL},str),BODY)
            self.assertEqual(calls,['https://example.com/robots.txt',URL])
            self.assertEqual(src.index_snapshot_metrics()['completed_build_sitemap_requests'],0)
            self.assertFalse(src.index_snapshot_metrics()['catalogue_available'])
            # A later explicit request for the existing catalogue still builds it.
            self.assertEqual(src.index.pages,[])
            self.assertEqual(set(calls[2:]),set(m.SITEMAPS))
            self.assertEqual(len(calls),2+len(m.SITEMAPS))
            self.assertEqual(src.index_snapshot_metrics()['completed_build_sitemap_requests'],len(m.SITEMAPS))

    def test_prepared_cache_and_nonweb_search_do_not_build_index(self):
        from unittest.mock import patch
        calls=[]
        def fetch(url,**kwargs):
            calls.append(url)
            return b'<urlset/>'
        prepared={'search_cache':[{'kind':'web','phrase':'retained query','hits':[{'url':URL}]}]}
        with patch.object(m,'filings',return_value=[{'kind':'filing','url':URL}]):
            src=m.Sources(fetch=fetch,prepared=prepared)
            self.assertEqual(src.search({'kind':'web','phrase':'retained query'}),[{'url':URL}])
            self.assertEqual(src.search({'kind':'filing','phrase':'supplier contract'}),[{'kind':'filing','url':URL}])
            self.assertEqual(calls,[])

    def test_late_concurrent_web_search_keeps_full_index_and_ranked_hits(self):
        from unittest.mock import patch
        calls=[];guard=threading.Lock()
        def fetch(url,**kwargs):
            with guard:calls.append(url)
            time.sleep(.001)
            return b'<urlset><loc>https://example.com/courier-delivery-rates</loc><loc>https://example.com/fence-installation-prices</loc></urlset>'
        with patch.object(m,'web_search',side_effect=lambda q,fetch:[{'kind':'web','url':'https://example.com/search','title':q,'snippet':''}]):
            src=m.Sources(fetch=fetch)
            self.assertEqual(calls,[])
            queries=[{'kind':'web','phrase':'courier delivery rates'},{'kind':'web','phrase':'fence installation prices'}]
            with ThreadPoolExecutor(2) as pool:
                results=list(pool.map(src.search,queries))
            self.assertEqual(len(calls),len(m.SITEMAPS))
            self.assertEqual(set(calls),set(m.SITEMAPS))
            self.assertEqual([r[0]['url'] for r in results],['https://example.com/courier-delivery-rates','https://example.com/fence-installation-prices'])
            self.assertEqual([r[-1]['title'] for r in results],[q['phrase'] for q in queries])
            self.assertEqual(src.search(queries[0]),results[0])
            self.assertEqual(len(calls),len(m.SITEMAPS))


if __name__=='__main__':unittest.main()
