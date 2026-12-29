"""Controlled built-in public fetch redirects, no real resolver, network or market."""
from unittest.mock import patch
from email.message import Message
from urllib.error import HTTPError
from urllib.request import Request
import unittest

import public_discovery as web
from market_sources import Index, Sources

A = "https://one.example/start"
B = "https://two.example/restricted"
C = "https://three.example/finish"
R1 = "https://one.example/robots.txt"
R2 = "https://two.example/robots.txt"
R3 = "https://three.example/robots.txt"
ALLOW = b"User-agent: *\nAllow: /\n"
DENY = b"User-agent: *\nDisallow: /restricted\n"
BODY = b"x" * 500


class Response:
    def __init__(self, url, body):self.url,self.body=url,body
    def __enter__(self):return self
    def __exit__(self,*unused):pass
    def geturl(self):return self.url
    def read(self,limit):return self.body[:limit]


class ControlledWeb:
    """Run the real redirect_request on fixtures before each simulated fetch."""
    def __init__(self, routes):self.routes=routes;self.calls=[]
    def opener(self, handler):
        class Opener:
            def open(_, req, timeout):
                for step in range(5):
                    url=req.full_url
                    self.calls.append(url)
                    result=self.routes[url]
                    if isinstance(result,Exception):raise result
                    if not isinstance(result,str):return Response(url,result)
                    req=handler.redirect_request(req,None,302,"Fixture redirect",{},result)
                    if req is None:raise AssertionError("unexpected no redirect")
                raise AssertionError("fixture redirect limit")
        return Opener()
    def public(self,url,**kwargs):
        return url.startswith(("https://one.example/","https://two.example/","https://three.example/"))
    def read(self,reader,url=A):
        with patch.object(web,"build_opener",side_effect=self.opener),patch.object(web,"public_url",side_effect=self.public):
            return reader.read({"kind":"web","url":url},lambda text:text)


def reader():
    return Sources(index=Index(sitemaps=[]))


class RedirectPolicy(unittest.TestCase):
    def test_cross_host_deny_stops_before_redirect_target_read(self):
        control=ControlledWeb({R1:ALLOW,A:B,R2:DENY,B:BODY})
        with self.assertRaisesRegex(ValueError,"redirect target.*policy"):
            control.read(reader())
        self.assertEqual(control.calls,[R1,A,R2])

    def test_same_host_path_deny_checks_redirect_not_only_origin(self):
        final="https://one.example/restricted"
        control=ControlledWeb({R1:DENY,A:final,final:BODY})
        with self.assertRaisesRegex(ValueError,"redirect target.*policy"):
            control.read(reader())
        self.assertEqual(control.calls,[R1,A])

    def test_every_permitted_hop_reuses_policy_and_admits_final_body(self):
        control=ControlledWeb({R1:ALLOW,A:B,R2:ALLOW,B:C,R3:ALLOW,C:BODY})
        self.assertEqual(control.read(reader()),BODY.decode())
        self.assertEqual(control.calls,[R1,A,R2,B,R3,C])

    def test_unknown_redirect_policy_holds_without_request_and_can_recover(self):
        control=ControlledWeb({R1:ALLOW,A:B,R2:HTTPError(R2,503,"PRIVATE failure",{},None),B:BODY})
        src=reader()
        with self.assertRaisesRegex(OSError,"ROBOTS_POLICY_UNAVAILABLE"):
            control.read(src)
        self.assertEqual(control.calls,[R1,A,R2])
        control.routes[R2]=ALLOW
        self.assertEqual(control.read(src),BODY.decode())
        self.assertEqual(control.calls,[R1,A,R2,A,R2,B])

    def test_nonpublic_redirect_rejected_before_policy_or_page_request(self):
        target="https://private.internal/r"
        control=ControlledWeb({R1:ALLOW,A:target})
        with self.assertRaisesRegex(ValueError,"nonpublic redirect forbidden"):
            control.read(reader())
        self.assertEqual(control.calls,[R1,A])

    def test_actual_handler_releases_origin_response_on_rejected_redirect(self):
        class FP:
            def __init__(self,fail):self.closed=False;self.fail=fail
            def read(self,*args):raise AssertionError("denied response must not be consumed")
            def close(self):
                self.closed=True
                if self.fail:raise OSError("fixture close failed")
        headers=Message();headers["Location"]=B
        def unknown(url):raise OSError("ROBOTS_POLICY_UNAVAILABLE: fixture")
        for public,guard,error,marker in (
            (True,lambda u:False,ValueError,"redirect target disallowed"),
            (True,unknown,OSError,"ROBOTS_POLICY_UNAVAILABLE"),
            (False,lambda u:True,ValueError,"nonpublic redirect forbidden")
        ):
            for close_fails in (False,True):
                fp=FP(close_fails)
                with self.subTest(public=public,marker=marker,close_fails=close_fails):
                    handler=web.Redirect(redirect_allowed=guard)
                    with patch.object(web,"public_url",return_value=public):
                        with self.assertRaisesRegex(error,marker):
                            handler.http_error_302(Request(A),fp,302,"Fixture",headers)
                    self.assertTrue(fp.closed)

    def test_existing_unscoped_fetch_and_injected_reader_contract_unchanged(self):
        control=ControlledWeb({A:B,B:BODY})
        with patch.object(web,"build_opener",side_effect=control.opener),patch.object(web,"public_url",side_effect=control.public):
            self.assertEqual(web.fetch(A),BODY)
        self.assertEqual(control.calls,[A,B])
        calls=[]
        def injected(url,timeout=12,source=False):
            calls.append(url);return ALLOW if url==R1 else BODY
        src=Sources(index=Index(sitemaps=[]),fetch=injected)
        self.assertEqual(src.read({"url":A},lambda x:x),BODY.decode())
        self.assertEqual(calls,[R1,A])
