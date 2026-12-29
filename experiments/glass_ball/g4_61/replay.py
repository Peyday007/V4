"""Exact retained ledger + current preflight; all source transport controlled."""
import sys,types,importlib.util,json,hashlib,threading
from pathlib import Path
from collections import Counter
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
sys.path.insert(0,sys.argv[1]);import market_sources as m

def load(path):
    spec=importlib.util.spec_from_file_location('preflight_'+hashlib.sha256(path.encode()).hexdigest()[:10],path)
    obj=importlib.util.module_from_spec(spec);spec.loader.exec_module(obj);return obj

a,b=load(sys.argv[2]),load(sys.argv[3]);raw=Path(sys.argv[4]).read_bytes();ledger=json.loads(raw)
assert hashlib.sha256(raw).hexdigest()=='d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295'
plan=a.prepare_plan(ledger);assert a.fingerprint(plan)==b.fingerprint(b.prepare_plan(ledger))
queries=[q for q in plan['queries'] if q['kind']=='web'][:36];assert queries
plan=dict(plan,queries=queries,query_count=len(queries));urls=[]
for ds in ledger['investigations']['dossiers'].values():
    for dossier in ds:
        for r in dossier.get('rounds',[]):
            urls += [p['url'] for p in r.get('pages',[]) if p.get('kind') in ('guide','web') and isinstance(p.get('url'),str) and web.public_url(p['url'])]
urls=list(dict.fromkeys(urls));bodies={u:('<urlset>'+''.join('<loc>'+p.replace('&','&amp;')+'</loc>' for p in urls[i::len(m.SITEMAPS)])+'</urlset>').encode() for i,u in enumerate(m.SITEMAPS)}

def run(preflight,fault):
    calls=Counter();lock=threading.Lock();search_calls=Counter()
    def fetch(u,**kw):
        assert u in bodies
        with lock:calls[u]+=1
        if fault and u==m.SITEMAPS[0]:raise HTTPError(u,429,'controlled rate limit',{},None)
        return bodies[u]
    def public_search(phrase,fetch):
        with lock:search_calls[phrase]+=1
        # Successfully returned empty public feed, never pretend historical evidence.
        return []
    m.web_search=public_search
    s=m.Sources(fetch=fetch,post=no_network)
    # No retained real body available here. Controlled body is explicitly not evidence.
    s.read=lambda h,p:'CONTROLLED TEXT ONLY '+str(h.get('title',''))
    bundle=preflight.collect(plan,s,lambda t:t,max_queries=len(queries),max_anchors=0)
    assert bundle['decision_evidence_readiness']=='NOT_VERIFIED'
    receipt_counts=Counter(r.get('web_search_receipt',{}).get('status','MISSING') for r in bundle['search_cache'])
    hits=sum(len(r['hits']) for r in bundle['search_cache'])
    before_calls=sum(calls.values());before_search=sum(search_calls.values())
    # Next CPU/paid source session: healthy catalogue is available now, public
    # search already returned and must not be repeated for a typed partial.
    s2=m.Sources(fetch=lambda u,**kw:bodies[u],post=no_network,prepared=bundle)
    recovered=[]
    for q in queries:recovered.append(s2.search(q))
    actual_status=Counter((s2.web_search_observation(q) or {}).get('status','UNKNOWN') for q in queries)
    stats={'receipts':dict(receipt_counts),'hits':hits,'prepared':bundle['prepared_candidate_count'],
           'screened':bundle['question_screened_candidate_count'],'search_attempts':before_search,'sitemap_requests':before_calls,
           'recovered_hits':sum(map(len,recovered)),'next_session_receipts':dict(actual_status),
           'next_public_attempts':sum(search_calls.values())-before_search,'next_index_builds':s2.index_snapshot_metrics()['build_attempts']}
    return stats,bundle,recovered

baseline,oldbundle,old_result=run(a,True);fixed,newbundle,new_result=run(b,True);healthy,_,healthy_result=run(b,False)
print(json.dumps({'ledger_sha256':hashlib.sha256(raw).hexdigest(),'queries':len(queries),'baseline':baseline,'fixed':fixed,'healthy':healthy},indent=2),flush=True)
assert fixed['receipts']=={'INCOMPLETE':len(queries)}
assert fixed['next_session_receipts']=={'COMPLETE':len(queries)} and fixed['next_public_attempts']==0
assert fixed['hits']==baseline['hits'] and fixed['prepared']==baseline['prepared'] and fixed['screened']==baseline['screened']
assert fixed['recovered_hits']>=healthy['recovered_hits'] and healthy['receipts']=={'COMPLETE':len(queries)} and healthy['next_index_builds']==0
assert all({(h.get('kind'),h.get('url')) for h in expected}<={(h.get('kind'),h.get('url')) for h in actual} for expected,actual in zip(healthy_result,new_result))
