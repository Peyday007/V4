"""Offline Run23 and proposed continuation replay; controlled source responses.
No source access, independent reviewer, hosted run, qualification or retry authority.
"""
import argparse, copy, hashlib, importlib.util, json, pathlib, sys
from unittest.mock import patch

p=argparse.ArgumentParser()
p.add_argument('--preview',type=pathlib.Path,required=True)
p.add_argument('--prior-publisher',type=pathlib.Path,required=True)
p.add_argument('--run23-state',type=pathlib.Path,required=True)
p.add_argument('--review23',type=pathlib.Path,required=True)
p.add_argument('--out',type=pathlib.Path,required=True)
a=p.parse_args()
sys.path.insert(0,str(a.preview.resolve()))
import market_sources as sources, research_preflight as pre, native_transport_diagnostic as pub
from native_selection_clock import at
from reviewed_source_priority import fingerprint

def sha(b):return hashlib.sha256(b).hexdigest()
def digest(p):return sha(p.read_bytes())
spec=importlib.util.spec_from_file_location('prior_publisher',a.prior_publisher)
prior=importlib.util.module_from_spec(spec);spec.loader.exec_module(prior)
assert digest(a.run23_state)=='3225167bd42186060c68883d07740eab61681f0242a93f157fae75e498f07b94'
summary=a.review23/'preflight-summary.json'
assert digest(summary)=='73965e39bb79019e4a595ecb54c3a3bcdc6cf2c781965096ec1705356ca4f8d3'
artifact_pins={'public-review.zip':'912bcd6c3b4502348ddaa51a1a8ab9c3e21b718c1d5cddecf5a09993c733129b',
               'receipts.zip':'672caf453088bbd9aa57aea4371517196f4207251f0cbe30bccf0d340b24571a',
               'consumed.zip':'001c6753f9edc811696e2663919ef9249ad63c5ce258c278f1e40655d2526609'}
for name,expected in artifact_pins.items():assert digest(a.review23/name)==expected
history=json.loads(summary.read_bytes())
assert history['native_selected_task_count']==2 and history['freshly_retrieved_page_count']==1 and history['retrieval_error_count']==1
assert history['decision_evidence_readiness']=='NOT_VERIFIED'
catalog=a.preview/'research-tick.json'
assert digest(catalog)=='a2b13e227720cdb0a1d18f3c4a21cd518e621d0fe17f70e6ae2565332a490c87'
catalog=json.loads(catalog.read_bytes())['sources']
next_state=a.review23/'no-fetch-check-later/ledger.json'
assert digest(next_state)=='aab813f80cff4ebde2846850290b46b5604de5f1f488f26cf5721385f9b9354c'
results=[]
for name,path,when,expected_fp,expected_ids in [
  ('actual_run23',a.run23_state,'2026-12-26T18:30:04Z',history['ledger_fingerprint'],
   {'9b802b282d8e420e20008e97','ca2f14c0797b80f6d1d9308c'}),
  ('proposed_run23_successor',next_state,'2026-12-26T18:42:16Z',
   '937f130dac077882b9ecd252d240b39741f57dfdfa9dddb2adbc46239d7783d3',{'9b802b282d8e420e20008e97'}),
]:
    state=json.loads(path.read_bytes());assert fingerprint(state)==expected_fp
    with at(when):
        plan=pre.prepare_plan(state,sources.catalogue(),native_catalog=catalog,native_only=True)
    assert {x['task_id'] for x in plan['native_decisive_source_tasks']}==expected_ids
    task_urls={c['native_decisive_task']['task_id']:c['native_decisive_task']['direct_source']['url'] for c in plan['candidates']}
    fail=task_urls['9b802b282d8e420e20008e97']
    for mode in ('controlled_policy_rate_limit','controlled_readable'):
        def fetch(url,**kwargs):
            if url.endswith('/robots.txt'):
                if mode=='controlled_policy_rate_limit' and 'flowgile' in url:
                    raise sources.web.HTTPError(url,429,'CONTROLLED PRIVATE ERROR',None,None)
                return b'User-agent: *\nAllow: /'
            if url in task_urls.values():return ('CONTROLLED response only; not actual evidence. event permit fees and delivery pricing. '*20).encode()
            raise AssertionError('unexpected request in controlled transport')
        with patch.object(sources,'web_search',side_effect=AssertionError('no generic search')),patch.object(pre.inv,'now',return_value=when):
            src=sources.Sources(fetch=fetch);bundle=pre.collect(plan,src,str,max_queries=36,max_anchors=0)
        metrics=src.transport_attempt_metrics()
        diag=pre.transport_diagnostic_receipt(bundle,metrics)
        assert prior.validate(state,bundle,diag)==pub.validate(state,bundle,diag)==diag
        assert {r['task_id'] for r in diag['native_tasks']}==expected_ids
        assert next(r for r in diag['native_tasks'] if r['task_id']=='9b802b282d8e420e20008e97')['cause']==('POLICY_HTTP_RATE_LIMIT' if mode=='controlled_policy_rate_limit' else 'READABLE')
        if mode=='controlled_policy_rate_limit' and name=='actual_run23':
            assert len(bundle['pages'])==history['freshly_retrieved_page_count'] and len(bundle['retrieval_errors'])==history['retrieval_error_count']
        adversaries=[]
        for field in ('native_direct_transport_outcomes','native_decisive_source_tasks','candidates'):
            modified=copy.deepcopy(bundle)
            if field=='native_decisive_source_tasks':
                modified[field]=[r for r in modified[field] if r['task_id']!='9b802b282d8e420e20008e97']
            elif field=='candidates':
                modified[field]=[r for r in modified[field] if r['native_decisive_task']['task_id']!='9b802b282d8e420e20008e97']
            else:
                modified[field]=[r for r in modified[field] if r['task_id']!='9b802b282d8e420e20008e97']
            rehashed=pre.transport_diagnostic_receipt(modified,metrics)
            assert prior.validate(state,modified,rehashed)==rehashed
            try:pub.validate(state,modified,rehashed)
            except ValueError:pass
            else:raise AssertionError('truncated original passed')
            adversaries.append({'omitted_from':field,'old_accepted':True,'new_refused':True})
        results.append({'case':name,'controlled_transport':mode,'ledger_fingerprint':expected_fp,
                        'plan_fingerprint':fingerprint(plan),'selected_ids':sorted(expected_ids),
                        'bundle_fingerprint':fingerprint(bundle),'valid_projection_unchanged':True,
                        'adversaries':adversaries,'source_cause_not_historical':True})
result={'authority':'SELF_VERIFIED_REAL_TASK_SELECTION_CONTROLLED_TRANSPORT_NOT_HISTORICAL_CAUSE',
 'actual_run_id':51989924463,'actual_summary_sha256':digest(summary),'actual_artifact_pins':artifact_pins,
 'next_state_sha256':digest(next_state),'actual_historical_cause':'UNKNOWN','cases':results,
 'controlled_valid_receipts':len(results),'truncated_rehashed_refused':sum(len(x['adversaries']) for x in results),
 'external_reads':0,'paid_calls':0,'commercial_qualification':False,'rental_authorized':False}
a.out.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
print('4 unchanged valid receipts; 12 previously admitted incomplete diagnostics now refused')
