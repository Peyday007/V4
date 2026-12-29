'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),crypto=require('node:crypto');
const {evaluateRevision,fixture,revisionDigest,financialQualification}=require('./commercial_slice.cjs');
const trace=fs.readFileSync(process.env.G2_TRACE_PATH || '../g2-native-dec28-524128-owned/evidence/goals.txt','utf8');
assert.equal(crypto.createHash('sha256').update(trace).digest('hex'),'50e5759664abf9afcc83a756eaebcf6bfecceccc737472a879fcebd2b3db1d95');
const observed=[...trace.matchAll(/^INTEGRITY (wst_\w+) OK (\S+) reach (.*)$/gm)].map(x=>({id:x[1],status:x[2],reach:x[3]}));
assert.equal(observed.length,12);assert(observed.every(x=>x.status==='CANDIDATE_ONLY'));assert(trace.includes('GOALS: FAILED the SSH session did not end within 27m'));
const old=fs.readFileSync(process.env.G2_DEFECT_PATH || '../g2-native-proof-owned/evidence/defectInjection.ts','utf8');
assert.equal(crypto.createHash('sha256').update(old).digest('hex'),'2e5aa132af1060b38ac8ceb60e659ac73abf15454525e525bfeb17fbcf377533');
assert(old.includes('a success probability the owner never asked for, imported and self-certified as calibrated'));
function fresh(changeR){const f=fixture();changeR?.(f.r);const digest=revisionDigest(f.r),e=evaluateRevision({revision:f.r,digest,contract:f.contract,model:f.model,required:null,worlds:500});assert.equal(e.financial.status,'ACCEPTED',JSON.stringify(e.gaps));return {revision:{...f.r,digest},check:{digest,problems:[],trace:{collectedInWindowCents:1000000},brain:{completed:true,error:null,financial:e.financial,revisionEvaluation:{gaps:[],grounds:[]}}},targetCents:1000000,required:null}}
function run(change,changeR){const x=fresh(changeR);change?.(x);return financialQualification(x)}
const cases=[
 ['exact evidenced scheduled plan positive',()=>run(),true],
 ['numeric likelihood positive control',()=>run(x=>{x.required=.8}),true],
 ['goal already attained is not an evaluated proposed revision',()=>run(x=>{x.check.brain.financial={status:'ACCEPTED',required:null,probability:{value:1,lowerBound:1,basis:'TARGET_MET',sample:1},acceptedIds:[],revisionForecast:null}}),false,/goal.*target|ledger|already.*met/i],
 ['old goal-level target-met receipt cannot certify a specified revision even with attached ids',()=>run(x=>{x.check.brain.financial.probability={value:1,lowerBound:1,basis:'TARGET_MET',sample:1};x.check.brain.financial.acceptedIds=['o']}),false,/goal.*target|ledger|already.*met/i],
 ['NaN cash trace cannot establish target',()=>run(x=>{x.check.trace.collectedInWindowCents=NaN}),false,/cash|minor units/i],
 ['infinite cash trace cannot establish target',()=>run(x=>{x.check.trace.collectedInWindowCents=Infinity}),false,/cash|minor units/i],
 ['fractional minor units in recorded cash cannot establish target',()=>run(x=>{x.check.trace.collectedInWindowCents=1000000.5}),false,/cash|minor units/i],
 ['malformed numeric target is not an unset target',()=>run(x=>{x.targetCents=NaN}),false,/target/i],
 ['missing chain row cannot certify a selected opening',()=>run(null,r=>{r.chain=[]}),false,/chain/i],
 ['duplicate chain witness for selected opening is ambiguous',()=>run(null,r=>{r.chain.push({...r.chain[0]})}),false,/chain/i],
 ['accepted ids cannot repeat',()=>run(x=>{x.check.brain.financial.acceptedIds=['o','o']}),false,/accepted|opening/i],
 ['fractional sample cannot certify reach',()=>run(x=>{x.check.brain.financial.probability.sample=100.5}),false,/sample/i],
 ['contradictory recorded evaluation gap still holds accepted summary',()=>run(x=>{x.check.brain.revisionEvaluation.gaps=['controlled delivery scope missing']}),false,/delivery scope missing/i],
 ['missing whole plan binding still blocked',()=>run(x=>{x.check.brain.financial.revisionForecast=null}),false,/exact revision|whole plan/i],
 ['genuine forecast gap still blocked',()=>run(x=>{x.check.brain.financial.gaps=['controlled unverified acquisition']}),false,/unverified acquisition/i],
 ['actual reach labels remain candidate-only (status projection; no original private revision or financial forecast)',()=>{const x=fresh();for(const o of observed){x.check.brain.financial={...x.check.brain.financial,status:o.status,probability:o.reach==='n/a'?null:{value:parseFloat(o.reach)/100,lowerBound:parseFloat(o.reach)/100,basis:'EVIDENCED_PORTFOLIO',sample:100},acceptedIds:null};assert.equal(financialQualification(x).qualifies,false,o.id)}return {qualifies:false,reasons:[]}},false]
];
let passed=0,failed=[],receipts=[];for(const [name,go,want,pattern] of cases){try{const q=go();receipts.push({name,qualifies:q.qualifies,reasons:q.reasons});assert.equal(q.qualifies,want,JSON.stringify(q.reasons));if(pattern)assert(q.reasons.some(x=>pattern.test(x)),JSON.stringify(q.reasons));console.log('PASS',name);passed++}catch(e){failed.push(name);console.log('FAIL',name,e.message.slice(0,240))}}console.log(JSON.stringify({mode:process.argv[3],passed,failed,receipts,observed}));if(process.argv[3]==='red')assert.equal(failed.length,11);else assert.deepEqual(failed,[]);
