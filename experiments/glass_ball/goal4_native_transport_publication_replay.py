"""Validate publication of prior exact actual-input controlled native diagnostics; no external reads."""
import argparse, hashlib, json, pathlib, sys, threading, tempfile, copy
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit
from unittest.mock import patch

p=argparse.ArgumentParser()
p.add_argument('--preview',type=pathlib.Path,required=True)
p.add_argument('--prior-replay',type=pathlib.Path,required=True)
p.add_argument('--receipts',type=pathlib.Path,required=True)
p.add_argument('--run22-receipts',type=pathlib.Path,required=True)
p.add_argument('--out',type=pathlib.Path,required=True)
a=p.parse_args()
root=a.preview.resolve();sys.path.insert(0,str(root))
import native_replay_input as replay, native_selection_clock as clock, market_sources as after, research_preflight as pre
from reviewed_source_priority import fingerprint
import native_transport_diagnostic as pub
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
assert len(after.SITEMAPS)==41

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

prior=json.loads(a.prior_replay.read_bytes());assert prior['effective_ledger']==effective
prior_by={r['controlled_fault']:r for r in prior['pairs']}
results=[]
for scenario,reason in controlled.items():
    tr=Transport(scenario)
    with patch.object(after,'web_search',side_effect=AssertionError('Unexpected generic search')),patch.object(pre.inv,'now',return_value='2026-12-26T06:36:35Z'):
        src=after.Sources(fetch=tr);bundle=pre.collect(plan,src,str,max_queries=2,max_anchors=0)
    receipt=pre.transport_diagnostic_receipt(bundle,src.transport_attempt_metrics())
    baseline=prior_by[scenario]
    assert fingerprint(bundle)==baseline['after']['bundle_fingerprint']
    assert tr.counts()=={k:baseline['after'][k] for k in ('robots_requests','direct_page_requests','sitemap_requests')}
    assert [{k:v for k,v in r.items() if not k.endswith('_seconds')} for r in receipt['native_tasks']]==baseline['diagnostic']['native_tasks']
    with tempfile.TemporaryDirectory() as directory:
        root=pathlib.Path(directory);paths=[root/(x+'.json') for x in ('ledger','bundle','diagnostic')];digests=[]
        for path,obj in zip(paths,(state,bundle,receipt)):
            blob=json.dumps(obj,sort_keys=True).encode();path.write_bytes(blob);digests.append(digest(blob))
        kw=dict(ledger_sha256=digests[0],bundle_sha256=digests[1],diagnostic_sha256=digests[2])
        output=root/'public.json';counts=pub.publish(*paths,output,**kw)
        safe=json.loads(output.read_bytes());assert safe==receipt and sum(counts.values())==2
        assert all(x not in output.read_text() for x in ('PRIVATE marker',failure,success))
        assert safe['rental_authorized'] is False
        # Even recomputing the sidecar raw digest cannot legitimize stale
        # bundle binding, leaked content, deleted row or mislabelled route.
        adversaries=[dict(receipt,bundle_fingerprint='0'*64),dict(receipt,raw='PRIVATE marker')]
        bad=copy.deepcopy(receipt);bad['native_tasks'].pop();adversaries.append(bad)
        bad=copy.deepcopy(receipt);bad['native_tasks'][0]['advisory_route']='REVIEW_ONLY';adversaries.append(bad)
        for i,bad in enumerate(adversaries):
            data=json.dumps(bad).encode();paths[-1].write_bytes(data);dest=root/f'bad-{i}.json'
            try:pub.publish(*paths,dest,**dict(kw,diagnostic_sha256=digest(data)))
            except ValueError:pass
            else:raise AssertionError('forged publication accepted')
            assert not dest.exists()
    results.append({'controlled_fault':scenario,'cause':reason,'task_advisory_counts':counts,
                    'bundle_fingerprint':fingerprint(bundle),'task_ids':[r['task_id'] for r in receipt['native_tasks']],
                    'denominator_preserved':True,'raw_private_content_absent':True,'forged_publications_rejected':len(adversaries),
                    'source_request_counts':tr.counts()})
assert fingerprint(state)==effective
result={'authority':'PRIOR_ACTUAL_INPUT_CONTROLLED_DIAGNOSTICS_PUBLICATION_NEGATIVE_CONTROLS_NOT_LIVE_EVIDENCE',
        'actual_run':51910002967,'effective_ledger':effective,'plan_fingerprint':fingerprint(plan),
        'actual_preflight_summary_sha256':digest(raw),'prior_replay_sha256':digest(a.prior_replay.read_bytes()),
        'historical_error_cause':'UNAVAILABLE_FROM_PUBLIC_RECEIPT','cases':results,
        'paid_calls':0,'external_reads':0,'real_qualification_proven':False}
a.out.write_text(json.dumps(result,sort_keys=True,indent=2)+'\n')
print(json.dumps(result,sort_keys=True,indent=2))
