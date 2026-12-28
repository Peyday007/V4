"""Paired exact recorded query replay; adapter outage/results are controlled, not historic HTTP evidence.
Run: python goal4_record_adapter_replay.py <market_sources> <research_preflight> <investigation> <ledger> red|green
"""
import ast, concurrent.futures, hashlib, importlib.util, json, re, sys, threading, time
from pathlib import Path
from types import SimpleNamespace, ModuleType

def sha(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def extract(path,names,env):
    nodes=[n for n in ast.parse(Path(path).read_bytes()).body if isinstance(n,ast.FunctionDef) and n.name in names or isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id in names for t in n.targets)]
    exec(compile(ast.Module(body=nodes,type_ignores=[]),str(path),'exec'),env)
    return env
def module(path):
    def forbidden(*a,**k):raise AssertionError('external IO forbidden')
    fake=ModuleType('public_discovery');fake.fetch=forbidden
    sys.modules['public_discovery']=fake
    spec=importlib.util.spec_from_file_location('market_replay',path)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    return m
def inputs(ledger):
    rows=[]
    for name,ds in ledger['investigations']['dossiers'].items():
        for d in ds:
            for r in d.get('rounds',[]):
                for q in r.get('searches',[]):
                    if q.get('kind') not in ('filing','contracts'):continue
                    leads=[dict(kind=p['kind'],url=p['url'],title=p.get('title',''),snippet='') for p in r.get('pages',[]) if p.get('kind')==q['kind'] and p.get('url') and p.get('sha256') and not p.get('unread')]
                    # Same-round/same-kind historic readable lead, not original response.
                    if sum(x.get('kind')==q['kind'] for x in r['searches'])!=1:leads=[]
                    rows.append(dict(candidate=name,query=q,leads=leads,historicStatus=(r.get('source_pipeline') or {}).get('status')))
    return rows
def round_pool(path, searches, sources):
    fn=next(x for x in ast.parse(Path(path).read_bytes()).body if isinstance(x,ast.FunctionDef) and x.name=='investigate')
    loop=next(x for x in fn.body if isinstance(x,ast.For) and isinstance(x.target,ast.Name) and x.target.id=='n')
    body=[]
    for n in loop.body[1:]:
        if isinstance(n,ast.Assign) and any((isinstance(t,ast.Name) and t.id=='before_wage_grouping') or (isinstance(t,ast.Subscript) and ast.unparse(t)=="row['pool']") for t in n.targets):break
        body.append(n)
    env=dict(searches=searches,sources=sources,workers=map,done=set(),opened=set(),findings={},candidate={},focus_question=None,n=0,flat=lambda x:x)
    exec(compile(ast.Module(body=body,type_ignores=[]),str(path),'exec'),env)
    return env['row'],env['pool']
