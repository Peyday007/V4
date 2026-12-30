'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const pins = require('./stack/pins.json');
const {current,refresh,plan}=require('./refresh.cjs');
const head=async ({commit_sha})=>({commit:{sha:commit_sha==='production'?pins.production:pins.g3}});
function fixture(update=row=>row) {
  const inputs=plan(pins,pins.production,pins.g3);
  const requests=[];
  async function read(q) {
    requests.push(q);
    const {expected}=inputs.find(row=>row.path===q.path && row.ref===q.ref);
    return update(!expected ? {error_code:'NOT_FOUND',error_data:{status:'404'}} :
      {sha:expected,display_url:'https://github.com/Peyday007/V5/blob/'+q.ref+'/'+q.path,
      content:'sample',encoding:'utf-8'},q);
  }
  return {requests,read};
}
test('pinned pair with full inventory needs no file requests, local verification stays mandatory',async()=>{
  const {requests,read}=fixture();
  const v=await current(pins,()=>true,read,head);
  assert.equal(requests.length,0);
  assert.equal(v.rows.length,27);
  assert.equal(v.mode,'PINNED_CONTENT_PENDING_LOCAL_VERIFICATION');
});
test('an asynchronous inventory miss retrieves all missing inputs',async()=>{
  const {requests,read}=fixture();
  const v=await current(pins,async()=>false,read,head);
  assert.equal(requests.length,27);
  assert.equal(v.files.length,26);
  assert.ok(requests.every(q=>!q.start_line));
});
test('partial cache asks for metadata on hits and full bytes on misses',async()=>{
  const {requests,read}=fixture();
  const v=await current(pins,r=>r.group.startsWith('g3'),read,head);
  assert.equal(requests.filter(r=>r.end_line===1).length,8);
  assert.equal(v.files.length,18);
});
test('an arbitrary revision cannot claim the original absence',async()=>{
  const moved={...pins,production:'3'.repeat(40)};
  let called=0;
  await assert.rejects(current(moved,()=>true,async()=>{called++;throw Error('refresh')},async q=>
    q.commit_sha==='production'?{commit:{sha:moved.production}}:head(q)),/refresh/);
  assert.ok(called);
});
test('branch drift and stale metadata block admission',async()=>{
  const {read}=fixture(r=>r.sha ? {...r,sha:'1'.repeat(40)}:r);
  await assert.rejects(refresh(pins,pins.production,pins.g3,()=>true,read),/Source changed/);
  await assert.rejects(current(pins,()=>true,read,async()=>({})),/Invalid inputs/);
});
test('wrong source, access errors, absent-path collision and LFS are inconclusive',async()=>{
  for(const change of [r=>r.sha?{...r,display_url:'unexpected'}:r,r=>r.sha?r:{error_code:'FORBIDDEN'},
    r=>r.sha?r:{content:'present'},r=>r.sha?{...r,git_lfs_pointer:true}:r]){
    await assert.rejects(refresh(pins,pins.production,pins.g3,()=>true,fixture(change).read));
  }
});
test('incomplete scope fails before a read',()=>{
  assert.throws(()=>plan({...pins,input:{...pins.input,g2deps:{}}},pins.production,pins.g3));
});
