'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),crypto=require('node:crypto');
const {evaluateRevision,fixture,revisionDigest,contractDigest,checkRevision}=require('./commercial_slice.cjs');
const audit=fs.readFileSync(process.env.G2_AUDIT_PATH || '../g2-native-pathway-owned/audit.md');
assert.equal(crypto.createHash('sha256').update(audit).digest('hex'),'7cfe97f50ce85c3bdfcd1bc135e1a203a89b20ea62551f1a83ce4681a2969ccf');
assert(audit.toString().includes('Outreach and payment costs are omitted.'));
const e=f=>{f.contract.digest=contractDigest(f.contract);f.r.contractDigest=f.contract.digest;return evaluateRevision({revision:f.r,digest:revisionDigest(f.r),contract:f.contract,model:f.model,required:null,worlds:500})};
const cash=(f,id)=>f.r.cash.find(c=>c.stepId===id&&['SPEND','FEE'].includes(c.kind));
const drop=(f,id)=>{f.r.cash=f.r.cash.filter(c=>c!==cash(f,id));return f};
const tests=[
 ['baseline positive',()=>fixture(),'ACCEPTED'],
 ['actual Nov23 outreach cost omitted from cash (controlled variant)',()=>drop(fixture(),'reach'),'CANDIDATE_ONLY',/outflow|omitted|cost/i],
 ['actual Nov23 payment fee omitted from cash (controlled variant)',()=>drop(fixture(),'collect'),'CANDIDATE_ONLY',/outflow|omitted|cost/i],
 ['delivery expense disappears despite declared reserve',()=>drop(fixture(),'deliver'),'CANDIDATE_ONLY',/outflow|omitted|cost/i],
 ['unlinked cash expense accepted independently',()=>{const f=fixture();delete cash(f,'reach').stepId;return f},'CANDIDATE_ONLY',/outflow|step/i],
 ['wrong linked step expense',()=>{const f=fixture();cash(f,'reach').stepId='absent';return f},'CANDIDATE_ONLY',/outflow|step/i],
 ['duplicate expense below total cap is still inconsistent',()=>{const f=fixture();f.r.cash.push({...cash(f,'reach')});return f},'CANDIDATE_ONLY',/outflow|cost/i],
 ['one cent omitted from declared expense',()=>{const f=fixture();cash(f,'reach').amountCents--;return f},'CANDIDATE_ONLY',/outflow|cost/i],
 ['expense one day after the goal window',()=>{const f=fixture();cash(f,'deliver').day=31;return f},'CANDIDATE_ONLY',/window|deadline/i],
 ['delivery expense postponed beyond delivery without terms',()=>{const f=fixture();cash(f,'deliver').day=25;return f},'CANDIDATE_ONLY',/defer|payment terms|expense/i],
 ['processor fee postponed beyond bank without terms',()=>{const f=fixture();cash(f,'collect').day=25;return f},'CANDIDATE_ONLY',/defer|payment terms|fee/i],
 ['extra REACH step after allocated contact window',()=>{const f=fixture();f.r.steps.push({id:'late',kind:'REACH',label:'late contacts',performer:'BRAIN',day:11,costCents:0,dependsOn:'reach',evidence:[]});f.r.execution.legs[0].stepIds.push('late');return f},'CANDIDATE_ONLY',/reach|contact/i],
 ['split genuine expense reconciles exactly',()=>{const f=fixture(),c=cash(f,'reach');c.amountCents=5000;f.r.cash.push({...c,label:'second actual cost'});return f},'ACCEPTED'],
 ['valid extra reach at contact window boundary',()=>{const f=fixture();f.r.steps.push({id:'last',kind:'REACH',label:'last contacts',performer:'BRAIN',day:10,costCents:0,dependsOn:'reach',evidence:[]});f.r.execution.legs[0].stepIds.push('last');return f},'ACCEPTED'],
];
let passed=0,failed=[],receipts=[];
for(const [n,make,status,match] of tests){try{const f=make(),o=e(f),structural=checkRevision(f.contract,f.r,null,'2026-11-29').filter(x=>['CASH_UNLINKED','STEP_COST_UNRECONCILED','SCHEDULE_CONFLICT'].includes(x.code));receipts.push({n,status:o.financial.status,acceptedIds:o.financial.acceptedIds,gaps:o.gaps,structural});assert.equal(o.financial.status,status,JSON.stringify(o.gaps));if(match)assert(o.gaps.some(x=>match.test(x)),JSON.stringify(o.gaps));if(status==='CANDIDATE_ONLY')assert.equal(o.financial.acceptedIds,null);passed++;console.log('PASS',n)}catch(e){failed.push(n);console.log('FAIL',n,e.message.slice(0,200))}}
console.log(JSON.stringify({mode:process.argv[3],passed,failed,receipts}));if(process.argv[3]==='red')assert(failed.length>=5);else assert.deepEqual(failed,[]);
