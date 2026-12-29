"""Replay exact bounded read loop with real captured D9 receipts and retained BLS rows.
Controlled source routing/response; no live requests, no new finding or proof.
"""
import ast,collections,hashlib,importlib.util,json,re,sys,types
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
def sha(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def deny(*a,**kw):raise AssertionError('unexpected network/model')
def exact(path):
 tree=ast.parse(path.read_bytes())
 names={'combine_wage_leads','read_attempt_key','distinct_read_pages'}
 helpers=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names]
 def sets(node,key):return isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id==key for t in node.targets)
 loops=[n for n in ast.walk(tree) if isinstance(n,ast.For) and any(sets(x,'attempted') for x in n.body) and any(isinstance(x,ast.FunctionDef) and x.name=='examine' for x in n.body)]
 assert len(loops)==1
 b=loops[0].body
 start=next(i for i,x in enumerate(b) if sets(x,'attempted'))
 stop=next(i for i,x in enumerate(b[start:],start) if isinstance(x,ast.Expr) and ast.unparse(x.value)=='dossier[\'rounds\'].append(row)')
 return compile(ast.Module(body=helpers,type_ignores=[]),str(path),'exec'),compile(ast.Module(body=b[start:stop],type_ignores=[]),str(path),'exec')
def project(code,chosen,ranked,positive=None):
 calls=[]
 def read(ask,sources,parse,p,*args):
  calls.append(p)
  note={k:p[k] for k in ('url','kind','title')}
  if p.get('text'):note['sha256']=sha(p['text'].encode())
  kept=[{'id':'CONTROLLED-positive'}] if positive is not None and p==positive else []
  return note,kept,[]
 env=dict(re=re,hashlib=hashlib,chosen=chosen,ranked=ranked,workers=map,read_page=read,ask=deny,sources=None,parse=None,
  dossier={'frame':{},'rounds':[]},needs=[],row={'pages':[],'refused':[]},receipt={'read_count':0,'retrieval_failures':0,'extraction_failures':0,'fallback_count':0,'new_findings':0},
  searches=[],model=None,result=None,standing=None,findings={},opened=set(),time_left=lambda:999)
 exec(code[0],env);exec(code[1],env)
 return calls,env['receipt']
