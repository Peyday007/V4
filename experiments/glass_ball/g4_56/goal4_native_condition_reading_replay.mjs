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
 const root=resolve(scratch,name);cpSync(resolve(input),root,{recursive:true});
 const path=resolve(root,modulePath);
 let source=readFileSync(path,'utf8');
 const fn='function fastReadingWithOrder(rows: Compiled[], L: Limits, committed: number, adj: Adjust, orderFor: (rows: Compiled[]) => readonly number[]): FastReading {';
 assert(source.includes(fn));source=source.replace(fn,fn+'\n globalThis.__g4Counts.math++;');
 const cond='outer: for (const s of leaders) {';
 assert(source.includes(cond));source=source.replace(cond,cond+'\n globalThis.__g4Counts.leaders.push(s.levels.join(","));');
 if(source.includes('if (repeatedConditionLeader) {')){
   source=source.replace('if (repeatedConditionLeader) {','if (repeatedConditionLeader) { globalThis.__g4Counts.hits++;');
   source=source.replace('if (key !== null) completedConditionLeaders.add(key);','if (key !== null) {completedConditionLeaders.add(key);globalThis.__g4Counts.highWater=Math.max(globalThis.__g4Counts.highWater,completedConditionLeaders.size);}');
 }
 if(mode==='uncached') source=source.replaceAll('stateCache.size < 20_000','stateCache.size < 0');
 writeFileSync(path,source);return root;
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
 ['controlled-additional-distinct-leaders', changed, {withOperator:true, maxVariations:30000}],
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
 globalThis.__g4Counts={math:0,hits:0,evictions:0,highWater:0,leaders:[]};
 const started=performance.now();
 const result=await mod.sweepVariables(ctx(raw,extra));
 return {result,ms:performance.now()-started,...globalThis.__g4Counts};
}
const records=[];let savings=0, failed=0, evictions=0;
for(const [name,raw,extra] of contexts){
 const a=await run(ref,raw,extra),b=await run(next,raw,extra);
 assert.deepEqual(b.result,a.result,name+' exact output parity incl. every supported/unsupported condition, direction, and sensitivity');
 assert.deepEqual(b.leaders,a.leaders);assert.equal(a.math-b.math,2*b.hits);
 if(!(b.math<a.math))failed++;savings+=a.math-b.math;evictions+=b.evictions;
 assert(b.highWater<=12);
 const r={name,openings:raw.length,variations:a.result.variations,conditionReads:a.result.conditionReads,leaders:a.leaders,baseMath:a.math,proposedMath:b.math,hits:b.hits,cacheHighWater:b.highWater,evictions:b.evictions,baseMs:+a.ms.toFixed(1),proposedMs:+b.ms.toFixed(1),resultSha256:createHash('sha256').update(JSON.stringify(a.result)).digest('hex')};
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
console.log(JSON.stringify({publicMutationAndCeilingControls:3,pairedFullOutputs:records.length,mathReductionFailedCases:failed,totalMathAvoided:savings,evictions}));
if(mode==='red') {assert.equal(failed,records.length);process.exitCode=1;}
else if(mode==='uncached'){assert.equal(failed,records.length);assert.equal(savings,0);}else {assert.equal(failed,0); assert(savings>0);assert(records.some(r=>new Set(r.leaders).size>1));}
