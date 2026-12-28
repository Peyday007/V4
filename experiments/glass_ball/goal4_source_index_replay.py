"""Offline replay of exact Index implementation on actually recorded URLs and queries.
Corpus is a partial projection, not the original 86,952-page index or live latency."""
import ast, gzip, hashlib, json, math, re, sys, time, urllib.parse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit

def sha(raw): return hashlib.sha256(raw).hexdigest()
def blob(raw): return hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()

def api(path):
    raw=Path(path).read_bytes(); tree=ast.parse(raw)
    selected=[n for n in tree.body if (isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='FILLER' for t in n.targets)) or (isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.name in ('words','Index'))]
    env=dict(re=re,gzip=gzip,math=math,ThreadPoolExecutor=ThreadPoolExecutor,urlsplit=urlsplit,SITEMAPS=(),web=SimpleNamespace(fetch=None,public_url=lambda u: urlsplit(u).scheme in ('http','https') and bool(urlsplit(u).hostname)))
    exec(compile(ast.Module(body=selected,type_ignores=[]),path,'exec'),env)
    return blob(raw),env['Index']

def corpus(path):
    urls=set()
    for line in Path(path).read_text().splitlines():
        r=json.loads(line); d=r['input']; d=json.loads(d) if isinstance(d,str) else d
        if 'Choose the pages most' in r['instruction']:
            urls.update(p['url'] for p in d['pages'] if isinstance(p,dict) and 'url' in p)
        if 'Read one page for' in r['instruction']: urls.add(d['page']['url'])
    return sorted(urls)

def queries(path):
    d=json.loads(Path(path).read_bytes())
    return [s['phrase'] for ds in d['investigations']['dossiers'].values() for row in ds for r in row.get('rounds',[]) for s in r.get('searches',[]) if s.get('kind')=='web']

def build(cls, urls):
    # Simulate only the original sitemap transport using captured URL locators.
    body=(''.join('<loc>'+u+'</loc>' for u in urls)).encode()
    start=time.perf_counter(); out=cls(fetch=lambda *a,**k:body,sitemaps=['recorded-projection']); return out,time.perf_counter()-start

def run(a,b,urls,q):
    x,tx=build(a,urls);y,ty=build(b,urls)
    assert x.pages==y.pages and x.count==y.count
    assert hasattr(y,'postings')
    controls=['','the and for','zzzznotpresent','construction pricing','commercial contractor license permit rate', 'company']
    q=[*q,*controls]
    start=time.perf_counter(); old=[x.search(v) for v in q]; ot=time.perf_counter()-start
    start=time.perf_counter(); new=[y.search(v) for v in q]; nt=time.perf_counter()-start
    assert old==new
    # Explicit selection limit and host cap parity.
    for phrase in q[::23]:
        for limit in (1,3,8,16): assert x.search(phrase,limit)==y.search(phrase,limit)
    return dict(capturedUrls=len(urls),indexedUrls=len(x.pages),queries=len(q),nonempty=sum(bool(v) for v in old),resultRows=sum(map(len,old)),exactParity=True,oldBuildMs=round(tx*1000,3),newBuildMs=round(ty*1000,3),oldQueryMs=round(ot*1000,3),newQueryMs=round(nt*1000,3),postings=sum(map(len,y.postings.values())))

if __name__=='__main__':
    base,proposed,main,held,mainledger,heldledger=sys.argv[1:]
    raw=[Path(p).read_bytes() for p in (main,held,mainledger,heldledger)]
    assert [sha(x) for x in raw]==['f0ac8b7d13d5a7933c61a84e7941d6eb56a9506f03e34c8dd3b89c3772df2275','188c844389cc9cff217e02b19169891f399313d4e9f064781e6789a43b20126d','15ff80689f0a48d0ca308267adb5d06874be0edf7ae668acf439477bb6fdacc9','20088ba713157d585d630c5d81835df08226160ce90f686dd4a69b727d130e0d']
    ab,a=api(base);bb,b=api(proposed)
    mq=queries(mainledger);hq=queries(heldledger)
    # Inherited queries deliberately excluded from second query cohort, not called independent.
    hold=[q for q in hq if q not in set(mq)]
    print(json.dumps(dict(baseBlob=ab,proposedBlob=bb,sourceHashes=[sha(x) for x in raw],main=run(a,b,corpus(main),mq),earlier=run(a,b,corpus(held),hold or hq),earlierNewQueries=len(hold),notFullIndex=True),indent=2))
