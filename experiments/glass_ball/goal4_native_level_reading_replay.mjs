import assert from 'node:assert/strict';
import { readFileSync, writeFileSync, cpSync, mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import { createHash } from 'node:crypto';
const [baseInput, fixedInput, mode = 'green'] = process.argv.slice(2);
if (!baseInput || !fixedInput) throw new Error('usage: node runner BASE_TREE FIXED_TREE red|green');
const imp = (root, p) => import(pathToFileURL(resolve(root,p)).href);
const modulePath = 'server/services/goals/reasoning/variables.ts';
// Instrument only temporary copies, never a native branch or the replay's inputs.
const scratch=mkdtempSync(resolve(tmpdir(),'g4-level-reading-'));
process.on('exit',()=>rmSync(scratch,{recursive:true,force:true}));
function instrument(input,name){
 const root=resolve(scratch,name); cpSync(resolve(input),root,{recursive:true});
 const path=resolve(root,modulePath), source=readFileSync(path,'utf8');
 const signature='const evalLevels = (levels: number[], approach: string): (Strategy & { sigHash: number }) | null => {';
 assert(source.includes(signature)); assert(source.includes('const f = finish(levels);'));
 let next=source.replace(signature,signature+'\n    globalThis.__g4Counts.calls++;').replace('const f = finish(levels);','globalThis.__g4Counts.finish++;\n    const f = finish(levels);');
 // Controlled small-cap pressure: output must remain identical under eviction.
 if(mode==='small' && name==='fixed') next=next.replace('const LEVEL_READING_LIMIT = 4096;', 'const LEVEL_READING_LIMIT = 7;');
 if(next.includes('levelReadings.set(key, result);')) next=next.replace('levelReadings.set(key, result);','levelReadings.set(key, result); globalThis.__g4Counts.highWater=Math.max(globalThis.__g4Counts.highWater,levelReadings.size);').replace('if (levelReadings.size >= LEVEL_READING_LIMIT) levelReadings.delete(levelReadings.keys().next().value!);','if (levelReadings.size >= LEVEL_READING_LIMIT) {globalThis.__g4Counts.evictions++;levelReadings.delete(levelReadings.keys().next().value!);}');
 writeFileSync(path,next);
 return root;
}
const baseRoot=instrument(baseInput,'base'), fixedRoot=instrument(fixedInput,'fixed');
const fixtures = await imp(baseRoot,'tests/fixtures/goal10k.ts');
const {manyOpenings} = await imp(baseRoot,'tests/fixtures/goalManyOpenings.ts');
const { GOAL_10K_OPENINGS: real, GOAL_10K_LIMITS: lim } = fixtures;
const ref = await imp(baseRoot,modulePath), next = await imp(fixedRoot,modulePath);
const clock = () => { let tick=0; return () => ++tick; };
const fixed = n => ({value:n, low:n, high:n, provenance:'EVIDENCE', source:null,note:'controlled'});
const changed = real.map((r,i)=>({...r,price:fixed(i%2?100+i:700-i),close:fixed(i%3?0.1:0.3),respond:fixed(.03),directCost:fixed(10+i)}));
const contexts = [
 ['actual-reduced-10k-42692716368', real, {}],
 ['controlled-revised-inputs', changed, {held:[changed[0].opportunity.id],executable:[changed[0].opportunity.id],unestablished:new Map([[changed[0].opportunity.id,['price']]])}],
 ['generated-140-openings', manyOpenings(140), {}],
 ['controlled-operator-changes', changed, {withOperator:true}],
];
function ctx(raw, extras) {
 const openings=structuredClone(raw); const {withOperator,...other}=extras;
 const state={openings,committed:0,changes:[]};
 const op = {key:'timing:controlled', apply(s) {
  if(s.changes.length) return null;
  return {...s,openings:s.openings.map((o,i)=> i%2 ? {...o,price:fixed(10000-i),daysToCash:fixed(2)} : o),changes:[{basis:'ASSUMPTION',label:'controlled timing',dimension:'CASH_TIMING'}]};
 }};
 const operators=withOperator?[op]:[];
 return {base:state, greedy:state, operators, operatorsFor:()=>operators, remaining:lim.remaining,daysLeft:lim.daysLeft,required:.9,contactsPerDay:fixed(lim.measuredCapacity.perDay),limits:lim,now:clock(),maxMs:1e9,maxVariations:12000,...other};
}
async function run(mod, raw, extra) {
 const original=Array.prototype.sort; let sorts=0, sortedRows=0;
 Array.prototype.sort=function(cmp) {
   if (typeof cmp==='function' && /vpi/.test(Function.prototype.toString.call(cmp)) && /rows\[/.test(Function.prototype.toString.call(cmp))) {sorts++; sortedRows+=this.length;}
   return original.call(this,cmp);
 };
 globalThis.__g4Counts={calls:0,finish:0,evictions:0,highWater:0};
 const started=performance.now();
 try { const result=await mod.sweepVariables(ctx(raw,extra)); return {result,sorts,sortedRows,ms:performance.now()-started,...globalThis.__g4Counts};}
 finally {Array.prototype.sort=original;}
}
const records=[];let savings=0, failed=0, evictions=0;
for (const [name,raw,extra] of contexts) {
 const a=await run(ref,raw,extra), b=await run(next,raw,extra);
 assert.deepEqual(b.result,a.result,name+' exact output parity incl. condition, direction, support and sensitivity');
 assert(a.sorts>0 && b.sorts>0,'sort counter matched native comparator');
 assert.equal(a.calls,b.calls);const saved=a.finish-b.finish; savings+=saved;
 if(!(b.finish<a.finish)) failed++;evictions+=b.evictions;if(mode==='small')assert(b.highWater<=7);else assert(b.highWater<=4096);
 const r={name,openings:raw.length,variations:a.result.variations,conditionReads:a.result.conditionReads,stop:a.result.stopped,evalCalls:a.calls,baseFinish:a.finish,proposedFinish:b.finish,evictions:b.evictions,cacheHighWater:b.highWater,baseSorts:a.sorts,proposedSorts:b.sorts,baseRowsSorted:a.sortedRows,proposedRowsSorted:b.sortedRows,baseMs:+a.ms.toFixed(1),proposedMs:+b.ms.toFixed(1),resultSha256:createHash('sha256').update(JSON.stringify(a.result)).digest('hex')};
 records.push(r);console.log(JSON.stringify(r));
}
// Public fastReading accepts external mutable arrays: never cache them or cross-call results.
// Change ordering, verify cold reference for each read, and verify over-ceiling rejects without sorting.
const state={openings:structuredClone(changed.slice(0,4)),changes:[],committed:0};
const rows=ref.compile(state,lim.beforeProof);
const L={remaining:10000,daysLeft:30,contacts:1,cvContacts:0,startingCapital:750,beforeProof:375,spendCeiling:3000,ceiling:3000};
assert.deepEqual(next.fastReading(rows,L,0),ref.fastReading(rows,L,0));
rows[0].vpi=-999; rows[1].vpi=999;
assert.deepEqual(next.fastReading(rows,L,0),ref.fastReading(rows,L,0));
assert.deepEqual(next.fastReading(rows,L,3001),ref.fastReading(rows,L,3001));
console.log(JSON.stringify({publicMutationAndCeilingControls:3,pairedFullOutputs:records.length,finishReductionFailedCases:failed,totalFinishAvoided:savings,evictions}));
if(mode==='red') {assert.equal(failed,records.length);process.exitCode=1;}
else if(mode==='small'){assert(evictions>0);}else {assert.equal(failed,0); assert(savings>0);}
