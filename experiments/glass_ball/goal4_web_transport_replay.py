"""Replay actual recorded NO_SOURCE_RESULTS singleton questions against the exact
Sources and collect implementation. Original adapter response/error is unavailable:
fail-once/always/returned-empty and partial-hit behavior are CONTROLLED at adapter IO.
Historical prior URL rows are only untrusted leads, never evidence or positive qualification."""
import ast, concurrent.futures, hashlib, importlib.util, json, re, sys, threading, time
from pathlib import Path
from types import SimpleNamespace, ModuleType

def sha(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def extract(path,names,env):
    nodes=[n for n in ast.parse(Path(path).read_bytes()).body if
           isinstance(n,ast.FunctionDef) and n.name in names or
           isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id in names for t in n.targets)]
    exec(compile(ast.Module(body=nodes,type_ignores=[]),str(path),'exec'),env)
    return env

def module(path):
    def forbidden(*a,**k):raise AssertionError('external IO forbidden')
    fake=ModuleType('public_discovery');fake.fetch=forbidden
    sys.modules['public_discovery']=fake
    spec=importlib.util.spec_from_file_location('market_replay',path)
    m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m

def inputs(ledger):
    book=ledger['investigations']; questions=[]; previous={}
    for name,ds in book['dossiers'].items():
        for d in ds:
            for r in d.get('rounds',[]):
                qs=r.get('searches',[])
                if len(qs)!=1 or qs[0].get('kind')!='web':continue
                q=qs[0]; key=(name,q['phrase'].lower())
                if (r.get('source_pipeline') or {}).get('status')=='NO_SOURCE_RESULTS':
                    questions.append(dict(candidate=name,query=q,prior=previous.get(key,[]),historicStarted=d.get('started_at'),historicResult=r['source_pipeline']))
                if r.get('pages'):
                    previous[key]=[dict(kind=p.get('kind','web'),url=p['url'],title=p.get('title',''),snippet='') for p in r['pages'] if p.get('url') and not p.get('unread')]
    return questions

def round_pool(path, searches, sources):
    # Execute the exact body's existing search/selection boundary, stop before
    # ranking, source reads or model calls. No synthesized model answers.
    fn=next(x for x in ast.parse(Path(path).read_bytes()).body if isinstance(x,ast.FunctionDef) and x.name=='investigate')
    loop=next(x for x in fn.body if isinstance(x,ast.For) and isinstance(x.target,ast.Name) and x.target.id=='n')
    body=[]
    for n in loop.body[1:]:
        if isinstance(n,ast.Assign) and any((isinstance(t,ast.Name) and t.id=='before_wage_grouping') or
            (isinstance(t,ast.Subscript) and ast.unparse(t)=="row['pool']") for t in n.targets):
            break
        body.append(n)
    env=dict(searches=searches,sources=sources,workers=map,done=set(),opened=set(),findings={},
             candidate={},focus_question=None,n=0,flat=lambda x:x)
    exec(compile(ast.Module(body=body,type_ignores=[]),str(path),'exec'),env)
    return env['row'],env['pool']

