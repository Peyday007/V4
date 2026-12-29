"""Paired exact G1 current projection, BLS excerpt and latest recorded D9 questions.
The historic source contents/transport are not replayed except separately retained official excerpt.
No network; no commercial acceptance or effects."""
import collections, hashlib, json, importlib.util, sys, threading, types, ast, tempfile
from pathlib import Path
from urllib.parse import urlsplit
from urllib.error import HTTPError
assert len(sys.argv)==7, "usage replay.py BASE_DIR FIXED_DIR DEPS_DIR LEDGER.json EXCERPT.json PRIOR.json"
base,fixed,deps,ledger,excerpt,prior=map(Path,sys.argv[1:])
def sha(b):return hashlib.sha256(b).hexdigest()
raw=ledger.read_bytes()
assert sha(raw)=='d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295'
x=json.loads(raw)
raw=excerpt.read_bytes()
assert sha(raw)=='97e60326a15e4fe167bc25601c97c3565a63f91de6e54c55caa4615a5849fb43'
scope=json.loads(raw);body='\n'.join(r['text'] for r in scope['rows']).encode()
def deny(*a,**k):raise AssertionError('unexpected live transport')
web=types.ModuleType('public_discovery');web.fetch=deny;web.HTTPError=HTTPError;web.CLIENT='controlled';web.MAX_BYTES=1
web.public_url=lambda u,**k:urlsplit(u).scheme=='https' and bool(urlsplit(u).hostname)
class IncompleteSearchResponse(ValueError):
    def __init__(self,message,leads):super().__init__(message);self.leads=leads
web.IncompleteSearchResponse=IncompleteSearchResponse
sys.modules['public_discovery']=web
sys.path.insert(0,str(deps))
def load(path,name):
    spec=importlib.util.spec_from_file_location(name,path);v=importlib.util.module_from_spec(spec);sys.modules[name]=v;spec.loader.exec_module(v);return v
def actual_plan(pairs):
    candidates={};queries={}
    for n,q in pairs:
        q={**q};key=(q['kind'],q['phrase'].lower())
        individual=candidates.setdefault(n,{'name':n,'queries':[]})
        if key not in [(v['kind'],v['phrase'].lower()) for v in individual['queries']]:individual['queries'].append(q)
        shared=queries.setdefault(key,dict(q,candidates=[]))
        if n not in shared['candidates']:shared['candidates'].append(n)
    return {'candidates':list(candidates.values()),'queries':list(queries.values())}
p9=json.loads(prior.read_text())['ownedGreen'][0]['actualQuestions'];assert len(p9)==9
pall=[(n,q) for n,ds in x['investigations']['dossiers'].items() for d in ds for r in d.get('rounds',[]) for q in r.get('searches',[]) if q.get('kind')=='wage']
assert len(pall)==133
plans=[actual_plan(p9),actual_plan(pall)]
def run(root,plan):
    m=load(root/'market_sources.py','market_sources')
    pre=load(root/'research_preflight.py','current_preflight')
    calls=[];lock=threading.Lock()
    def fetch(u,**kw):
        assert u==scope['url']
        with lock:calls.append(u)
        return body
    sources=m.Sources(fetch=fetch,post=deny)
    bundle=pre.collect(plan,sources,lambda t:t,max_queries=len(plan['queries']),max_anchors=0)
    wanted={(n,q['phrase'],sha(h['text'].encode())) for q,row in zip(plan['queries'],bundle['search_cache']) for n in q['candidates'] for h in row['hits'] if h.get('text')}
    seen={(r['candidate'],r['phrase'],r['text_sha256']) for r in bundle['question_screen_receipts']}
    report={'questions':len(plan['queries']),'provider_fetches':len(calls),'hits':sum(len(r['hits']) for r in bundle['search_cache']),'pages':len(bundle['pages']),
            'wanted_bindings':len(wanted),'actual_bindings':len(seen),'exact_bindings':len(seen&wanted),'wrong_bindings':len(seen-wanted),
            'screened_candidates':bundle['question_screened_candidate_count'],'prepared_candidates':bundle['prepared_candidate_count'],'index_builds':sources.index_snapshot_metrics()['build_attempts']}
    # A retained complete inline row should not invoke another provider or
    # become a bare URL cache entry. Empty/unknown queries remain eligible.
    if hasattr(sources,'wage_snapshot_metrics'):
        cached=m.Sources(fetch=deny,post=deny,prepared=bundle)
        nonempty=[(q,row) for q,row in zip(plan['queries'],bundle['search_cache']) if row['hits']]
        for q,row in nonempty:
            got=cached.search(q);assert got==row['hits'] and all(cached.read(h,lambda t:t)==h['text'] for h in got)
        report.update({'rehydrated_nonempty':len(nonempty),'bare_wage_cache':cached.prepared_page({'kind':'wage','url':scope['url']}) is not None,'metric':bundle.get('wage_source_metrics')})
    assert bundle['decision_evidence_readiness']=='NOT_VERIFIED'
    return report,bundle,m
