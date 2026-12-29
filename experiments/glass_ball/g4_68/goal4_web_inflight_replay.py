"""D9 receipt-paired scheduling replay; all body bytes/timing are controlled.
Run: python goal4_web_inflight_replay.py MARKET_SOURCES.py D9_LEDGER.json
The runtime's actual Sources constructor/read and exact URLs are exercised.
No network; never claim recovered historical bodies or measured GPU savings.
"""
import collections
import concurrent.futures
import hashlib
import importlib.util
import itertools
import json
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

def sha(b): return hashlib.sha256(b).hexdigest()
def cohort(path):
    raw=Path(path).read_bytes()
    assert sha(raw)=='d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295'
    groups=collections.defaultdict(list)
    for name,ds in json.loads(raw)['investigations']['dossiers'].items():
        for i,d in enumerate(ds):
            for ri,r in enumerate(d.get('rounds',[])):
                for p in r.get('pages',[]):
                    if p.get('kind')=='web' and p.get('sha256') and p.get('url'):
                        groups[p['url'],p['sha256']].append(
                            (d.get('started_at'),d.get('finished_at'),name,i,ri))
    selected=[]
    for (url,digest),xs in groups.items():
        pairs=[(a,b) for a,b in itertools.combinations(xs,2) if
               all(a[:2]) and all(b[:2]) and a[2]!=b[2] and a[0]<b[1] and b[0]<a[1]]
        if pairs: selected.append((url,digest,pairs))
    assert len(selected)==18 and sum(len(p) for _,_,p in selected)==44
    return selected

def runtime(path):
    # Dependency stub only for default transport/robots identity. Injected fetch
    # rejects every unexpected URL; actual Sources methods are not stubbed.
    sys.modules['public_discovery']=SimpleNamespace(
        fetch=lambda *a,**k: (_ for _ in ()).throw(AssertionError('live fetch')),
        CLIENT='GB2-controlled', HTTPError=__import__('urllib.error',fromlist=['HTTPError']).HTTPError)
    spec=importlib.util.spec_from_file_location('market_sources_replay',path)
    m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m.Sources

def overlap(Sources,url,body,other_kind='web',other_parse=None,fail=False):
    calls=[]; enter=threading.Event(); release=threading.Event(); lock=threading.Lock()
    def fetch(target, **kwargs):
        if target.endswith('/robots.txt'): return b'User-agent: *\nAllow: /'
        assert target==url and kwargs=={'timeout':45,'source':True}
        with lock: calls.append(target)
        enter.set()
        assert release.wait(3), 'test did not release transport'
        if fail: raise OSError('controlled failed fetch')
        return body
    s=Sources(index=SimpleNamespace(),fetch=fetch)
    parse=lambda x:x
    def read(kind,parser):
        try: return ('OK',s.read(dict(kind=kind,url=url),parser))
        except OSError as exc: return ('ERROR',str(exc))
    with concurrent.futures.ThreadPoolExecutor(2) as ex:
        a=ex.submit(read,'web',parse)
        assert enter.wait(2)
        b=ex.submit(read,other_kind,other_parse or parse)
        # Release only after second transport OR a verified coalesced waiter.
        end=time.monotonic()+2
        while time.monotonic()<end:
            metric=getattr(s,'web_read_metrics',lambda:{})()
            if len(calls)==2 or metric.get('coalesced_waits',0): break
            time.sleep(.001)
        else: release.set(); raise AssertionError('second caller not accounted for')
        release.set()
        results=[a.result(timeout=3),b.result(timeout=3)]
    expected=('ERROR','controlled failed fetch') if fail else ('OK',body.decode())
    assert results==[expected,expected]
    initial=len(calls)
    # An immediately subsequent read must use fresh transport, even after failure.
    body=b'new controlled version ' * 30
    fail=False
    assert s.read({'kind':'web','url':url},parse)==body.decode()
    assert len(calls)==initial+1
    metric=getattr(s,'web_read_metrics',lambda:{})()
    return initial,metric

def main():
    S=runtime(sys.argv[1]); rows=cohort(sys.argv[2]); results=[]
    for url,digest,pairs in rows:
        body=('controlled body; historical digest='+digest+'; ')*8
        count,metric=overlap(S,url,body.encode())
        a,b=pairs[0]
        results.append(dict(url=url,historical_sha256=digest,overlap_pairs=len(pairs),
                            cohort=[a,b],physical_fetches=count,metrics=metric))
    u=rows[0][0]; body=b'controlled source data '*30
    parser_control=overlap(S,u,body,other_parse=lambda x:x)[0]
    kind_control=overlap(S,u,body,other_kind='filing')[0]
    failure_control=overlap(S,u,body,fail=True)[0]
    def never(*a,**k): raise AssertionError('inline must not fetch')
    s=S(index=SimpleNamespace(),fetch=never)
    assert s.read({'kind':'web','url':u,'text':'inline'},lambda x:x)=='inline'
    # Denied robots policy is still checked and no source GET is performed.
    blocked_calls=[]
    def blocked(url,**kw):
        blocked_calls.append(url)
        assert url.endswith('/robots.txt')
        return b'User-agent: *\nDisallow: /'
    denied=S(index=SimpleNamespace(),fetch=blocked)
    try: denied.read({'kind':'web','url':u},lambda x:x)
    except ValueError as exc: assert 'not to read' in str(exc)
    else: raise AssertionError('robots denied page was read')
    assert len(blocked_calls)==1
    if hasattr(denied,'web_read_metrics'):
        assert denied.web_read_metrics()['retrieval_attempts']==1
        assert denied.web_read_metrics()['failed_fetches']==1
        assert denied.web_read_metrics()['inflight']==0
    # Prepared evidence is served before coalescing and doesn't acquire network.
    prepared_body='controlled prepared body'
    prepared=S(index=SimpleNamespace(),fetch=never,
               prepared={'pages':[{'kind':'web','url':u,'text':prepared_body,
                                   'text_sha256':sha(prepared_body.encode())}]})
    assert prepared.read({'kind':'web','url':u},lambda x:x)==prepared_body
    if hasattr(prepared,'web_read_metrics'):
        assert prepared.web_read_metrics()['retrieval_attempts']==0
    out=dict(authority='HISTORICAL_URL_AND_SHA_PAIRS_CONTROLLED_SIMULTANEITY_BODY_AND_TRANSPORT',
             market_blob_sha1=hashlib.sha1(b'blob '+str(len(Path(sys.argv[1]).read_bytes())).encode()+b'\0'+Path(sys.argv[1]).read_bytes()).hexdigest(),
             historical_groups=len(rows),historical_cross_candidate_dossier_overlap_pairs=44,
             first_two_physical_fetches=sum(r['physical_fetches'] for r in results),
             subsequent_fresh_reads=18,decoder_isolation_fetches=parser_control,
             kind_isolation_fetches=kind_control,failed_overlap_fetches=failure_control,
             inline_unchanged=True,prepared_unchanged=True,robots_denial_preserved=True,groups=results)
    print(json.dumps(out,indent=2),flush=True)
    assert out['first_two_physical_fetches']==18 and parser_control==kind_control==2 and failure_control==1
    assert all(r['metrics']['retrieval_attempts']==2 and r['metrics']['coalesced_waits']==1 and r['metrics']['inflight']==0 for r in results)
if __name__=='__main__': main()
