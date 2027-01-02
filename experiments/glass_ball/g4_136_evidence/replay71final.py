"""Verify only scheduling/disposition receipts. No collection, model or private records."""
import socket
def deny(*a,**k): raise RuntimeError("network denied")
socket.socket.connect=deny;socket.create_connection=deny
import json,zipfile,hashlib,collections,re,sys
from pathlib import Path
self=Path(__file__).resolve().parent
old=self.parent/'g4-135-owned'
sys.path.insert(0,str(old/'source'))
import research_preflight as p,step2_public_prepare as s
def sha(b):return hashlib.sha256(b).hexdigest()
def githash(b):return hashlib.sha1(f"blob {len(b)}\0".encode()+b).hexdigest()
def rd(z,n):return zipfile.ZipFile(z).read(n)
def arc(z,expected):assert sha(z.read_bytes())==expected
A=Path('/workspace/scratch/89a5d07a9bea/g2-174/18457384323.zip')
B=Path('/workspace/scratch/89a5d07a9bea/g2-176/18462783278.zip')
H=old/'18461317767.zip';I=old/'18461463546.zip';F=self/'18463485496.zip'
archives={A:'ba0a56d8e1e7789fb891e2ecd707f744100f9423af14df06a540d3a4e3d85f26',B:'9f9fce5956bcf9e2c875a2bf252d388c9a4ca24346e1df41b32cb47cb958ef5a',H:'ab50aa8b020638d08635937ac96e70d2f429babb1b90ff9b1e39bb9cfe3f194d',I:'78dc034c60c1708754aff27c4643e5a162228636b79bd16ddeb0fd9fa789b3cd',F:'0bdba2fdd9db579116a6ec7c9b682f19c6a8713f398ccf44127933d9ab17f651'}
for z,want in archives.items():arc(z,want)
raw0=rd(A,'public-research-state.json');status0=json.loads(rd(A,'public-research-status.json'));raw1=rd(B,'public-research-state.json');status1=json.loads(rd(B,'public-research-status.json'))
ib=rd(I,'initial-receipt.json');fb=rd(F,'free-receipt.json');i=json.loads(ib);f=json.loads(fb)
h1=json.loads(rd(H,'initial-receipt.json'));h2=json.loads(rd(H,'free-receipt.json'))
assert sha(raw0)==status0['ledger_sha256']==i['ledger_sha256']==f['prior_ledger_sha256']==h2['ledger_sha256']
assert sha(raw1)==status1['ledger_sha256']==f['ledger_sha256']
assert githash(raw1)=='5db8b4a31958cc18e333a47dc8813dfd973a52b5'
assert githash(rd(B,'public-research-status.json'))=='85d3826625c4c6b9cea4495a10b043979c3ebcf4'
assert sha((old/'source'/'research-tick.json').read_bytes())==status0['source_catalog_sha256']==status1['source_catalog_sha256']
plan0=p.prepare_plan(json.loads(raw0));plan1=p.prepare_plan(json.loads(raw1))
keys0=[p.fingerprint(q) for q in plan0['queries']];keys1=[p.fingerprint(q) for q in plan1['queries']]
assert len(keys0)==len(set(keys0))==346 and keys0==keys1
assert s.routing_hash(plan0)==s.routing_hash(plan1)==i['routing_sha256']==f['routing_sha256']==h1['routing_sha256']==h2['routing_sha256']
assert i['authority']==f['authority']==h1['authority']==h2['authority']=='UNVERIFIED_FREE_PREPARATION_ONLY'
assert i['candidate_count']==f['candidate_count']==140
attempted_history=s.attempted_keys(h1)|s.attempted_keys(h2)
history=(set(h2['covered_queries'])-attempted_history)|(set(h2['covered_queries'])&s.readable_queries(plan0,[h1,h2]))
history.intersection_update(keys0)
assert len(history)==i['historically_carried_queries']==f['historically_carried_queries']==166
assert history==set(h2['covered_queries'])
def verify_batch(plan,receipt,coverage):
    pending,_=s.defer_queries(plan,coverage)
    assert receipt['queries']==pending['queries'][:s.WIDTH]
    keys=[p.fingerprint(q) for q in receipt['queries']]
    assert len(keys)==len(set(keys))==receipt['attempted']==36
    assert set(keys)==set(receipt['query_outcomes']) and not set(keys)&coverage
    read=s.readable_queries(plan,[receipt]);assert read=={k for k,v in receipt['query_outcomes'].items() if v=='READABLE_UNVERIFIED'}
    assert len(read)==20 and receipt['prepared']==20
    assert set(receipt['covered_queries'])==coverage|read
    return keys,read
