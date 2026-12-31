'use strict';
// Controlled adversarial two-leg extension of existing native fixture.
const assert=require('node:assert/strict');
const {evaluateRevision,fixture,fixed,revisionDigest,contractDigest}=require('./commercial_slice.cjs');
function run(a,b,shared=0) {
 const {r,contract,model}=fixture(),leg=r.execution.legs[0],m=model.legs[0];
 const l2=structuredClone(leg);l2.opportunityId='o2';l2.stepIds=l2.stepIds.map(x=>x+'2');
 const m2=structuredClone(m);m2.model.opportunity.id='o2';m2.model.opportunity.title='Controlled second service';m2.model.opportunity.payer='Controlled separate payer population';
 for(const x of [m,m2]){x.capacity.ownerHoursPerOrder=1;x.model.hours=fixed(1);}
 r.strategy.opportunityIds.push('o2');r.chain.push({opportunityId:'o2',missing:[]});
 r.steps.push(...r.steps.map(s=>({...structuredClone(s),id:s.id+'2',dependsOn:s.dependsOn?s.dependsOn+'2':null})));
 r.cash.push(...r.cash.map(c=>({...structuredClone(c),stepId:c.stepId+'2'})));
 for(const [id,hours] of [['deliver',a],['deliver2',b]]){const s=r.steps.find(s=>s.id===id);s.performer='OWNER';s.ownerHours=hours;}
 if(shared)r.steps.push({id:'shared',kind:'OTHER',label:'shared owner work',performer:'OWNER',day:20,ownerHours:shared,costCents:0,dependsOn:null,evidence:[]});
 r.execution.legs.push(l2);model.legs.push(m2);model.contactsPerDay=400;
 Object.assign(contract.terms,{targetCents:2_000_000,totalSpendCapCents:200_000,preProofSpendCapCents:100_000,exposureCapCents:200_000,ownerHoursPerWeek:20,ownerPhysicalWork:'ALLOWED'});
 contract.digest=contractDigest(contract);r.contractDigest=contract.digest;
 return evaluateRevision({revision:r,digest:revisionDigest(r),contract,model,required:null,worlds:500});
}
let total=0,pass=0;function test(name,fn){total++;try{fn();pass++;console.log('PASS',name)}catch(e){console.log('FAIL',name,e.message)}}
const shortage=run(5,5),enough=run(10,10),shared=run(0,0,10),sharedEnough=run(0,0,20),misallocated=run(20,0),balancedShared=run(10,0,10);
for(const [name,e] of Object.entries({shortage,enough,shared,sharedEnough,misallocated,balancedShared}))console.log(name,e.financial.status,JSON.stringify(e.gaps));
const hoursGap=e=>e.grounds.some(g=>g.basis==='ADVERSE_EVIDENCE'&&/owner work.*required hours|combined.*owner hours/.test(g.detail));
test('two legs each need 10 hours; 10 total is insufficient',()=>{assert.equal(shortage.financial.status,'CANDIDATE_ONLY');assert.ok(hoursGap(shortage))});
test('20 total hours remain admissible at scope gate',()=>assert.equal(hoursGap(enough),false));
test('shared owner work cannot be double-counted',()=>assert.ok(hoursGap(shared)));
test('sufficient shared owner work remains admissible at scope gate',()=>assert.equal(hoursGap(sharedEnough),false));
test('surplus attached to a different leg cannot pay another leg requirement',()=>assert.ok(hoursGap(misallocated)));
test('unallocated shared hours can cover the remaining explicit deficit',()=>assert.equal(hoursGap(balancedShared),false));
console.log('RESULT',pass+'/'+total);if(pass!==total)process.exitCode=1;
