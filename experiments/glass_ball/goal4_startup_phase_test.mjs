// Controlled virtual-clock tests against exact V5 source projections.
// No networking, model invocation, or pod effects.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {stripTypeScriptTypes} from 'node:module';
import test from 'node:test';
const file=process.argv[2];
const src=readFileSync(file,'utf8');
const body=src.slice(src.indexOf('async function serves('),src.indexOf('async function down('));
const fn=stripTypeScriptTypes(body);
const expected='openai/gpt-oss-120b';
async function run(pattern,budget=0.5) {
  let now=0; const calls=[],logs=[];
  const fetch=async (url, opts)=>{
    const next=pattern(now);
    calls.push({at:now,timeout:opts.signal.timeout});
    now+=Math.min(next.duration??0,opts.signal.timeout);
    if(next.throw || (next.duration??0)>opts.signal.timeout)throw Error('controlled timeout');
    return {ok:next.ok,json:async()=>next.body};
  };
  const pause=async ms=>{now+=ms};
  const date={now:()=>now};
  const signal={timeout:ms=>({timeout:ms})};
  const fakeConsole={log:v=>logs.push(JSON.parse(v))};
  const factory=new Function('fetch','pause','Date','AbortSignal','console',fn+'\nreturn serves;');
  const serves=factory(fetch,pause,date,signal,fakeConsole);
  // Old signature is three args. Keep original call convention, append
  // demanded identity; exact pre-change code ignores it.
  const ready=await serves('https://example.com/v1','controlled-key',budget,expected);
  return {ready,now,calls,logs};
}
test('200 advertising an unexpected model cannot pass readiness',async()=>{
  const r=await run(()=>({ok:true,body:{data:[{id:'different-model'}]}}));
  assert.equal(r.ready,false);
  assert.equal(r.logs.at(-1).wrong_model_responses,r.calls.length);
  assert.equal(r.now,30000);
});
test('exact model appears at t=6s; quicker bounded observation',async()=>{
  const r=await run(now=>({ok:now>=6000,body:{data:[{id:expected}]}}));
  assert.equal(r.ready,true);
  assert.equal(r.now,10000);
  assert.deepEqual(r.calls.map(c=>c.at),[0,10000]);
  assert.equal(r.logs.at(-1).status,'READY');
});
test('remaining deadline bounds fetch timeout and sleep',async()=>{
  const r=await run(()=>({throw:true,duration:15000}),0.4);
  assert.equal(r.ready,false);
  assert.equal(r.now,24000);
  assert.deepEqual(r.calls,[{at:0,timeout:15000},{at:15000,timeout:9000}]);
});
test('valid exact model at initial poll does not wait',async()=>{
  const r=await run(()=>({ok:true,body:{data:[{id:expected}]}}));
  assert.equal(r.ready,true);
  assert.equal(r.now,0);
  assert.equal(r.calls.length,1);
});
test('success arriving after deadline is fail-closed',async()=>{
  // Test an adapter that reports timeout on the clipped budget boundary.
  const r=await run(()=>({ok:true,body:{data:[{id:expected}]},duration:12000}),0.2);
  assert.equal(r.ready,false);
  assert.equal(r.now,12000);
});
test('last probe is clipped to remaining deadline',async()=>{
  const r=await run(()=>({throw:true,duration:15000}),0.5);
  assert.equal(r.ready,false);
  assert.equal(r.now,30000);
  assert.deepEqual(r.calls,[{at:0,timeout:15000},{at:15000,timeout:15000}]);
});
test('malformed 200 does not pass, subsequent exact model does',async()=>{
  const r=await run(now=>({ok:true,body:now===0?{data:'unexpected'}:{data:[{id:expected}]}}));
  assert.equal(r.ready,true); assert.equal(r.now,10000);
  assert.equal(r.logs.at(-1).wrong_model_responses,1);
});

test('slow unsuccessful probe no longer adds an additional full poll wait',async()=>{
 const r=await run(now=>now===0?{throw:true,duration:12000}:{ok:true,body:{data:[{id:expected}]}});
 assert.equal(r.ready,true);assert.equal(r.now,12000);
 assert.deepEqual(r.calls.map(x=>x.at),[0,12000]);
 const receipt=r.logs.at(-1);
 assert.equal(receipt.active_probe_ms,12000);assert.equal(receipt.poll_wait_ms,0);
 assert.equal(receipt.elapsed_ms,12000);assert.equal(receipt.last_unsuccessful_probe_end_ms,12000);
 assert.equal(receipt.ready_observed_ms,12000);
});
test('fast unsuccessful probe consumes only remainder of fixed interval',async()=>{
 const r=await run(now=>now===0?{ok:false,duration:3000}:{ok:true,body:{data:[{id:expected}]},duration:2000});
 assert.equal(r.ready,true);assert.equal(r.now,12000);
 assert.deepEqual(r.calls.map(x=>x.at),[0,10000]);
 const receipt=r.logs.at(-1);
 assert.equal(receipt.active_probe_ms,5000);assert.equal(receipt.poll_wait_ms,7000);
 assert.equal(receipt.elapsed_ms,12000);assert.equal(receipt.unattributed_ms,0);
 assert.equal(receipt.last_unsuccessful_probe_end_ms,3000);
});
test('deadline receipt contains no false observation or credentials',async()=>{
 const r=await run(()=>({throw:true,duration:15000}),0.4); const receipt=r.logs.at(-1);
 assert.equal(receipt.ready_observed_ms,null);
 assert.equal(receipt.active_probe_ms,24000);
 assert.equal(receipt.poll_wait_ms,0);
 assert.equal(receipt.last_unsuccessful_probe_end_ms,24000);
 assert.equal(receipt.elapsed_ms,24000);
 assert(!JSON.stringify(receipt).includes('controlled-key'));
});
