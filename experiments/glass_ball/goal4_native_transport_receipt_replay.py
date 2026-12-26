"""Actual immutable Run22 task replay; controlled diagnostic routes ONLY."""
import argparse, hashlib, html, importlib.util, json, pathlib, sys, time, threading
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit
from unittest.mock import patch

p=argparse.ArgumentParser()
p.add_argument('--preview',type=pathlib.Path,required=True)
p.add_argument('--before',type=pathlib.Path,required=True)
p.add_argument('--receipts',type=pathlib.Path,required=True)
p.add_argument('--run22-receipts',type=pathlib.Path,required=True)
p.add_argument('--out',type=pathlib.Path,required=True)
a=p.parse_args()
root=a.preview.resolve();sys.path.insert(0,str(root))
import native_replay_input as replay, native_selection_clock as clock, market_sources as after, research_preflight as pre
from reviewed_source_priority import fingerprint
spec=importlib.util.spec_from_file_location('sources_before',a.before)
before=importlib.util.module_from_spec(spec);spec.loader.exec_module(before)
paths={'canonical':a.receipts/'native-c8.json','prior':a.receipts/'public-research-state.json','catalog':root/'research-tick.json','envelope':root/'integration_preflight/actual-c8-targeted-connector-leads.json'}
pins={'canonical':'c8b1e083091acb2b3478bd4b2c44308897bedb8f39e3cef348fbd2e994f17efc','prior':'d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295','catalog':'a2b13e227720cdb0a1d18f3c4a21cd518e621d0fe17f70e6ae2565332a490c87','envelope':'5f165de5c5981a0afebb4fa33531b45b04a6b9a1dcee1af73c70f97f8a6cb167','merged':'d441e9426ddf3850eae5e028229be906720550a04ba2e8b99e64db54d5a98371'}
effective='8c30ec3573e16aca5205cf7759ca48d0bce9eaab2bc0800151a9cea8ec410228'
def digest(b):return hashlib.sha256(b).hexdigest()

with clock.at('2026-12-26T06:36:35Z'):
    data={k:path.read_bytes() for k,path in paths.items()}
    state,_=replay.reconstruct(data,pins,'https://github.com/Peyday007/V4/issues/2#issuecomment-8085062905',effective)
    cat=json.loads(data['catalog'])['sources']
    plan=pre.prepare_plan(state,after.catalogue(),native_catalog=cat,native_only=True)
    assert fingerprint(plan)=='277a7f86cca390290fcf60f00fcf20b850409cb69699da42f55323b98f4fb4ee'
tasks=[c['native_decisive_task'] for c in plan['candidates'] if c.get('native_decisive_task')]
assert len(tasks)==2
actual={r['task_id']:r['direct_source']['url'] for r in tasks}
failure=actual['9b802b282d8e420e20008e97']
success=actual['299234c16367a900214b941f']
assert len(set(actual.values()))==2
assert before.SITEMAPS==after.SITEMAPS and len(after.SITEMAPS)==41

raw=(a.run22_receipts/'preflight-summary.json').read_bytes()
summary=json.loads(raw)
assert summary['ledger_fingerprint']==effective
assert summary['retrieval_error_count']==1 and summary['freshly_retrieved_page_count']==1
assert summary['attempted_queries']==2 and summary['native_selected_task_count']==2
controlled={'policy_http':'POLICY_HTTP_RATE_LIMIT','policy_timeout':'POLICY_TIMEOUT',
            'policy_denied':'POLICY_PATH_DENIED','page_timeout':'PAGE_TIMEOUT',
            'page_http':'PAGE_HTTP_SERVER','short_body':'PAGE_SHORT_BODY',
            'page_io':'PAGE_IO_ERROR','page_validation':'PAGE_VALIDATION_ERROR'}
class Transport:
    def __init__(self,scenario):self.calls=[];self.lock=threading.Lock();self.scenario=scenario
    def __call__(self,u,**kwargs):
        with self.lock:self.calls.append(u)
        fault=self.scenario
        if u.endswith('/robots.txt'):
            if 'flowgile' in u:
                if fault=='policy_http':raise after.web.HTTPError(u,429,'CONTROLLED PRIVATE marker',None,None)
                if fault=='policy_timeout':raise TimeoutError('CONTROLLED PRIVATE marker')
                if fault=='policy_denied':return b'User-agent: *\nDisallow: /pricing/'
            return b'User-agent: *\nAllow: /'
        if u==failure:
            if fault=='page_timeout':raise TimeoutError('CONTROLLED PRIVATE marker')
            if fault=='page_http':raise after.web.HTTPError(u,503,'CONTROLLED PRIVATE marker',None,None)
            if fault=='page_io':raise OSError('CONTROLLED PRIVATE marker')
            if fault=='page_validation':raise ValueError('CONTROLLED PRIVATE marker')
            if fault=='short_body':return b'short'
        if u==success:return ('CONTROLLED event permit information; this is not actual source evidence. '*20).encode()
        raise AssertionError('Unexpected source in control')
    def counts(self):
        return {'robots_requests':sum(u.endswith('/robots.txt') for u in self.calls),
                'direct_page_requests':sum(u in actual.values() for u in self.calls),
                'sitemap_requests':sum(u in after.SITEMAPS for u in self.calls)}

