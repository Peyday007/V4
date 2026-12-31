'use strict';
// Controlled adaptation/evidence variants only; no external or actual business event.
const assert=require('node:assert/strict');
const {evaluateRevision,fixture,revisionDigest}=require('./commercial_slice.cjs');
const f=fixture();
function evalWith(actualFinancial,daysAvailable){const model={...structuredClone(f.model),actualFinancial,daysAvailable}; return evaluateRevision({revision:f.r,digest:revisionDigest(f.r),contract:f.contract,model,required:null,worlds:500});}
const actual={projectId:'controlled-project',currency:'USD',remainingCents:1000000,deployableCents:100000};
const positive=evalWith(actual,30);
const mixed=evalWith({...actual,remainingCents:900000},30);
const loss=evalWith({...actual,remainingCents:1000001},30);
const unavailable=evalWith({...actual,deployableCents:0},30);
const currency=evalWith({...actual,currency:'EUR'},30);
const clock=evalWith(actual,19);
const preTrading=evalWith({...actual,deployableCents:null},30);
let ok=0,fail=0;function test(name,fn){try{fn();ok++;console.log('PASS',name)}catch(e){fail++;console.log('FAIL',name,e.message)}}
test('unchanged positive controlled ledger projection accepted',()=>assert.equal(positive.financial.status,'ACCEPTED'));
test('partially satisfied objective still obeys original contractual floor',()=>{assert.equal(mixed.financial.status,'ACCEPTED');assert.equal(mixed.committeeInput.evidence.remaining,10000)});
test('same arithmetic with changed remaining ledger binds distinct identity',()=>{assert.deepEqual(mixed.financial.probability,positive.financial.probability);assert.notEqual(mixed.modelIdentity,positive.modelIdentity)});
test('loss/refund above original target fails closed',()=>{assert.equal(loss.financial.status,'CANDIDATE_ONLY');assert.ok(loss.gaps.some(x=>x.includes('losses/refunds')))});
test('deployable cash shock fails closed',()=>{assert.equal(unavailable.financial.status,'CANDIDATE_ONLY');assert.ok(unavailable.gaps.some(x=>x.includes('deployable')))});
test('different currency fails closed',()=>{assert.equal(currency.financial.status,'CANDIDATE_ONLY');assert.ok(currency.gaps.some(x=>x.includes('different currency')))});
test('remaining deadline shock fails closed',()=>{assert.equal(clock.financial.status,'CANDIDATE_ONLY');assert.ok(clock.gaps.some(x=>x.includes('remaining goal deadline')))});
test('distinct refusal identities for distinct ledger/currency/clock states',()=>assert.equal(new Set([loss,unavailable,currency,clock].map(x=>x.modelIdentity)).size,4));
test('pre-trading null deployable not confused with zero or prior actual ledger',()=>{assert.equal(preTrading.financial.status,'ACCEPTED');assert.notEqual(preTrading.modelIdentity,positive.modelIdentity);assert.notEqual(preTrading.modelIdentity,unavailable.modelIdentity)});
console.log('CONTROLLED actualFinancial/clock:',`${ok}/${ok+fail}`); if(fail)process.exitCode=1;
