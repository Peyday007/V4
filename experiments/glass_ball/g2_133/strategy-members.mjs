import fs from 'node:fs';
import {stripTypeScriptTypes} from 'node:module';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
const [setFile,reconFile]=process.argv.slice(2);
const s=fs.readFileSync(setFile,'utf8'),r=fs.readFileSync(reconFile,'utf8');
const api=Function(stripTypeScriptTypes(s.replace(/^export /gm,'').replace(/^import type .*;\n/gm,''),{mode:'transform'})+'\nreturn {candidateFromStrategy,buildPlanSet};')();
const start=r.lastIndexOf('reading = {',r.indexOf('memberIds: b?.members.map')),end=r.indexOf('\n      };',start)+9;
assert(start>=0&&end>start);
const emit=Function('key','state','p','w','flagsOf','const b=p.best; let reading; '+r.slice(start,end)+';return reading;');
const model=Object.fromEntries(['acquisitionRoute','fulfilmentRoute','costs','capital','timing','controls','evidence'].map(k=>[k,{value:1,low:1,high:1,status:'PROVEN',basis:'controlled'}]));
const candidate=(id,cash)=>({id,title:'Shared display title',source:'PATHWAY',opportunityIds:[id],dimensions:{mechanism:'service',channel:'direct',fulfilment:'owned',risk:'one',revenue:'once'},customers:[id],cashSources:[id],channels:['direct'],suppliers:[],model,modelled:{p10:100,p50:120,p90:140},observedCollections:cash,enforceableCommitments:0,capitalRequired:1,daysToCash:1,attempts:{researched:true,authorized:true,executed:false},whyItWorks:[],transfers:[],stopsTransferringWhen:[]});
const a=candidate('id-A',12),b=candidate('id-B',8),pathways=new Map([[a.id,a],[b.id,b]]);
const read=(members,flags=[])=>emit('v',{changes:[],committed:2},{best:{members:members.map(([opportunityId,title])=>({opportunityId,title})),reach:0.95,settledP10:250,settledP50:300,settledP90:400},basis:'PROBABILITY'},64,()=>flags);
const condition={amount:200,daysLeft:10,confidence:0.9,capitalCeiling:100},calibration={calibrated:true,observations:30,basis:'controlled exact scope',covers:[a.id,b.id]};
const valid=read([[a.id,a.title],[b.id,b.title]]),none={ids:null,observed:null,accepted:0,confidence:null},accepted={ids:[a.id,b.id],observed:20,accepted:1,confidence:0.9};
const cases=[
['native title collision exact IDs',valid,accepted],
['display text may change',read([[a.id,b.id],[b.id,'edited title']]),accepted],
['unknown exact ID with matching title',read([[a.id,a.id],['unknown-id',b.id]]),none],
['known partial member cannot attach full distribution',read([[a.id,a.id],['absent','unknown display']]),none],
['length mismatch',{...valid,members:[a.id,b.id],memberIds:[a.id]},none],
['duplicate exact member',{...valid,members:[a.id,a.id],memberIds:[a.id,a.id]},none],
['legacy title-only membership cannot authenticate',{...valid,members:[a.id,b.id],memberIds:undefined},none],
['clone without exact modeled route',read([[a.id,a.id],[b.id+'~channel',b.id]]),none],
['infeasible reading',{...valid,members:[a.id,b.id],feasible:false},none],
['unresolved plausibility critique',read([[a.id,a.id],[b.id,b.id]],[{kind:'RETURN',detail:'controlled objection'}]),none]];
const rows=cases.map(([name,input,expected])=>{const c=api.candidateFromStrategy(input,pathways);const set=api.buildPlanSet(c?[c]:[],condition,calibration);const actual={ids:c?.opportunityIds??null,observed:c?.observedCollections??null,accepted:set.accepted,confidence:set.plans[0]?.confidence.value??null};let pass=true;try{assert.deepEqual(actual,expected)}catch{pass=false}return {name,members:input.members,memberIds:input.memberIds,actual,expected,pass}});
const hash=x=>createHash('sha1').update('blob '+Buffer.byteLength(x)+'\0'+x).digest('hex');
const total=rows.length,passed=rows.filter(x=>x.pass).length;
console.log(JSON.stringify({classification:'Controlled exact native reconstruction object producer + plan-set consumer; no market evidence',blobs:{planSet:hash(s),reconstruction:hash(r)},total,passed,rows},null,2));if(total!==passed)process.exitCode=1;
