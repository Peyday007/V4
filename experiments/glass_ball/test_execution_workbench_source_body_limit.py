"""Controlled HTTP body boundaries, never actual business or network research."""
from contextlib import contextmanager
from unittest.mock import patch
import unittest

import public_discovery as web
from market_sources import Index, Sources
from execution_workbench_sources import collect, review
from test_execution_workbench import request, run
from test_execution_workbench_redirect_policy import ControlledWeb, Response, A, B, R1, R2, ALLOW

LIMIT=500
FILING_LIMIT=800
SEC='https://www.sec.gov/fixture-filing'
RS='https://www.sec.gov/robots.txt'
BODY=b'X'*LIMIT


class BoundResponse(Response):
    def __init__(self,url,body,status=200,length=None):
        super().__init__(url,body); self.status=status
        self.headers={} if length is None else {'Content-Length':str(length)}


class BoundWeb(ControlledWeb):
    def public(self,url,**kwargs):return url.startswith(('https://one.example/','https://two.example/','https://www.sec.gov/'))
    def opener(self,handler):
        class Opener:
            def open(_,req,timeout):
                url=req.full_url;self.calls.append(url)
                result=self.routes[url]
                if isinstance(result,BoundResponse):return result
                return BoundResponse(url,result)
        return Opener()
    @contextmanager
    def controlled(self):
        with patch.object(web,'build_opener',side_effect=self.opener),patch.object(web,'public_url',side_effect=self.public),\
             patch.object(web,'SOURCE_BYTES',LIMIT),patch.object(web,'FILING_BYTES',FILING_LIMIT),\
             patch('execution_workbench_sources.parse_page',side_effect=lambda body:body):
            yield


def source():return Sources(index=Index(sitemaps=[]))


def packet():
    # Simulate the authorized caller path with explicitly synthetic data and
    # a fully mocked transport: fixture-origin must still reject native readers.
    req=request('SYNTHETIC TRANSPORT FIXTURE','Fixture buyer','Fixture offer');req['origin']='OWNER_SUPPLIED'
    task=run(req)['next_tasks'];return req, [dict(task_id=t['task_id'],alternative=None,urls=[A] if i<2 else [B]) for i,t in enumerate(task)]


