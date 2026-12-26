"""Synthetic transport fixtures only; the caller never receives authority."""
import base64
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

import exclusive_task_preflight as adapter
import exclusive_task_prepare as prep
from reviewed_source_priority import KEYS, digest, fingerprint
from test_exclusive_task_prepare import input_fixture, write_roles


def refresh(data):
    request, response, summary=data['source_request'],data['source_response'],data['source_summary']
    response['request_fingerprint']=fingerprint(request)
    summary['reviewer_identity']['body_fingerprint']=fingerprint(response)
    data['private_receipt']={'protocol':adapter.RECEIPT_PROTOCOL,'context':request['context'],
        'bundle_fingerprint':request['bundle_fingerprint'],'request_fingerprint':fingerprint(request),
        'responses':copy.deepcopy(response['responses']),'reviewer_identity':copy.deepcopy(summary['reviewer_identity'])}


def fixture():
    ledger, focus, request, response, summary=input_fixture()
    q=request['batches'][0][0]; d=response['responses'][0]['decisions'][0]
    q['source_kind']='web'
    d['reason']='Controlled synthetic quote transport test only.'
    body=d['quote']
    request['quote_window_indexes']={q['text_sha256']:base64.b64encode(adapter._window(body,q['text_sha256'])).decode()}
    bundle={'protocol':'gb2_cpu_preflight_v1','ledger_fingerprint':focus['ledger_fingerprint'],
            'focus':{'manifest_fingerprint':fingerprint(focus),'names':list(focus['focus'])},
            'candidates':[{'name':'fixture','frame':{'customer':q['buyer'],'job':q['transaction']},
                           'queries':[copy.deepcopy(focus['focus']['fixture']['question'])]}],
            'pages':[{'kind':'web','url':q['url'],'text_sha256':q['text_sha256'],'text':body}],
            'question_screen_receipts':[{**{k:q[k] for k in KEYS},'own_question':True,'to_learn':q['question']}],
            'candidate_pages':{'fixture':[q['url']]}}
    request['bundle_fingerprint']=response['bundle_fingerprint']=summary['bundle_fingerprint']=fingerprint(bundle)
    data=dict(ledger=ledger,focus=focus,source_request=request,source_response=response,source_summary=summary,bundle=bundle)
    refresh(data)
    return data


def run(data, path, protected=True):
    roles=adapter.PROTECTED if protected else adapter.HISTORICAL
    return adapter.replay(path,write_roles(path,{k:data[k] for k in roles},adapter.MANIFEST_PROTOCOL,'preflight-prepare-manifest.json'))


class PreflightAdapterTest(unittest.TestCase):
    def test_full_original_input_contract_only_structural_and_matches_producer(self):
        f=fixture()
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); out=run(f,p)
            self.assertEqual(out['mode'],'PINNED_PROTECTED_INPUTS_STRUCTURAL_ONLY')
            self.assertEqual(out['actual_body_quotes_checked'],1)
            self.assertEqual(out['source_response_fingerprint'],fingerprint(f['source_response']))
            self.assertEqual(out['hold'],'PROTECTED_COORDINATOR_MUST_ASSERT_REAL_INDEPENDENT_REVIEW')
            same=prep.prepare(*(f[k] for k in prep.ROLES),ledger_sha256=out['artifact_sha256']['ledger'])
            self.assertEqual(out['preparation'],same)
            self.assertFalse(any(out[k] for k in ('rental_authorized','reviewer_authenticated','requires_task_review','commercial_qualification','paid_ready')))

    def test_historical_only_explicit_missing_originals_and_no_fallback(self):
        f=fixture()
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); out=run(f,p,False)
            self.assertEqual(out['mode'],'HISTORICAL_CAPTURE_ONLY')
            self.assertEqual(out['missing_original_inputs'],['bundle','private_receipt'])
            self.assertEqual(out['hold'],'HISTORICAL_ONLY_PRIVATE_INPUTS_UNAVAILABLE')
            self.assertIsNone(out['actual_body_quotes_checked'])
            self.assertEqual(out['quote_commitments_checked'],1)
            m=write_roles(p,{k:f[k] for k in adapter.PROTECTED},adapter.MANIFEST_PROTOCOL,'preflight-prepare-manifest.json')
            (p/'private_receipt.json').unlink()
            with self.assertRaises(FileNotFoundError): adapter.replay(p,m)

    def test_exact_pins_and_private_body_identity(self):
        f=fixture()
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);m=write_roles(p,{k:f[k] for k in adapter.PROTECTED},adapter.MANIFEST_PROTOCOL,'preflight-prepare-manifest.json')
            (p/'private_receipt.json').write_bytes(b'{}')
            with self.assertRaisesRegex(ValueError,'SHA256 mismatch'): adapter.replay(p,m)
            f['private_receipt']['responses'][0]['decisions'][0]['reason']='Edited valid-looking fixture reason.'
            with self.assertRaisesRegex(ValueError,'response differs'): run(f,p)

    def test_original_focus_and_exact_source_scope(self):
        f=fixture()
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            f['source_request']['batches'][0][0]['transaction']='Other transaction'
            refresh(f)
            with self.assertRaisesRegex(ValueError,'prepared candidate question'): run(f,p)
            f=fixture(); f['focus']['other_candidates'][0]['reason']='Different exact focus'
            with self.assertRaisesRegex(ValueError,'exact focus'): run(f,p)

    def test_no_claim_without_original_commitment_and_notice_omitted_accepted(self):
        f=fixture()
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            f['source_request']['quote_window_indexes'][next(iter(f['source_request']['quote_window_indexes']))]=''
            refresh(f)
            with self.assertRaisesRegex(ValueError,'missing from original commitment'): run(f,p,False)
            f=fixture();f['source_summary']['accepted']=[];f['source_summary']['ready_candidate_count']=0
            with self.assertRaisesRegex(ValueError,'summary differs'): run(f,p)

    def test_body_quote_not_proven_by_self_consistent_opaque_index(self):
        # A self-consistent fixture can carry a matching quote commitment yet
        # lack the quote in the original CPU bundle. Only protected path can
        # check original body; no positive authenticated status either way.
        f=fixture();q=f['source_request']['batches'][0][0]
        d=f['source_response']['responses'][0]['decisions'][0]
        page=f['bundle']['pages'][0];page['text']='Different source body without the claimed words.'
        sha=digest(page['text']);page['text_sha256']=q['text_sha256']=sha
        ident=fingerprint([q[k] for k in KEYS]); q['id']=d['id']=ident
        f['bundle']['question_screen_receipts'][0]['text_sha256']=sha
        f['source_summary']['accepted'][0].update(question_sha256=ident,source_sha256=sha)
        f['source_request']['quote_window_indexes']={sha:base64.b64encode(adapter._window(d['quote'],sha)).decode()}
        f['source_request']['bundle_fingerprint']=f['source_response']['bundle_fingerprint']=f['source_summary']['bundle_fingerprint']=fingerprint(f['bundle'])
        refresh(f)
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            with self.assertRaisesRegex(ValueError,'missing from prepared body'): run(f,p)
            self.assertEqual(run(f,p,False)['hold'],'HISTORICAL_ONLY_PRIVATE_INPUTS_UNAVAILABLE')


if __name__=='__main__': unittest.main()
