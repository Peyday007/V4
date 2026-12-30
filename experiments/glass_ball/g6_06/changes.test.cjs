'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {run,start,reconcile}=require('./changes.cjs');
const url='https://github.com/Peyday007/V5/issues/2024';
const api='https://api.github.com/repos/Peyday007/V5/issues';
const time=i=>new Date(i*1000).toISOString().replace('.000Z','Z');
const comment=(id,t=id,body='unchanged')=>({id,url:url+'#issuecomment-'+id,
  created_at:time(id),updated_at:time(t),body,user:{id:5,login:'fixture'}});
const raw=c=>({...c,html_url:c.url,url:api+'/comments/'+c.id,issue_url:api+'/2024'});
const snap=(...comments)=>({issue:{id:12,title:'contract',body:'work',state:'open',
  issue_number:2024,created_at:time(0),updated_at:time(15),url,comments:comments.length},comments});
const prior=snap(comment(1),comment(4),comment(8));
const current=snap(...prior.comments,comment(10));
const page=current.comments.slice(-2).map(raw);
const req=start(prior);
const merge=(delta=page,a=current.issue,b=a,pins=[1])=>reconcile(req,a,delta,b,pins);
test('use the last comment watermark even when issue metadata moved later',()=>{
  assert.equal(req.since,time(6));
  assert.match(req.url,/since=1970-01-01T00%3A00%3A06Z&per_page=100&page=1$/);
  assert.deepEqual(merge().selected.added,[10]);
  assert.deepEqual(merge().snapshot,current);
});
test('same timestamp edits, late updates and boundary rows retained exactly once',()=>{
  const delta=[raw(comment(1,11,'late')),raw(comment(4,6,'boundary')),
    raw(comment(8,8,'same second')),raw(comment(10))];
  const out=merge(delta);
  assert.deepEqual(out.selected.edited,[1,4,8]);
  assert.deepEqual(out.selected.added,[10]);
  assert.equal(out.snapshot.comments.length,4);
});
test('missing overlap, unobserved additions and deletion with replacement refuse merge',()=>{
  assert.throws(()=>merge(page.slice(1)));
  assert.throws(()=>merge(page.slice(0,1)));
  assert.throws(()=>merge(page,prior.issue));
});
test('reject ambiguous 100-row result, unsorted, duplicate or foreign records',()=>{
  assert.throws(()=>merge(Array(100).fill(page[1])),/page limit/);
  for(const change of [{url:'other'},{html_url:'other'},{issue_url:api+'/1'},
    {user:{login:'x',id:123}},{created_at:time(4)},{updated_at:time(7)},{updated_at:time(16)}])
    assert.throws(()=>merge([{...page[0],...change},page[1]]));
  assert.throws(()=>merge([...page].reverse()));
  assert.throws(()=>merge([page[0],...page]));
});
test('raced headers or changed contract trigger reconciliation',()=>{
  const a=current.issue;
  for(const change of [{body:'other'},{comments:43},{id:100},{updated_at:time(22)}])
    assert.throws(()=>merge(page,a,{...a,...change}));
  assert.throws(()=>merge(page,{...a,state:'closed'}));
});
test('a failed page read falls back to a verified complete snapshot and leaves input alone',async()=>{
  const saved=JSON.stringify(prior);
  const x=await run(prior,[1],{issue:async()=>current.issue,
    page:async()=>{throw Error('partial read')},all:async()=>current.comments});
  assert.equal(x.mode,'full');
  assert.equal(x.reason,'partial read');
  assert.deepEqual(x.selected.rows,current.comments);
  assert.equal(JSON.stringify(prior),saved);
});
test('inconsistent fallback or absent outstanding pin stops even after recovery',async()=>{
  const read={issue:async()=>current.issue,page:async()=>[],all:async()=>prior.comments};
  await assert.rejects(run(prior,[1],read));
  await assert.rejects(run(prior,[99],{...read,all:async()=>current.comments}));
});
test('deleted closed record triggers full human reconciliation, never automatic closure',async()=>{
  const changed=snap(comment(1),comment(8),comment(10));
  const x=await run(prior,[1],{issue:async()=>changed.issue,page:async()=>page,all:async()=>changed.comments});
  assert.equal(x.mode,'full');
  assert.equal(x.selected.fullRead,true);
});
test('a missing anchor does not label the full history as new work',async()=>{
  const x=await run(prior,[1],{issue:async()=>current.issue,page:async()=>page.slice(1),all:async()=>current.comments});
  assert.equal(x.mode,'full');
  assert.deepEqual(x.selected.added,[10]);
  assert.deepEqual(x.selected.rows,current.comments);
  const unchanged=await run(prior,[1],{issue:async()=>prior.issue,page:async()=>[],all:async()=>prior.comments});
  assert.deepEqual(unchanged.selected.added,[]);
});
test('a broken baseline forces unknown change status, no synthetic change list',async()=>{
  const invalid={...prior,comments:[comment(1),comment(4)]};
  const x=await run(invalid,[1],{issue:async()=>current.issue,page:async()=>page,all:async()=>current.comments});
  assert.equal(x.mode,'full');
  assert.equal(x.selected.added,null);
  assert.equal(x.selected.rows.length,4);
});
