"""Controlled source policy recovery and duplicate-check prevention; no network."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event
from urllib.error import HTTPError, URLError
from unittest.mock import patch
import unittest
import os

from market_sources import Sources, Index
from test_execution_workbench_search_singleflight import ObservedLock

HOST = "https://one.example"
ROBOTS = HOST + "/robots.txt"
PAGE = HOST + "/restricted"
BODY = b"x" * 500
ALLOW = b"User-agent: *\nAllow: /\n"
DENY = b"User-agent: *\nDisallow: /restricted\n"


def source(fetch):
    return Sources(index=Index(fetch=fetch, sitemaps=[]), fetch=fetch)


class RobotPolicyRecovery(unittest.TestCase):
    def test_ambiguous_policy_failure_never_admits_page_then_recovers(self):
        for error in (OSError("PRIVATE diagnostic"), TimeoutError("PRIVATE diagnostic"),
                      URLError("PRIVATE diagnostic"), ValueError("PRIVATE diagnostic"),
                      HTTPError(ROBOTS, 503, "PRIVATE diagnostic", {}, None)):
            with self.subTest(error=repr(error)):
                calls = []
                def fetch(url, **kwargs):
                    calls.append(url)
                    if url == ROBOTS:
                        if calls.count(ROBOTS) == 1:
                            raise error
                        return ALLOW
                    return BODY
                reader = source(fetch)
                with self.assertRaises(OSError) as caught:
                    reader.read({"kind": "web", "url": PAGE}, lambda x: x)
                self.assertIn("ROBOTS_POLICY_UNAVAILABLE", str(caught.exception))
                self.assertNotIn("PRIVATE", str(caught.exception))
                self.assertEqual(calls, [ROBOTS])
                self.assertEqual(reader.robots, {})
                self.assertEqual(reader.read({"kind": "web", "url": PAGE}, lambda x: x), BODY.decode())
                self.assertEqual(calls, [ROBOTS, ROBOTS, PAGE])

    def test_rate_limit_or_retry_after_holds_for_reader_lifetime(self):
        for status,headers in ((429,{}),(503,{"Retry-After":"120"}),(404,{"Retry-After":"120"})):
            with self.subTest(status=status):
                calls=[]
                def fetch(url, **kwargs):
                    calls.append(url)
                    if url == ROBOTS:raise HTTPError(url,status,"PRIVATE diagnostic",headers,None)
                    return BODY
                reader=source(fetch)
                for _ in range(2):
                    with self.assertRaisesRegex(OSError,"ROBOTS_POLICY_UNAVAILABLE"):
                        reader.read({"url":PAGE},lambda x:x)
                self.assertEqual(calls,[ROBOTS])
                self.assertEqual(reader.robots,{})
                self.assertEqual(getattr(reader,"_robots_key_locks",{}),{})

    def test_html_policy_response_is_unknown_not_permission(self):
        for response in (b"<html><title>Verify you are human</title></html>",
                         b"\xef\xbb\xbf  <!DOCTYPE HTML><html>challenge</html>",
                         b"  <head>not a robots policy</head>"):
            with self.subTest(response=response):
                calls=[]
                def fetch(url, **kwargs):
                    calls.append(url)
                    if url == ROBOTS:return response if calls.count(ROBOTS)==1 else b""
                    return BODY
                reader=source(fetch)
                with self.assertRaisesRegex(OSError,"ROBOTS_POLICY_UNAVAILABLE"):
                    reader.read({"url":PAGE},lambda x:x)
                self.assertEqual(calls,[ROBOTS])
                self.assertEqual(reader.robots,{})
                self.assertEqual(reader.read({"url":PAGE},lambda x:x),BODY.decode())
                self.assertEqual(calls,[ROBOTS,ROBOTS,PAGE])

    def test_explicit_absence_and_explicit_denial_keep_existing_semantics(self):
        for status in (404, 410, 401, 403):
            with self.subTest(status=status):
                calls = []
                def fetch(url, **kwargs):
                    calls.append(url)
                    if url == ROBOTS: raise HTTPError(url, status, "fixture", {}, None)
                    return BODY
                reader = source(fetch)
                for _ in range(2):
                    if status in (404, 410):
                        self.assertEqual(reader.read({"url": PAGE}, lambda x: x), BODY.decode())
                    else:
                        with self.assertRaisesRegex(ValueError, "asks automated readers"):
                            reader.read({"url": PAGE}, lambda x: x)
                self.assertEqual(calls.count(ROBOTS), 1)
                self.assertEqual(calls.count(PAGE), 2 if status in (404,410) else 0)

    def test_policy_matches_configured_actual_user_agent(self):
        calls = []
        def fetch(url, **kwargs):
            calls.append(url)
            if url == ROBOTS:
                return b"User-agent: FixtureResearch\nDisallow: /restricted\nUser-agent: *\nAllow: /\n"
            return BODY
        reader = source(fetch)
        with patch.dict(os.environ, {"GB2_USER_AGENT": "FixtureResearch/1.0"}):
            with self.assertRaisesRegex(ValueError, "asks automated readers"):
                reader.read({"url": PAGE}, lambda x: x)
        self.assertEqual(calls,[ROBOTS])

    def test_concurrent_same_host_policy_read_once(self):
        for rules in (ALLOW, DENY):
            with self.subTest(rules=rules):
                entered, release = Event(), Event()
                calls = []
                def fetch(url, **kwargs):
                    calls.append(url)
                    if url == ROBOTS:
                        entered.set()
                        if not release.wait(5):raise AssertionError("fixture not released")
                        return rules
                    return BODY
                reader = source(fetch)
                witness = ObservedLock()
                reader.lock = witness
                launch = Barrier(2)
                def read(url):
                    launch.wait(5)
                    return reader.allowed(url)
                with ThreadPoolExecutor(max_workers=2) as pool:
                    a=pool.submit(read,PAGE); b=pool.submit(read,HOST+"/public")
                    try:
                        self.assertTrue(entered.wait(5))
                        self.assertTrue(witness.both.wait(5))
                    finally:release.set()
                    self.assertEqual(a.result(timeout=5), rules == ALLOW)
                    self.assertTrue(b.result(timeout=5))
                self.assertEqual(calls,[ROBOTS])
                self.assertEqual(getattr(reader,"_robots_key_locks",{}),{})

    def test_distinct_hosts_still_parallel(self):
        barrier = Barrier(2)
        calls = []
        def fetch(url, **kwargs):
            calls.append(url);barrier.wait(5);return ALLOW
        reader = source(fetch)
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(list(pool.map(reader.allowed,[PAGE,"https://two.example/page"])),[True,True])
        self.assertCountEqual(calls,[ROBOTS,"https://two.example/robots.txt"])
        self.assertEqual(getattr(reader,"_robots_key_locks",{}),{})