def transient(m,query):
    attempts=[]
    def fetch(u,**kw):
        attempts.append(u)
        if len(attempts)==1:raise TimeoutError('controlled first transient')
        return body
    s=m.Sources(fetch=fetch,post=deny)
    first=s.search(query); second=s.search(query)
    assert not first
    return len(attempts),len(second)
def closeout(root,m,query):
    fn=next(n for n in ast.parse((root/'gpu_session.py').read_bytes()).body if isinstance(n,ast.FunctionDef) and n.name=='investigations')
    tail=[n for n in fn.body if isinstance(n,ast.Expr) and isinstance(n.value,ast.Call) and isinstance(n.value.func,ast.Attribute) and n.value.func.attr=='write_text' and any(k in ast.unparse(n) for k in ('source-errors.json','wage-source-metrics.json'))]
    s=m.Sources(fetch=lambda *a,**k:body,post=deny);s.search(query)
    with tempfile.TemporaryDirectory() as dest:
        exec(compile(ast.Module(body=tail,type_ignores=[]),str(root/'gpu_session.py'),'exec'),dict(out=Path(dest),json=json,sources=s))
        return {p.name:json.loads(p.read_text()) for p in Path(dest).iterdir()}
results=[]
for plan in plans:
    old,ob,om=run(base,plan);new,nb,nm=run(fixed,plan)
    # Search transport and candidate denominator must remain exactly the same.
    assert ob['search_cache']==nb['search_cache'] and ob['candidate_pages']==nb['candidate_pages']
    results.append({'before':old,'after':new})
q=plans[0]['queries'][0]
red=transient(om,q);green=transient(nm,q)
oldfiles=closeout(base,om,q);newfiles=closeout(fixed,nm,q);receipt=newfiles.pop('wage-source-metrics.json',None)
print(json.dumps({'ledger':sha(ledger.read_bytes()),'official_excerpt':sha(excerpt.read_bytes()),'raw_d9_wage_requests':len(pall),'paired':results,'transient_before':red,'transient_after':green,'closeout_metric':receipt,'prior_closeout_files_equal':oldfiles==newfiles,'authority':'CONTROLLED_RETRIEVAL_OF_RETAINED_OFFICIAL_EXCERPT_NOT_HISTORIC_OUTCOME'},indent=2),flush=True)
for pair in results:
    o,n=pair['before'],pair['after']
    assert n['provider_fetches']==1 and n['exact_bindings']==n['wanted_bindings'] and n['wrong_bindings']==0
    assert n['index_builds']==o['index_builds']==0 and n['prepared_candidates']==o['prepared_candidates'] and not n.get('bare_wage_cache',True)
    assert n['metric']['fetches']==1
assert results[0]['after']['wanted_bindings']==17 and results[0]['after']['screened_candidates']==4
assert green[0]==2 and green[1]>0 and receipt and receipt['fetches']==1 and oldfiles==newfiles
