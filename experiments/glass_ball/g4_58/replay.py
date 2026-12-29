"""Exact native Sources host-policy replay on recorded current ledger URLs.
All policies, timing and transport are controlled; no live requests.
"""
import sys, types, importlib.util, json, hashlib, time, threading
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit
from urllib.error import HTTPError

def no_network(*a,**k): raise AssertionError('unexpected network')
web=types.ModuleType('public_discovery')
web.fetch=no_network
web.HTTPError=HTTPError
web.CLIENT='controlled-reader'
web.MAX_BYTES=1
sys.modules['public_discovery']=web
def load(path):
    spec=importlib.util.spec_from_file_location('market_'+hashlib.sha256(path.encode()).hexdigest()[:10],path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module
base,proposed,ledger=sys.argv[1:4]
data=json.loads(Path(ledger).read_bytes())
original=[]
for series in data['investigations']['dossiers'].values():
    for dossier in series:
        for r in dossier.get('rounds',[]):
            for p in r.get('pages',[]):
                u=p.get('url')
                if p.get('kind') in ('guide','web') and isinstance(u,str) and urlsplit(u).scheme=='https' and urlsplit(u).hostname:
                    original.append((p['kind'],u))
rows=list(dict.fromkeys(original))
hosts={urlsplit(u).hostname for _,u in rows}
# Simulated path-level denial for one exact observed URL per dense host;
# no claim these sites had these actual rules.
count=Counter(urlsplit(u).hostname for _,u in rows)
deny={}
for _,u in rows:
    h=urlsplit(u).hostname
    path=urlsplit(u).path
    if count[h]>=20 and path not in ('','/') and h not in deny: deny[h]=path

def run(m,order):
    c=Counter();lock=threading.Lock()
    def fetch(url,**kw):
        h=urlsplit(url).hostname
        assert urlsplit(url).path=='/robots.txt'
        with lock:c[h]+=1
        time.sleep(.004)
        return ('User-agent: *\n'+('Disallow: '+deny[h] if h in deny else 'Allow: /')).encode()
    source=m.Sources(index=object(),fetch=fetch,post=no_network)
    t=time.monotonic()
    with ThreadPoolExecutor(6) as pool: result=list(pool.map(lambda x:source.allowed(x[1]),order))
    elapsed=time.monotonic()-t
    return {'rule_gets':sum(c.values()),'hosts':len(c),'denied':result.count(False),'allowed':result.count(True),'digest':hashlib.sha256(json.dumps(result).encode()).hexdigest(),'controlled_wall':round(elapsed,6),'metrics':getattr(source,'robots_snapshot_metrics',lambda:None)()}

def retry(m):
    calls=0;lock=threading.Lock();barrier=threading.Barrier(2)
    def fetch(url,**kw):
        nonlocal calls
        with lock:calls+=1;n=calls
        if n==1:
            time.sleep(.03)
            raise OSError('simulated unknown host policy')
        return b'User-agent: *\nDisallow: /denied'
    s=m.Sources(index=object(),fetch=fetch,post=no_network)
    def one(path):
        barrier.wait()
        try:return s.allowed('https://controlled.invalid/'+path)
        except OSError:return 'HOLD'
    with ThreadPoolExecutor(2) as pool: result=list(pool.map(one,['ok','denied']))
    # Old racy baseline outcomes may depend on completion order; deterministic
    # single-caller unknown policy test below proves the actual failure.
    next_results=[s.allowed('https://controlled.invalid/'+p) for p in ['ok','denied']]
    return {'first':result,'next':next_results,'calls':calls}

def simple(m,fail):
    count=0
    def fetch(url,**kw):
        nonlocal count
        count+=1
        if count==1:
            if isinstance(fail,int):raise HTTPError(url,fail,'controlled',None,None)
            raise fail
        return b'User-agent: *\nDisallow: /denied'
    s=m.Sources(index=object(),fetch=fetch,post=no_network)
    def read(p):
        try:return s.allowed('https://controlled.invalid/'+p)
        except (OSError,ValueError):return 'HOLD'
    return {'first':read('denied'),'second':read('denied'),'calls':count}

a,b=load(base),load(proposed)
pairs=[]
for order in [rows,list(reversed(rows))]:
    x=run(a,order);y=run(b,order)
    assert x['digest']==y['digest'] and x['hosts']==y['hosts']==len(hosts)
    pairs.append({'before':x,'after':y})
checks={
 'unknown_timeout':simple(b,OSError('controlled')),
 'unknown_invalid':simple(b,ValueError('controlled')),
 'absence_404':simple(b,404),
 'absence_410':simple(b,410),
 'deny_403':simple(b,403),
 'deny_429':simple(b,429),
 'deny_503':simple(b,503),
 'waiter_retry':retry(b),
}
baseline={'unknown_timeout':simple(a,OSError('controlled')),'unknown_invalid':simple(a,ValueError('controlled'))}
result={'ledger_sha256':hashlib.sha256(Path(ledger).read_bytes()).hexdigest(),'historical_page_rows':len(original),'unique_kind_urls':len(rows),'hosts':len(hosts),'pairs':pairs,'baseline_failure':baseline,'controls':checks}
print(json.dumps(result,indent=2))
assert all(p['after']['rule_gets']==len(hosts) for p in pairs)
assert sum(p['before']['rule_gets']-p['after']['rule_gets'] for p in pairs)>0
for k in ['unknown_timeout','unknown_invalid']:assert checks[k]=={'first':'HOLD','second':False,'calls':2}
for k in ['absence_404','absence_410']:assert checks[k]=={'first':True,'second':True,'calls':1}
for k in ['deny_403','deny_429','deny_503']:assert checks[k]=={'first':False,'second':False,'calls':1}
assert checks['waiter_retry']=={'first':['HOLD','HOLD'],'next':[True,False],'calls':2}
