"""Controlled concurrency of the existing exact-key search transport; no network."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier,Event,Lock,get_ident
import unittest
from unittest.mock import patch
from test_execution_workbench_search_diagnostics import source_for,HIT,Script


class ObservedLock:
    """Witness distinct callers crossing the existing short cache lock."""
    def __init__(self):
        self.lock=Lock();self.ids=set();self.both=Event()
    def __enter__(self):
        self.lock.acquire();return self
    def __exit__(self,*unused):
        self.ids.add(get_ident())
        if len(self.ids)>=2:self.both.set()
        self.lock.release()


def concurrent_same_key(name,case,*,refresh=False):
    entered=Event();release=Event();counter=Lock()
    index_calls=[];web_calls=[]
    def index(phrase):
        with counter:
            index_calls.append(phrase);n=len(index_calls)
        entered.set()
        if not release.wait(5):raise AssertionError("controlled provider not released")
        if case=="failed_then_success" and n==1:raise OSError("controlled first route failed")
        return [] if case=="clean_empty" else [HIT]
    def web(phrase,*unused):
        with counter:web_calls.append(phrase)
        if case=="partial":raise OSError("controlled partial route failure")
        return []
    source=source_for(index)
    witness=ObservedLock();source.lock=witness
    launch=Barrier(2)
    def call(phrase):
        launch.wait(5)
        reader=source.refresh_search_with_acquisition if refresh else source.search_with_acquisition
        return reader(dict(kind="web",phrase=phrase))
    with patch("market_sources.web_search",side_effect=web),ThreadPoolExecutor(max_workers=2) as pool:
        a=pool.submit(call,name);b=pool.submit(call,"  "+name.upper().replace(" ","   ")+" ")
        try:
            assert entered.wait(5),"controlled provider never started"
            assert witness.both.wait(5),"both callers must cross the cache lock before provider is released"
        finally:release.set()
        results=[a.result(timeout=5),b.result(timeout=5)]
    return source,results,index_calls,web_calls


class SearchSingleFlight(unittest.TestCase):
    def test_same_key_success_clean_empty_and_partial_share_one_acquisition(self):
        for name,case in (("Fixture inspection","success"),("Fixture document handling","clean_empty"),
                          ("Fixture equipment schedule","partial")):
            with self.subTest(case=case):
                source,results,index,web=concurrent_same_key(name,case)
                self.assertEqual(len(index),1)
                self.assertEqual(len(web),1)
                a,b=results
                self.assertEqual(a[:2],b[:2])
                self.assertEqual({a[2]["mode"],b[2]["mode"]},{"ACQUIRED","CACHE_REPLAY"})
                self.assertEqual(a[2]["id"],b[2]["id"])
                self.assertIsNotNone(a[2]["id"])
                self.assertEqual(a[2]["provider_key"],b[2]["provider_key"])
                self.assertEqual(bool(a[0]),case!="clean_empty")
                self.assertEqual(bool(a[1]),case=="partial")
                self.assertEqual(getattr(source,"_search_key_locks",{}),{})

    def test_distinct_keys_keep_parallel_provider_work(self):
        crossing=Barrier(2)
        calls=[]
        def index(phrase):
            calls.append(phrase);crossing.wait(5);return [HIT]
        source=source_for(index)
        with patch("market_sources.web_search",return_value=[]),ThreadPoolExecutor(max_workers=2) as pool:
            result=list(pool.map(source.search_with_acquisition,[dict(kind="web",phrase="Fixture A"),dict(kind="web",phrase="Fixture B")]))
        self.assertEqual(set(calls),{"Fixture A","Fixture B"})
        self.assertEqual([r[2]["mode"] for r in result],["ACQUIRED","ACQUIRED"])
        self.assertNotEqual(result[0][2]["id"],result[1][2]["id"])
        self.assertEqual(getattr(source,"_search_key_locks",{}),{})

    def test_explicit_refresh_remains_two_independent_acquisitions(self):
        source,results,index,web=concurrent_same_key("Fixture explicit refresh","success",refresh=True)
        self.assertEqual((len(index),len(web)),(2,2))
        a,b=results
        self.assertEqual([a[2]["mode"],b[2]["mode"]],["ACQUIRED","ACQUIRED"])
        self.assertNotEqual(a[2]["id"],b[2]["id"])
        self.assertEqual(getattr(source,"_search_key_locks",{}),{})

    def test_failed_empty_diagnostic_retry_still_acquires_distinct_result(self):
        source,results,index,web=concurrent_same_key("Fixture failed empty","failed_then_success")
        self.assertEqual((len(index),len(web)),(2,2))
        self.assertEqual({r[2]["mode"] for r in results},{"ACQUIRED"})
        self.assertNotEqual(results[0][2]["id"],results[1][2]["id"])
        self.assertEqual(sorted(bool(r[0]) for r in results),[False,True])
        self.assertEqual(source.cache[("web","fixture failed empty")],[HIT])
        self.assertEqual(getattr(source,"_search_key_locks",{}),{})

    def test_unexpected_failure_releases_key_and_next_call_recovers(self):
        index=Script([AssertionError("controlled unexpected callback failure"),[HIT]])
        source=source_for(index)
        item=dict(kind="web",phrase="Fixture exception cleanup")
        with patch("market_sources.web_search",return_value=[]):
            with self.assertRaises(AssertionError):source.search_with_acquisition(item)
            self.assertEqual(getattr(source,"_search_key_locks",{}),{})
            result=source.search_with_acquisition(item)
        self.assertEqual(result[0],[HIT])
        self.assertEqual(result[2]["mode"],"ACQUIRED")
        self.assertEqual(getattr(source,"_search_key_locks",{}),{})

if __name__=="__main__":unittest.main()
