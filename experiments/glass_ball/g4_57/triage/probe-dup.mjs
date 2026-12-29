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
 const fn=source.includes('function fastReadingWithOrder(')?'function fastReadingWithOrder(rows: Compiled[], L: Limits, committed: number, adj: Adjust, orderFor: (rows: Compiled[]) => readonly number[]): FastReading {':'export function fastReading(rows: Compiled[], L: Limits, committed: number, adj: Adjust = {}): FastReading {';
 assert(source.includes(fn));source=source.replace(fn,fn+'\n globalThis.__g4Counts.math++; const z=globalThis.__g4Counts; let m=z.keys.get(rows); if(!m)z.keys.set(rows,m=new Set()); const key=JSON.stringify([L,committed,Object.entries(adj).filter(([k,v])=>v!==1).sort()]); if(m.has(key))z.dupes++; else m.add(key);');
 const cond='outer: for (const s of leaders) {';
 assert(source.includes(cond));source=source.replace(cond,cond+'\n globalThis.__g4Counts.leaders.push(s.levels.join(",") + "|" + s.supported);');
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
const clock = (step=1) => { let tick=0; return () => (tick+=step); };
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
 const openings=structuredClone(raw); const {withOperator,clockStep=1,...other}=extras;
 const state={openings,committed:0,changes:[]};
 const op = {key:'timing:controlled', apply(s) {
  if(s.changes.length) return null;
  return {...s,openings:s.openings.map((o,i)=> i%2 ? {...o,price:fixed(10000-i),daysToCash:fixed(2)} : o),changes:[{basis:'ASSUMPTION',label:'controlled timing',dimension:'CASH_TIMING'}]};
 }};
 const operators=withOperator?[op]:[];
 return {base:state, greedy:state, operators, operatorsFor:()=>operators, remaining:lim.remaining,daysLeft:lim.daysLeft,required:.9,contactsPerDay:fixed(lim.measuredCapacity.perDay),limits:lim,now:clock(clockStep),maxMs:1e9,maxVariations:12000,...other};
}
async function run(mod, raw, extra) {
 globalThis.__g4Counts={math:0,hits:0,evictions:0,highWater:0,leaders:[],keys:new WeakMap(),dupes:0};
 const started=performance.now();
 const result=await mod.sweepVariables(ctx(raw,extra));
 return {result,ms:performance.now()-started,...globalThis.__g4Counts};
}
const normalize=({elapsedMs,...rest})=>rest;
const records=[];let savings=0;
for(const [name,raw,extra] of contexts){
 const a=await run(ref,raw,extra),b=await run(next,raw,extra),c=await run(next,raw,{...extra,clockStep:5});
 assert.deepEqual(normalize(b.result),normalize(a.result),name+' exact decisions, coverage, requirements, and effects after composition');
 assert.deepEqual(normalize(c.result),normalize(b.result),name+' 5x logical-clock difference');
 assert.deepEqual(b.leaders,a.leaders);
 assert(b.result.variations<=(extra.maxVariations??12000));assert.equal(b.result.requirements.length,8);
 assert(b.result.directions.length>0);assert(b.result.bestSupported!==null);
 savings+=a.math-b.math;
 const r={name,openings:raw.length,variations:a.result.variations,conditionReads:a.result.conditionReads,leaders:a.leaders,dupes:a.dupes,baseMath:a.math,proposedMath:b.math,hits:b.hits,baseMs:+a.ms.toFixed(1),proposedMs:+b.ms.toFixed(1),clock5Ms:+c.ms.toFixed(1),resultSha256:createHash('sha256').update(JSON.stringify(normalize(a.result))).digest('hex')};
 records.push(r);console.log(JSON.stringify(r));
}
for(const mod of [ref,next]){
 await assert.rejects(()=>mod.sweepVariables(ctx(real,{maxVariations:5})),/budget cannot cover its required evidence reads/);
 await assert.rejects(()=>mod.sweepVariables(ctx(real,{maxMs:2})),/deadline exceeded.*no partial strategy returned/);
}
console.log(JSON.stringify({pairedFullOutputExceptElapsed:records.length,clock5Parity:records.length,smallBudgetAndHardDeadlineControls:4,totalMathAvoided:savings}));
