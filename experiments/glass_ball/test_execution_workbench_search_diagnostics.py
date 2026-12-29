"""Controlled transport fixtures: provider errors are not negative evidence."""
import unittest
from unittest.mock import patch

from execution_workbench_queries import plan, search, route
from market_sources import Sources
from test_execution_workbench import request


class Script:
    def __init__(self, answers):
        self.answers = list(answers)
        self.calls = []

    def __call__(self, phrase, *unused):
        self.calls.append(phrase)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


class ControlledReader:
    """Explicit test-only adapter to the real G1 source method, no live reader."""
    def __init__(self, source):
        self.source = source

    def search(self, item):
        return self.source.search(item)

    def search_with_diagnostics(self, item):
        return self.source.search_with_diagnostics(item)


def no_network(*args, **kwargs):
    raise AssertionError("fixture must never use network")


def source_for(index):
    class Index:
        search = staticmethod(index)
    return Sources(index=Index(), fetch=no_network, post=no_network)


HIT = {"kind":"web", "url":"https://example.invalid/terms", "title":"Fixture terms", "snippet":""}


class SearchDiagnostics(unittest.TestCase):
    def test_four_mechanisms_distinguish_error_retry_clean_and_partial(self):
        cases = (
            ("Fixture equipment rental", [OSError("private detail"), [HIT]], [ValueError("other detail"), []], True, True, False),
            ("Fixture data service", [[], [HIT]], [OSError("private detail"), []], True, True, False),
            ("Fixture digital licensing", [[]], [[]], False, False, False),
            ("Fixture fulfillment", [[HIT]], [OSError("private detail")], True, False, True),
        )
        for business, index_answers, web_answers, failed, retried, partial in cases:
            with self.subTest(business=business):
                index, web = Script(index_answers), Script(web_answers)
                source = source_for(index)
                adapter = ControlledReader(source)
                req = request(business, "Fixture buyer", "Fixture offer")
                qp = plan(req, max_queries=1)
                with patch("market_sources.web_search", web):
                    first = search(req, qp, reader=adapter)
                    again = search(req, qp, reader=adapter)
                a, b = first["queries"][0], again["queries"][0]
                self.assertEqual(a["error"] is not None, failed)
                self.assertNotIn("private detail", str(a["error"]))
                self.assertEqual(bool(a["hits"]), partial)
                self.assertEqual(b["error"] is not None, partial)
                self.assertEqual(bool(b["hits"]), retried or partial)
                self.assertEqual(len(index.calls), 2 if retried else 1)
                self.assertEqual(len(web.calls), 2 if retried else 1)
                for receipt, hit in ((first, partial), (again, retried or partial)):
                    routed = route(req, qp, receipt, max_urls_per_association=1, max_unique_urls=1)
                    self.assertEqual(bool(routed["directives"]), hit)
                    self.assertFalse(routed["execution_authorized"])
                reasons = {x["reason"] for x in route(req, qp, first, max_urls_per_association=1, max_unique_urls=1)["unresolved_associations"]}
                if failed and not partial:
                    self.assertIn("SEARCH_ERROR", reasons)
                    self.assertNotIn("NO_RETURNED_LEADS", reasons)
                if not failed:
                    self.assertIn("NO_RETURNED_LEADS", reasons)

    def test_legacy_cache_shape_and_explicit_retry_of_legacy_failed_empty(self):
        index, web = Script([OSError("index"), [HIT]]), Script([OSError("web"), []])
        source = source_for(index)
        item = {"kind":"web", "phrase":"fixture example"}
        with patch("market_sources.web_search", web):
            self.assertEqual(source.search(item), [])
            self.assertEqual(source.search(item), [])
            self.assertEqual(len(index.calls), 1)
            rows, error = source.search_with_diagnostics({**item, "phrase":"  FIXTURE   example "})
            self.assertEqual(rows, [HIT])
            self.assertIsNone(error)
            self.assertEqual(source.search(item), [HIT])
        self.assertEqual(len(index.calls), 2)
        self.assertEqual(len(source.errors), 2)
        self.assertEqual(source.cache[("web", "fixture example")], [HIT])

    def test_fixture_guard_before_provider_calls(self):
        index, web = Script([]), Script([])
        source = source_for(index)
        req = request()
        with patch("market_sources.web_search", web):
            with self.assertRaises(ValueError):
                search(req, plan(req, max_queries=1), reader=source)
        self.assertEqual(index.calls, [])
        self.assertEqual(web.calls, [])

    def test_custom_instance_and_class_transports_are_not_bypassed(self):
        from execution_workbench_queries import _read_search_leads
        item = {"kind":"web", "phrase":"fixture explicit custom transport"}
        index, web, custom = Script([]), Script([]), Script([[HIT], [HIT]])
        source = source_for(index)
        source.search = lambda item: custom(item["phrase"])
        class CustomSources(Sources):
            def search(self, item):
                return custom(item["phrase"])
        subclass = CustomSources(index=source.index, fetch=no_network, post=no_network)
        with patch("market_sources.web_search", web):
            self.assertEqual(_read_search_leads(source, item), ([HIT], None))
            self.assertEqual(_read_search_leads(subclass, item), ([HIT], None))
            source.search_with_diagnostics = lambda item: ([HIT], "FIXTURE_DIAGNOSTIC")
            self.assertEqual(_read_search_leads(source, item), ([HIT], "FIXTURE_DIAGNOSTIC"))
        self.assertEqual(len(custom.calls),2)
        self.assertEqual(index.calls, [])
        self.assertEqual(web.calls, [])

    def test_static_index_failure_is_not_clean_even_when_web_returns_empty(self):
        from market_sources import Index
        sitemap_calls = []
        def failed_sitemap(url, **kwargs):
            sitemap_calls.append(url)
            raise OSError("fixture sitemap failure")
        index = Index(fetch=failed_sitemap, sitemaps=["https://example.invalid/sitemap.xml"])
        source = Sources(index=index, fetch=no_network, post=no_network)
        web = Script([[], []])
        req = request("Fixture static index", "Fixture buyer", "Fixture offer")
        qp = plan(req, max_queries=1)
        with patch("market_sources.web_search", web):
            one = search(req, qp, reader=ControlledReader(source))["queries"][0]
            two = search(req, qp, reader=ControlledReader(source))["queries"][0]
        self.assertEqual(one["error"], "SEARCH_INDEX_INCOMPLETE")
        self.assertEqual(two["error"], "SEARCH_INDEX_INCOMPLETE")
        self.assertEqual(len(sitemap_calls), 1)
        self.assertEqual(len(web.calls), 2) # only the web route was refreshed

    def test_explicit_refresh_racing_failed_empty_does_not_replace_usable_cache(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event, Lock
        started, release, lock = Event(), Event(), Lock()
        calls = []
        def index(phrase):
            with lock:
                calls.append(phrase)
                n = len(calls)
            if n == 1:
                started.set()
                if not release.wait(2):
                    raise AssertionError("fixture release timed out")
                raise OSError("fixture late error")
            return [HIT]
        source = source_for(index)
        web = Script([[], []])
        item = {"kind":"web", "phrase":"same fixture query"}
        with patch("market_sources.web_search", web), ThreadPoolExecutor(2) as pool:
            older = pool.submit(source.search_with_diagnostics, item)
            try:
                self.assertTrue(started.wait(2))
                # An ordinary same-key second caller now waits/reuses;
                # deliberately request an independent refresh to retain the
                # original late-failed-empty cache replacement regression.
                refreshed=pool.submit(source.refresh_search_with_acquisition, item).result(2)
                self.assertEqual(refreshed[:2], ([HIT], None))
                self.assertEqual(refreshed[2]["mode"],"ACQUIRED")
            finally:
                release.set()
            rows, error = older.result(2)
            self.assertEqual(rows, [])
            self.assertIsNotNone(error)
            self.assertEqual(source.search_with_diagnostics(item), ([HIT], None))
        self.assertEqual(len(calls), 2)
        self.assertEqual(len(web.calls), 2)

    def test_prepared_cache_unknown_completeness_and_distinct_kind(self):
        index = Script([])
        source = source_for(index)
        source.cache[("web", "fixture same")] = [HIT]  # no original diagnostic supplied
        filings = Script([OSError("fixture filing failure"), []])
        item = {"phrase":"fixture same"}
        with patch("market_sources.filings", filings):
            self.assertEqual(source.search_with_diagnostics({**item, "kind":"web"}), ([HIT], "SEARCH_CACHE_COMPLETENESS_UNKNOWN"))
            rows, error = source.search_with_diagnostics({**item, "kind":"filing"})
            self.assertEqual(rows, [])
            self.assertIn("SEARCH_PROVIDER_FAILURE", error)
            self.assertEqual(source.search_with_diagnostics({**item, "kind":"filing"}), ([], None))
            self.assertEqual(source.search_with_diagnostics({**item, "kind":"web"}), ([HIT], "SEARCH_CACHE_COMPLETENESS_UNKNOWN"))
        self.assertEqual(len(filings.calls), 2)
        self.assertEqual(index.calls, [])
