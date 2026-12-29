"""Current-source port proof; actual ledger questions/URLs, controlled transport only."""
import sys,types,importlib.util,json,hashlib,time,threading
from pathlib import Path
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit
from urllib.error import HTTPError
def no_network(*a,**k):raise AssertionError('unexpected network')
web=types.ModuleType('public_discovery')
web.fetch=no_network;web.HTTPError=HTTPError;web.CLIENT='controlled-reader';web.MAX_BYTES=1
web.public_url=lambda u,**k:urlsplit(u).scheme=='https' and bool(urlsplit(u).hostname)
web.IncompleteSearchResponse=type('IncompleteSearchResponse',(Exception,),{})
sys.modules['public_discovery']=web
def load(p):
    s=importlib.util.spec_from_file_location('market_'+hashlib.sha256(p.encode()).hexdigest()[:10],p)
    m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':')).encode()).hexdigest()
base,proposed,ledger=sys.argv[1:4]
raw=Path(ledger).read_bytes()
d=json.loads(raw)
queries=[];recorded=[]
for ds in d['investigations']['dossiers'].values():
    for dossier in ds:
        for r in dossier.get('rounds',[]):
            queries += [s['phrase'] for s in r.get('searches',[]) if s.get('kind')=='web' and isinstance(s.get('phrase'),str)]
            recorded += [(p['kind'],p['url']) for p in r.get('pages',[]) if p.get('kind') in ('guide','web') and isinstance(p.get('url'),str) and web.public_url(p['url'])]
queries=list(dict.fromkeys(queries));rows=list(dict.fromkeys(recorded))
urls=list(dict.fromkeys(u for _,u in rows))
# Actual page URLs deliberately redistributed over synthetic sitemap responses;
# no historical sitemap availability/ranking assertion.
def make(m):
    calls=Counter();lock=threading.Lock()
    bodies={u:('<urlset>'+''.join('<loc>'+p+'</loc>' for p in urls[i::len(m.SITEMAPS)])+'</urlset>').encode() for i,u in enumerate(m.SITEMAPS)}
    def fetch(u,**k):
        with lock:
            tag='sitemap' if u in bodies else 'robots' if urlsplit(u).path=='/robots.txt' else 'page'
            calls[tag]+=1
        if tag=='sitemap':time.sleep(.006);return bodies[u]
        if tag=='robots':return b'User-agent: *\nAllow: /'
        assert u in urls
        return (('controlled readable content for recorded URL '+u+' ')*24).encode()
    m.web_search=lambda *a,**k:[]
    return calls,fetch
def direct(m):
    calls,fetch=make(m)
    t=time.monotonic()
    cached={'kind':'web','phrase':queries[0],'hits':[{'kind':rows[0][0],'url':rows[0][1]}]}
    s=m.Sources(fetch=fetch,post=no_network,prepared={'search_cache':[cached]})
    start=dict(calls);v=s.search({'kind':'web','phrase':queries[0]})
    contents=[s.read({'kind':k,'url':u},lambda x:x) for k,u in rows[:2]]
    return {'requests':dict(calls),'at_init':start,'digest':digest([v,contents]),'wall':round(time.monotonic()-t,6),'index_metrics':getattr(s,'index_snapshot_metrics',lambda:None)()}
def ordinary(m,order):
    calls,fetch=make(m);t=time.monotonic()
    s=m.Sources(fetch=fetch,post=no_network)
    start=dict(calls)
    # Exercise real Sources.search concurrently on a cold index; preserve
    # each query's exact ordered output independent of completion sequence.
    with ThreadPoolExecutor(6) as pool:
        results=list(pool.map(lambda q:s.search({'kind':'web','phrase':q}),order))
    return {'requests':dict(calls),'at_init':start,'result_digest':digest(results),'hits':sum(map(len,results)),'hit_queries':sum(bool(x) for x in results),'wall':round(time.monotonic()-t,6),'index_metrics':getattr(s,'index_snapshot_metrics',lambda:None)()}
def controls(m):
    sentinel=object();s=m.Sources(index=sentinel,fetch=no_network,post=no_network)
    assert s.index is sentinel
    actual=m.Index;calls=Counter();_,fetch=make(m)
    def fault(*a,**k):
        calls['build']+=1
        if calls['build']==1:raise RuntimeError('controlled index init failure')
        return actual(*a,**k)
    m.Index=fault
    try:
        s=m.Sources(fetch=fetch,post=no_network)
        try:s.index
        except RuntimeError:pass
        else:raise AssertionError('failed init published')
        assert not s.index_snapshot_metrics()['catalogue_available']
        assert s.index is s.index
        return {'injected_identity':True,'retry_builds':calls['build'],'metrics':s.index_snapshot_metrics()}
    finally:m.Index=actual
a,b=load(base),load(proposed)
direct_pair=[direct(a),direct(b)]
ordinary_pairs=[]
for order in (queries,list(reversed(queries))):
    x,y=ordinary(a,order),ordinary(b,order)
    ordinary_pairs.append([x,y])
out={'ledger_sha256':hashlib.sha256(raw).hexdigest(),'real_distinct_web_queries':len(queries),'real_distinct_source_urls':len(urls),'direct_pair':direct_pair,'ordinary_pairs':ordinary_pairs}
print(json.dumps(out,indent=2),flush=True)
assert direct_pair[0]['digest']==direct_pair[1]['digest']
assert direct_pair[0]['requests'].get('sitemap')==len(a.SITEMAPS) and not direct_pair[1]['requests'].get('sitemap')
assert direct_pair[0]['requests'].get('page')==direct_pair[1]['requests'].get('page')==2
for x,y in ordinary_pairs:
    assert x['result_digest']==y['result_digest'] and x['requests']==y['requests']=={'sitemap':len(a.SITEMAPS)}
    assert y['at_init']=={} and y['index_metrics']['build_attempts']==1
c=controls(b);print(json.dumps({'controls':c},indent=2));assert c['retry_builds']==2 and c['metrics']['build_attempts']==2