def main():
    market,pre,invest,ledger,mode=sys.argv[1:]
    data=Path(ledger).read_bytes();assert sha(data)=='15ff80689f0a48d0ca308267adb5d06874be0edf7ae668acf439477bb6fdacc9'
    actual=inputs(json.loads(data));assert len(actual)==211,len(actual)
    m=module(market);orig_contracts=m.contracts
    inv=SimpleNamespace(**extract(invest,{'ranked_pages','EMPTY_WORDS'},dict(re=re))); inv.now=lambda:'CONTROLLED_CLOCK'
    collect=extract(pre,{'collect','screen_question','_tokens','_COMMON','SCREEN_AUTHORITY'},dict(inv=inv,re=re,hashlib=hashlib,ThreadPoolExecutor=concurrent.futures.ThreadPoolExecutor,market_sources=m))['collect']
    def source(override,kind):
        setattr(m,'filings' if kind=='filing' else 'contracts',override)
        s=m.Sources(index=SimpleNamespace(search=lambda p:[]),fetch=lambda *a,**k:None)
        def no_read(*a,**k):raise ValueError('controlled: original body unavailable')
        s.read=no_read
        return s
    cases=[]
    for x in actual:
        q=x['query'];kind=q['kind'];calls=[]
        def adapter(phrase,*a):
            assert phrase==' '.join(q['phrase'].split())[:80]
            calls.append(phrase)
            if len(calls)==1:raise OSError('controlled transient outage')
            return x['leads']
        s=source(adapter,kind)
        bundle=collect(dict(candidates=[dict(name=x['candidate'],queries=[q])],queries=[dict(q,candidates=[x['candidate']])]),s,lambda t:t)
        row=bundle['search_cache'][0]
        s.search(q)
        cases.append(dict(candidate=x['candidate'],query=q,historicStatus=x['historicStatus'],historicReadableLeadCount=len(x['leads']),calls=len(calls),returned=len(row['hits']),receipt=row.get('record_search_receipt')))
        assert bundle['decision_evidence_ready_candidate_count'] is None
        if mode=='green':
            assert len(calls)==2 and row['hits']==x['leads']
            assert row['record_search_receipt']['status']=='COMPLETE'
            assert row['record_search_receipt']['attempts_this_session']=={kind:2}
    print(json.dumps(dict(marketBlob=blob(Path(market).read_bytes()),preflightBlob=blob(Path(pre).read_bytes()),investigationBlob=blob(Path(invest).read_bytes()),ledgerSHA256=sha(data),recordedQueries=len(actual),recordedKindCounts={k:sum(x['query']['kind']==k for x in actual) for k in ('filing','contracts')},historicSameRoundReadableLeadCases=sum(bool(x['leads']) for x in actual),completeReceipts=sum((x['receipt'] or {}).get('status')=='COMPLETE' for x in cases),returnedLeadCases=sum(bool(x['returned']) for x in cases),adapterCalls=sum(x['calls'] for x in cases),cases=cases),indent=2),flush=True)
    if mode=='red':
        assert all(x['calls']==2 and x['receipt'] for x in cases),'original failed adapter cached empty'
        return
    for kind in ('filing','contracts'):
        q=next(x['query'] for x in actual if x['query']['kind']==kind)
        calls=[]
        def empty(*a):calls.append(1);return []
        s=source(empty,kind);assert s.search_preflight(q)==[] and s.search(q)==[] and len(calls)==1
        receipt=s.record_search_observation(q);assert receipt['status']=='COMPLETE'
        def fail(*a):calls.append(1);raise OSError('controlled persistent outage')
        setattr(m,'filings' if kind=='filing' else 'contracts',fail)
        prepared=dict(search_cache=[dict(kind=kind,phrase=q['phrase'],hits=[],record_search_receipt=receipt)])
        s2=m.Sources(index=SimpleNamespace(search=lambda p:[]),fetch=lambda *a,**k:None,prepared=prepared)
        assert s2.search(q)==[] and len(calls)==1
        calls.clear();s=source(fail,kind);assert s.search_preflight(q)==[] and s.search(q)==[] and len(calls)==2
        receipt=s.record_search_observation(q);assert receipt['status']=='INCOMPLETE'
        prepared['search_cache'][0]['record_search_receipt']=receipt
        calls.clear();source(empty,kind)
        s2=m.Sources(index=SimpleNamespace(search=lambda p:[]),fetch=lambda *a,**k:None,prepared=prepared)
        assert s2.record_search_observation(q)['status']=='INCOMPLETE'
        assert s2.search(q)==[] and len(calls)==1 and s2.record_search_observation(q)['status']=='COMPLETE'
        prepared['search_cache'][0]['record_search_receipt']=dict(receipt,status='COMPLETE',providers={kind:'RETURNED'},kind='wrong')
        s2=m.Sources(index=SimpleNamespace(search=lambda p:[]),fetch=lambda *a,**k:None,prepared=prepared)
        assert s2.record_search_observation(q)['status']=='INCOMPLETE'
        calls.clear();gate=threading.Event()
        def delay(*a):calls.append(1);gate.wait(2);return []
        s=source(delay,kind)
        with concurrent.futures.ThreadPoolExecutor(6) as pool:
            fs=[pool.submit(s.search,q) for _ in range(6)];time.sleep(.03);gate.set();assert all(f.result()==[] for f in fs)
        assert len(calls)==1
    a=next(x['query'] for x in actual if x['query']['kind']=='contracts')
    b=next(x['query'] for x in actual if x['query']['kind']=='filing')
    s=source(lambda *a:(_ for _ in ()).throw(OSError('controlled outage')),'contracts');m.filings=lambda *a:[]
    rr,pool=round_pool(invest,[a,b],s);assert [x['record_search_receipt']['status'] for x in rr['source_queries']]==['INCOMPLETE','COMPLETE']
    for invalid in ({}, {'results':None}, {'results':[None]}, []):
        try:orig_contracts('benchmark',post=lambda *a:invalid,today='2026-12-28')
        except ValueError:pass
        else:raise AssertionError('malformed USAspending body accepted')
    assert orig_contracts('benchmark',post=lambda *a:{'results':[]},today='2026-12-28')==[]
    print(json.dumps(dict(negativeControls='both kinds: successful empty/hydration, persistent bound, next session recovery, wrong kind, concurrent coalescing; mixed query attribution; malformed response (4), valid empty',actualProviderTimingMeasured=False,actualQualificationAdded=0)))
if __name__=='__main__':main()
