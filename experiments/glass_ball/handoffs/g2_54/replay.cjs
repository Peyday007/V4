'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),crypto=require('node:crypto');
const {evaluateRevision,fixture,revisionDigest,contractDigest}=require('./commercial_slice.cjs');
const audit=fs.readFileSync(process.env.G2_AUDIT_PATH || '../g2-native-pathway-owned/audit.md');
assert.equal(crypto.createHash('sha256').update(audit).digest('hex'),'7cfe97f50ce85c3bdfcd1bc135e1a203a89b20ea62551f1a83ce4681a2969ccf');
assert(audit.toString().includes('pay[s] in arrears'));
assert(audit.toString().includes('nothing settles until the offer (step 8) shows they will pay in advance'));
const ev=f=>{f.contract.digest=contractDigest(f.contract);f.r.contractDigest=f.contract.digest;return evaluateRevision({revision:f.r,digest:revisionDigest(f.r),contract:f.contract,model:f.model,required:null,worlds:500})};
const modelOf=f=>f.model.legs[0].model, leg=f=>f.r.execution.legs[0], receipt=f=>f.r.cash.find(c=>c.kind==='RECEIPT');
function terms(t){const f=fixture();modelOf(f).opportunity.paymentTerms=t;return f;}
function after(t,bank=25){
 const f=terms(t),r=f.r,l=leg(f);l.settlesDay=bank;
 const collect=r.steps.find(s=>s.id==='collect'),deliver=r.steps.find(s=>s.id==='deliver');
 collect.day=20;collect.dependsOn='deliver';deliver.dependsOn='reach';receipt(f).day=20;receipt(f).settlesDay=bank;
 r.cash.find(s=>s.kind==='FEE').day=bank;r.proofDay=bank;
 f.contract.terms.preProofSpendCapCents=100000;
 f.model.legs[0].operationalScope.paymentWithinDays=bank-l.lastContactDay;
 return f;
}
function split(early){
 const f=terms('50% deposit, balance on delivery'),r=f.r,l=leg(f);
 l.settlesDay=25;r.proofDay=25;f.contract.terms.preProofSpendCapCents=100000;f.model.legs[0].operationalScope.paymentWithinDays=15;
 receipt(f).amountCents=early;receipt(f).settlesDay=25;
 r.steps.push({id:'balance',kind:'COLLECT',label:'collect balance on delivery',performer:'BRAIN',day:20,costCents:0,dependsOn:'deliver',evidence:[]});
 l.stepIds.push('balance');r.cash.push({day:20,kind:'RECEIPT',amountCents:1000000-early,settlesDay:25,label:'balance bank',stepId:'balance'});
 r.cash.find(x=>x.kind==='FEE').day=25;
 return f;
}
const tests=[
 ['positive controlled exact prepaid schedule',()=>fixture(),'ACCEPTED'],
 ['actual Nov23 arrears versus proposed prepay contradiction (controlled terms variant)',()=>terms('in arrears'),'CANDIDATE_ONLY',/payment terms|arrears/i],
 ['no stated terms do not establish any advance collection',()=>terms(null),'CANDIDATE_ONLY',/payment terms|prepayment/i],
 ['unquantified deposit does not establish full prepayment',()=>terms('deposit required'),'CANDIDATE_ONLY',/payment terms|prepayment/i],
 ['partial deposit does not establish full prepayment',()=>terms('50% deposit, balance on delivery'),'CANDIDATE_ONLY',/payment terms|prepayment/i],
 ['explicit absence of prepayment is not prepaid',()=>terms('no prepayment required'),'CANDIDATE_ONLY',/payment terms|prepayment/i],
 ['optional advance is not guaranteed',()=>terms('prepayment optional'),'CANDIDATE_ONLY',/payment terms|prepayment/i],
 ['invalid upfront percentage cannot default to full',()=>terms('150% upfront'),'CANDIDATE_ONLY',/payment terms|prepayment/i],
 ['linked collection on day 10 cannot receive its money on day 8',()=>{const f=fixture();receipt(f).day=8;return f},'CANDIDATE_ONLY',/linked collection|collection step/i],
 ['missing explicit bank day even when receipt date equals planned bank day',()=>{const f=fixture();receipt(f).day=15;delete receipt(f).settlesDay;return f},'CANDIDATE_ONLY',/bank date|bank day|settlement/i],
 ['after-delivery receipt with net 14 terms cannot assume five-day bank settlement',()=>after('net 14',25),'CANDIDATE_ONLY',/payment terms|net 14/i],
 ['after-delivery receipt on delivery terms, explicit later bank day',()=>after('on delivery'),'ACCEPTED'],
 ['after-delivery unknown prepayment terms never receives ahead of delivery',()=>after(null),'ACCEPTED'],
 ['explicit 50 percent advance and balance on delivery, lump bank schedule',()=>split(500000),'ACCEPTED'],
 ['one cent beyond the stated 50 percent advance must not finance the plan',()=>split(500001),'CANDIDATE_ONLY',/payment terms|prepayment/i],
 ['competitive award cannot masquerade as repeatable direct orders',()=>{const f=fixture();modelOf(f).competitiveAward=true;return f},'CANDIDATE_ONLY',/competitive award|award/i],
];
let passed=0,failed=[],receipts=[];
for(const [n,make,status,match] of tests){try{const e=ev(make());receipts.push({n,status:e.financial.status,lowerBound:e.financial.probability?.lowerBound,acceptedIds:e.financial.acceptedIds,gaps:e.gaps});assert.equal(e.financial.status,status,JSON.stringify(e.gaps));if(match)assert(e.gaps.some(x=>match.test(x)),JSON.stringify(e.gaps));if(status==='CANDIDATE_ONLY')assert.equal(e.financial.acceptedIds,null);passed++;console.log('PASS',n)}catch(e){failed.push(n);console.log('FAIL',n,String(e.message).slice(0,400))}}
console.log(JSON.stringify({mode:process.argv[3],passed,failed,receipts}));if(process.argv[3]==='red')assert(failed.length>=5);else assert.deepEqual(failed,[]);
