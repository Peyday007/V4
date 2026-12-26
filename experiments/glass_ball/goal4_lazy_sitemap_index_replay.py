"""Exact Run22 plan + captured Run21 query/URL cohort; controlled transport ONLY."""
import argparse, hashlib, html, importlib.util, json, pathlib, sys, time, threading
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit
from unittest.mock import patch

p=argparse.ArgumentParser()
p.add_argument('--preview',type=pathlib.Path,required=True)
p.add_argument('--before',type=pathlib.Path,required=True)
p.add_argument('--receipts',type=pathlib.Path,required=True)
p.add_argument('--run21',type=pathlib.Path,required=True)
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
raw=a.run21.read_bytes()
assert digest(raw)=='0585f835b6f50b4727cbff8931d92261e6f733663dbbc4db3829eceb9ac5bad5'
rows=[x for b in json.loads(raw)['batches'] for x in b if x.get('url')]
urls=sorted({x['url'] for x in rows})
queries=sorted({(x['kind'],x['phrase']) for x in rows})
assert len(rows)==92 and len(urls)==79 and all(k=='web' for k,q in queries)
# The real sitemap snapshots aren't available. Use captured reviewed URL
# inventory as a held-constant synthetic sitemap corpus, not historical rankings.
sitemap={s:('<urlset>'+''.join('<loc>'+html.escape(u)+'</loc>' for u in urls[i::len(after.SITEMAPS)])+'</urlset>').encode()
         for i,s in enumerate(after.SITEMAPS)}
class Transport:
    def __init__(self):self.calls=[];self.lock=threading.Lock()
    def __call__(self,u,**kwargs):
        with self.lock:self.calls.append(u)
        if u in sitemap:
            time.sleep(.006)
            return sitemap[u]
        if u.endswith('/robots.txt'):return b'User-agent: *\nAllow: /'
        if u==failure:raise OSError('CONTROLLED unavailable exact source; actual cause unknown')
        if u==success:return ('CONTROLLED event permit information; this body is not actual source evidence. '*20).encode()
        raise AssertionError('No network or unexpected source '+u)
    def counts(self):
        return {'sitemap_requests':sum(u in sitemap for u in self.calls),
                'distinct_sitemaps':len(set(self.calls)&set(sitemap)),
                'robots_requests':sum(u.endswith('/robots.txt') for u in self.calls),
                'direct_page_requests':sum(u in actual.values() for u in self.calls)}

runs=[];bundle_hash=None;ordinary_hash=None
for iteration,order in enumerate([(before,after),(after,before)]):
    direct={};generic={}
    for mod in order:
        label='before' if mod is before else 'after';tr=Transport()
        with patch.object(mod,'web_search',side_effect=AssertionError('Unexpected generic search in native direct path')),patch.object(pre.inv,'now',return_value='2026-12-26T06:36:35Z'):
            t=time.monotonic();src=mod.Sources(fetch=tr);init=time.monotonic()-t
            bundle=pre.collect(plan,src,str,max_queries=2,max_anchors=0)
            wall=time.monotonic()-t
        h=fingerprint(bundle)
        if bundle_hash is None:bundle_hash=h
        assert h==bundle_hash
        receipts={r['task_id']:r['status'] for r in bundle['native_direct_transport_outcomes']}
        assert receipts['9b802b282d8e420e20008e97']=='RETRYABLE_TRANSPORT_ERROR'
        assert receipts['299234c16367a900214b941f']=='READABLE_CONSTRAINT_CONTEXT_PENDING_REVIEW'
        assert bundle['decision_evidence_ready_candidate_count'] is None
        assert bundle['transport_ready_candidate_count']==1
        direct[label]=dict(tr.counts(),init_wall_seconds=round(init,6),init_and_collect_wall_seconds=round(wall,6),bundle_fingerprint=h,outcome_statuses=receipts)
        assert direct[label]['sitemap_requests']==(41 if mod is before else 0)
        assert direct[label]['direct_page_requests']==2
        tr=Transport()
        with patch.object(mod,'web_search',return_value=[]):
            src=mod.Sources(fetch=tr)
            with ThreadPoolExecutor(6) as pool:
                results=list(pool.map(src.search,[{'kind':k,'phrase':q} for k,q in queries]))
        h=fingerprint(results)
        if ordinary_hash is None:ordinary_hash=h
        assert h==ordinary_hash
        hits={r['url'] for result in results for r in result}
        assert hits and hits.issubset(set(urls)) and tr.counts()['sitemap_requests']==41
        generic[label]=dict(tr.counts(),ranked_hit_count=sum(map(len,results)),distinct_hit_urls=len(hits),ranked_results_fingerprint=h)
    assert direct['before']['robots_requests']==direct['after']['robots_requests']
    runs.append({'order':['before' if m is before else 'after' for m in order],'native_direct':direct,'ordinary_web':generic})
assert fingerprint(state)==effective
result={'authority':'ACTUAL_CAPTURED_INPUTS_PAIRED_CONTROLLED_TRANSPORT_NO_NETWORK_OR_NEW_EVIDENCE',
        'native_actual_run':51910002967,'effective_ledger':effective,'plan_fingerprint':fingerprint(plan),
        'source_read_status_counts_from_actual_run':{'transport_error':1,'reviewed_constraint_only':1},
        'controlled_plan_urls':actual,'run21_actual_run':51900525119,'run21_request_sha256':digest(raw),
        'run21_captured_rows':len(rows),'run21_distinct_urls':len(urls),'run21_distinct_queries':len(queries),
        'run21_distinct_hosts':len({urlsplit(u).hostname for u in urls}),
        'before_sha256':digest(a.before.read_bytes()),'after_sha256':digest((root/'market_sources.py').read_bytes()),
        'pairs':runs,'paid_calls':0,'real_qualification_proven':False}
a.out.write_text(json.dumps(result,sort_keys=True,indent=2)+'\n')
print(json.dumps(result,sort_keys=True,indent=2))
