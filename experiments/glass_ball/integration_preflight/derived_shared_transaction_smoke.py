#!/usr/bin/env python3
"""Offline derived V4 smoke: a single *controlled* fixture, never commercial proof."""
import argparse
import copy
import hashlib
import importlib
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch
import urllib.request

EXPECTED_LEDGER = 'd9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295'
MODULES = (
    'research_preflight', 'gpu_session', 'market_sources', 'investigation',
    'qualification', 'runtime', 'plan_integration', 'planning',
    'test_preflight_qualification', 'test_plan_integration',
    'test_objective_fit_packet', 'test_candidate_review_bridge',
    'test_protected_plan_review_bridge', 'test_plan_review_response',
)

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def file_receipt(path):
    raw = path.read_bytes()
    return {'sha256':sha(raw), 'git_blob_sha1':hashlib.sha1(
        b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()}

def forbidden(*args, **kwargs):
    raise AssertionError('Network, external source or model action forbidden in offline smoke')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--target',type=Path,required=True,help='Disposable Glass Ball directory')
    p.add_argument('--actual-ledger',type=Path,required=True)
    p.add_argument('--receipt',type=Path,required=True,help='New receipt, outside target and actual ledger')
    a=p.parse_args()
    target=a.target.resolve(strict=True); actual=a.actual_ledger.resolve(strict=True)
    receipt=a.receipt.resolve()
    if receipt.exists() or receipt==actual or target in receipt.parents:
        raise ValueError('Receipt must be new and outside the test target and actual ledger')
    raw_before=actual.read_bytes()
    assert sha(raw_before)==EXPECTED_LEDGER, 'unexpected actual ledger digest'
    sys.path.insert(0,str(target))
    sys.dont_write_bytecode=True
    pins={name+'.py':file_receipt(target/(name+'.py')) for name in MODULES}
    imported={}
    with patch.object(socket.socket,'connect',side_effect=forbidden),          patch.object(socket.socket,'connect_ex',side_effect=forbidden),          patch.object(socket,'create_connection',side_effect=forbidden),          patch.object(urllib.request,'urlopen',side_effect=forbidden):
        for name in MODULES:
            mod=importlib.import_module(name)
            assert Path(mod.__file__).resolve()==target/(name+'.py'), 'unexpected module path'
            imported[name]=mod
        pre=imported['research_preflight']; gpu=imported['gpu_session']
        ms=imported['market_sources']; inv=imported['investigation']; qual=imported['qualification']
        rt=imported['runtime']; pi=imported['plan_integration']
        from test_objective_fit_packet import ObjectiveFitPacket
        from test_candidate_review_bridge import verified
        from test_protected_plan_review_bridge import invoke, identity
        from test_plan_review_response import synthetic_pass_shape
        with patch.object(rt,'ask',side_effect=forbidden):
            state,old_packet,proposal,goal=ObjectiveFitPacket().feasible()
            d=state['investigations']['dossiers']['freight'][-1]
            fixture_findings=copy.deepcopy(d['findings'])
            # Prepare one existing, uninvestigated controlled candidate from an exact seed.
            seed=copy.deepcopy(state); seed['investigations']['dossiers']['freight']=[]
            source_url=fixture_findings[0]['url']
            assert {f['url'] for f in fixture_findings}=={source_url}
            body=' '.join(f['quote'] for f in fixture_findings)
            q={'kind':'web','phrase':'freight brokerage shipment economics',
               'decision_target':'dimension_supplier_access',
               'to_learn':'Identify the matched shipment payment, carrier and fulfillment scope.'}
            focus={'protocol':'gb2_codex_focus_v1','ledger_fingerprint':pre.fingerprint(seed),
                   'focus':{'freight':{'question':q,'sources':[{'url':source_url}],
                                       'research_frame':copy.deepcopy(d['frame'])}}}
            plan=pre.prepare_plan(seed,facts={},focus=focus)
            assert [c['name'] for c in plan['candidates']]==['freight']
            assert plan['query_count']==1 and plan['prepared_candidate_count']==0
            page={'kind':'web','url':source_url,'title':'CONTROLLED fixture source','snippet':''}
            class Offline:
                errors=[]
                def __init__(self):self.searches=[];self.reads=[]
                def search(self,requested):
                    self.searches.append(requested['phrase']);return [page]
                def read(self,item,parse):
                    self.reads.append(item['url']);assert item['url']==source_url;return body
            sources=Offline()
            bundle=pre.collect(plan,sources,str,max_queries=1,pages_per_query=1)
            assert sources.searches==[q['phrase']] and sources.reads==[source_url]
            assert bundle['candidate_pages']=={'freight':[source_url]}
            assert bundle['prepared_candidate_count']==1
            assert bundle['decision_evidence_readiness']=='NOT_VERIFIED'
            assert bundle['pages'][0]['text_sha256']==sha(body.encode())
            with tempfile.TemporaryDirectory() as td:
                bundle_path=Path(td)/'prepared.json'
                bundle_path.write_text(json.dumps(bundle),encoding='utf-8')
                checked=gpu.load_prepared(bundle_path,seed)
                changed=copy.deepcopy(seed); changed['cycles'].append({'id':'controlled-stale'})
                try:gpu.load_prepared(bundle_path,changed)
                except ValueError as e:assert 'exact starting ledger' in str(e)
                else:raise AssertionError('stale preflight accepted')
                corrupt=copy.deepcopy(bundle);corrupt['pages'][0]['text']='changed'
                bundle_path.write_text(json.dumps(corrupt),encoding='utf-8')
                try:gpu.load_prepared(bundle_path,seed)
                except ValueError as e:assert 'invalid' in str(e)
                else:raise AssertionError('corrupt source admitted')
            adapter=ms.Sources(index=SimpleNamespace(search=forbidden),fetch=forbidden,post=forbidden,prepared=checked)
            chosen=adapter.search(q)[0]
            assert chosen['url']==source_url and chosen['kind']=='web'
            read_body=adapter.read(chosen,str)
            assert read_body==body
            fake=copy.deepcopy(fixture_findings[0]);fake['low']=901;fake['high']=901
            admitted,refused=inv.admit(fixture_findings+[fake],chosen,read_body)
            assert len(admitted)==len(fixture_findings) and len(refused)==1
            assert refused[0]['why']=='the quote does not state the figure'
            # Keep exact IDs produced by the real quote-admission function. No ID fabrication.
            expected_ids=['f'+sha((source_url+'\n'+f['quote']+f"\n{f['low']}|{f['high']}").encode())[:10]
                          for f in fixture_findings]
            assert [f['id'] for f in admitted]==expected_ids
            assert len(set(expected_ids))==len(expected_ids)
            idmap={f['id']:g['id'] for f,g in zip(fixture_findings,admitted)}
            for f,ad in zip(fixture_findings,admitted):
                assert {k:ad[k] for k in ('quote','low','high','url')}=={k:f[k] for k in ('quote','low','high','url')}
            for row in d['model']['inputs']:
                row['finding_ids']=[idmap[i] for i in row['finding_ids']]
            for support in d['model']['support'].values():
                support['finding_ids']=[idmap[i] for i in support['finding_ids']]
            d['findings']=admitted
            # This is the unchanged fixture's independent-check-shaped metadata, not a real review.
            d['challenge_fingerprint']=inv.decision_fingerprint(d['model'],admitted,d['frame'],None)
            packets=qual.review_packets(state)
            assert len(packets)==1
            packet=packets[0]
            assert packet['candidate']=='freight' and packet['stage']=='INDEPENDENT_REVIEW_DUE'
            assert packet['fingerprint']!=old_packet['fingerprint']
            assert packet['computed']['worst']==280 and not packet['independently_verified']
            # The fresh packet is tied to admitted quote IDs; require all IDs through actual packet.
            assert all(i in json.dumps(packet,sort_keys=True) for i in expected_ids)
            assert not any(f['id'] in expected_ids for f in fixture_findings)
            proposal['gb2_binding']['packet_fingerprint']=packet['fingerprint']
            refs=[packet['fingerprint']+':42']
            out_before=invoke(state,proposal,goal,[])
            b=out_before['proposals'][0]['gb2_binding']
            assert b['numeric_reconciliation']['status']=='EXACT_ARITHMETIC_MATCH_ONLY'
            assert out_before['proposals'][0]['conditional_cash']['meets_target']
            assert not out_before['execution_authorized'] and out_before['gb2_integration']['selected_plan'] is None
            with patch.object(qual,'verify_independent_review',side_effect=verified) as candidate:
                out_candidate=invoke(state,proposal,goal,refs)
                candidate.assert_called_once_with(packet,42,issue_number=2)
                candidate_mock_calls=candidate.call_count
            li=out_candidate['proposals'][0]['gb2_binding']
            assert out_candidate['gb2_integration']['authenticated_qualified_count']==1
            assert li['candidate_qualification_authenticated']
            assert not li['objective_fit_verified']
            assert out_candidate['gb2_integration']['selected_plan'] is None
            protected=li['protected_plan_review_request']
            assert protected['current_request']['candidate_packet_fingerprint']==packet['fingerprint']
            assert protected['candidate_review_comment_id']==42
            response={'protocol':'gb1_protected_plan_review_response_v1',
                      'protected_request_fingerprint':protected['fingerprint'],
                      'plan_review_response':synthetic_pass_shape(protected['current_request'])}
            auth=SimpleNamespace()
            with patch.object(qual,'verify_independent_review',side_effect=verified) as candidate,                  patch.object(auth,'authenticated_response',return_value=(response,identity()),create=True) as whole,                  patch.dict(sys.modules,review_authority=auth):
                out_whole=invoke(state,proposal,goal,refs,[protected['fingerprint']+':43'])
                candidate.assert_called_once_with(packet,42,issue_number=2)
                whole.assert_called_once_with(43,issue_number=2)
                candidate_mock_calls+=candidate.call_count
                whole_mock_calls=whole.call_count
            row=out_whole['gb2_integration']['plan_review_receipts'][0]
            assert row['status']=='AUTHENTICATED_COMMENT_CLAIM_UNRESOLVED'
            assert row['claimed_decision']=='PASS' and row['review_identity_authenticated']
            assert row['validation']['unresolved_external_receipts']
            assert all(not row[k] for k in ('evidence_verified','translation_verified','objective_fit_verified',
                                             'independent_lineage_verified','execution_authorized'))
            assert not out_whole['execution_authorized'] and out_whole['gb2_integration']['selected_plan'] is None
            # Separate exact real-ledger negative: mock gate functions must never be touched.
            auth=SimpleNamespace()
            with patch.object(qual,'verify_independent_review',side_effect=forbidden) as candidate,                  patch.object(auth,'authenticated_response',side_effect=forbidden,create=True) as whole,                  patch.dict(sys.modules,review_authority=auth):
                real=invoke(actual,proposal,goal,refs,[protected['fingerprint']+':43'])
                candidate.assert_not_called(); whole.assert_not_called()
            rb=real['gb2_integration']
            assert rb['authenticated_qualified_count']==0 and rb['review_packets']==[]
            assert rb['selected_plan'] is None and not real['execution_authorized']
    assert actual.read_bytes()==raw_before
    assert pins=={name+'.py':file_receipt(target/(name+'.py')) for name in MODULES},'target source changed'
    result={'authority':'CONTROLLED_DERIVED_V4_SHARED_TRANSACTION_SMOKE_ONLY_NOT_MARKET_PROOF',
            'tested_code':pins,'script_sha256':sha(Path(__file__).read_bytes()),
            'controlled':{'mechanism_label':'existing freight fixture, synthetic not a recommendation',
                          'source_query_count':len(sources.searches),'source_read_count':len(sources.reads),
                          'prepared_candidate_count':bundle['prepared_candidate_count'],
                          'prepared_fingerprint':pre.fingerprint(bundle),'prepared_body_sha256':sha(body.encode()),
                          'source_evidence_readiness':bundle['decision_evidence_readiness'],
                          'admitted_count':len(admitted),'admitted_ids':expected_ids,
                          'rejected_forged_amount_count':len(refused),'rejection':refused[0]['why'],
                          'candidate_packet_fingerprint':packet['fingerprint'],
                          'candidate_review_stage':packet['stage'],
                          'conditional_cash_target_met':out_before['proposals'][0]['conditional_cash']['meets_target'],
                          'mock_candidate_review_unique_comment_ids':1,'mock_candidate_review_calls':candidate_mock_calls,
                          'mock_separate_whole_plan_review_calls':whole_mock_calls,
                          'whole_plan_request_fingerprint':protected['fingerprint'],
                          'whole_plan_claim_status':row['status'],
                          'unresolved_external_receipts':bool(row['validation']['unresolved_external_receipts']),
                          'selected_plan':None,'execution_authorized':False},
            'actual_ledger_negative':{'sha256_before':sha(raw_before),'sha256_after':sha(actual.read_bytes()),
                                      'unchanged':True,'review_due':len(rb['review_packets']),
                                      'qualified':rb['authenticated_qualified_count'],
                                      'selected_plan':None,'execution_authorized':False,
                                      'candidate_review_calls':0,'plan_review_calls':0},
            'operations':{'network_calls':0,'model_calls':0,'real_review_authentication':0,
                           'private_receipts_accessed':0,'spend':0},
            'limits':['All fixture source text, economics, objective and mock reviewer identities are controlled; none prove market demand or owner commercial objective.',
                      'The source collection, admission, scope, packet, conditional cash and review-routing functions are actual derived V4 code; original af2065 bundle, positive full-plan receipt lineage, live approval and deployment are unavailable.',
                      'Mock PASS claims intentionally remain unresolved; actual retained ledger permits no plan selection.']}
    with receipt.open('x',encoding='utf-8') as file:json.dump(result,file,indent=2,sort_keys=True);file.write('\n')
    print(json.dumps({'receipt':str(receipt),'sha256':sha(receipt.read_bytes()),'controlled':result['controlled'],
                      'actual_ledger_negative':result['actual_ledger_negative']},indent=2))

if __name__=='__main__':main()
