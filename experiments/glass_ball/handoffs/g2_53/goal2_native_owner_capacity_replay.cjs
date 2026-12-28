'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),crypto=require('node:crypto');
const {evaluateRevision,fixture,fixed,revisionDigest,contractDigest}=require('./commercial_slice.cjs');
const audit=fs.readFileSync(process.env.G2_AUDIT_PATH || '../g2-native-pathway-owned/audit.md');
assert.equal(crypto.createHash('sha256').update(audit).digest('hex'),'7cfe97f50ce85c3bdfcd1bc135e1a203a89b20ea62551f1a83ce4681a2969ccf');
assert(audit.toString().includes('against the 0 owner hours allowed'));
assert(audit.toString().includes('Handling about 90 interested replies and 22 deliveries: about 10–20 hours'));
const ev=f=>{f.contract.digest=contractDigest(f.contract);f.r.contractDigest=f.contract.digest;return evaluateRevision({revision:f.r,digest:revisionDigest(f.r),contract:f.contract,model:f.model,required:null,worlds:500})};
function owner(f,id,hours,day,leg){f.r.steps.push({id,kind:'OTHER',label:'controlled owner handling',performer:'OWNER',ownerHours:hours,day,costCents:0,dependsOn:null,evidence:[]});if(leg!=null)f.r.execution.legs[leg].stepIds.push(id);}
function twice(){
 const f=fixture(), r=f.r;
 const l=structuredClone(r.execution.legs[0]);l.opportunityId='o2';l.stepIds=l.stepIds.map(x=>x+'2');
 r.steps.push(...r.steps.map(s=>({...s,id:s.id+'2',dependsOn:s.dependsOn?s.dependsOn+'2':null})));
 r.cash.push(...r.cash.map(c=>({...c,stepId:c.stepId+'2'})));
 r.execution.legs.push(l);r.strategy.opportunityIds.push('o2');r.chain.push({opportunityId:'o2',missing:[]});
 const b=structuredClone(f.model.legs[0]);b.model.opportunity.id='o2';b.model.opportunity.title='Other scoped controlled service';f.model.legs.push(b);
 f.model.contactsPerDay=400;
 Object.assign(f.contract.terms,{targetCents:2_000_000,totalSpendCapCents:300_000,preProofSpendCapCents:150_000,exposureCapCents:300_000,ownerHoursPerWeek:30});
 return f;
}
function need(f,n=.5){for(const b of f.model.legs){b.capacity.ownerHoursPerOrder=n;b.model.hours=fixed(n)}}
let passed=0,failed=[],receipts=[];
function test(n,make,expected,match){try{
 const f=make(),e=ev(f);receipts.push({n,status:e.financial.status,gaps:e.gaps,lowerBound:e.financial.probability?.lowerBound,acceptedIds:e.financial.acceptedIds});
 assert.equal(e.financial.status,expected,JSON.stringify(e.gaps));if(match)assert(e.gaps.some(x=>match.test(x)),JSON.stringify(e.gaps));if(expected==='CANDIDATE_ONLY')assert.equal(e.financial.acceptedIds,null);
 passed++;console.log('PASS',n)
 }catch(e){failed.push(n);console.log('FAIL',n,String(e.message).slice(0,350))}
}
test('controlled two-leg positive distinct allocated owner hours',()=>{const f=twice();need(f);owner(f,'a',5,12,0);owner(f,'b',5,12,1);return f},'ACCEPTED');
test('same five owner hours claimed twice across two distinct legs',()=>{const f=twice();need(f);owner(f,'a',5,12,0);return f},'CANDIDATE_ONLY',/o2:.*hours/);
test('unallocated shared setup cannot count as every leg order handling',()=>{const f=twice();need(f);owner(f,'setup',10,1,null);return f},'CANDIDATE_ONLY',/hours/);
test('owner work after delivery cannot establish prior order fulfillment',()=>{const f=twice();need(f);owner(f,'a',5,25,0);owner(f,'b',5,12,1);return f},'CANDIDATE_ONLY',/o:.*hours/);
test('zero owner hours contract from actual Nov23 audit cannot support owner handling',()=>{const f=twice();need(f);owner(f,'a',5,12,0);owner(f,'b',5,12,1);f.contract.terms.ownerHoursPerWeek=0;return f},'CANDIDATE_ONLY',/owner.*week|weekly|owner hours over the window/i);
test('shared setup counts once toward weekly cap, not silently excluded',()=>{const f=twice();need(f);owner(f,'a',5,12,0);owner(f,'b',5,12,1);owner(f,'setup',2,12,null);f.contract.terms.ownerHoursPerWeek=11;return f},'CANDIDATE_ONLY',/owner.*week|weekly|owner hours over the window/i);
test('unknown owner duration cannot count as zero',()=>{const f=twice();need(f,0);owner(f,'unknown',null,12,0);return f},'CANDIDATE_ONLY',/owner.*hours/i);
test('unknown owner availability cannot establish an exact financial forecast',()=>{const f=twice();need(f);owner(f,'a',5,12,0);owner(f,'b',5,12,1);f.contract.terms.ownerHoursPerWeek=null;return f},'CANDIDATE_ONLY',/availability/);
test('total partial-week allowance still binds even where each week fits',()=>{const f=twice();need(f,0);f.contract.terms.ownerHoursPerWeek=10;for(const day of [1,8,15,22,29])owner(f,'setup'+day,9,day,null);return f},'CANDIDATE_ONLY',/owner hours over the window/);
test('a duplicated owner step ID cannot manufacture unique allocation',()=>{const f=twice();need(f);owner(f,'a',2.5,12,0);owner(f,'a',2.5,12,null);owner(f,'b',5,12,1);return f},'CANDIDATE_ONLY',/duplicate step identities/);
test('valid zero-hour separate legs',()=>twice(),'ACCEPTED');
test('valid single-leg no owner required',()=>fixture(),'ACCEPTED');
test('valid leg allocation with weekly cap exactly met',()=>{const f=twice();need(f);owner(f,'a',5,12,0);owner(f,'b',5,12,1);f.contract.terms.ownerHoursPerWeek=10;return f},'ACCEPTED');
console.log(JSON.stringify({mode:process.argv[3],passed,failed,receipts}));
if(process.argv[3]==='red')assert(failed.length>=5);else assert.deepEqual(failed,[]);
