"""Actual captured question and page identities; controlled transport/wage faults.
No source or model calls, no claimed original search-result sets or commercial admission."""
import ast, collections, hashlib, json, re, sys, threading, types
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
def sha(v):return hashlib.sha256(v).hexdigest()
base,after,invpath,ledger,failed=map(Path,sys.argv[1:])
assert sha(ledger.read_bytes())=='d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295'
assert sha(failed.read_bytes())=='65dd4f5bab8d4f75bfbfc2bfb8c777eab30d22664a2cf9e3b325dc8a46966226'
x=json.loads(ledger.read_bytes());native=json.loads(failed.read_bytes())
def extract(path,names,env):
    tree=ast.parse(path.read_bytes())
    chosen=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names or isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id in names for t in n.targets)]
    exec(compile(ast.Module(body=chosen,type_ignores=[]),str(path),'exec'),env);return env
inv=types.SimpleNamespace(**extract(invpath,{'ranked_pages','EMPTY_WORDS'},dict(re=re)))
inv.now=lambda:'CONTROLLED_CLOCK'
def pre(path):
    return extract(path,{'collect','_tokens','screen_question','_COMMON','SCREEN_AUTHORITY'},
        dict(re=re,hashlib=hashlib,ThreadPoolExecutor=ThreadPoolExecutor,inv=inv,market_sources=types.SimpleNamespace(WAGE_TABLE=WAGE)))['collect']
WAGE='https://www.bls.gov/oes/current/oes_nat.htm'
old,new=pre(base),pre(after)
def key(h):
    k=h.get('kind'),h.get('url')
    return k+(sha(h['text'].encode()),) if k==('wage',WAGE) and h.get('text') else k
def plan_for(pairs):
    candidates={};queries=[];hits={}
    for n,q,rows in pairs:
        q=dict(q);c=candidates.setdefault(n,{'name':n,'queries':[]});c['queries'].append(q)
        queries.append(dict(q,candidates=[n]));hits[(q['kind'],q['phrase'])]=rows
    return {'candidates':list(candidates.values()),'queries':queries},hits
class Sources:
    def __init__(self,hits,fail):
        self.hits=hits;self.fail=fail;self.searched=[];self.reads=[];self.errors=[];self.lock=threading.Lock()
    def search(self,q):
        k=q['kind'],q['phrase']
        with self.lock:self.searched.append(k)
        return self.hits[k]
    def web_search_observation(self,q):return {'query_key':q['phrase'].lower(),'status':'CONTROLLED_TRANSPORT_RECEIPT'}
    def read(self,h,parse):
        k=key(h)
        with self.lock:self.reads.append(k)
        if k in self.fail:raise TimeoutError('controlled retrieval failure')
        return h.get('text') or ('CONTROLLED UNTRUSTED BODY '+h['url']+' ')*12
def run(fn,plan,hits,fail,limit=1):
    s=Sources(hits,fail);r=fn(plan,s,lambda t:t,max_queries=len(plan['queries']),pages_per_query=limit,max_anchors=0)
    assert r['decision_evidence_readiness']=='NOT_VERIFIED' and r['decision_evidence_ready_candidate_count'] is None
    assert len(s.searched)==len(plan['queries']) and len(s.reads)==len(set(s.reads))
    return r,s
def pairs_of(r):
    return {(a['candidate'],a['kind'],a['phrase'],a['url'],a['text_sha256']) for a in r['question_screen_receipts']}
def report(r,s):
    return dict(searches=len(s.searched),reads=len(s.reads),readable_questions=len({(a['kind'],a['phrase']) for a in r['question_screen_receipts']}),bindings=len(pairs_of(r)),candidates=r['prepared_candidate_count'],errors=len(r['retrieval_errors']),recovery_reads=r.get('recovery_read_count'),recovery_statuses=dict(collections.Counter(a['status'] for a in r.get('recovery_receipts',[]))))
# Historic selected source-page sets are merely a controlled candidate lead pool.
# Choose all distinct actual web questions with >=2 distinct successful non-wage page identities.
pairs=[];seen=set()
for n,ds in x['investigations']['dossiers'].items():
    for d in ds:
        for r in d.get('rounds',[]):
            qs=r.get('searches',[])
            if len(qs)!=1 or qs[0].get('kind')!='web':continue
            q=qs[0];k=(q['kind'],q['phrase'])
            if k in seen:continue
            pages={key(p):{**p,'title':p.get('title') or '', 'snippet':''} for p in r.get('pages',[]) if p.get('kind') in ('web','guide') and p.get('url') and p.get('sha256')}
            if len(pages)<2:continue
            seen.add(k);pairs.append((n,q,list(pages.values())))
