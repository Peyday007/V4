'use strict';
// Actual failed workflow timing and frontier receipts; controlled opening economics
// because the captured trace does not contain the private opening/world inputs.
// Exact native sampler, activity/evidence helpers, report loop and basis selection.
// Pre-loop refusal decisions and display-only restructuring dependency are controlled.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),assert=require('node:assert/strict'),ts=require('typescript');
const [base,proposed,trace1,trace2,mode]=process.argv.slice(2);
const hashes=['6515cbbba4296088110d50fff0484d5cb6375013a5b862cdb7872a345127c836','f8fe1d7e684c199b5e308519dbb522842297fdbf3844e806f6977e0f184e1849'];
const cohorts=[];
for(const [i,p] of [trace1,trace2].entries()){
 const raw=fs.readFileSync(p);assert.equal(crypto.createHash('sha256').update(raw).digest('hex'),hashes[i]);
 let frontier=0,ms=null;for(const l of raw.toString().split('\n')){
  const f=l.match(/shared frontier: (\d+) opening/);if(f)frontier=+f[1];
  const r=l.match(/trace plan \+(\d+)ms .*reconstruction$/);if(r)ms=+r[1];
  const z=l.match(/^INTEGRITY (\S+) OK (\S+)/);if(z){assert.equal(z[2],'CANDIDATE_ONLY');assert(ms!==null);cohorts.push({id:z[1],frontier,ms,attempt:i+1});frontier=0;ms=null;}
 }
}
assert.equal(cohorts.length,28);assert.equal(new Set(cohorts.map(c=>c.id)).size,28);
const compile=s=>{const r=ts.transpileModule(s,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});assert.equal(r.diagnostics.length,0);return r.outputText;};
const decl=(a,n)=>a.statements.find(st=>(ts.isFunctionDeclaration(st)&&st.name?.text===n)||(ts.isVariableStatement(st)&&st.declarationList.declarations.some(x=>x.name.getText(a)===n)));
function build(root){
 const read=p=>fs.readFileSync(path.join(root,p),'utf8'),ast=p=>ts.createSourceFile(p,read(p),ts.ScriptTarget.Latest,true);
 const p='server/services/goals/portfolio.ts', d=ast(p),s=read(p);
 const extract=(a,names)=>names.map(n=>{const st=decl(a,n);assert(st,n);return st.getText(a).replace(/^export /,'')}).join('\n');
 const deps=extract(ast('server/services/goals/reasoning/rank.ts'),['isEstablished'])+'\n'+extract(ast('server/services/cash/volume.ts'),['contactsWithin'])+'\n'+extract(ast('server/services/cash/towardTarget.ts'),['agreedCostUnits','costedDeals'])+'\n'+extract(ast('server/services/scenario/random.ts'),['splitmix32','rotl','makeRng']);
 const names=['centreOf','heldCentreOf','sampler','drawOf','poisson','binomial','DEMAND_CACHE_WORLDS','demandCache','demandCached','drawn','demandKeyReplacer','demandWorlds','drawDemandWorlds','paymentSchedule','spreadCache','spread','INPUT_NAMES','OUTREACH_SHARES','BEHAVIOURAL_RATES','LABEL','inputEvidence','drawnFields','sampleSizeOf','needsOf','unverifiableOf','established','activityOf'];
 const start=s.indexOf('    const reach = one.channel?.perDay ?? contactsPerDay;',s.indexOf('export function evaluateGoalPortfolio'));
 const end=s.indexOf('  const problem: PortfolioProblem',start);assert(start>0&&end>start);
 const loop=s.slice(start,end);
 const bStart=s.indexOf('  const memberIds = new Set(best?.members.map',end);
 const bEnd=s.indexOf("  if (!probe && measuredRates",bStart);assert(bStart>0&&bEnd>bStart);
 const basis=s.slice(bStart,bEnd);
 const run='function run(rows,probe,best,worlds=64,seed=20261103){\n'+
 'const input={daysLeft:30,remaining:1000};const activities=[],demand=[],probeBasis=[],recipes=new Map(),memberOf=new Map(),histories=new Map(),stated=25,contactsPerDay={value:25,low:25,high:25,provenance:"EVIDENCE"},gates=[{id:"capacity",contactsPerDay:{value:60,low:60,high:60,provenance:"EVIDENCE"}},{id:"own"}];'+
 'const pricedBest=undefined,result={};const before={...counts};for(const row of rows){let {one,id,refused,heldOut,unestablished,capital,heldCapital,heldCost,cashStructure,restructureFor,stakeFunded}=row;const history=null;\n'+loop+
 basis+'\nreturn {activities,demand,basis,missing,stats:Object.fromEntries(Object.keys(counts).map(k=>[k,counts[k]-before[k]]))};}\n';
 // Instrument source helpers at function entry without changing their return behavior.
 let body=deps+'\n'+extract(d,names);
 for(const [n,k] of [['demandWorlds','worlds'],['drawDemandWorlds','misses'],['spread','spreads'],['inputEvidence','evidence']]){
  const a=ts.createSourceFile('slice.ts',body,ts.ScriptTarget.Latest,true),st=decl(a,n);assert(st?.body,n);const at=st.body.getStart(a)+1;body=body.slice(0,at)+'\ncounts.'+k+'++;\n'+body.slice(at);
 }
 // Constants from native quant evaluator; history null in causal:false reconstruction.
 // Controlled display dependency deliberately not used by any Activity.
 const pre='const counts={worlds:0,misses:0,spreads:0,evidence:0,restructure:0};const MIN_EVIDENCE_SAMPLE=20;const restructuringOf=(one,x)=>{counts.restructure++;return {...x,mechanisms:[]}};const restructureTail=r=>"; controlled display tail";';
 return new Function(compile(pre+'\n'+body+'\n'+run+'\nreturn {run,clear:()=>{demandCache.clear();demandCached=0;}};'))();
}
const a=build(base),b=build(proposed);
const fixed=(value,provenance='EVIDENCE')=>({value,low:value,high:value,provenance,source:null,note:'CONTROLLED'});
function row(i,type){
 const id='controlled-'+i,repeatable=['repeat','deposit','late','channel','gated','held'].includes(type);
 const one={index:i,repeatable,agreedValue:type==='agreed'?150:0,agreedDeals:type==='agreed'?2:0,opportunity:{id,title:id,paymentTerms:type==='agreed'?'50% upfront, balance net 14':'net 14'},price:fixed(75),daysToCash:fixed(type==='late'?45:14),respond:fixed(.25),close:fixed(.6),directCost:fixed(3.88),volume:fixed(10),population:50};
 if(type==='deposit')one.deposit={low:.5,high:.5,days:2};
 if(type==='channel')one.channel={perDay:fixed(15),resource:'ownchannel',riskGroup:'channel'};
 if(type==='gated')one.gate='own';
 if(type==='unknown')one.price={value:null,low:0,high:75,provenance:'UNKNOWN',source:null,note:'CONTROLLED'};
 return {one,id,capital:{amount:8},heldCapital:null,heldCost:null,cashStructure:null,heldOut:type==='held'?'capital held out':null,refused:type==='refused'?'owner hours insufficient':null,restructureFor:type==='held'?{kind:'CAPITAL',exposure:{low:500,high:750},limit:100}:null,unestablished:type==='unknown'?['price']:[],stakeFunded:false};
}
const best=ids=>({members:ids.map(opportunityId=>({opportunityId})),reach:.3});
const withoutStats=({stats,...x})=>x;
const failed=[];function test(n,f){try{f();console.log('PASS',n)}catch(e){failed.push(n);console.log('FAIL',n,String(e.message).split('\n')[0])}}
const fixture=['repeat','oneoff','unknown','agreed','deposit','channel','gated','held','refused','late'].map((t,i)=>row(i+1,t));
function pair(rows,selected,worlds=64){
 a.clear();b.clear();const old=a.run(rows,true,selected,worlds),next=b.run(rows,true,selected,worlds);
 assert.deepEqual(next.activities,old.activities,'exact activity worlds/evidence/gates');
 assert.equal(next.basis,old.basis);assert.deepEqual(next.missing.filter(x=>x.includes('not established')),old.missing.filter(x=>x.includes('not established')));
 return [old,next];
}
test('full demand display, evidence and activity outputs unchanged including held-out detail and timing',()=>{
 a.clear();b.clear();const old=a.run(fixture,false,best(['controlled-3'])),next=b.run(fixture,false,best(['controlled-3']));
 assert.deepEqual(withoutStats(next),withoutStats(old));assert.deepEqual(next.stats,old.stats);assert(next.demand.some(x=>x.noContactBecause));assert(next.demand.some(x=>x.restructure));assert(next.activities.some(x=>x.gated));
});
test('internal report removed without skipping any eligible activity or altering unknown basis',()=>{
 const [old,next]=pair(fixture,best(['controlled-3']));assert.equal(next.basis,'COVERAGE');assert(next.missing.some(x=>x.includes('capital held out')));assert.equal(next.demand.length,0);assert.equal(next.stats.spreads,0);assert.equal(next.stats.restructure,0);assert(next.stats.worlds<old.stats.worlds);
});
test('sample no excluded opening and skip unused share 1 for one-off/agreed cash',()=>{
 const x=fixture.filter(x=>[2,4,8,9].includes(x.one.index));const [old,next]=pair(x,best(['controlled-2','controlled-4']));assert.equal(next.basis,'PROBABILITY');assert.equal(next.activities.length,2);assert.equal(next.stats.worlds,2);assert.equal(next.stats.misses,2);assert.equal(old.stats.worlds,6);
});
test('no eligible opening remains no combination and actual unknown cannot become justified',()=>{
 const [old,next]=pair(fixture.filter(x=>x.heldOut||x.refused),null);assert.equal(next.basis,'COVERAGE');assert.equal(next.activities.length,0);assert.equal(next.stats.worlds,0);assert.equal(next.stats.spreads,0);
 const dup=[row(15,'oneoff'),{...row(16,'unknown'),id:'controlled-15'}];const [x,y]=pair(dup,best(['controlled-15']));assert.equal(y.basis,'COVERAGE');
});
test('28 real failed workflow cohort IDs, controlled mix projected capped at 24 openings, exact activity parity and counts',()=>{
 const total={old:{worlds:0,misses:0,spreads:0,evidence:0,restructure:0},next:{worlds:0,misses:0,spreads:0,evidence:0,restructure:0}};
 const types=['repeat','oneoff','unknown','agreed','deposit','channel','gated','held','refused','late'];
 for(const c of cohorts){
  const rows=Array.from({length:Math.min(c.frontier,24)},(_,i)=>row(i+1,types[(i+c.frontier)%types.length]));
  const [x,y]=pair(rows,best(rows.filter(r=>!r.refused&&!r.heldOut).slice(0,2).map(r=>r.id)));
  for(const k of Object.keys(total.old)){total.old[k]+=x.stats[k];total.next[k]+=y.stats[k];}
 }
 console.log(JSON.stringify({cohorts:cohorts.length,observedReconstructionEnvelopeMs:cohorts.reduce((s,x)=>s+x.ms,0),total,projection:'controlled activity/evidence; not production CPU or savings'}));
 assert(total.next.worlds<total.old.worlds);assert(total.next.misses<total.old.misses);assert.equal(total.next.spreads,0);assert.equal(total.next.restructure,0);assert(total.next.evidence<total.old.evidence);
});
console.log(JSON.stringify({mode,passed:5-failed.length,failed}));if(mode==='red')assert(failed.length===4);else assert.deepEqual(failed,[]);