ki,ri=verify_batch(plan0,i,history)
kf,rf=verify_batch(plan1,f,history|ri)
assert f['carried_readable_queries']==len(ri)==20 and i['carried_readable_queries']==0
ui=[k for k in ki if i['query_outcomes'][k]=='RETRIEVAL_FAILED_UNKNOWN']
uf=[k for k in kf if f['query_outcomes'][k]=='RETRIEVAL_FAILED_UNKNOWN']
assert ui==uf and kf[:16]==ui and len(ui)==16 and not set(ki)&rf
allread=history|ri|rf
assert len(allread)==206
# Exact published-lineage successor history import, no source fetch or materialization of a new receipt.
def carry_from_history(plan,batches,published_digest):
    first,last=batches
    assert last['ledger_sha256']==published_digest and last['routing_sha256']==s.routing_hash(plan)
    assert first['ledger_sha256']==last['prior_ledger_sha256'] and first['routing_sha256']==last['routing_sha256'] and first['authority']==last['authority']
    attempted=set().union(*(s.attempted_keys(batch) for batch in batches))
    covered=set(last['covered_queries'])-attempted
    covered.update(set(last['covered_queries'])&s.readable_queries(plan,batches))
    return covered.intersection(p.fingerprint(q) for q in plan['queries'])
next_cover=carry_from_history(plan1,[i,f],sha(raw1))
assert next_cover==allread
nextplan,_=s.defer_queries(plan1,next_cover)
pending=[p.fingerprint(q) for q in nextplan['queries'] if p.fingerprint(q) not in next_cover]
kn=pending[:36]
assert len(pending)==140 and kn[:16]==ui and not set(kn[16:])&(set(ki)|set(kf))
# Prior historical pairs may include failed older attempts. Count fresh relative to both #71 and immediate #70 separately.
data={'scope':'UNVERIFIED_FREE_PREPARATION_ONLY; derived scheduling hashes, no provider data or source text; next batch is deterministic replay under exact #71 published lineage, not a new execution or qualification',
      'producer_run_id':53287851851,'protected_input_head':'f5b376b9d82de3827d3caf7bcc8af6e48ad472fe','staged_output_head':'88b60937639e823e70052e7e72dd205d741ebca1',
      'archive_sha256':{z.stem:v for z,v in archives.items()},'receipt_json_sha256':{'initial':sha(ib),'final':sha(fb)},
      'ledger_sha256':{'initial':sha(raw0),'final':sha(raw1)},'final_state_git':githash(raw1),'final_status_git':githash(rd(B,'public-research-status.json')),
      'source_git':{name:githash((old/'source'/name).read_bytes()) for name in ['research_preflight.py','step2_public_prepare.py']},
      'routing_sha256':i['routing_sha256'],'query_count':len(keys1),'covered_counts':[len(history),len(history|ri),len(allread)],
      'candidate_count':i['candidate_count'],'qualified_candidate_count':status1['qualified_candidate_count'],'pending_count':len(pending),
      'initial':{'ordered_query_hashes':ki,'ordered_dispositions':[i['query_outcomes'][k] for k in ki],'errors':i['errors'],'readable':len(ri),'source_checks_count':len(i['source_checks'])},
      'final':{'ordered_query_hashes':kf,'ordered_dispositions':[f['query_outcomes'][k] for k in kf],'errors':f['errors'],'readable':len(rf),'source_checks_count':len(f['source_checks'])},
      'ordered_repeated_unknown_hashes':ui,'next_batch_sha256':p.fingerprint(nextplan['queries'][:36]),'next_batch_ordered_hashes':kn,
      'next_batch_ordered_hashes_sha256':p.fingerprint(kn),'next_batch_positions':[keys1.index(k)+1 for k in kn],
      'next_batch_pending_partition':{'repeated_unknown_from_71':16,'unattempted_in_71':len(set(kn)-set(ki)-set(kf)),'unattempted_in_70_and_71':len(set(kn)-set(ki)-set(kf)-attempted_history)},
      'all_pending_partition':{'unknown_attempted_in_71':16,'unattempted_in_71':len(set(pending)-set(ki)-set(kf)),'unattempted_in_70_and_71':len(set(pending)-set(ki)-set(kf)-attempted_history)},
      'no_per_query_elapsed_or_cost_measured':True}
assert data['qualified_candidate_count']==0
out=self/'71-scheduling-hashes.json';out.write_text(json.dumps(data,sort_keys=True,indent=2)+'\n')
print('PASS exact final native #71 archived pair; 346 exact ordered route; 166 -> 186 -> 206 coverage; 16/16 repeated unknown; 140 pending; next 16 retries +20 unattempted in #71; scheduling only.')
print('receipt json digests',data['receipt_json_sha256'])
print('source git',data['source_git'])
print('next batch exact query hash',data['next_batch_sha256'],'ordered hashes digest',data['next_batch_ordered_hashes_sha256'],'positions',data['next_batch_positions'])
print('pending', data['all_pending_partition'], 'next batch',data['next_batch_pending_partition'])
print('evidence',out.name,'sha256',sha(out.read_bytes()),'git',githash(out.read_bytes()))
