import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import { stripTypeScriptTypes } from 'node:module';
import { createHash } from 'node:crypto';
import { serialize } from 'node:v8';
const [beforeRoot, afterRoot, fixtureRoot, scenarioPath, historicalLog, mode='green'] = process.argv.slice(2);
if (!historicalLog) throw new Error('usage: node runner BEFORE AFTER FIXTURE_ROOT GOAL_SCENARIO HISTORICAL_LOG red|green');
const imp = p => import(pathToFileURL(resolve(fixtureRoot,p)).href);
const {GOAL_10K_OPENINGS: real, GOAL_10K_LIMITS: limits}=await imp('tests/fixtures/goal10k.ts');
const {manyOpenings}=await imp('tests/fixtures/goalManyOpenings.ts');
const dir=await imp('server/services/goals/reasoning/directions.ts');
const {budgetsAllowed,DAYS_TO_FIRST_PROOF}=await imp('server/services/goals/acquisitionLevers.ts');
const read=(root,name)=>readFileSync(resolve(root,'server/services/goals',name+'.ts'),'utf8');
const sc=readFileSync(scenarioPath,'utf8');
const historical=readFileSync(historicalLog,'utf8');
const rawRows=[...historical.matchAll(/^  trace plan \+(\d+)ms \(\d+ms\) reconstruction$/gm)].map(x=>Number(x[1]));
assert.equal(rawRows.length,11);assert.equal(rawRows.reduce((a,b)=>a+b,0),587554);
assert(!historical.includes('phase=diagnose'));
console.log(JSON.stringify({actualReceiptSha256:createHash('sha256').update(historical).digest('hex'),legacyReconstructionRows:rawRows,legacyWallMs:587554,finePhasesPresent:0}));
// Extract exact top-level production functions; substitute only named test boundaries.
// This is an orchestration diagnostic, not an engine/model or commercial proof.
function extract(s,name) {
 const start=s.search(new RegExp('^(?:export )?(?:async )?function '+name+'\\(', 'm'));
 assert(start>=0,name);
 const end=s.indexOf('\n}',start);assert(end>start,name);
 return s.slice(start,end+2).replace(/^export /,'');
}
const evaluateSource=(text,deps,ret)=>Function(...Object.keys(deps),stripTypeScriptTypes(text,{mode:'transform'})+'\nreturn '+ret)(...Object.values(deps));
const actualSc=evaluateSource(['middle','losesMoneyPerDeal','priceSupported'].map(n=>extract(sc,n)).join('\n'),{},'{losesMoneyPerDeal,priceSupported}');
const constants=['SCREEN_WORLDS','SCREEN_WORK','SCREEN_MIN_WORLDS','RETURN_BOUND','DEAL_CAPACITY_MULTIPLE','HEADROOM_SLACK','HEADROOM_EXEMPT','MATERIAL_REACH','MATERIAL_P50','MOVABLE_UNRANKED','REPAIR_DROP','COMMITTEE_REVIEWS_PER_PASS','money','pct','PROOF_DAY'];
function lines(s,names) {return names.map(n=>{const ln=s.match(new RegExp('^(?:export )?const '+n+'(?:[: =]).*$', 'm'));assert(ln,n);return ln[0].replace(/^export /,'');}).join('\n');}
const helpers=['scale','favourable','sellsThroughOutreach','knownMid','partitionOpenings','gatesOf','allowedFor','currentContacts','wilsonLower','flagged','repairOperators','variantMemoKey'];
const fixed=n=>({value:n,low:n,high:n,provenance:'EVIDENCE',source:null,note:'controlled test'});
const challenge={status:'UNTESTED',finding:'controlled challenge',assumption:'control',testedBy:'EVIDENCE'};
const ops=()=>[
 {key:'control-over',dimension:'CAPACITY',apply:s=>({...s,committed:999999,changes:[{dimension:'CAPACITY',label:'over',detail:'over',cost:999999,basis:'ASSUMPTION'}]})},
 {key:'control-cost',dimension:'FULFILMENT',apply:s=>({...s,openings:s.openings.map(o=>({...o,directCost:fixed(1)})),changes:[{dimension:'FULFILMENT',label:'cost',detail:'cost',cost:0,basis:'ASSUMPTION'}]})}
];
const basePortfolio={best:{members:[]},alternatives:[],demand:[],limits:{contactsPerDay:{value:945}},missing:[],measuredRates:null};
const contextFor=(openings, cfg)=>({openings, portfolio:{...limits,contactsPerDay:fixed(945)},baseline:basePortfolio,required:0.9,worlds:150,levers:[],explore:cfg.disabled?null:{},defectsOf:()=>null});
async function run(root, openings,cfg, traceOn) {
 const native=read(root,'reconstruction');
 let engineCalls=0, active=0, maxActive=0, sweepCalls=0, observedArgs=[], records=[], warn=[];
 const deps={...dir,...actualSc,budgetsAllowed,DAYS_TO_FIRST_PROOF,createHash,serialize,ACQUISITION_LEVERS:[],buildOperators:ops,prepaymentChallenge:()=>challenge,fulfilmentChallenge:()=>challenge,fulfilmentQuestions:()=>[],console:{warn:s=>warn.push(s)},
   exploreDirections:async ({base,evaluate})=>{
    await evaluate(base,true,' @test-repeat');
    await evaluate(base,true,' @test-repeat');
    await Promise.all([evaluate(base,true,' @parallel-a'),evaluate(base,true,' @parallel-b')]);
    return {winner:null,asks:[],all:[]};
   }};
 const impl=evaluateSource(lines(native,constants)+'\n'+helpers.map(n=>extract(native,n)).join('\n')+'\n'+extract(native,'reconstructPlanOn'),deps,'reconstructPlanOn');
 const evaluator={threads:2,async evaluate(args) {
   engineCalls++; observedArgs.push(args); active++;maxActive=Math.max(active,maxActive);
   try {await new Promise(r=>setTimeout(r,1));if(cfg.errorAt===engineCalls) throw new Error('controlled evaluator failure');
    const x=cfg.defensible?0.99:0.2;return {basis:cfg.defensible?'PROBABILITY':'COVERAGE',best:{reach:x,settledP10:100,settledP50:200,settledP90:300,members:[],dealsP50:0}};
   } finally {active--;}
 },async sweep(){sweepCalls++;if(cfg.sweepError)throw new Error('controlled sweep failure');return {variations:12040,conditionReads:12000,stopped:'VARIATIONS'};}};
 const inp=contextFor(structuredClone(openings),cfg);
 if(traceOn)inp.trace=l=>{records.push(l);if(cfg.traceThrows)throw new Error('diagnostic sink unavailable');};
 let value,error;
 try {value=await impl(inp,evaluator);}catch(e){error=e.message;}
 return {value,error,records,engineCalls,sweepCalls,observedArgs,maxActive,warn};
}
function metrics(lines) {return lines.map(l=>Object.fromEntries([...l.matchAll(/([A-Za-z]+)=([^ ]+)/g)].map(m=>[m[1],/^\d+$/.test(m[2])?+m[2]:m[2]])));}
const cases=[
 ['actual-reduced-10k-42692716368',real,{}],
 ['controlled-140-openings',manyOpenings(140),{}],
 ['controlled-defensible-skip',real,{defensible:true}],
 ['controlled-disabled',real,{disabled:true}],
 ['controlled-sweep-failure',real,{sweepError:true}],
 ['controlled-engine-failure',real,{errorAt:4}],
 ['controlled-trace-sink-failure',real,{traceThrows:true}],
];
let uninstrumented=0;
for(const [name,openings,cfg] of cases){
 const base=await run(beforeRoot,openings,cfg,false);
 const off=await run(afterRoot,openings,cfg,false);
 const on=await run(afterRoot,openings,cfg,true);
 for(const r of [off,on]){assert.deepEqual(r.value,base.value,name+' unchanged result');assert.equal(r.error,base.error);assert.deepEqual(r.observedArgs,base.observedArgs);assert.equal(r.sweepCalls,base.sweepCalls);assert.deepEqual(r.warn,base.warn);}
 assert.equal(off.records.length,0);
 if(!on.records.length){uninstrumented++;continue;}
 const rows=metrics(on.records), sum=k=>rows.reduce((n,r)=>n+(r[k]||0),0);
 assert.equal(sum('engineCalls'),on.engineCalls);assert.equal(sum('engineDone')+sum('engineFailed'),on.engineCalls);
 assert.equal(sum('probes'),sum('engineCalls')+sum('cacheHits')+sum('budgetRefused'));
 if(!cfg.errorAt){assert.equal(rows.length,10);assert.equal(rows.at(-1).phase,'conclude');assert.equal(rows.at(-1).status,'COMPLETE');assert(sum('budgetRefused')>0);}
 else {assert.equal(rows.at(-1).status,'FAILED');assert.equal(sum('engineFailed'),1);}
 if(!cfg.errorAt&&!cfg.disabled){assert.equal(on.maxActive,2);assert(sum('cacheHits')>0);}
 if(cfg.sweepError)assert.equal(rows.find(r=>r.phase==='sweep').status,'FAILED');
 if(cfg.defensible)assert.equal(rows.find(r=>r.phase==='sweep').status,'SKIPPED_DEFENSIBLE');
 if(cfg.disabled)assert.equal(rows.find(r=>r.phase==='sweep').status,'SKIPPED_DISABLED');
 if(!cfg.defensible&&!cfg.disabled&&!cfg.errorAt&&!cfg.sweepError){const s=rows.find(r=>r.phase==='sweep');assert.equal(s.status,'RETURNED');assert.equal(s.variations,12040);}
 console.log(JSON.stringify({case:name,openings:openings.length,engineCalls:on.engineCalls,cacheHits:sum('cacheHits'),budgetRefused:sum('budgetRefused'),maxActive:on.maxActive,sweepCalls:on.sweepCalls,engineFailure:on.error??null,phases:rows,resultSha256:createHash('sha256').update(JSON.stringify(on.value??on.error)).digest('hex')}));
}
if(mode==='red'){assert.equal(uninstrumented,cases.length);process.exitCode=1;}else assert.equal(uninstrumented,0);
// Exact outer call path + exact native planTrace; controlled library/scorer and
// evaluator substitutes. Verify trace opt-in, cache identity, scopes and failure.
async function runOuter(root,enabled,brokenSink=false) {
 const native=read(root,'plan');
 const logs=[], calls={core:0,library:0,stance:0,close:0,record:0}, explored=new Map();
 const process={env:enabled?{BRAIN_PLAN_TRACE:'1'}:{}};
 const diagnosticConsole={error(line){logs.push(line);if(brokenSink)throw new Error('diagnostic stderr unavailable');}};
 const planTrace=evaluateSource('let lastTrace=null;\n'+extract(sc,'planTrace'),{process,console:diagnosticConsole},'planTrace');
 const deps={process,planTrace,explored,EXPLORATION_HELD_MS:100000,sha256:s=>createHash('sha256').update(s).digest('hex'),sharedEvaluator:()=>({close:async()=>{calls.close++;}}),committeeScorerOf:()=>null,
   loadLibrary:async()=>{calls.library++;return [];},loadStancePrior:async()=>{calls.stance++;return {};},inventDue:()=>false,inventEnabled:()=>false,inventDirections:()=>{},recordExploration:async()=>{calls.record++;},errorText:e=>e.message,
   reconstructPlan:async(arg)=>{calls.core++;arg.trace?.('phase=controlled_core');await new Promise(r=>setTimeout(r,2));if(arg.required===0.3)throw new Error('controlled outer failure');return {exploration:{},required:arg.required};}};
 const fn=evaluateSource('let reconstructionTraceSequence=0;\n'+extract(native,'reconstructionFor'),deps,'reconstructionFor');
 const degraded=[];
 const model={portfolio:basePortfolio,portfolioInput:{...limits,openings:real}};
 const x=await Promise.all([fn(model,.9,{goalId:'a',persist:true}),fn(model,.8,{goalId:'b',persist:true})]);
 const cache=await fn(model,.9,{goalId:'a',persist:true});
 const fail=await fn(model,.3,{goalId:'fail',degraded});
 assert.strictEqual(cache,x[0]);assert.equal(fail,null);assert.equal(degraded.length,1);
 return {x,fail,degraded,calls,logs};
}
const originalOuter=await runOuter(beforeRoot,false);
const offOuter=await runOuter(afterRoot,false);
const onOuter=await runOuter(afterRoot,true);
const brokenOuter=await runOuter(afterRoot,true,true);
for(const r of [offOuter,onOuter,brokenOuter]){assert.deepEqual(r.x,originalOuter.x);assert.deepEqual(r.degraded,originalOuter.degraded);assert.deepEqual(r.calls,originalOuter.calls);}
assert.equal(offOuter.logs.length,0);assert.equal(originalOuter.logs.length,0);
if(mode==='green') {
 const parsed=onOuter.logs.map(l=>{const m=l.match(/^  trace (\S+) \+(\d+)ms \((\d+)ms\) (.*)$/);assert(m,l);return {scope:m[1],wall:+m[2],elapsed:+m[3],label:m[4]};});
 const groups=Object.groupBy(parsed,r=>r.scope);assert.equal(Object.keys(groups).length,4);
 for(const [scope,rows] of Object.entries(groups)) {
   for(let i=1;i<rows.length;i++)assert(rows[i].elapsed>=rows[i-1].elapsed);
   assert(rows[0].label.startsWith('phase=inputs'));
   if(rows[0].label.endsWith('CACHE_HIT')){assert.equal(rows.length,1);continue;}
   assert(rows.some(r=>r.label==='phase=pool_close'));
   if(scope.includes(':fail:')) assert(rows.some(r=>r.label==='phase=outer_failure status=FAILED'));
 }
 console.log(JSON.stringify({outerControlledCalls:onOuter.calls,distinctScopes:Object.keys(groups).length,traceLines:parsed.length,cacheHitScopes:Object.values(groups).filter(g=>g[0].label.endsWith('CACHE_HIT')).length,traceOptOut:true,sinkFailureParity:true,outerScopes:groups}));
} else assert.equal(onOuter.logs.length,0);
