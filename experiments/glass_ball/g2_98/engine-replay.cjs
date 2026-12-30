'use strict';
const fs=require('fs'),ts=require('typescript'),assert=require('node:assert/strict');
const f=process.argv[2];const sf=ts.createSourceFile(f,fs.readFileSync(f,'utf8'),ts.ScriptTarget.Latest,true);
assert.equal(sf.parseDiagnostics.length,0);
const names=['reconcileEngineGaps'],constants=['MAX_OPEN_ENGINE_QUESTIONS'];
const lines=sf.statements.filter(x=>ts.isFunctionDeclaration(x)&&names.includes(x.name?.text)||ts.isVariableStatement(x)&&x.declarationList.declarations.some(d=>constants.includes(d.name.getText(sf)))).map(x=>x.getText(sf).replace(/^export /,''));
assert.equal(lines.length,2);
const src=ts.transpileModule(lines.join('\n')+'\nreturn {reconcileEngineGaps,MAX_OPEN_ENGINE_QUESTIONS};',{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});
assert.equal(src.diagnostics.length,0);
const fields=['revenueRange','directCosts','requiredCapital','timeToFirstCash','buyerVolume','conversionRates','hours'];
const key=(o,f)=>'question:'+o+':'+f;
async function run(opts) {
 const needs=opts.needs.map((n,i)=>({id:'n'+i,opportunityId:'o'+i,requestKey:key('o'+i,n.field),state:'OPEN',...n}));
 const before=needs.map(n=>({...n}));let closeCalls=[],raised=[],duplicateCalls=0,defer=0;
 const openings=opts.openings.map((n,i)=>({id:n.id??'candidate'+i,title:'CONTROLLED route',priceCents:10000,peakFundingCents:1000,createdAt:'2026-12-29',...n}));
 const dep={
 getCashMode:async()=>({state:'ACTIVE'}),listNeeds:async()=>needs.filter(n=>n.state==='OPEN').map(n=>({...n})),NEED_RESEARCHABLE_ENGINE_FIELDS:fields,
 questionKey:key,cardFact:async(o,f)=>{const n=needs.find(n=>n.opportunityId===o&&n.field===f);return n?.fact===false?null:{kind:'EVIDENCE',claimId:'clm'}},
 closeNeed:async c=>{closeCalls.push(c.needId);const n=needs.find(n=>n.id===c.needId);if(n.refuse)return {ok:false,reason:'controlled current evidence readback refused'};n.state='RESOLVED';return {ok:true,value:n}},
 listOpportunities:async()=>openings,cardFactsFor:async()=>[],diveOwnsItsQuestions:()=>false,notWorthResearching:async()=>null,cashNow:()=>new Date().toISOString(),
 cashEngineCard:({opportunity})=>({entries:opportunity.fields.map(key=>({key,label:key,task:'lookup'}))}),evidenceCard:()=>({readiness:null}),
 cashTier:({opportunity})=>({tier:'CANDIDATE',toAdvance:opportunity.fields.map(key=>({key}))}),executionPolicyForProject:async()=>null,whyNotDiving:async()=>({kind:'EPOCH_SPENT'}),
 capacityDeferralCandidates:opps=>opps,CAPACITY_DEFERRALS_PER_PASS:12,recordCapacityDeferrals:async()=>{defer++},compareQuestionCandidates:()=>0,
 raiseNeed:async x=>{const old=needs.find(n=>n.requestKey===x.requestKey&&n.state==='OPEN');if(old){duplicateCalls++;return {ok:true,value:old}}const n={id:'new'+raised.length,requestKey:x.requestKey,opportunityId:x.opportunityId,state:'OPEN'};raised.push(n);needs.push(n);return {ok:true,value:n}},
 BRAIN:'BRAIN',parseBlockerKey:x=>x};
 const api=new Function(...Object.keys(dep),src.outputText)(...Object.values(dep));
 const out=await api.reconcileEngineGaps('p');
 return {out,needs,closeCalls,raised,duplicateCalls,defer,before,open:needs.filter(n=>n.state==='OPEN').length};
}
let pass=0,fail=0;async function test(name,fn){try{await fn();pass++;console.log('PASS',name)}catch(e){fail++;console.log('FAIL',name,e.message)}}
const n=(field,refuse=true)=>({field,refuse});
(async()=>{
 for(const field of fields){
  await test(field+' 12 refused closures retain cap',async()=>{const r=await run({needs:Array.from({length:12},()=>n(field)),openings:[{fields:[field]}]});assert.equal(r.closeCalls.length,12);assert.equal(r.open,12);assert.equal(r.raised.length,0);assert.equal(r.out.length,0);assert.equal(r.defer,1)});
  await test(field+' refused closure retains existing key',async()=>{const r=await run({needs:[n(field)],openings:[{id:'o0',fields:[field]}]});assert.equal(r.open,1);assert.equal(r.duplicateCalls,0);assert.equal(r.out.length,0)});
  await test(field+' 11 refused plus one successful frees precisely one slot',async()=>{const r=await run({needs:[...Array.from({length:11},()=>n(field)),n(field,false)],openings:[{fields:[field]},{fields:[field]}]});assert.equal(r.open,12);assert.equal(r.raised.length,1);assert.equal(r.out.length,1)});
  await test(field+' genuine settlement frees key',async()=>{const r=await run({needs:[n(field,false)],openings:[{id:'o0',fields:[field]}]});assert.equal(r.raised.length,1);assert.equal(r.open,1);assert.equal(r.duplicateCalls,0)});
  await test(field+' empty fact does not settle or duplicate',async()=>{const r=await run({needs:[{...n(field),fact:false}],openings:[{id:'o0',fields:[field]}]});assert.equal(r.closeCalls.length,0);assert.equal(r.out.length,0);assert.equal(r.open,1)});
 }
 console.log(JSON.stringify({pass,fail}));if(fail)process.exitCode=1;
})().catch(e=>{console.error(e);process.exitCode=1});
