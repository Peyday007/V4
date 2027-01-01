'use strict';
// Controlled diagnostic inputs derived from the existing exact native fixture. No live business effect.
const assert=require('node:assert/strict');
const {evaluateRevision,fixture,revisionDigest,contractDigest,checkRevision,cashTrace}=require('./commercial_slice.cjs');
function run({sameDayDelivery=true, exposure=15000, deployable=15000, unrelatedFee=false, deliveryAsFee=false}={}) {
 const {r,contract,model}=fixture();
 if(sameDayDelivery) {
   r.steps.find(s=>s.id==='deliver').day=15;
   r.steps.find(s=>s.id==='deliver').dependsOn='reach';
   r.steps.find(s=>s.id==='collect').day=15;
   r.steps.find(s=>s.id==='collect').dependsOn='deliver';
   r.execution.legs[0].deliveryDay=15;
   r.cash.find(c=>c.stepId==='deliver').day=15;
   r.cash.find(c=>c.kind==='RECEIPT').day=15;
   model.legs[0].operationalScope.deliveryWithinDays=5;
   model.legs[0].model.opportunity.paymentTerms='payment after completed delivery';
 }
 if(unrelatedFee){
    const original=r.steps.find(s=>s.id==='collect');
    const other={...original,id:'collect-other',day:15};
    original.costCents=0; r.steps.push(other);
    r.execution.legs[0].stepIds.push(other.id);
    r.cash.find(c=>c.kind==='FEE').stepId=other.id;
 }
 if(deliveryAsFee)r.cash.find(c=>c.stepId==='deliver').kind='FEE';
 contract.terms.exposureCapCents=exposure;
 contract.terms.preProofSpendCapCents=60000;
 model.actualFinancial={projectId:'controlled-project',currency:'USD',remainingCents:1_000_000,deployableCents:deployable};
 contract.digest=contractDigest(contract);r.contractDigest=contract.digest;
 const trace=cashTrace(r,contract.terms);
 const forecast=evaluateRevision({revision:r,digest:revisionDigest(r),contract,model,required:null,worlds:500});
 const checks=checkRevision(contract,r,null,'2026-11-29').filter(x=>['EXPOSURE_OVER','CASH_SHORTFALL'].includes(x.code));
 return {trace,status:forecast.financial.status,identity:forecast.modelIdentity,gaps:forecast.gaps,checks};
}
const actualOnly=run({exposure:100000});const limitOnly=run({deployable:100000});const both=run();
const exact=run({exposure:30000,deployable:30000});const after=run({sameDayDelivery:false});
const unrelated=run({exposure:30000,deployable:30000,unrelatedFee:true});
const deliverFee=run({deliveryAsFee:true});
const cases={both,actualOnly,limitOnly,exact,after,unrelated,deliverFee};
for(const [k,v] of Object.entries(cases)){console.log(k,JSON.stringify({status:v.status,identity:v.identity,maxExposureCents:v.trace.maxExposureCents,minCashCents:v.trace.minCashCents,gaps:v.gaps,checks:v.checks.map(x=>x.code)}));}
let count=0,passes=0;function test(name,fn){count++;try{fn();passes++;console.log('PASS',name)}catch(e){console.log('FAIL',name,e.message)}}
const blocked=x=>assert.equal(x.status,'CANDIDATE_ONLY');
test('delivery before first same-day bank settlement needs $300 not $100',()=>{assert.equal(both.trace.maxExposureCents,30000);assert.equal(both.trace.minCashCents,-15000);blocked(both);assert.ok(both.checks.some(x=>x.code==='CASH_SHORTFALL'));assert.ok(both.checks.some(x=>x.code==='EXPOSURE_OVER'))});
test('actual deployable $150 alone prevents financing delivery before receipt',()=>{blocked(actualOnly);assert.ok(actualOnly.gaps.some(x=>x.includes('deployable')));});
test('owner exposure $150 alone prevents financing delivery before receipt',()=>{blocked(limitOnly);assert.ok(limitOnly.gaps.some(x=>x.includes('exposure')));});
test('matched same-day collection fee is withheld, $300 exact funding accepted',()=>{assert.equal(exact.trace.maxExposureCents,30000);assert.equal(exact.trace.minCashCents,0);assert.equal(exact.status,'ACCEPTED');assert.equal(exact.trace.netCents,940000);assert.equal(exact.trace.collectedInWindowCents,1000000);});
test('known prior day bank receipt can still fund later delivery',()=>{assert.equal(after.trace.maxExposureCents,10000);assert.equal(after.status,'ACCEPTED');});
test('same-day fee attached to a collection step without its own receipt needs reserve',()=>{assert.equal(unrelated.trace.maxExposureCents,60000);blocked(unrelated);});
test('delivery cost labeled FEE does not become collection fee',()=>{assert.equal(deliverFee.trace.maxExposureCents,30000);blocked(deliverFee);});
console.log('RESULT',passes+'/'+count);if(passes!==count)process.exitCode=1;
