"""Captured request URL cohorts, controlled policy/body/latency; no network."""
import argparse, collections, concurrent.futures, hashlib, importlib.util, json, pathlib, sys, threading, time
from types import SimpleNamespace
from urllib.parse import urlsplit
p=argparse.ArgumentParser()
p.add_argument('--preview',type=pathlib.Path,required=True)
p.add_argument('--before',type=pathlib.Path,required=True)
p.add_argument('--run21',type=pathlib.Path,required=True)
p.add_argument('--run22',type=pathlib.Path,required=True)
p.add_argument('--out',type=pathlib.Path,required=True)
a=p.parse_args()
sys.path.insert(0,str(a.preview.resolve()))
import market_sources as new
spec=importlib.util.spec_from_file_location('market_sources_before',a.before)
old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
def sha(b):return hashlib.sha256(b).hexdigest()
def fp(obj):return sha(json.dumps(obj,sort_keys=True,separators=(',',':')).encode())
def inputs(path,expected):
    raw=path.read_bytes();assert sha(raw)==expected
    request=json.loads(raw)
    rows=[r for group in request['batches'] for r in group if 'url' in r and 'source_kind' in r]
    items=list(dict.fromkeys((r['source_kind'],r['url']) for r in rows))
    return rows,items
def sample(mod,items,blocked):
    calls=[]; lock=threading.Lock()
    def fetch(url,**kw):
        with lock:calls.append(url)
        if url.endswith('/robots.txt'):
            time.sleep(.035)  # controlled overlap, NOT historical latency
            if blocked and urlsplit(url).hostname==urlsplit(blocked).hostname:
                return ('User-agent: *\nDisallow: '+urlsplit(blocked).path).encode()
            return b'User-agent: *\nAllow: /'
        time.sleep(.003)
        return (('CONTROLLED_DIAGNOSTIC_BODY '+url+' ')*20).encode()
    source=mod.Sources(index=SimpleNamespace(search=lambda _: []),fetch=fetch)
    def read(pair):
        kind,url=pair
        try:return (kind,url,sha(source.read({'kind':kind,'url':url},str).encode()))
        except ValueError:return (kind,url,'DENIED')
    start=time.monotonic()
    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        all_result=list(pool.map(read,items))
    elapsed=time.monotonic()-start
    robots=[u for u in calls if u.endswith('/robots.txt')]
    pages=[u for u in calls if not u.endswith('/robots.txt')]
    return {'rule_requests':len(robots),'distinct_rule_hosts':len(set(robots)),
            'page_requests':len(pages),'denied':sum(r[2]=='DENIED' for r in all_result),
            'result_fingerprint':fp(sorted(all_result)),
            'wall_seconds_controlled':round(elapsed,6),
            **({'rule_metrics':source.robots_snapshot_metrics()} if hasattr(source,'robots_snapshot_metrics') else {})},all_result,pages
out=[]
for path,run,expected in [
    (a.run21,51900525119,'0585f835b6f50b4727cbff8931d92261e6f733663dbbc4db3829eceb9ac5bad5'),
    (a.run22,51910002967,'bd9e9d52487fe028bb07a0818e2e02fe4072804ae808d611fd667fa5cc7df749')]:
    rows,items=inputs(path,expected)
    hosts=len({urlsplit(url).hostname for _,url in items})
    blocked='https://homeguide.com/costs/ac-coil-cleaning-cost' if run==51900525119 else None
    if blocked:assert blocked in {u for _,u in items}
    paired=[]
    for reverse in (False,True):
        ordered=list(reversed(items)) if reverse else items
        results={}
        for mod,label in ([(new,'after'),(old,'before')] if reverse else [(old,'before'),(new,'after')]):
            rec,res,pages=sample(mod,ordered,blocked)
            results[label]=(rec,res,pages)
        before,bres,bpages=results['before'];after,ares,apages=results['after']
        assert bres==ares and sorted(bpages)==sorted(apages)
        assert after['rule_requests']==hosts and before['rule_requests']>=hosts
        assert after['denied']==int(bool(blocked))
        if blocked:assert blocked not in bpages+apages
        paired.append({'reverse':reverse,'before':before,'after':after})
    out.append({'actual_run':run,'request_sha256':expected,'packet_rows':len(rows),
                'exact_distinct_source_kind_urls':len(items),'exact_distinct_hosts':hosts,
                'input_fingerprint':fp(items),'controlled_denied_path':blocked,'pair_results':paired})
result={'authority':'ACTUAL_CAPTURED_URLS_CONTROLLED_HOST_POLICY_BODY_AND_LATENCY_NO_SOURCE_RETRIEVAL_OR_ADMISSION',
        'cohorts':out,'paid_ready':0,'commercial_qualification':False,
        'before_blob_sha256':sha(a.before.read_bytes()),
        'after_blob_sha256':sha((a.preview/'market_sources.py').read_bytes())}
a.out.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
print(json.dumps(result,indent=2,sort_keys=True))
