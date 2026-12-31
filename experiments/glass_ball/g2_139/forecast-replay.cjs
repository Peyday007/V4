'use strict';
// Native evaluator + narrowly projected prior G2-57 consumer via exact pure-call closure.
// D9 findings are real negative-ledger receipts; their IDs only exercise controlled audit
// identity. The accepted arithmetic is the repository's synthetic dental-service fixture.
const fs=require('node:fs'), crypto=require('node:crypto'), assert=require('node:assert/strict');
const {evaluateRevision,fixture,revisionDigest,financialQualification,contractDigest}=require('./commercial_slice.cjs');
const ledger=process.env.G2_LEDGER;
if (!ledger) throw Error('G2_LEDGER must point to original extracted D9 ledger');
const bytes=fs.readFileSync(ledger);
assert.equal(crypto.createHash('sha256').update(bytes).digest('hex'),'d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295');
const d9=JSON.parse(bytes), ids=['ff97ea14f73','faa51b7cbc7'], found=new Map();
function find(x){if(!x||typeof x!=='object')return;if(ids.includes(x.id)&&x.quote)found.set(x.id,x);for(const v of Object.values(x))find(v)}
find(d9);
for(const id of ids){const e=found.get(id);assert.ok(e);assert.equal(e.low,30);assert.equal(e.high,30);assert.match(e.quote,/Minimum charge: \$30\.00/);assert.equal(new URL(e.url).hostname.replace(/^www\./,''),'commercialfilterservice.com');}
console.log('D9 SHA verified; actual same URL / $30 advertised minimum, distinct findings:',ids.join(', '),'(0 qualification; IDs only mapped into controlled fixture)');
const tests=[];function test(name,fn){try{fn();tests.push(true);console.log('PASS',name)}catch(e){tests.push(false);console.log('FAIL',name,'--',e.message)}}
const f=fixture();const selected=(m,id)=>{m.legs[0].model.price.selectedEvidence=[{role:'QUANTITY',observationIds:[id],lineageIds:['controlled-shared-lineage']}];};
selected(f.model,ids[0]);
const input=(overrides={})=>({revision:f.r,digest:revisionDigest(f.r),contract:f.contract,model:f.model,required:null,worlds:500,...overrides});
const base=evaluateRevision(input());
console.log('Controlled positive',base.financial.status,base.financial.probability,base.modelIdentity);
const variant=(fn,extra={})=>{const m=structuredClone(f.model);fn(m);return evaluateRevision(input({model:m,...extra}))};
const witness=variant(m=>selected(m,ids[1]));
const variants=[
 ['selected observation substitution',witness],
 ['source-bound fixed cost',variant(m=>m.legs[0].fixedCosts.costCents=9000)],
 ['contact quota',variant(m=>m.contactsPerDay=199)],
 ['remaining deadline',variant(m=>m.daysAvailable=19)],
 ['authority change',variant(m=>m.permissionsMissing=['INSTANTLY'])],
 ['operational distribution sample',variant(m=>m.legs[0].executionSuccess.samples[0]=0)],
 ['world count',evaluateRevision(input({worlds:501}))],
 ['fixed-cost source ceiling',variant(m=>m.legs[0].fixedCosts.maxContacts=1999)],
 ['required likelihood',evaluateRevision(input({required:.96}))],
];
test('positive native fixture accepted',()=>assert.equal(base.financial.status,'ACCEPTED'));
test('same input stable',()=>assert.equal(evaluateRevision(input()).modelIdentity,base.modelIdentity));
test('canonical object order stable',()=>assert.equal(evaluateRevision(input({model:Object.fromEntries(Object.entries(f.model).reverse())})).modelIdentity,base.modelIdentity));
test('same-value witness selection does not change arithmetic',()=>{assert.equal(witness.financial.status,'ACCEPTED');assert.deepEqual(witness.financial.probability,base.financial.probability);});
for(const [name,e] of variants)test('exact fingerprint changes: '+name,()=>assert.notEqual(e.modelIdentity,base.modelIdentity));
const expiring=structuredClone(f.model);expiring.legs[0].model.opportunity.expiresAt='2026-12-30T00:00:00.000Z';
function atTime(iso,fn){const NativeDate=global.Date;global.Date=class extends NativeDate{constructor(...a){super(...(a.length?a:[iso]))}static now(){return NativeDate.parse(iso)}};try{return fn()}finally{global.Date=NativeDate}}
const beforeExpiry=atTime('2026-12-29T23:59:00Z',()=>evaluateRevision(input({model:expiring})));
const afterExpiry=atTime('2026-12-30T00:01:00Z',()=>evaluateRevision(input({model:expiring})));
test('time-dependent expiry crossing changes identity with same raw model',()=>assert.notEqual(beforeExpiry.modelIdentity,afterExpiry.modelIdentity));
test('same expiry state stable across times',()=>assert.equal(beforeExpiry.modelIdentity,atTime('2026-12-29T23:58:00Z',()=>evaluateRevision(input({model:expiring}))).modelIdentity));
test('refused forecasts have distinct full identities',()=>assert.notEqual(variants[2][1].modelIdentity,variants[3][1].modelIdentity));
test('committee binds exact evaluated model',()=>assert.equal(base.committeeInput.evidence.forecastEvidenceIdentity,base.modelIdentity));
test('inner financial binding carries exact key',()=>assert.equal(base.financial.revisionForecast.inputsKey,base.modelIdentity));
test('same value different witness changes committee identity',()=>assert.notEqual(witness.committeeInput.evidence.forecastEvidenceIdentity,base.committeeInput.evidence.forecastEvidenceIdentity));
// Exact native wrapper's financial projection (no DB/effect calls). Native completeRevisionCheck
// stores this outer value and the detailed evaluation together.
function outer(e){return {...structuredClone(e.financial),gaps:e.gaps,...(e.grounds?{grounds:e.grounds}:{}),applied:e.legs.map(leg=>`${leg.opportunityId}: sales lower bound ${leg.salesLowerBound}; operational failure upper bound ${leg.operationalFailureBound}; complete-plan contribution ${leg.lowerBound}`),revisionForecast:e.financial.status==='ACCEPTED'&&e.financial.revisionForecast?{...e.financial.revisionForecast,inputsKey:e.modelIdentity}:null}}
function check(o=outer(base),e=base,target=1_000_000){return financialQualification({revision:{...f.r,digest:revisionDigest(f.r)},check:{digest:revisionDigest(f.r),problems:[],trace:{collectedInWindowCents:1_000_000},brain:{completed:true,error:null,financial:o,revisionEvaluation:e}},targetCents:target,required:null})}
const block=(name,o,e)=>test(name,()=>assert.equal(check(o,e).qualifies,false));
test('exact full positive proof accepted',()=>assert.equal(check().qualifies,true));
test('starter plan still no financial proof required',()=>assert.equal(check(null,undefined,null).qualifies,true));
const outerEdit=fn=>{const o=outer(base);fn(o);return o};
const detailEdit=fn=>{const e=structuredClone(base);fn(e);return e};
block('outer key missing',outerEdit(o=>delete o.revisionForecast.inputsKey),base);
block('outer key different but syntactically valid',outerEdit(o=>o.revisionForecast.inputsKey='a'.repeat(24)),base);
block('detail modelIdentity missing',outer(base),detailEdit(e=>delete e.modelIdentity));
block('detail key missing',outer(base),detailEdit(e=>delete e.financial.revisionForecast.inputsKey));
block('detail key different',outer(base),detailEdit(e=>e.financial.revisionForecast.inputsKey='b'.repeat(24)));
block('detail financial missing',outer(base),detailEdit(e=>delete e.financial));
block('outer accepted while detail refused',outer(base),detailEdit(e=>e.financial.status='CANDIDATE_ONLY'));
block('outer probability differs from detailed probability',outerEdit(o=>o.probability.value=.99),base);
block('outer sample differs from detailed probability',outerEdit(o=>o.probability.sample+=1),base);
block('inner accepted IDs differ',outer(base),detailEdit(e=>e.financial.acceptedIds=['wrong']));
block('inner contract differs',outer(base),detailEdit(e=>e.financial.revisionForecast.contractDigest='wrong'));
block('inner engine reach differs',outer(base),detailEdit(e=>e.financial.revisionForecast.engine.reach=.99));
function both(name,fn){const e=detailEdit(fn);block(name,outer(e),e)}
both('coordinated missing engine is not exact evidence',e=>delete e.financial.revisionForecast.engine);
both('coordinated inconsistent engine reach is not exact evidence',e=>e.financial.revisionForecast.engine.reach=.99);
both('coordinated zero worlds are not exact evidence',e=>e.financial.revisionForecast.engine.worlds=0);
both('coordinated wrong engine members are not exact evidence',e=>e.financial.revisionForecast.engine.members=['wrong']);
block('old outer proof paired with new same-value witness evaluation',outer(base),witness);
block('whole detail absent',outer(base),null);
block('detailed gap still blocks even matching key',outer(base),detailEdit(e=>e.gaps.push('known controlled gap')));
test('same arithmetic new intact proof accepted',()=>assert.equal(check(outer(witness),witness).qualifies,true));
console.log('RESULT',tests.filter(Boolean).length+'/'+tests.length);
if(tests.includes(false))process.exitCode=1;