class SourceBodyLimitTests(unittest.TestCase):
    def test_over_limit_cannot_be_reviewed_as_complete_source(self):
        for label,body in [('one-byte-over',BODY+b'9'),('many-over',BODY+b'9'*99)]:
            with self.subTest(label=label):
                req,ds=packet();control=BoundWeb({R1:ALLOW,R2:ALLOW,A:body,B:BODY})
                with control.controlled():out=collect(req,ds,reader=source())
                self.assertCountEqual(control.calls,[R1,R2,A,B])
                self.assertEqual([p['url'] for p in out['pages']],[B])
                self.assertEqual([m['url'] for m in out['missing_reads']],[A,A])
                self.assertIn('SOURCE_BODY_LIMIT_EXCEEDED',out['retrieval_errors'][0]['error'])
                r=review(req,ds,out,[],expected_fingerprint=out['collection_fingerprint'])
                self.assertEqual(len(r['missing_reads']),2)
                self.assertFalse(r['execution_authorized'])

    def test_exact_boundary_and_normal_legacy_prefix_unchanged(self):
        req,ds=packet();control=BoundWeb({R1:ALLOW,R2:ALLOW,A:BODY,B:BODY})
        with control.controlled():
            out=collect(req,ds,reader=source())
            self.assertEqual(len(out['pages']),2)
            control.routes[A]=BODY+b'EXTRA'
            self.assertEqual(source().read({'kind':'web','url':A},lambda x:x),BODY.decode())
            self.assertEqual(web.fetch(A,source=True),BODY)

    def test_http_partial_and_short_declared_body_are_not_full_context(self):
        for result,marker in ((BoundResponse(A,BODY,status=206),'SOURCE_BODY_PARTIAL_HTTP_RESPONSE'),
                              (BoundResponse(A,BODY[:-1],length=LIMIT),'SOURCE_BODY_LENGTH_MISMATCH')):
            with self.subTest(marker=marker):
                req,ds=packet();control=BoundWeb({R1:ALLOW,R2:ALLOW,A:result,B:BODY})
                with control.controlled():out=collect(req,ds,reader=source())
                self.assertEqual([p['url'] for p in out['pages']],[B])
                self.assertEqual([m['url'] for m in out['missing_reads']],[A,A])
                self.assertIn(marker,out['retrieval_errors'][0]['error'])

    def test_partial_policy_cannot_grant_native_read_access(self):
        for policy in (BoundResponse(R1,ALLOW,status=206),BoundResponse(R1,ALLOW,length=len(ALLOW)+1)):
            with self.subTest(status=policy.status):
                req,ds=packet();control=BoundWeb({R1:policy,R2:ALLOW,A:BODY,B:BODY})
                native=source()
                with control.controlled():
                    first=collect(req,ds,reader=native)
                    self.assertNotIn(A,control.calls)
                    self.assertEqual([p['url'] for p in first['pages']],[B])
                    self.assertEqual([m['url'] for m in first['missing_reads']],[A,A])
                    self.assertIn('ROBOTS_POLICY_UNAVAILABLE',first['retrieval_errors'][0]['error'])
                    control.routes[R1]=ALLOW
                    second=collect(req,ds,reader=native)
                self.assertEqual([p['url'] for p in second['pages']],[A,B])
                self.assertEqual(control.calls.count(R1),2)
                self.assertEqual(control.calls.count(A),1)

    def test_caller_read_overrides_retain_original_two_argument_contract(self):
        req,ds=packet();calls=[]
        def custom(item,parse):
            calls.append(item['url']);return BODY.decode()
        native=source();native.read=custom
        class Overridden(Sources):
            def read(self,item,parse):return custom(item,parse)
        for reader in (native,Overridden(index=Index(sitemaps=[]))):
            with self.subTest(reader=type(reader).__name__):
                calls.clear();out=collect(req,ds,reader=reader)
                self.assertCountEqual(calls,[A,B]);self.assertEqual(len(out['pages']),2)
        calls.clear()
        with patch.object(Sources,'read',lambda self,item,parse:custom(item,parse)):
            out=collect(req,ds,reader=source())
        self.assertCountEqual(calls,[A,B]);self.assertEqual(len(out['pages']),2)
        class Inherited(Sources):pass
        control=BoundWeb({R1:ALLOW,R2:ALLOW,A:BODY+b'9',B:BODY})
        with control.controlled():out=collect(req,ds,reader=Inherited(index=Index(sitemaps=[])))
        self.assertEqual([p['url'] for p in out['pages']],[B])

    def test_sec_distinct_cap_and_existing_injected_reader_signature(self):
        req,ds=packet();ds[0]['urls']=[SEC];ds[1]['urls']=[SEC]
        control=BoundWeb({RS:ALLOW,R2:ALLOW,SEC:b'x'*FILING_LIMIT,B:BODY})
        with control.controlled():
            ok=collect(req,ds,reader=source());self.assertEqual(len(ok['pages']),2)
            control.routes[SEC]=b'x'*(FILING_LIMIT+1)
            failed=collect(req,ds,reader=source());self.assertEqual([p['url'] for p in failed['pages']],[B])
            self.assertEqual([m['url'] for m in failed['missing_reads']],[SEC,SEC])
        calls=[]
        def injected(url,timeout=12,source=False):
            calls.append(url);return ALLOW if url.endswith('/robots.txt') else BODY
        with patch('execution_workbench_sources.parse_page',side_effect=lambda body:body):
            out=collect(req,ds,reader=Sources(index=Index(sitemaps=[]),fetch=injected))
        self.assertEqual(len(out['pages']),2);self.assertCountEqual(calls,[RS,R2,SEC,B])

if __name__=='__main__':unittest.main()
