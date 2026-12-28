"""Offline receipt-surface integration; exact preflight collect/ranking and GPU
closeout tail with nine actual historical question strings, controlled clock
and current official public table excerpt. No GPU execution."""
import ast, concurrent.futures, hashlib, json, re, sys, tempfile
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from goal4_wage_snapshot_replay import build,blob,sha

def extract(path,names,env):
    data=Path(path).read_bytes()
    nodes=[n for n in ast.parse(data).body if
           isinstance(n,ast.FunctionDef) and n.name in names or
           isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id in names for t in n.targets)]
    exec(compile(ast.Module(body=nodes,type_ignores=[]),str(path),'exec'),env)
    return env

def main():
    market,invest,prebase,preproposed,gpubase,gpuproposed,source,prior=sys.argv[1:]
    data=Path(source).read_bytes()
    assert sha(data)=='97e60326a15e4fe167bc25601c97c3565a63f91de6e54c55caa4615a5849fb43'
    body='\n'.join(x['text'] for x in json.loads(data)['rows']).encode()
    actual=json.loads(Path(prior).read_text())['ownedGreen'][0]['actualQuestions']
    queries=[dict(q,candidates=[name]) for name,q in actual]
    plan=dict(candidates=[dict(name=name,queries=[q]) for name,q in actual],queries=queries)
    assert len(queries)==9
    ctor,clock,_,_=build(market)
    inv=SimpleNamespace(**extract(invest,{'ranked_pages','EMPTY_WORDS'},dict(re=re)))
    inv.now=lambda:'CONTROLLED_CLOCK_NOT_ACTUAL_RECEIPT'
    def pre(path,with_metrics=True):
        s=ctor(lambda *args,**kwargs:body)
        if not with_metrics:
            s.wage_snapshot_metrics=None
        env=extract(path,{'collect','screen_question','_tokens','_COMMON','SCREEN_AUTHORITY'},
                    dict(inv=inv,re=re,hashlib=hashlib,ThreadPoolExecutor=concurrent.futures.ThreadPoolExecutor,market_sources=SimpleNamespace(WAGE_TABLE=json.loads(data)['url'])))
        return env['collect'](plan,s,lambda x:x)
    old=pre(prebase); new=pre(preproposed)
    metric=new.pop('wage_source_metrics',None)
    assert old['search_cache']==new['search_cache']
    assert old['candidate_pages']==new['candidate_pages']
    assert new['decision_evidence_ready_candidate_count'] is None
    assert old['prepared_candidate_count']==new['prepared_candidate_count']==9
    assert all(p['url']==json.loads(data)['url'] for p in new['pages'])
    assert len({p['text_sha256'] for p in new['pages']})==len(new['pages'])
    # Each question receipt must bind its own exact returned occupation row.
    wanted={(name,q['phrase'],hashlib.sha256(h['text'].encode()).hexdigest())
            for name,q in actual for row in new['search_cache'] if row['phrase']==q['phrase'] for h in row['hits']}
    got={(r['candidate'],r['phrase'],r['text_sha256']) for r in new['question_screen_receipts']}
    expected_positive={'septic_tank_pumping_service','chain_link_fence_repair','junk_removal','fire_extinguisher_inspection'}
    positive={r['candidate'] for r in new['question_screen_receipts'] if r['status']=='LEXICAL_MATCH_ONLY'}
    print(json.dumps(dict(marketBlob=blob(Path(market).read_bytes()),preBaseBlob=blob(Path(prebase).read_bytes()),
                          preProposedBlob=blob(Path(preproposed).read_bytes()),oldPrepared=len(old['pages']),
                          retainedSearchRows=sum(len(x['hits']) for x in old['search_cache']),
                          preflightScreenCount=[old['question_screened_packet_count'],new['question_screened_packet_count']],
                          preparedRows=[len(old['pages']),len(new['pages'])],questionRowBindings=[len(old['question_screen_receipts']),len(got)],
                          positive=sorted(positive),preflightMetrics=metric,searchCacheAndCandidateURLsIdentical=True),indent=2),flush=True)
    assert got==wanted and len(got)==17 and positive==expected_positive
    assert metric and metric['fetches']==1 and metric['snapshot_hits']+metric['coalesced_waits']==8
    assert pre(preproposed,False)['wage_source_metrics'] is None
    # Rehydrate exact prepared packet: no arbitrary last occupation at bare URL,
    # while query-scoped inline rows are preserved and ordinary guides still work.
    guide='ordinary controlled guide body'
    bundle=dict(new,pages=new['pages']+[dict(kind='guide',url='https://example.test/guide',text=guide,text_sha256=sha(guide.encode()))])
    def never(*args,**kwargs): raise AssertionError('prepared query needed no network')
    prepared=type(ctor(never))(index=SimpleNamespace(search=lambda q:[]),fetch=never,prepared=bundle)
    assert prepared.prepared_page(dict(kind='wage',url=json.loads(data)['url'])) is None
    assert prepared.prepared_page(dict(kind='guide',url='https://example.test/guide'))==guide
    for _,q in actual:
        hits=prepared.search(q)
        assert hits==next(x['hits'] for x in new['search_cache'] if x['phrase']==q['phrase'])
        assert all(prepared.read(h,lambda t:t)==h['text'] for h in hits)
    assert prepared.wage_snapshot_metrics()['fetches']==0
    print(json.dumps(dict(preparedInlineRowsPreserved=17,bareWageURLCacheAbsent=True,ordinaryGuideCacheUnchanged=True)))
    # Only execute actual closeout tail. Do not import or run GPU session.
    def closeout(path):
        raw=Path(path).read_bytes()
        fn=next(x for x in ast.parse(raw).body if isinstance(x,ast.FunctionDef) and x.name=='investigations')
        tail=[x for x in fn.body if isinstance(x,ast.Expr) and isinstance(x.value,ast.Call)
              and isinstance(x.value.func,ast.Attribute) and x.value.func.attr=='write_text'
              and any(term in ast.unparse(x) for term in ('source-errors.json','source-snapshot-metrics.json','wage-source-metrics.json'))]
        src=ctor(lambda *args,**kwargs:body)
        for q in queries: src.search(q)
        with tempfile.TemporaryDirectory() as dest:
            exec(compile(ast.Module(body=tail,type_ignores=[]),str(path),'exec'),dict(out=Path(dest),json=json,sources=src))
            return {p.name:json.loads(p.read_text()) for p in Path(dest).iterdir()}
    old=closeout(gpubase); new=closeout(gpuproposed)
    gpu=new.pop('wage-source-metrics.json',None)
    assert old==new and gpu and gpu['fetches']==1 and gpu['snapshot_hits']==8
    print(json.dumps(dict(gpuBaseBlob=blob(Path(gpubase).read_bytes()),gpuProposedBlob=blob(Path(gpuproposed).read_bytes()),
                          gpuCloseoutMetrics=gpu,preexistingFilesUnchanged=True,actualGPUOrProviderTimingMeasured=False),indent=2))

if __name__=='__main__':main()