def main():
    market,pre,invest,ledger,mode=sys.argv[1:]
    data=Path(ledger).read_bytes(); assert sha(data)=='15ff80689f0a48d0ca308267adb5d06874be0edf7ae668acf439477bb6fdacc9'
    actual=inputs(json.loads(data)); assert len(actual)==11, len(actual)
    m=module(market)
    inv=SimpleNamespace(**extract(invest,{'ranked_pages','EMPTY_WORDS'},dict(re=re)))
    inv.now=lambda:'CONTROLLED_CLOCK'
    collect=extract(pre,{'collect','screen_question','_tokens','_COMMON','SCREEN_AUTHORITY'},
                      dict(inv=inv,re=re,hashlib=hashlib,ThreadPoolExecutor=concurrent.futures.ThreadPoolExecutor,market_sources=m))['collect']
    cases=[]
    for row in actual:
        q=row['query']; name=row['candidate']; count={'publisher_index':0,'public_web':0}
        # The actual earlier read URL list is not the original provider list; controlled adapter return only.
        recovered=row['prior']
        def index(p):
            assert p.lower()==q['phrase'].lower()
            count['publisher_index']+=1
            return []
        def web(p,fetch):
            assert p.lower()==q['phrase'].lower()
            count['public_web']+=1
            if count['public_web']==1:raise OSError('controlled transient provider failure')
            return recovered
        m.web_search=web
        s=m.Sources(index=SimpleNamespace(search=index),fetch=lambda *a,**k:None)
        def no_read(*a,**k):raise ValueError('controlled: original full historic page body unavailable')
        s.read=no_read
        plan=dict(candidates=[dict(name=name,queries=[q])],queries=[dict(q,candidates=[name])])
        bundle=collect(plan,s,lambda t:t)
        observed=bundle['search_cache'][0]
        cases.append(dict(candidate=name,query=q,historicResult=row['historicResult'],historicStarted=row['historicStarted'],
                          priorReadableURLs=len(recovered),adapterCalls=dict(count),returned=len(observed['hits']),
                          receipt=observed.get('web_search_receipt'),prepared=bundle['prepared_candidate_count'],
                          decisionReady=bundle['decision_evidence_ready_candidate_count']))
        assert not bundle['prepared_candidate_count'] and bundle['decision_evidence_ready_candidate_count'] is None
        if mode=='green':
            assert count=={'publisher_index':1,'public_web':2}
            assert observed['hits']==recovered
            assert observed['web_search_receipt']['status']=='COMPLETE'
            assert observed['web_search_receipt']['attempts_this_session']==count
            before=dict(count); assert s.search(q)==recovered and count==before
            assert s.errors[0]['provider']=='public_web'
    print(json.dumps(dict(marketBlob=blob(Path(market).read_bytes()),preflightBlob=blob(Path(pre).read_bytes()),
                          investigationBlob=blob(Path(invest).read_bytes()),actualLedger=sha(data),actualSingletons=len(actual),
                          realPriorReadableLeadCases=sum(bool(r['prior']) for r in actual),cases=cases),indent=2),flush=True)
    if mode=='red':
        # The target behavior must fail on the original source, not be inferred from code.
        assert all(x['adapterCalls']=={'publisher_index':1,'public_web':2} and x['receipt'] for x in cases)
    q=actual[0]['query']; hit=next(x['prior'][0] for x in actual if x['prior'])
    def scenario(index_rows,web_rows,fail=''):
        count={'publisher_index':0,'public_web':0}
        def one(name,rows):
            count[name]+=1
            if fail==name:raise OSError('controlled permanent unavailable')
            if fail=='both':raise OSError('controlled both unavailable')
            return rows
        m.web_search=lambda *a:one('public_web',web_rows)
        src=m.Sources(index=SimpleNamespace(search=lambda p:one('publisher_index',index_rows)),fetch=lambda *a,**k:None)
        return src,count
    # Genuine successful empty is cached; no wasted second call.
    s,c=scenario([],[]);assert s.search_preflight(q)==[] and s.search(q)==[] and c==dict(publisher_index=1,public_web=1)
    assert s.web_search_observation(q)['status']=='COMPLETE'
    # Partial success is not cached as complete; maximum two attempts in session.
    s,c=scenario([hit],[],fail='public_web')
    assert s.search_preflight(q)==[hit] and s.search(q)==[hit]
    receipt=s.web_search_observation(q); assert receipt['status']=='INCOMPLETE' and c==dict(publisher_index=1,public_web=2)
    assert receipt['providers']==dict(publisher_index='RETURNED',public_web='FAILED')
    # Exact prepared partial seeds retained, completed adapter not repeated.
    prepared=dict(search_cache=[dict(kind='web',phrase=q['phrase'],hits=[hit],web_search_receipt=receipt)])
    c2={'publisher_index':0,'public_web':0}
    def idx(_):c2['publisher_index']+=1;return []
    def recover(*a):c2['public_web']+=1;return [hit]
    m.web_search=recover
    s2=m.Sources(index=SimpleNamespace(search=idx),fetch=lambda *a,**k:None,prepared=prepared)
    assert s2.search(q)==[hit] and c2==dict(publisher_index=0,public_web=1)
    assert s2.web_search_observation(q)['status']=='COMPLETE'
    # Incomplete EMPTY survives hydration and remains distinguishable.
    s,c=scenario([],[],fail='both');assert s.search_preflight(q)==[] and s.search(q)==[] and c==dict(publisher_index=2,public_web=2)
    assert s.web_search_observation(q)['status']=='INCOMPLETE'
    prepared=dict(search_cache=[dict(kind='web',phrase=q['phrase'],hits=[],web_search_receipt=s.web_search_observation(q))])
    s2=m.Sources(index=SimpleNamespace(search=lambda p:[]),fetch=lambda *a,**k:None,prepared=prepared)
    assert s2.web_search_observation(q)['status']=='INCOMPLETE'
    # Legacy complete cached leads retain old routing (unknown adapter provenance).
    s2=m.Sources(index=SimpleNamespace(search=lambda p:[]),fetch=lambda *a,**k:None,prepared={'search_cache':[dict(kind='web',phrase=q['phrase'],hits=[hit])]})
    assert s2.search(q)==[hit] and s2.web_search_observation(q) is None
    # Concurrent repeated exact question coalesces one successful wave.
    gate=threading.Event(); calls=[0,0]
    def ix(p):calls[0]+=1;gate.wait(2);return []
    def wb(*a):calls[1]+=1;return [hit]
    m.web_search=wb
    s=m.Sources(index=SimpleNamespace(search=ix),fetch=lambda *a,**k:None)
    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        f=[pool.submit(s.search,q) for _ in range(6)]; time.sleep(.03);gate.set()
        assert all(x.result()==[hit] for x in f)
    assert calls==[1,1]
    # Current investigation preserves exact per-query provider status rather
    # than conflating another query's successful return with this failure.
    a,b=[x['query'] for x in actual[:2]]
    def wb(p,*args):
        if p.lower()==a['phrase'].lower():raise OSError('controlled query-local provider failure')
        return [hit]
    m.web_search=wb
    s=m.Sources(index=SimpleNamespace(search=lambda p:[]),fetch=lambda *a,**k:None)
    rr,pool=round_pool(invest,[a,b],s)
    rr=rr['source_queries']
    assert len(pool)==1 and len(rr)==2 and rr[0]['returned_hits']==0 and rr[1]['returned_hits']==1
    assert [x['web_search_receipt']['status'] for x in rr]==['INCOMPLETE','COMPLETE']
    # Corrupted purported complete receipt must not become complete cache.
    prepared=dict(search_cache=[dict(kind='web',phrase=q['phrase'],hits=[hit],web_search_receipt={'status':'COMPLETE','providers':{'public_web':'RETURNED'}})])
    src=m.Sources(index=SimpleNamespace(search=lambda p:[]),fetch=lambda *a,**k:None,prepared=prepared)
    assert src.web_search_observation(q)['status']=='INCOMPLETE'
    print(json.dumps(dict(negativeControls=8,actualRoundMixedQueryReceipt=True,malformedPreparedIncomplete=True,successfulEmptyNoRetry=True,persistentFailureBound=True,partialPreparedReusesSuccessfulAdapter=True,
                          emptyIncompleteHydrated=True,legacyCompatible=True,concurrentOneWave=True,
                          actualProviderTimingMeasured=False,actualQualificationAdded=0)))

if __name__=='__main__':main()
