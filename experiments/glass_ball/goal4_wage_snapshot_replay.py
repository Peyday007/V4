"""Offline paired exact Sources replay. Historical requests; current official excerpt,
not historical response bytes or measured provider transport."""
import ast, collections, concurrent.futures, hashlib, html, json, re, sys, threading, time
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace


def sha(b): return hashlib.sha256(b).hexdigest()
def blob(b): return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()


def build(path):
    b=Path(path).read_bytes()
    clock=SimpleNamespace(value=0)
    clock.monotonic=lambda:clock.value
    web_calls=[]
    def web_search(phrase, fetch):
        web_calls.append(phrase)
        return []
    env=dict(re=re,html=html,web=SimpleNamespace(fetch=None),post_json=None,
             threading=threading,ET=ET,hashlib=hashlib,OrderedDict=collections.OrderedDict,
             Future=concurrent.futures.Future,time=clock,web_search=web_search,
             filings=None,contracts=None)
    nodes=[n for n in ast.parse(b).body if
           isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.name in {'Sources','words','wage'} or
           isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='WAGE_TABLE' for t in n.targets)]
    exec(compile(ast.Module(body=nodes,type_ignores=[]),path,'exec'),env)
    def source(fetch):
        return env['Sources'](index=SimpleNamespace(search=lambda phrase:[]),fetch=fetch)
    return source,clock,web_calls,blob(b)


def main():
    baseline,proposed,ledger,summary,excerpt=sys.argv[1:]
    ledger,summary,excerpt=map(lambda p:Path(p).read_bytes(),(ledger,summary,excerpt))
    assert sha(ledger)=='15ff80689f0a48d0ca308267adb5d06874be0edf7ae668acf439477bb6fdacc9'
    assert sha(summary)=='c0965b4014a6748a01b1b9fa3e95f6b70de792b5d0d69bf250b87f9a307983b2'
    assert sha(excerpt)=='97e60326a15e4fe167bc25601c97c3565a63f91de6e54c55caa4615a5849fb43'
    source=json.loads(excerpt)
    body='\n'.join(x['text'] for x in source['rows']).encode()
    d=json.loads(ledger); counts=collections.Counter(x['name'] for x in json.loads(summary))
    questions=[]
    for name,n in counts.items():
        for rec in d['investigations']['dossiers'][name][-n:]:
            for round in rec.get('rounds',[]):
                for s in round.get('searches',[]):
                    if s['kind']=='wage':
                        questions.append((name,dict(kind='wage',phrase=s['phrase'])))
    assert len(questions)==len({q['phrase'].lower() for _,q in questions})==9
    def factory():
        calls=[]
        def fetch(url,**kwargs):
            assert url==source['url'] and kwargs==dict(timeout=60,source=True)
            calls.append(url)
            return body
        return fetch,calls
    def project(path):
        new,clk,web_calls,h=build(path); fetch,calls=factory(); session=new(fetch)
        rows=[session.search(q) for _,q in questions]
        return new,clk,web_calls,h,rows,len(calls),session
    old=project(baseline); new=project(proposed)
    assert old[4]==new[4] and sum(map(len,new[4]))==17 and old[5]==9
    create,clock,web_calls,source_blob,rows,count,session=new
    print(json.dumps(dict(baseBlob=old[3],proposedBlob=source_blob,ledgerSha256=sha(ledger),
                          investigationsSha256=sha(summary),excerptSha256=sha(excerpt),
                          actualQuestions=questions,identicalRows=sum(map(len,rows)),
                          sameWindowTransportCalls=[old[5],count],historicalTransportMeasured=False)),flush=True)
    assert count==1, 'same-window repeated official source transport'
    assert session.wage_snapshot_metrics()['snapshot_hits']==8
    controls=[]
    # TTL and session isolation. Unique request text preserves existing query-cache contract.
    fetch,calls=factory(); s=create(fetch); clock.value=0
    assert s.search(questions[0][1]); clock.value=599
    assert s.search(questions[1][1]); assert len(calls)==1
    clock.value=600; assert s.search(questions[2][1]); assert len(calls)==2
    assert create(fetch).search(questions[3][1]); assert len(calls)==3
    controls.append('TTL+new session')
    # Deterministic timing attribution control; never historical duration.
    def timed_fetch(*args,**kwargs):
        clock.value+=2.25
        return body
    s=create(timed_fetch)
    assert s.search(questions[0][1])==old[4][0]
    assert s.search(questions[1][1])==old[4][1]
    assert s.wage_snapshot_metrics()['transport_seconds']==2.25
    controls.append('controlled elapsed transport accounted once; no inferred GPU time')
    # Identical actual question recovers after transport error, unlike old sticky empty result.
    def recover(make,first):
        calls=[]
        def fetch(*args,**kwargs):
            calls.append(1)
            if len(calls)==1:
                if isinstance(first,Exception): raise first
                return first
            return body
        s=make(fetch); q=questions[0][1]
        a=s.search(q); b=s.search(q)
        return a,b,len(calls),s
    x=recover(old[0],OSError('offline controlled error')); y=recover(create,OSError('offline controlled error'))
    assert x[:3]==([],[],1) and y[0]==[] and y[1]==old[4][0] and y[2]==2
    assert y[3].wage_snapshot_metrics()['failed_fetches']==1
    controls.append('actual-question transport failure retry: old 0/new exact rows')
    for bad in [b'<html>access denied</html>',body.replace(b'May 2025',b'undated')]:
        a,b,c,s=recover(create,bad)
        assert b==old[4][0] and c==2 and s.wage_snapshot_metrics()['unusable_bodies']==1
    controls.append('access body and undated matching rows never durable cached')
    fetch,calls=factory(); s=create(fetch)
    assert s.search({'kind':'wage','phrase':'qzxvv xqzv'})==[]
    assert s.search(questions[0][1])==old[4][0] and len(calls)==1
    controls.append('valid table, unrelated occupation remains empty without discarding other questions')
    # Concurrent same exact table request, actual distinct phrases. Block the fetch
    # until six callers have joined; timeout is a test failure, no external I/O.
    start=threading.Barrier(7); release=threading.Event(); calls=[]
    def transport(*args,**kwargs):
        calls.append(1)
        assert release.wait(5)
        return body
    s=create(transport)
    def work(q):
        start.wait(5)
        return s.search(q)
    with concurrent.futures.ThreadPoolExecutor(max_workers=7) as pool:
        futures=[pool.submit(work,q) for _,q in questions[:7]]
        try:
            end=time.monotonic()+4
            while s.wage_snapshot_metrics()['coalesced_waits']!=6 and time.monotonic()<end:
                time.sleep(.001)
            assert s.wage_snapshot_metrics()['coalesced_waits']==6
        finally:
            release.set()
        assert [f.result(timeout=5) for f in futures]==old[4][:7]
    assert len(calls)==1
    controls.append('7 actual distinct concurrent calls: 1 transport/6 waits; exact rows')
    assert s.search({'kind':'web','phrase':'unrelated control'})==[]
    assert s.search({'kind':'web','phrase':'unrelated control'})==[]
    assert web_calls==['unrelated control']
    controls.append('unrelated web query cache unchanged')
    print(json.dumps(dict(controls=controls,concurrentMetrics=s.wage_snapshot_metrics(),
                          historicFailedQuestions=9,actualProviderTimeOrCostMeasured=False,
                          independentQualificationMeasured=False),indent=2))


if __name__=='__main__': main()
