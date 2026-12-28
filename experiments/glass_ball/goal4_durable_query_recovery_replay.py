"""Replay actual current-version query histories; receipt projection controlled."""
import ast,hashlib,json,sys,copy
from pathlib import Path
source, ledger, mode=sys.argv[1:]
tree=ast.parse(Path(source).read_text())
names={'completed_search_keys','incomplete_search_receipt','source_recovery_due'}
nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names]
g={'VERSION':'investigation-v8'}
exec(compile(ast.Module(body=nodes,type_ignores=[]),source,'exec'),g)
completed=g['completed_search_keys']
data=Path(ledger).read_bytes()
assert hashlib.sha256(data).hexdigest()=='15ff80689f0a48d0ca308267adb5d06874be0edf7ae668acf439477bb6fdacc9'
d=json.loads(data);cohort=[];actual_positive=[]
for name,ds in d['investigations']['dossiers'].items():
 for dos in ds:
  if dos.get('version')!=g['VERSION']:continue
  for r in dos.get('rounds',[]):
   for q in r.get('searches',[]):
    if q['kind']=='web' and len(r['searches'])==1 and (r.get('source_pipeline') or {}).get('status')=='NO_SOURCE_RESULTS':
     cohort.append((name,q,r))
    if q['kind']=='contracts' and (r.get('source_pipeline') or {}).get('status')=='NEW_EVIDENCE':actual_positive.append((name,q,r))
assert len(cohort)==11 and len(actual_positive)==9
def key(q):return q['kind'],q['phrase'].lower()
def dossier(r):return {'version':g['VERSION'],'rounds':[copy.deepcopy(r)]}
def receipt(q,status='INCOMPLETE'):
 kind=q['kind'];name='web_search_receipt' if kind=='web' else 'record_search_receipt'
 providers={'publisher_index':'RETURNED','public_web':'FAILED'} if kind=='web' else {kind:'FAILED'}
 if status=='COMPLETE':providers={k:'RETURNED' for k in providers}
 return {'kind':kind,'phrase':q['phrase'],'decision_target':q.get('decision_target'),'returned_hits':0,name:{
 'kind':kind,'query_key':' '.join(q['phrase'].split())[:80].lower(),'status':status,'providers':providers,
 'authority':'ADAPTER_RETURN_ONLY_NOT_EVIDENCE','attempts_this_session':{k:1 for k in providers}}}
def projected(r,q,status='INCOMPLETE'):
 z=copy.deepcopy(r);z['source_queries']=[receipt(q,status)];return z
cases=[]
for name,q,r in cohort:
 one=projected(r,q); two=[dossier(one),dossier(one)]
 cases.append({'candidate':name,'queryHash':hashlib.sha256(q['phrase'].encode()).hexdigest(),'legacySuppressed':key(q) in completed([dossier(r)]),'incompleteSuppressed':key(q) in completed([dossier(one)]),'twoDossiersSuppressed':key(q) in completed(two),'completeSuppressed':key(q) in completed([dossier(projected(r,q,'COMPLETE'))])})
print(json.dumps({'actualFailureQuestions':len(cohort),'actualMixedPositiveControls':len(actual_positive),'firstIncompleteSuppressed':sum(x['incompleteSuppressed'] for x in cases),'secondIncompleteSuppressed':sum(x['twoDossiersSuppressed'] for x in cases),'legacySuppressed':sum(x['legacySuppressed'] for x in cases),'completeSuppressed':sum(x['completeSuppressed'] for x in cases),'cases':cases},sort_keys=True,indent=2),flush=True)
assert all(not x['incompleteSuppressed'] and x['twoDossiersSuppressed'] and x['legacySuppressed'] and x['completeSuppressed'] for x in cases)
for name,q,r in actual_positive:
 # A recorded success in mixed round remains consumed. A separately
 # attributed incomplete contract query must not consume itself or reopen siblings.
 assert key(q) in completed([dossier(r)])
 mixed=projected(r,q)
 got=completed([dossier(mixed)])
 assert key(q) not in got and all(key(x) in got for x in r['searches'] if key(x)!=key(q))
q=cohort[0][1];r=cohort[0][2];one=projected(r,q)
# Repeated records within one dossier do not consume the next-session repair.
assert key(q) not in completed([{'version':g['VERSION'],'rounds':[one,one]}])
# One genuine completed query must never be revived by a later incomplete one.
assert key(q) in completed([dossier(projected(r,q,'COMPLETE')),dossier(one)])
assert key(q) in completed([dossier(one),dossier(projected(r,q,'COMPLETE'))])
for field,value in [('query_key','different question'),('status','COMPLETE'),('providers',{'public_web':'FAILED'}),('authority','not adapter receipt')]:
 bad=copy.deepcopy(one);bad['source_queries'][0]['web_search_receipt'][field]=value
 assert key(q) in completed([dossier(bad)])
bad=copy.deepcopy(one);bad['source_queries'][0]['decision_target']='wrong';assert key(q) in completed([dossier(bad)])
bad=copy.deepcopy(one);bad['source_queries'].append(receipt(q,'COMPLETE'));assert key(q) in completed([dossier(bad)])
bad=copy.deepcopy(one);bad['source_queries']=None;assert key(q) in completed([dossier(bad)])
if 'source_recovery_due' in g:
    targeted=0
    for _,q,r in cohort:
        one=projected(r,q); ds=[dossier(one)]
        assert g['source_recovery_due'](ds)==bool(q.get('decision_target'))
        assert not g['source_recovery_due'](ds+ds)
        targeted+=bool(q.get('decision_target'))
    assert targeted==6
    print('PRIORITY PASS: six target-specific real questions, not ordinary or exhausted')
eligible=0; retained=0
for name,q,r in cohort:
    prior=copy.deepcopy(d['investigations']['dossiers'][name])
    # Project just the observed round, leave other historical questions intact.
    match=[rd for dos in prior if dos.get('version')==g['VERSION'] for rd in dos.get('rounds',[]) if rd==r]
    assert len(match)==1
    match[0]['source_queries']=[receipt(q)]
    if key(q) not in completed(prior):eligible+=1
    else:retained+=1
print(json.dumps({'fullCandidateHistoryProjectedEligible':eligible,'fullCandidateHistoryOtherAttemptsRetained':retained}))
assert eligible+retained==11
print('CONTROL PASS: mixed query attribution, bounded durable retry, completed and legacy unchanged, malformed/ambiguous scope cannot reopen')
