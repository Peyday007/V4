"""Controlled standard-library HTTP errors must not erase completed scoped work."""
import gzip
from http.client import BadStatusLine, IncompleteRead, RemoteDisconnected
import unittest
from unittest.mock import patch

from execution_workbench_sources import collect,review
from execution_workbench_queries import plan,search,route
from market_sources import Index,Sources
from test_execution_workbench import request,run
from test_execution_workbench_sources import A,B
from test_execution_workbench_search_diagnostics import ControlledReader,Script,source_for,HIT


class HttpPartialTests(unittest.TestCase):
    def test_parallel_page_failure_preserves_other_body_and_all_affected_questions(self):
        for label,error in (
            ("Fixture equipment",IncompleteRead(b"PRIVATE PARTIAL BODY",18)),
            ("Fixture service",BadStatusLine("PRIVATE PARTIAL STATUS")),
            ("Fixture license",IncompleteRead(b"PRIVATE PARTIAL BODY",4)),
        ):
            with self.subTest(label=label):
                req=request(label,"Fixture buyer","Fixture offer")
                tasks=run(req)["next_tasks"]
                ds=[dict(task_id=t["task_id"],alternative=None,urls=[A] if i<2 else [B]) for i,t in enumerate(tasks)]
                class Reader:
                    def __init__(self):self.calls=[]
                    def read(self,item,parse):
                        self.calls.append(item["url"])
                        if item["url"]==A:raise error
                        return "Complete controlled fixture B."
                reader=Reader()
                c=collect(req,ds,reader=reader)
                self.assertCountEqual(reader.calls,[A,B])
                self.assertEqual([p["url"] for p in c["pages"]],[B])
                self.assertEqual([m["url"] for m in c["missing_reads"]],[A,A])
                self.assertEqual(len(c["retrieval_errors"]),1)
                self.assertNotIn("PRIVATE PARTIAL",str(c["retrieval_errors"]))
                self.assertEqual(c["metrics"]["retrieved_pages"],1)
                r=review(req,ds,c,[],expected_fingerprint=c["collection_fingerprint"])
                self.assertEqual(len(r["unreviewed"]),1)
                self.assertEqual(len(r["missing_reads"]),2)
                self.assertFalse(r["execution_authorized"])

    def test_custom_search_http_error_preserves_other_exact_query(self):
        req=request("Fixture search failure","Fixture buyer","Fixture offer")
        qp=plan(req,max_queries=2)
        calls=[]
        class Reader:
            def search(self,item):
                calls.append(item["phrase"])
                if len(calls)==1:raise BadStatusLine("PRIVATE PARTIAL STATUS")
                return [HIT]
        sr=search(req,qp,reader=Reader())
        self.assertEqual(len(calls),2)
        self.assertEqual(sr["queries"][0]["hits"],[])
        self.assertTrue(sr["queries"][0]["error"])
        self.assertNotIn("PRIVATE PARTIAL",sr["queries"][0]["error"])
        self.assertEqual(sr["queries"][1]["hits"],[HIT])
        self.assertFalse(route(req,qp,sr,max_urls_per_association=1,max_unique_urls=2)["execution_authorized"])

    def test_existing_g1_provider_http_failure_retains_other_route_and_diagnostic(self):
        req=request("Fixture route failure","Fixture buyer","Fixture offer")
        qp=plan(req,max_queries=1)
        idx=Script([[HIT]])
        web=Script([IncompleteRead(b"PRIVATE PARTIAL BODY",17)])
        src=source_for(idx)
        with patch("market_sources.web_search",web):
            sr=search(req,qp,reader=ControlledReader(src))
        first=sr["queries"][0]
        self.assertEqual(first["hits"],[HIT])
        self.assertIn("SEARCH_PROVIDER_FAILURE: 1/2",first["error"])
        self.assertEqual((len(idx.calls),len(web.calls)),(1,1))
        self.assertEqual(len(src.errors),1)
        self.assertNotIn("PRIVATE PARTIAL",str(src.errors))

    def test_index_transport_and_truncated_gzip_keep_other_sitemap(self):
        a="https://fixtures.example/a.xml";b="https://fixtures.example/b.xml";c="https://fixtures.example/c.xml"
        def fetch(url,**kwargs):
            if url==a:raise IncompleteRead(b"PRIVATE PARTIAL BODY",6)
            if url==b:return gzip.compress(b"<root><loc>https://fixtures.example/missing</loc></root>")[:-8]
            return b"<root><loc>https://fixtures.example/fixture-equipment</loc></root>"
        index=Index(fetch=fetch,sitemaps=[a,b,c])
        self.assertEqual([p[0] for p in index.pages],["https://fixtures.example/fixture-equipment"])
        self.assertCountEqual([e["sitemap"] for e in index.errors],[a,b])
        self.assertNotIn("PRIVATE PARTIAL",str(index.errors))

    def test_programmer_assertion_is_not_labeled_transport_failure(self):
        req=request("Fixture programming error","Fixture buyer","Fixture offer")
        qp=plan(req,max_queries=1)
        class Reader:
            def search(self,item):raise AssertionError("fixture programmer error")
            def read(self,item,parse):raise AssertionError("fixture programmer error")
        with self.assertRaises(AssertionError):search(req,qp,reader=Reader())
        t=run(req)["next_tasks"][0]
        with self.assertRaises(AssertionError):
            collect(req,[dict(task_id=t["task_id"],alternative=None,urls=[A])],reader=Reader())

    def test_robots_protocol_failure_never_fetches_the_blocked_page(self):
        for error in (BadStatusLine("PRIVATE PARTIAL STATUS"),RemoteDisconnected("PRIVATE PARTIAL STATUS")):
            with self.subTest(error=type(error).__name__):
                self._check_robots_partial(error)

    def _check_robots_partial(self,error):
        req=request("Fixture robots failure","Fixture buyer","Fixture offer")
        tasks=run(req)["next_tasks"]
        ds=[dict(task_id=tasks[0]["task_id"],alternative=None,urls=[A]),
            dict(task_id=tasks[1]["task_id"],alternative=None,urls=[B])]
        calls=[]
        def fetch(url,**kwargs):
            calls.append(url)
            if url=="https://one.example/robots.txt":
                raise error
            if url=="https://two.example/robots.txt":return b"User-agent: *\nAllow: /\n"
            if url==B:return ("<p>"+" ".join("Fixture term number "+str(i) for i in range(60))+"</p>").encode()
            raise AssertionError("blocked page must not be fetched")
        source=Sources(index=Index(fetch=fetch,sitemaps=[]),fetch=fetch)
        class Reader:
            # Controlled body parser: this fixture exercises actual robots
            # and HTTP handling, not G1's separate HTML runtime dependencies.
            def read(self,item,parse):return source.read(item,lambda markup:markup)
        result=collect(req,ds,reader=Reader())
        self.assertNotIn(A,calls)
        self.assertCountEqual(calls,["https://one.example/robots.txt","https://two.example/robots.txt",B])
        self.assertEqual([p["url"] for p in result["pages"]],[B])
        self.assertEqual([r["url"] for r in result["missing_reads"]],[A])
        self.assertNotIn("PRIVATE PARTIAL",str(result))
