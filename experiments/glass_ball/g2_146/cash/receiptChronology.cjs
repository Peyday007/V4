'use strict';
// Controlled perturbation of the native forecast fixture, not a real sale.
const assert=require('node:assert/strict');
const {evaluateRevision,fixture,revisionDigest}=require('./commercial_slice.cjs');
function run(change) {
 const {r,contract,model}=fixture();
 const collect=r.steps.find(s=>s.id==='collect');
 const receipt=r.cash.find(c=>c.kind==='RECEIPT');
 change(r,collect,receipt);
 return evaluateRevision({revision:r,digest:revisionDigest(r),contract,model,required:null,worlds:500});
}
const base=run(()=>{});
const early=run((r,s,c)=>{c.day=9;});
const reversed=run((r,s,c)=>{c.day=16;});
const unlinkedKind=run((r,s,c)=>{r.cash.push({...c,day:1,settlesDay:1,amountCents:100000,stepId:'reach'});});
const fractional=run((r,s,c)=>{c.day=10.5;});
const laterLinked=run((r,s,c)=>{const other={...s,id:'collect-later',day:12,costCents:0};r.steps.push(other);r.execution.legs[0].stepIds.push(other.id);c.stepId=other.id;});
const laterLinkedValid=run((r,s,c)=>{const other={...s,id:'collect-later',day:12,costCents:0};r.steps.push(other);r.execution.legs[0].stepIds.push(other.id);c.stepId=other.id;c.day=12;});
const sameDay=run((r,s,c)=>{c.day=15;});
const validLater=run((r,s,c)=>{c.day=12;});
let pass=0,total=0;
function test(name,fn){total++;try{fn();pass++;console.log('PASS',name)}catch(e){console.log('FAIL',name,e.message)}}
for(const [n,x] of Object.entries({base,early,reversed,unlinkedKind,fractional,laterLinked,laterLinkedValid,sameDay,validLater})) console.log(n,x.financial.status,JSON.stringify(x.gaps));
const chrono=x=>x.gaps.some(g=>/receipt.*collection step.*settlement|receipt chronology/i.test(g));
test('native prepayment before delivery remains admissible',()=>assert.equal(chrono(base),false));
test('receipt cannot be collected before the linked collection step',()=>{assert.equal(early.financial.status,'CANDIDATE_ONLY');assert.ok(chrono(early));});
test('bank settlement cannot precede the receipt',()=>{assert.equal(reversed.financial.status,'CANDIDATE_ONLY');assert.ok(chrono(reversed));});
test('receipt attached to reach is not a collection',()=>{assert.equal(unlinkedKind.financial.status,'CANDIDATE_ONLY');assert.ok(chrono(unlinkedKind));});
test('fractional receipt day is outside integer schedule',()=>{assert.equal(fractional.financial.status,'CANDIDATE_ONLY');assert.ok(chrono(fractional));});
test('earlier unrelated collection cannot legitimize receipt linked to a later collection',()=>{assert.equal(laterLinked.financial.status,'CANDIDATE_ONLY');assert.ok(chrono(laterLinked));});
test('receipt on the actual later collection day remains admissible',()=>{assert.equal(laterLinkedValid.financial.status,'ACCEPTED');assert.equal(chrono(laterLinkedValid),false);});
test('same-day receipt and bank settlement remains admissible',()=>assert.equal(chrono(sameDay),false));
test('receipt recorded after collection but before bank remains admissible',()=>assert.equal(chrono(validLater),false));
console.log('RESULT',pass+'/'+total);if(pass!==total)process.exitCode=1;