pairs=[]
for scenario,reason in controlled.items():
    pair={}
    for mod in (before,after):
        label='before' if mod is before else 'after';tr=Transport(scenario)
        with patch.object(mod,'web_search',side_effect=AssertionError('Unexpected generic search')),patch.object(pre.inv,'now',return_value='2026-12-26T06:36:35Z'):
            src=mod.Sources(fetch=tr)
            bundle=pre.collect(plan,src,str,max_queries=2,max_anchors=0)
        statuses={r['task_id']:r['status'] for r in bundle['native_direct_transport_outcomes']}
        assert statuses=={'9b802b282d8e420e20008e97':'RETRYABLE_TRANSPORT_ERROR','299234c16367a900214b941f':'READABLE_CONSTRAINT_CONTEXT_PENDING_REVIEW'}
        assert bundle['decision_evidence_ready_candidate_count'] is None and bundle['transport_ready_candidate_count']==1
        pair[label]=dict(tr.counts(),bundle_fingerprint=fingerprint(bundle),statuses=statuses)
        if label=='after':
            metrics=src.transport_attempt_metrics()
            assert metrics['attempts']==2 and metrics['page_fetch_attempts']==tr.counts()['direct_page_requests']
            assert metrics['outcomes']=={reason:1,'READABLE':1}
            assert all(x not in str(metrics) for x in ('PRIVATE marker',failure,success))
            keyed={r['url_sha256']:r for r in metrics['sources']}
            assert keyed[digest(failure.encode())]['outcomes']=={reason:1}
            assert keyed[digest(success.encode())]['outcomes']=={'READABLE':1}
            # Timing is observed controlled wall/aggregate only, excluded from
            # reproducible decision and count digest.
            pair[label]['typed_outcomes_by_task']={t:keyed[digest(url.encode())]['outcomes'] for t,url in actual.items()}
    assert {k:v for k,v in pair['after'].items() if k!='typed_outcomes_by_task'}==pair['before']
    assert pair['after']['sitemap_requests']==0
    receipt=pre.transport_diagnostic_receipt(bundle,metrics)
    by_task={r['task_id']:r for r in receipt['native_tasks']}
    bad=by_task['9b802b282d8e420e20008e97'];good=by_task['299234c16367a900214b941f']
    assert receipt['ledger_fingerprint']==effective
    assert receipt['bundle_fingerprint']==pair['after']['bundle_fingerprint']
    assert bad['cause']==reason and good['cause']=='READABLE'
    assert good['advisory_route']=='REVIEW_ONLY' and receipt['rental_authorized'] is False
    expected={'policy_http':'DEFER_RECHECK_POLICY','policy_timeout':'BOUNDED_RETRY_OR_ALTERNATIVE',
              'policy_denied':'HOLD_ACCESS_SEEK_ALLOWED_ALTERNATIVE','page_timeout':'BOUNDED_RETRY_OR_ALTERNATIVE',
              'page_http':'BOUNDED_RETRY_OR_ALTERNATIVE','short_body':'SEEK_READABLE_ORIGINAL_OR_ALTERNATIVE',
              'page_io':'BOUNDED_RETRY_OR_ALTERNATIVE','page_validation':'SEEK_READABLE_ORIGINAL_OR_ALTERNATIVE'}
    assert bad['advisory_route']==expected[scenario]
    assert all(x not in json.dumps(receipt) for x in ('PRIVATE marker',failure,success))
    # Same actual task inputs without unique live attribution must never guess.
    for ambiguous in ({'sources':[]},{'sources':metrics['sources']*2}):
        held=pre.transport_diagnostic_receipt(bundle,ambiguous)
        assert all(r['advisory_route']=='HOLD_UNATTRIBUTED' for r in held['native_tasks'])
    pair['diagnostic']={'authority':receipt['authority'],'bundle_fingerprint':receipt['bundle_fingerprint'],
                        'ledger_fingerprint':receipt['ledger_fingerprint'],
                        'native_tasks':[{k:v for k,v in r.items() if not k.endswith('_seconds')}
                                        for r in receipt['native_tasks']],
                        'missing_or_duplicate_attribution_held':True}
    pairs.append({'controlled_fault':scenario,'old_typed_record_available':False,**pair})
assert fingerprint(state)==effective
result={'authority':'ACTUAL_CAPTURED_INPUTS_PAIRED_CONTROLLED_TRANSPORT_NO_NETWORK_OR_NEW_EVIDENCE',
        'actual_run':51910002967,'effective_ledger':effective,'plan_fingerprint':fingerprint(plan),
        'actual_preflight_summary_sha256':digest(raw),'actual_counts':{'transport_error':1,'readable':1},
        'historical_error_cause':'UNAVAILABLE_FROM_PUBLIC_RECEIPT',
        'source_url_sha256_by_task':{t:digest(u.encode()) for t,u in actual.items()},
        'before_sha256':digest(a.before.read_bytes()),'after_sha256':digest((root/'market_sources.py').read_bytes()),
        'preflight_sha256':digest((root/'research_preflight.py').read_bytes()),
        'pairs':pairs,'paid_calls':0,'new_source_reads':0,'real_qualification_proven':False}
a.out.write_text(json.dumps(result,sort_keys=True,indent=2)+'\n')
print(json.dumps(result,sort_keys=True,indent=2))
