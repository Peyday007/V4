"""Real retained query/URL corpus, controlled sitemap transport; no live calls."""
import sys,types,importlib.util,json,hashlib,threading
from pathlib import Path
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit
from urllib.error import HTTPError
web=types.ModuleType('public_discovery')
def no_network(*a,**k):raise AssertionError('unexpected network')
web.fetch=no_network;web.HTTPError=HTTPError;web.CLIENT='controlled';web.MAX_BYTES=1
web.public_url=lambda u,**k:urlsplit(u).scheme=='https' and bool(urlsplit(u).hostname)
class IncompleteSearchResponse(ValueError):
    def __init__(self,message,leads):super().__init__(message);self.leads=leads
web.IncompleteSearchResponse=IncompleteSearchResponse
sys.modules['public_discovery']=web
def load(path):
    spec=importlib.util.spec_from_file_location('market_'+hashlib.sha256(path.encode()).hexdigest()[:10],path)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':')).encode()).hexdigest()
baseline,proposed,ledger=sys.argv[1:4]
raw=Path(ledger).read_bytes();d=json.loads(raw);queries=[];urls=[]
for ds in d['investigations']['dossiers'].values():
    for dossier in ds:
        for r in dossier.get('rounds',[]):
            queries += [s['phrase'] for s in r.get('searches',[]) if s.get('kind')=='web' and isinstance(s.get('phrase'),str)]
            urls += [p['url'] for p in r.get('pages',[]) if p.get('kind') in ('guide','web') and isinstance(p.get('url'),str) and web.public_url(p['url'])]
queries=list(dict.fromkeys(queries));urls=list(dict.fromkeys(urls))
# Actual recorded URLs assigned to controlled sitemap bodies; no historical
# sitemap availability inferred. Use the first eight sitemaps for disjoint defects.
a,b=load(baseline),load(proposed)
def run(m,mode,order=queries):
    calls=Counter(); lock=threading.Lock()
    bodies={u:('<urlset>'+''.join('<loc>'+p.replace('&','&amp;')+'</loc>' for p in urls[i::len(m.SITEMAPS)])+'</urlset>').encode() for i,u in enumerate(m.SITEMAPS)}
    target=m.SITEMAPS[0];truncated=m.SITEMAPS[1]
    def fetch(u,**kw):
        assert u in bodies
        with lock:calls[u]+=1;n=calls[u]
        if u==target and mode in ('timeout_once','persistent_timeout') and (n==1 or mode=='persistent_timeout'):raise TimeoutError('controlled sitemap timeout')
        if u==target and mode=='rate_limited':raise HTTPError(u,429,'Retry Later',{},None)
        if u==target and mode=='malformed':return b'<html>temporary gateway response</html>'
        if u==target and mode=='empty':return b'<urlset></urlset>'
        if u==truncated and mode=='timeout_once' and n==1:raise TimeoutError('controlled second sitemap timeout')
        return bodies[u]
    m.web_search=lambda *args,**kw:[]
    s=m.Sources(fetch=fetch,post=no_network)
    with ThreadPoolExecutor(6) as ex:
        results=list(ex.map(lambda q:s.search_preflight({'kind':'web','phrase':q}),order))
    receipts=[s.web_search_observation({'kind':'web','phrase':q}) for q in order]
    return {'calls':sum(calls.values()),'first':calls[target],'second':calls[truncated],
            'ranked':results,'digest':digest(results),'hits':sum(map(len,results)),
            'complete':sum(x['status']=='COMPLETE' for x in receipts),
            'incomplete':sum(x['status']=='INCOMPLETE' for x in receipts),
            'max_publisher_attempts':max(x['attempts_this_session'].get('publisher_index',0) for x in receipts),
            'final_errors':len(s.index.errors),'index_metrics':s.index_snapshot_metrics()}
def brief(x):return {k:v for k,v in x.items() if k!='ranked'}
healthy=run(a,'healthy');healthy_after=run(b,'healthy');red=run(a,'timeout_once');green=run(b,'timeout_once')
# persistently incomplete modes over controlled stratified ordered 100 real queries.
small=queries[:100]
negatives={mode:[run(a,mode,small),run(b,mode,small)] for mode in ('persistent_timeout','rate_limited','malformed','empty')}
reversed_green=run(b,'timeout_once',list(reversed(queries)))
print(json.dumps({'ledger_sha256':hashlib.sha256(raw).hexdigest(),'distinct_queries':len(queries),'distinct_urls':len(urls),'healthy_before':brief(healthy),'healthy_after':brief(healthy_after),'transient_before':brief(red),'transient_after':brief(green),'reversed_transient_after':brief(reversed_green),'negative_controls':{k:[brief(x) for x in v] for k,v in negatives.items()}},indent=2),flush=True)
assert healthy_after['ranked']==healthy['ranked']
assert healthy_after['calls']==healthy['calls']==len(a.SITEMAPS)
assert green['ranked']==healthy['ranked'] and reversed_green['ranked']==list(reversed(healthy['ranked']))
assert green['calls']==len(a.SITEMAPS)+2 and green['first']==green['second']==2 and green['final_errors']==0
assert green['complete']==len(queries) and red['ranked']!=healthy['ranked']
# Additional actual Index constructor control for a broken compressed body.
calls=Counter()
def broken_once(url,**kw):
    calls[url]+=1
    return b'\x1f\x8b' if calls[url]==1 else b'<urlset><loc>https://example.invalid/example-job</loc></urlset>'
repaired=b.Index(broken_once,sitemaps=('https://example.invalid/sitemap.xml',))
assert repaired.attempted_sitemaps==2 and repaired.recovered_sitemaps==1 and not repaired.errors and len(repaired.retry_errors)==1
assert repaired.pages[0][0]=='https://example.invalid/example-job'
print(json.dumps({'truncated_gzip_control':'PASS','retry_history_retained':len(repaired.retry_errors)}))

for mode in ('persistent_timeout','rate_limited','malformed'):
    x,y=negatives[mode];assert y['incomplete']==len(small) and y['complete']==0 and y['max_publisher_attempts']==1
    assert y['ranked']==x['ranked'],mode+' lost prior valid partial leads'
    assert y['first']==(2 if mode=='persistent_timeout' else 1)
x,y=negatives['empty'];assert y['complete']==len(small) and y['ranked']==x['ranked'] and y['first']==1
