"""Controlled native source context only, no actual commercial evidence."""
import copy
import unittest
from unittest.mock import patch

import native_frame_packet as framing
import test_native_frame_context as context_tests
import runtime
from reviewed_source_priority import fingerprint


class FramePacketTests(unittest.TestCase):
    def setUp(self):
        self.f=context_tests.FrameContextTest()
        self.f.setUp()
        self.f.bundle['native_only']=True

    def build(self):
        f=self.f
        with patch.object(runtime,'mechanism_frontier',return_value=([],{'selected':[f.task]})),patch.object(runtime,'decisive_source_request',return_value=f.request):
            return framing.build(f.state,f.bundle,f.catalog)

    def response(self,request):
        t=request['tasks'][0];s=t['sources'][0]
        quote='hypothesis input for an independent courier delivery operator.'
        return {'protocol':framing.RESPONSE,'request_fingerprint':fingerprint(request),'decisions':[{
                'id':t['id'],'decision':'HYPOTHESIS',
                'frame':{'business':'Unverified operator hypothesis','customer':'Unverified payer hypothesis','job':'Unverified delivery hypothesis','biggest_doubt':'Exact unit and payer still need proof'},
                'quotes':[{'field':field,'url':s['url'],'body_sha256':s['body_sha256'],'quote':quote} for field in ('business','customer','job')],
                'reason':'Controlled fixture only. The next scoped source decision remains required.'}]}

    def test_source_bound_hypothesis_remains_unqualified(self):
        before=copy.deepcopy(self.f.state)
        request=self.build();self.assertEqual(len(request['tasks']),1)
        frame=framing.validate(request,self.response(request))[0]
        self.assertIsNone(frame['frame']['reached_by'])
        self.assertFalse(frame['commercial_qualification']);self.assertFalse(frame['rental_authorized'])
        self.assertEqual(frame['paid_ready'],0);self.assertEqual(self.f.state,before)

    def test_wrong_fingerprint_source_quote_or_incomplete_response_refused(self):
        request=self.build()
        for wrong in ('fingerprint','source','quote','task','omitted'):
            with self.subTest(wrong=wrong):
                response=self.response(request)
                if wrong=='fingerprint':response['request_fingerprint']='bad'
                if wrong=='source':response['decisions'][0]['quotes'][0]['body_sha256']='bad'
                if wrong=='quote':response['decisions'][0]['quotes'][0]['quote']='Invented unsupported words with no match.'
                if wrong=='task':response['decisions'][0]['id']='bad'
                if wrong=='omitted':response['decisions']=[]
                with self.assertRaises(ValueError):framing.validate(request,response)

    def test_no_readable_body_never_creates_framing_request_task(self):
        self.f.bundle['pages']=[];self.f.bundle['candidate_pages']={}
        request=self.build();self.assertEqual(request['tasks'],[])

    def test_insufficient_hypothesis_retains_unknown(self):
        request=self.build();r=self.response(request);r['decisions'][0].update(decision='INSUFFICIENT',frame=None,quotes=[])
        self.assertEqual(framing.validate(request,r),[])


if __name__=='__main__':unittest.main()
