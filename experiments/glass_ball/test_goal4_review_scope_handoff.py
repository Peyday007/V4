"""Offline contract tests for a *handoff* patch against the protected V5 gate.
The exact gate paths must be provided to exercise the projected code; tests
are controlled diagnostics; no GitHub calls or authentic approval.
"""
import importlib.util
import os
import unittest
from pathlib import Path
from goal4_review_scope_replay import load_module

PATH=os.environ.get('GOAL4_SCOPE_GATE')
G1=os.environ.get('GOAL4_SCOPE_ROUTING')

@unittest.skipUnless(PATH and G1,'exact protected source projection supplied explicitly')
class ReviewScopeTests(unittest.TestCase):
    def setUp(self):
        self.g=load_module(Path(PATH),'scope_gate')
        self.r=load_module(Path(G1),'scope_routing')
        self.ctx={'GITHUB_RUN_ID':'controlled','GITHUB_RUN_ATTEMPT':'1','GITHUB_SHA':'a'*40}
        self.buyer='A'*500+' includes restricted operator role'
        self.job='X'*500+' excludes all costs quoted before delivery'
        self.question='Q'*500+' ask liability for the precise transaction'
        d=self.g.digest
        self.body='Controlled buyer paid an amount for one checked transaction.'
        self.q={'kind':'web','phrase':'controlled quote','decision_target':'dimension_unit_margin','to_learn':self.question}
        self.page={'kind':'web','url':'https://example.invalid/offer','text':self.body,'text_sha256':d(self.body)}
        self.bundle={'protocol':'gb2_cpu_preflight_v1','ledger_fingerprint':'a'*64,
            'candidates':[{'name':'test','frame':{'customer':self.buyer,'job':self.job},'queries':[self.q]}],
            'pages':[self.page],'candidate_pages':{'test':[self.page['url']]},
            'question_screen_receipts':[dict(self.q,candidate='test',own_question=True,url=self.page['url'],text_sha256=self.page['text_sha256'])]}
    def request(self):
        return self.g.review_request(self.bundle,self.ctx,'2026-12-25T00:00:00Z')
    def test_full_exact_scope_then_existing_routing(self):
        req=self.request(); q=req['batches'][0][0]
        self.assertEqual((q['buyer'],q['transaction'],q['question']),(self.buyer,self.job,self.question))
        self.g.validate_request(self.bundle,req,self.ctx)
        summary={'protocol':'gb2_protected_codex_preflight_v2','authority':'PROTECTED_AUTHENTICATED_CODEX_PREFLIGHT_ONLY_NOT_QUALIFICATION',
            'gate_status':'PASS','run_context':self.ctx,'ledger_fingerprint':self.bundle['ledger_fingerprint'],'bundle_fingerprint':req['bundle_fingerprint'],
            'accepted':[{'question_sha256':q['id'],'candidate':'test','source_sha256':q['text_sha256'],'quote_sha256':self.g.digest(self.body),'decision':'ANSWERS_QUESTION'}]}
        routes=self.r.ReviewedSources(self.bundle,req,summary)
        self.assertEqual(len(routes.matching('test',[self.q],self.bundle['candidates'][0]['frame'])),1)
        bad=dict(self.bundle['candidates'][0]['frame'],job=self.job[:-1])
        self.assertEqual(routes.matching('test',[self.q],bad),[])
        req['batches'][0][0]['transaction']=self.job[:500]
        with self.assertRaises(ValueError):self.g.validate_request(self.bundle,req,self.ctx)
        with self.assertRaises(ValueError):self.r.ReviewedSources(self.bundle,req,summary)
    def test_original_short_fields_preserved_and_whitespace_only_normalized(self):
        self.bundle['candidates'][0]['frame']={'customer':'A  buyer','job':'one\n transaction'}
        self.bundle['question_screen_receipts'][0]['to_learn']='a\t question'
        req=self.request()['batches'][0][0]
        self.assertEqual((req['buyer'],req['transaction'],req['question']),('A buyer','one transaction','a question'))
    def test_oversize_holds_before_export_without_truncation(self):
        self.bundle['candidates'][0]['frame']['job']='ü'*5000
        with self.assertRaisesRegex(self.g.GateError,'scope exceeds'):
            self.request()
    def test_wrong_bundle_and_quote_validation_untouched(self):
        req=self.request(); q=req['batches'][0][0]
        with self.assertRaises(self.g.GateError):
            self.g.verify_batch([q],{'decisions':[{'id':q['id'],'decision':'ANSWERS_QUESTION','quote':'This quote is not in the checked body','reason':'controlled negative test case'}]},
                {(q['url'],q['text_sha256']):self.body})
