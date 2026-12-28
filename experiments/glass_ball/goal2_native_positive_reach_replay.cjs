'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),crypto=require('node:crypto');
const {evaluateRevision,fixture,fixed,revisionDigest,financialQualification,meetsRequirement}=require('./goal2_native_positive_reach_slice.cjs');
const audit=fs.readFileSync(process.env.G2_AUDIT_PATH || '../g2-native-pathway-owned/audit.md');
assert.equal(crypto.createHash('sha256').update(audit).digest('hex'),'7cfe97f50ce85c3bdfcd1bc135e1a203a89b20ea62551f1a83ce4681a2969ccf');
assert(audit.toString().includes('eligible for deposit 14 days after a sale'));
const ev=(f,required=null)=>evaluateRevision({revision:f.r,digest:revisionDigest(f.r),contract:f.contract,model:f.model,required,worlds:500});
const qualification=(f,e)=>financialQualification({revision:{...f.r,digest:revisionDigest(f.r)},check:{digest:revisionDigest(f.r),problems:[],trace:{collectedInWindowCents:1_000_000},brain:{completed:true,error:null,financial:e.financial}},targetCents:1_000_000,required:null});
let passed=0,failed=[];const receipts=[];
function test(n,fn){try{fn();passed++;console.log('PASS',n)}catch(e){failed.push(n);console.log('FAIL',n,String(e.message).split('\n')[0])}}
function negative(n,apply){
 test(n,()=>{const f=fixture();apply(f);const e=ev(f);receipts.push({n,status:e.financial.status,prob:e.financial.probability,raw:e.legs[0]?.deals,bank:e.legs[0]?.bankEligibleDeals,gaps:e.gaps});assert.equal(e.financial.probability?.lowerBound,0);assert.equal(e.financial.status,'CANDIDATE_ONLY');assert.equal(e.financial.acceptedIds,null);assert(e.gaps.some(g=>/positive.*lower bound/.test(g)));assert(!qualification(f,e).qualifies);});
}
negative('historical audit payout 14 days (controlled fixture) against five-day bank schedule',f=>{f.model.legs[0].model.daysToCash=fixed(14)});
negative('insufficient contacts cannot establish ten orders',f=>{f.r.execution.legs[0].contactsPerDay=1});
negative('no credible completed-order success lower bound',f=>{f.model.legs[0].executionSuccess.samples=f.model.legs[0].executionSuccess.samples.map(()=>0)});
test('late raw sales remain visible separately from zero bank-eligible orders',()=>{
 const f=fixture();f.model.legs[0].model.daysToCash=fixed(14);const e=ev(f);
 assert.equal(e.legs[0].deals.p90,10);assert.deepEqual(e.legs[0].bankEligibleDeals,{p10:0,p50:0,p90:0});assert.equal(e.legs[0].completionScope,'CONDITIONAL_FORECAST_NOT_OBSERVATION');
 assert.deepEqual(e.committeeInput.evidence.legs[0].demand.bankEligibleDeals,e.legs[0].bankEligibleDeals);
});
test('valid scoped fixture still passes under explicit and absent likelihood requirements',()=>{
 const f=fixture();for(const required of [null,.9]){const e=ev(f,required);assert.equal(e.financial.status,'ACCEPTED');assert(e.financial.probability.lowerBound>.9);assert.deepEqual(e.legs[0].bankEligibleDeals,{p10:10,p50:10,p90:10});assert(qualification(f,e).qualifies)}
});
test('no imported likelihood threshold: arbitrarily small positive finite bound is permitted; zero, missing and invalid are not',()=>{
 assert(meetsRequirement(.0001,null));assert(meetsRequirement(.0001,0));assert(!meetsRequirement(.0001,.9));
 for(const p of [0,null,undefined,NaN,Infinity,-.1,1.01])assert(!meetsRequirement(p,null),String(p));
 assert(!meetsRequirement(.9,NaN));assert(!meetsRequirement(.9,-.5));
});
test('stale accepted zero-bound check cannot qualify even with planned $10k cash and exact IDs',()=>{
 const f=fixture(),e=ev(f);e.financial.probability.value=0;e.financial.probability.lowerBound=0;assert.equal(e.financial.status,'ACCEPTED');assert(!qualification(f,e).qualifies);
});
test('stale accepted genuinely positive small bound still qualifies without imported threshold',()=>{
 const f=fixture(),e=ev(f);e.financial.probability.value=.0001;e.financial.probability.lowerBound=.0001;assert(qualification(f,e).qualifies);
});
test('explicit likelihood threshold is unchanged',()=>{const f=fixture();const e=ev(f,.99);assert.equal(e.financial.status,'CANDIDATE_ONLY');assert(e.gaps.some(x=>x.includes('below')));});
test('invalid joint operational samples cannot qualify',()=>{const f=fixture();f.model.legs[0].executionSuccess.samples=f.model.legs[0].executionSuccess.samples.map(()=>1.1);assert.equal(ev(f).financial.status,'CANDIDATE_ONLY');});
console.log(JSON.stringify({mode:process.argv[3],passed,failed,receipts}));
if(process.argv[3]==='red')assert(failed.length>=7);else assert.deepEqual(failed,[]);