plan,hits=plan_for(pairs)
assert len(pairs)>20
healthy,hs=run(old,plan,hits,set());h2,h2s=run(new,plan,hits,set())
assert healthy['search_cache']==h2['search_cache'] and healthy['pages']==h2['pages'] and pairs_of(healthy)==pairs_of(h2) and set(hs.reads)==set(h2s.reads)
# Derive the fault mask from actual rank order; not a historical outage.
faults={key(inv.ranked_pages(rows,[q],None)[0]) for _,q,rows in pairs}
r1,s1=run(old,plan,hits,faults);r2,s2=run(new,plan,hits,faults)
expected=0
for n,q,rows in pairs:
    if any(key(h) not in faults for h in rows):expected+=1
# Independent control: one spare may be shared by two questions; source fetched once.
a={'kind':'web','url':'https://a.invalid/fail','title':'primary'}
b={'kind':'web','url':'https://b.invalid/shared','title':'alternate'}
p,hh=plan_for([('candidate_a',{'kind':'web','phrase':'primary first','to_learn':'first scope'},[a,b]),('candidate_b',{'kind':'web','phrase':'primary second','to_learn':'second scope'},[a,b])])
share,ss=run(new,p,hh,{key(a)})
# A second query already read the alternate, another reuses it without transport.
p,hh=plan_for([('candidate_a',{'kind':'web','phrase':'primary first','to_learn':'first scope'},[a,b]),('candidate_b',{'kind':'web','phrase':'alternate second','to_learn':'second scope'},[b])])
reuse,rs=run(new,p,hh,{key(a)})
# Distinct wage rows at the same source URL never collide in recovery bookkeeping.
w1={'kind':'wage','url':WAGE,'title':'first occupation','text':'controlled first occupation'}
w2={'kind':'wage','url':WAGE,'title':'second occupation','text':'controlled second occupation'}
p,hh=plan_for([('a',{'kind':'wage','phrase':'first occupation','to_learn':'scope'},[w1,w2])])
w,ws=run(new,p,hh,{key(w1)})
# Real prior native preflight had two URL failures and two empty search sets,
# no spare in the captured source results. Preserve zero preparation and HOLD.
qmap={(q['kind'],q['phrase']):q for q in native['queries']}
npairs=[]
for row in native['search_cache']:
    q=qmap[(row['kind'],row['phrase'])]
    npairs.append((q['candidates'][0],q,row['hits']))
p,hh=plan_for(npairs)
na,ns=run(new,p,hh,{key(h) for rows in hh.values() for h in rows})
# A failed reserve remains failed, no third attempt.
p,hh=plan_for([('a',{'kind':'web','phrase':'primary first','to_learn':'scope'},[a,b,{'kind':'web','url':'https://c.invalid/third','title':'third'}])])
f,fs=run(new,p,hh,{key(a),key(b)})
direct_control=None
if 'direct=[]' in after.read_text():
    # Exact direct focus priority remains ahead of ranking. The spare is a
    # distinct already-ranked lead, not an extra search or a change of scope.
    q={'kind':'web','phrase':'alternate second','to_learn':'source-specific scope'}
    p,hh=plan_for([('candidate_a',q,[b])])
    p['candidates'][0].update(focus_question=q,focus_sources=[{'url':a['url']}])
    dr,ds=run(new,p,hh,{key(a)})
    direct_control=report(dr,ds)
    direct_pass=(len(ds.reads)==2 and len(dr['pages'])==1 and dr['pages'][0]['url']==b['url'] and bool(dr.get('recovery_receipts')) and dr['recovery_receipts'][0]['status']=='RECOVERY_READABLE')
out={'historical_questions':len(pairs),'historic_usable_lead_occurrences':sum(len(rows) for _,_,rows in pairs),
     'healthy_before':report(healthy,hs),'healthy_after':report(h2,h2s),'failed_before':report(r1,s1),'failed_after':report(r2,s2),'recoverable_questions':expected,'shared_reserve':report(share,ss),'readable_reuse':report(reuse,rs),'wage_control':report(w,ws),'real_native_no_spare_control':report(na,ns),'failed_reserve':report(f,fs),'direct_focus_control':direct_control,'authority':'CONTROLLED TRANSPORT; NO HISTORICAL SEARCH-RESPONSE RECONSTRUCTION OR QUALIFICATION'}
print(json.dumps(out,indent=2),flush=True)
assert direct_control is None or direct_pass
assert report(r1,s1)['readable_questions']==0 and report(r2,s2)['readable_questions']==expected and expected>0
assert len(share['question_screen_receipts'])==2 and len(ss.reads)==2 and share['recovery_read_count']==1
assert len(reuse['question_screen_receipts'])==2 and len(rs.reads)==2 and reuse['recovery_read_count']==0 and reuse['recovery_receipts'][0]['status']=='REUSE_READABLE_BODY'
assert len(w['pages'])==1 and w['pages'][0]['text']==w2['text'] and w['recovery_receipts'][0]['source_body_sha256']==key(w2)[2] and len(ws.reads)==2
assert not na['pages'] and len(ns.reads)==2 and na['recovery_read_count']==0 and len(na['recovery_receipts'])==2
assert not f['pages'] and len(fs.reads)==2 and f['recovery_receipts'][0]['status']=='RECOVERY_FAILED'
