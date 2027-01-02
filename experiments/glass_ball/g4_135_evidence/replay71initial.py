import socket
def deny(*a,**k): raise RuntimeError("network denied")
socket.socket.connect=deny; socket.create_connection=deny
import zipfile,json,hashlib,collections,re
import research_preflight as p, step2_public_prepare as s
def rd(z,n):
 with zipfile.ZipFile(z) as f:return f.read(n)
def rec(z,n):return json.loads(rd(z,n))
def sha(b):return hashlib.sha256(b).hexdigest()
path='/workspace/scratch/89a5d07a9bea/g2-174/18457384323.zip'
assert sha(open(path,'rb').read())=='ba0a56d8e1e7789fb891e2ecd707f744100f9423af14df06a540d3a4e3d85f26'
h='18461317767.zip'; initial='18461463546.zip'
assert sha(open(h,'rb').read())=='ab50aa8b020638d08635937ac96e70d2f429babb1b90ff9b1e39bb9cfe3f194d'
assert sha(open(initial,'rb').read())=='78dc034c60c1708754aff27c4643e5a162228636b79bd16ddeb0fd9fa789b3cd'
assert rd(h,'initial-receipt.json')==rd('../g4-133-owned/18456204349.zip','initial-receipt.json')
assert rd(h,'free-receipt.json')==rd('../g4-133-owned/18457862392.zip','free-receipt.json')
first=rec(h,'initial-receipt.json');last=rec(h,'free-receipt.json');i=rec(initial,'initial-receipt.json')
start=rd(h,'producer-input.sha256').decode().strip()
raw=rd(path,'public-research-state.json'); status=rec(path,'public-research-status.json')
assert sha(raw)==status['ledger_sha256']==i['ledger_sha256']==last['ledger_sha256']
assert start==first['ledger_sha256']==last['prior_ledger_sha256']
assert status['source_catalog_sha256']==sha(open('source/research-tick.json','rb').read())
plan=p.prepare_plan(json.loads(raw))
keys=[p.fingerprint(q) for q in plan['queries']]
idx={key:j+1 for j,key in enumerate(keys)}
assert len(keys)==len(idx)==346 and s.routing_hash(plan)==i['routing_sha256']==first['routing_sha256']==last['routing_sha256']
assert first['authority']==last['authority']==i['authority']=='UNVERIFIED_FREE_PREPARATION_ONLY'
attempted=s.attempted_keys(first)|s.attempted_keys(last)
past_readable=s.readable_queries(plan,[first,last])
hist=(set(last['covered_queries'])-attempted)|(set(last['covered_queries'])&past_readable)
hist.intersection_update(keys)
assert len(hist)==i['historically_carried_queries']==166 and hist==set(last['covered_queries'])
pending,_=s.defer_queries(plan,hist)
assert i['queries']==pending['queries'][:36] and i['attempted']==36
attempts={p.fingerprint(q) for q in i['queries']}
assert attempts==set(i['query_outcomes']) and not hist&attempts
readable=s.readable_queries(plan,[i])
assert len(readable)==20
assert readable=={k for k,v in i['query_outcomes'].items() if v=='READABLE_UNVERIFIED'}
assert hist|readable==set(i['covered_queries']) and len(hist|readable)==186
counts=collections.Counter(i['query_outcomes'].values())
print('ledger',sha(raw),'route',i['routing_sha256'],'questions',len(keys),'historical',len(hist),'new_readable',len(readable),'total',len(hist|readable),'pending',len(keys)-len(hist|readable))
print('outcomes',dict(counts),'errors',i['errors'],'checks',len(i['source_checks']),'screened',i['screened'],'prepared',i['prepared'])
print('positions',[idx[p.fingerprint(q)] for q in i['queries']])
prior_attempts=s.attempted_keys(first)|s.attempted_keys(last)
print('prior_attempted_failed_retry',len(attempts&prior_attempts),'new_to_70',len(attempts-prior_attempts),'retry_dispositions',dict(collections.Counter(i['query_outcomes'][k] for k in attempts&prior_attempts)))
print('PASS actual #71 new route/outcome reader carries exact legacy published #70, all attempted outcomes and same-question checks reconcile, no already readable repeated; no authenticated source review')