def main():
 inv,market,ledger,excerpt=map(Path,sys.argv[1:])
 lr,er=ledger.read_bytes(),excerpt.read_bytes()
 assert sha(lr)=='d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295'
 assert sha(er)=='97e60326a15e4fe167bc25601c97c3565a63f91de6e54c55caa4615a5849fb43'
 data=json.loads(lr);e=json.loads(er);body='\n'.join(x['text'] for x in e['rows']).encode()
 web=types.ModuleType('public_discovery');web.fetch=deny;web.HTTPError=HTTPError;web.CLIENT='controlled';web.MAX_BYTES=1
 web.public_url=lambda u,**kw:urlsplit(u).scheme=='https' and bool(urlsplit(u).hostname)
 web.IncompleteSearchResponse=type('IncompleteSearchResponse',(ValueError,),{});sys.modules['public_discovery']=web
 spec=importlib.util.spec_from_file_location('market',market);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 transport=[]
 def fetch(url,**kw):assert url==e['url'];transport.append(url);return body
 src=m.Sources(fetch=fetch,post=deny);code=exact(inv);env={'re':re};exec(code[0],env);group=env['combine_wage_leads']
 counts=collections.Counter(); hist=collections.Counter(); pairs=[]; rows_by_hash={}; rows_by_title={}; observed_pairs=[]
 for name,ds in data['investigations']['dossiers'].items():
  for d in ds:
   for r in d.get('rounds',[]):
    old=[p for p in r.get('pages',[]) if p.get('kind')=='wage' and p.get('sha256')]
    if len(old)>1 and len({p['url'] for p in old})==1:
     observed_pairs.append((name,old));hist['recordedSameUrlPairs']+=1;hist['distinctHashes']+=len({p['sha256'] for p in old})
    qs=[q for q in r.get('searches',[]) if q.get('kind')=='wage']
    for q in qs:
     counts['questions']+=1
     hits=src.search(q)
     for h in hits:rows_by_hash[sha(h['text'].encode())]=h;rows_by_title[h['title']]=h
     counts['returnedRows']+=len(hits)
     grouped=group([dict(h,id=str(i)) for i,h in enumerate(hits)])
     calls,rec=project(code,grouped,grouped)
     counts['normalGroupedReads']+=len(calls)
     counts['normalRowsReachingReader']+=sum(any(h['text'] in p.get('text','') for p in calls) for h in hits)
     if len(hits)>1:pairs.append(hits[:2])
 assert counts['questions']==133 and counts['returnedRows']==159 and hist['recordedSameUrlPairs']==17
 assert len(transport)==1
 for _,old in observed_pairs:
  if all(p['sha256'] in rows_by_hash for p in old):
   hist['fullyRehydratedHistoricalPairs']+=1
   exact_rows=[rows_by_hash[p['sha256']] for p in old]
   calls,r=project(code,exact_rows,exact_rows)
   hist['exactPairsBothReachReader']+=calls==exact_rows
   # Normal same-edition grouping already retains both in a single read.
   grouped=group(exact_rows);calls,r=project(code,grouped,grouped)
   hist['exactPairsConsolidatedWithoutLoss']+=len(calls)==1 and all(any(q['text'] in p['text'] for p in calls) for q in exact_rows)
  for p in old:
   if p['sha256'] in rows_by_hash:hist['exactHistoricalBodyMatches']+=1
 # The current grouping already protects same-edition rows in normal mode.
 # Deliberately pass different records after grouping, as another inline
 # kind/title/body can survive G4-66's pool and reach the exact examine loop.
 for h,k in pairs:
  distinct=dict(k,kind='CONTROLLED-distinct-kind')
  unchanged=dict(h,id='CONTROLLED-repeated-id')
  same_body_title=dict(h,title=h['title']+' CONTROLLED-other-title')
  p=[h,unchanged,distinct,same_body_title]
  calls,r=project(code,p,p,positive=distinct)
  counts['inlineCases']+=1
  counts['distinctSelectedReachReader']+=calls==[h,distinct,same_body_title] and r['new_findings']==1
  counts['uniqueUrlTelemetry']+=r['attempted_urls']==1 and r.get('source_attempts')==3
  # Several duplicate aliases occur ahead of distinct ranked alternatives.
  # Selection must skip them BEFORE consuming the remaining five slots.
  alts=[dict(x,url='https://controlled.invalid/'+str(i)) for i,x in enumerate([h,k,h,k,h,k],1)]
  ranked=[h,distinct,distinct,same_body_title,same_body_title,*alts]
  calls,r=project(code,[h],ranked)
  counts['fallbackCases']+=1
  counts['fallbackDistinctFive']+=calls==[h,distinct,same_body_title,*alts[:3]] and r['fallback_count']==5
  counts['fallbackWithinSix']+=len(calls)<=6
  noninline=dict(h,text=None);noninline2=dict(k,text=None)
  calls,r=project(code,[noninline,noninline2],[noninline,noninline2])
  counts['ordinaryURLDedup']+=len(calls)==1
  # Ordinary full initial logical budget cannot trigger additional fallback.
  calls,r=project(code,alts, [*alts,h,distinct])
  counts['fullBudgetNoFallback']+=len(calls)==6 and r['fallback_count']==0
 out={'ledger_sha256':sha(lr),'excerpt_sha256':sha(er),'source_blob':blob(inv.read_bytes()),'market_blob':blob(market.read_bytes()),'counts':dict(counts),'historical':dict(hist),'controlled_fetches':len(transport),'authority':'ACTUAL_RECORDED_INPUTS_AND_RETAINED_SOURCE_PROJECTION; CONTROLLED_READ_OUTCOMES_AND_VARIANTS'}
 print(json.dumps(out,indent=2),flush=True)
 assert counts['normalRowsReachingReader']==159
 assert hist['fullyRehydratedHistoricalPairs']==hist['exactPairsBothReachReader']==hist['exactPairsConsolidatedWithoutLoss']==9
 assert counts['inlineCases']>0
 assert counts['inlineCases']==counts['distinctSelectedReachReader']==counts['uniqueUrlTelemetry']==counts['fallbackDistinctFive']==counts['fallbackWithinSix']==counts['ordinaryURLDedup']==counts['fullBudgetNoFallback']
if __name__=='__main__':main()
