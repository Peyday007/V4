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
if __name__=='__main__':unittest.main()
