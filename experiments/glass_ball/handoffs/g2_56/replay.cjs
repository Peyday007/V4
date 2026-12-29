'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),crypto=require('node:crypto');
const {evaluateRevision,fixture,revisionDigest,contractDigest,checkRevision,financialQualification}=require('./commercial_slice.cjs');
const old=fs.readFileSync(process.env.G2_DEFECT_PATH || '../g2-native-proof-owned/evidence/defectInjection.ts');
assert.equal(crypto.createHash('sha256').update(old).digest('hex'),'2e5aa132af1060b38ac8ceb60e659ac73abf15454525e525bfeb17fbcf377533');
assert(old.toString().includes("title: 'a step scheduled before the step it depends on'"));
assert(old.toString().includes("title: 'scaling spend released by a proof day set before the step that produces the proof'"));
const ev=(f,digest=revisionDigest(f.r),r=f.r)=>evaluateRevision({revision:r,digest,contract:f.contract,model:f.model,required:null,worlds:500});
const cases=[
 ['raw exact current revision',()=>{const f=fixture();return ev(f)},'ACCEPTED'],
 ['native wrapper carries attached digest but hashes content',()=>{const f=fixture(),d=revisionDigest(f.r);return ev(f,d,{...f.r,digest:d})},'ACCEPTED'],
 ['stored metadata does not alter exact content',()=>{const f=fixture(),d=revisionDigest(f.r);return ev(f,d,{...f.r,digest:d,revisionId:'rev1',author:{kind:'APP_SESSION',id:'controlled',model:'controlled'},createdAt:'2026-11-29'})},'ACCEPTED'],
 ['different input revision content under old digest',()=>{const f=fixture(),d=revisionDigest(f.r);f.r.strategy.why='changed';return ev(f,d)},'CANDIDATE_ONLY',/digest|exact revision/],
 ['attached digest contradicts supplied exact digest',()=>{const f=fixture(),d=revisionDigest(f.r);return ev(f,d,{...f.r,digest:'stale'})},'CANDIDATE_ONLY',/digest/],
 ['old contract digest after objective content changes',()=>{const f=fixture();f.contract.terms.totalSpendCapCents=110000;return ev(f)},'CANDIDATE_ONLY',/contract|digest/],
 ['new contract objective digest with old revision',()=>{const f=fixture();f.contract.terms.totalSpendCapCents=110000;f.contract.digest=contractDigest(f.contract);return ev(f)},'CANDIDATE_ONLY',/contract|digest/],
 ['cross-goal revision cannot borrow current commercial model',()=>{const f=fixture();f.r.goalId='other';return ev(f)},'CANDIDATE_ONLY',/goal|contract/],
 ['truncated revision still has same raw digest but cannot qualify',()=>{const f=fixture();f.r.truncated=true;return ev(f)},'CANDIDATE_ONLY',/truncated/],
 ['historic ID-1 controlled scheduled work before its dependency',()=>{const f=fixture();f.r.steps.find(s=>s.id==='reach').dependsOn='collect';return ev(f)},'CANDIDATE_ONLY',/before|depends|follows/],
 ['nonexistent dependency',()=>{const f=fixture();f.r.steps.find(s=>s.id==='collect').dependsOn='absent';return ev(f)},'CANDIDATE_ONLY',/step|dependency/],
 ['same day cycle cannot pass chronology',()=>{const f=fixture();f.r.steps.push({id:'loop',kind:'OTHER',label:'controlled loop',performer:'BRAIN',day:1,costCents:0,dependsOn:'reach',evidence:[]});f.r.execution.legs[0].stepIds.push('loop');f.r.steps.find(s=>s.id==='reach').dependsOn='loop';return ev(f)},'CANDIDATE_ONLY',/depends|cycle/],
 ['collection work has no prerequisite',()=>{const f=fixture();f.r.steps.find(s=>s.id==='collect').dependsOn=null;return ev(f)},'CANDIDATE_ONLY',/follows|depend/],
 ['historic UC-4 controlled proof before producer',()=>{const f=fixture();f.r.proofDay=8;return ev(f)},'CANDIDATE_ONLY',/proof/],
 ['fractional proof cutoff',()=>{const f=fixture();f.r.proofDay=15.5;return ev(f)},'CANDIDATE_ONLY',/proof/],
 ['explicit current complete-plan check qualifies',()=>{const f=fixture(),d=revisionDigest(f.r),o=ev(f,d);const q=financialQualification({revision:{...f.r,digest:d},check:{digest:d,problems:[],trace:{collectedInWindowCents:1000000},brain:{completed:true,error:null,financial:o.financial}},targetCents:1000000,required:null});return {financial:{status:q.qualifies?'ACCEPTED':'CANDIDATE_ONLY',acceptedIds:null},gaps:q.reasons}},'ACCEPTED'],
 ['stale persisted content cannot inherit matching old check/forecast digest',()=>{const f=fixture(),d=revisionDigest(f.r),o=ev(f,d);f.r.strategy.why='changed after check';const q=financialQualification({revision:{...f.r,digest:d},check:{digest:d,problems:[],trace:{collectedInWindowCents:1000000},brain:{completed:true,error:null,financial:o.financial}},targetCents:1000000,required:null});return {financial:{status:q.qualifies?'ACCEPTED':'CANDIDATE_ONLY',acceptedIds:null},gaps:q.reasons}},'CANDIDATE_ONLY',/digest|exact revision/],
];
let passed=0,failed=[],receipts=[];
for(const [n,fn,status,match] of cases){try{const o=fn();receipts.push({n,status:o.financial.status,acceptedIds:o.financial.acceptedIds,gaps:o.gaps});assert.equal(o.financial.status,status,JSON.stringify(o.gaps));if(match)assert(o.gaps.some(x=>match.test(x)),JSON.stringify(o.gaps));if(status==='CANDIDATE_ONLY')assert.equal(o.financial.acceptedIds,null);passed++;console.log('PASS',n)}catch(e){failed.push(n);console.log('FAIL',n,e.message.slice(0,200))}}
console.log(JSON.stringify({mode:process.argv[3],passed,failed,receipts}));if(process.argv[3]==='red')assert(failed.length>=5);else assert.deepEqual(failed,[]);
