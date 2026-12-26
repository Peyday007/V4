"""Literal retained source + failed arithmetic input from c8b1e083..., 8f06d62.
No provider query or claim of demand/economics; exact full state replays separately.
"""
import copy
import unittest
from unittest.mock import patch
import runtime
import unit_economics

NAME='last_mile_delivery_services'
CID='source-5e271d3445abb5d6'
QUOTE='Our warehousing and last -mile delivery services are essential for supporting cross -border e -commerce operations and meeting our customers’ dynamic demands. We generate revenue by charging service fees for our warehousing and last -mile delivery services, with rates typically ranging from $15 to $36 per service.'
EXACT='6cb18afa89243d5476394614bcb2283a2d11d18bb3e561b793f62be559c33b87'

class RefusedRevenueRange(unittest.TestCase):
    def setUp(self):
        self.evidence={CID:QUOTE}
        self.record={'fingerprint':EXACT,'attempts':1,'result':None,'error':'formula and inputs differ: service_fee_revenue_max','model':{'inputs':[{'name':'service_fee_revenue','role':'revenue','value':15,'evidence_id':CID},{'name':'service_fee_revenue_max','role':'revenue','value':36,'evidence_id':CID}]}}
        self.state={'unit_economics':{NAME:self.record}}
    def test_exact_unchanged_refused_packet_is_a_question_not_a_verdict(self):
        self.assertEqual(unit_economics.fingerprint(self.evidence),EXACT)
        gap=runtime.economics_refusal_gap(self.state,NAME,{},self.evidence)
        self.assertIn('same specific service, payer and unit',gap['question'])
        self.assertIn('direct cost',gap['search_terms'])
        self.assertNotIn('verdict',gap)
        self.assertEqual(self.record['attempts'],1)
    def test_new_evidence_or_explicit_costs_remain_retryable(self):
        for evidence in ({CID:QUOTE,'new':'Same unit direct cost $8.'},{CID:QUOTE+' Direct labor costs $8.'}):
            self.assertIsNone(runtime.economics_refusal_gap(self.state,NAME,{},evidence))
        same_scope={CID:QUOTE+' Direct labor costs $8.'}
        self.record['fingerprint']=unit_economics.fingerprint(same_scope)
        self.assertIsNone(runtime.economics_refusal_gap(self.state,NAME,{},same_scope))
    def test_missing_or_broader_record_does_not_hold(self):
        for rec in ({},dict(self.record,error=None),dict(self.record,result={}),dict(self.record,fingerprint='stale'),dict(self.record,model={'inputs':[{'role':'cost','value':None}]})):
            self.assertIsNone(runtime.economics_refusal_gap({'unit_economics':{NAME:rec}},NAME,{},self.evidence))

if __name__=='__main__':unittest.main()
