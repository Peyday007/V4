// Offline, no provider or database. Run with Node 24 in a V5 checkout containing both commits,
// or pass the three local files in this order: base worker, head worker, head summary.
import {readFileSync} from 'node:fs';
import {execFileSync} from 'node:child_process';
import {stripTypeScriptTypes} from 'node:module';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
const base='0c902a05d1070aa0a0303f077faac36d2cbff28d', head='01593088f7ed3f2663c074961e3ecc755c5ce1b3';
const path='server/services/freeLane/worker.ts';
const files=process.argv.slice(2);
assert.ok([0,3].includes(files.length));
function source(i,sha,p,blob) {
  const data=files.length ? readFileSync(files[i]) : execFileSync('git',['show',sha+':'+p]);
  assert.equal(createHash('sha1').update('blob '+data.length+'\0').update(data).digest('hex'), blob, p);
  return data.toString('utf8');
}
const old=source(0,base,path,'571ab6dec371d7d8ccbeffdb99d57ab942424c7f');
const next=source(1,head,path,'fc0eda2d4962b8bdceaa08d78c0bec8cc8f9c6ee');
const reporter=source(2,head,'scripts/standing-completion-summary.ts','59e37d17842a8d6ee7d4a3b068a2e4e109792845');
const load=code=>import('data:text/javascript;base64,'+Buffer.from(stripTypeScriptTypes(code,{mode:'transform'})).toString('base64'));
const {standingProducerMetadata}=await load(reporter);
async function run(text,prior=false,mutate=false) {
  const lines=text.split('\n');
  const at=n=>n-(prior ? (n>=1170?8:n>=1043?1:0) : 0);
  const block=(a,b=a)=>lines.slice(at(a)-1,at(b)).join('\n');
  // These are original source ranges, referenced to the PR head. Keep actual phase
  // calls, callback, item meter, event builder and report. Omit network and DB work.
  const parts=[[949,953],[1043],[1068,1170],[1795,1875],[2800,2803],[2822],
    [2835,2840],[3495,3497],[3658,3719]].map(range=>block(...range)).join('\n');
  const program=parts+`
    const isRunpodSlot=()=>false, utf8Bytes=s=>Buffer.byteLength(s);
    export async function exercise() {
      let event, count=0;
      const recordBinEvent=async e=>{ event=e; };
      const usage={modelCalls:0,networkBytesOut:0,networkBytesIn:0};
      const route='groq/openai/gpt-oss-120b';
      const io=meteredIo(usage, {completer:async ()=>{
        count++;
        throw Error('cheap lane HTTP '+(count===1?'429':'503')+' fixture_detail_omit');
      }});
      const ctx={route,config:{},completer:io.completer,usage};
      const brief={}, MAX_SOURCES=2, lanePriority='', unreachableNote=()=>'', prompt='controlled', standing=true;
      ${block(2142,2163)}
      ${block(2288)}
      const one={workItemId:'test',projectId:'test',workType:'RESEARCH_FRAGMENT',leaseGeneration:1};
      const worker={workerId:'test'}, owners=new Map(), session='test', servedBy=new Set(), reportedModels=new Set();
      const used=usage, ms=0, ok=false, refund=true;
      const standingProducerRoute={preferred:route,alternate:null,selected:route,reason:'PREFERRED_CHECKER_UNFIT'};
      ${block(4845,4866)}
      return {event,count,plan,answer};
    }`;
  const variant=mutate ? program.replace('trace.calls.push({ ...attempt,','trace.calls.push({ ...attempt, failure: undefined,') : program;
  if(mutate) assert.notEqual(variant,program);
  const {exercise}=await load(variant);
  const {event,count,plan,answer}=await exercise();
  assert.equal(count,2);
  assert.equal(plan,null); assert.equal(answer,null);
  assert.equal(event.eventType,'FREE_LANE_ITEM');
  assert.equal(event.measures.usage.modelCalls,2);
  const payload=JSON.stringify(event.measures);
  assert.ok(!payload.includes('fixture_detail_omit'));
  const report=standingProducerMetadata(payload);
  assert.ok(report?.completion);
  assert.equal(report.completion.total,2);
  assert.deepEqual(report.completion.calls.map(c=>[c.phase,c.result,c.itemCallOrdinal,c.askAttempt]),[
    ['standing source discovery','thrown',1,1],['standing claims extraction','thrown',2,1]]);
  const noRoute={...event.measures}; delete noRoute.standingProducerRoute;
  assert.equal(standingProducerMetadata(noRoute),undefined);
  return report.completion.calls.map(c=>c.failure??null);
}
const before=await run(old,true);
const after=await run(next);
const loss=await run(next,false,true);
assert.deepEqual(before,[null,null]);
assert.deepEqual(after,[{category:'provider availability',httpStatus:429},{category:'provider availability',httpStatus:503}]);
assert.deepEqual(loss,[null,null]);
console.log(JSON.stringify({base,head,before,after,callbackDropsFailure:loss,controlledCallsPerVariant:2,providerCalls:0,dbActions:0},null,2));
