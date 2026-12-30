import {registerHooks} from 'node:module';
import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
const server = new URL('server/',pathToFileURL(process.argv[2] + '/'));
const stubs = {
 'repos/register.ts': 'export const getWorkstream=async()=>s.goal',
 'services/goals/target.ts': 'export const readTarget=async()=>s.target',
 'services/cash/money.ts': 'export const cashPosition=async()=>{s.balanceReads++;return {deployableCents:s.deployable}}',
 'services/cash/goalScenario.ts': 'export const composeGoalModel=async()=>({considered:[s.offer]})',
 'services/quant/knowledge.ts': `export const loadCashKnowledge=async()=>({facts:s.facts, watermark:'wm',sources:new Map(), opportunities:new Map([['o',s.offer.opportunity]])}),forgetKnowledge=()=>{},inferCashQuantity=(k,q,t)=>{s.quant=k.facts;return {contested:true}},nodeFor=fail`,
 'services/quant/reconstruct.ts': 'export const reconstruct=fail',
 'services/quant/pool.ts': 'export const ageOf=fail',
 'services/research/approvalEnvelope.ts': 'export const ANY_NAMED_MARKET="*"',
 'services/cash/providers/instantly.ts': 'export const instantlyCapacity=async()=>({perDay:25}),instantlyMeasuredRates=fail',
 'services/goals/portfolio.ts': 'export const statedContactsPerDay=()=>null,measuredReplyInterval=fail,withMeasuredReply=fail,activityOf=fail,demandWorlds=fail,inputEvidence=fail,parameterReachOf=fail,sampleSizeOf=fail,unverifiableOf=fail',
 'services/quant/portfolio.ts': 'export const assess=fail,evaluateCombination=fail,MIN_EVIDENCE_SAMPLE=3',
 'services/goals/committee.ts': 'export const reviewPlan=fail',
 'services/goals/pathways.ts': 'export const pathwayOf=fail',
 'services/goals/plan.ts': 'export const missingPermissions=async()=>[]',
 'db/database.ts': 'export const getDb=()=>({all:async()=>[]})',
 'repos/cashCardFacts.ts': 'export const cardFactsForProject=async()=>s.facts',
 'repos/research.ts': 'export const claimSources=async()=>new Map()',
 'repos/construction.ts': 'export const listProjectConstructionFacts=async()=>[]',
 'repos/cashPortfolio.ts': 'export const listOpportunities=async()=>[s.offer.opportunity]',
 'repos/industry.ts':'export const listNodes=async()=>[]',
};
registerHooks({
 resolve(spec,ctx,next){
   if(ctx.parentURL?.startsWith(server.href)&&spec.startsWith('.')){
     const url=new URL(spec,ctx.parentURL).href;
     if(Object.hasOwn(stubs,url.slice(server.href.length))) return {url,shortCircuit:true};
   }
   return next(spec,ctx)
 },
 load(url,ctx,next){
   const stub=url.startsWith(server.href)&&stubs[url.slice(server.href.length)];
   if(stub)return {format:'module',source:'const s=globalThis.testState,fail=()=>{s.unexpectedCalls++;throw Error("Unexpected call to '+url+'")};'+stub,shortCircuit:true};
   return next(url,ctx)
 }
});
const s=globalThis.testState={balanceReads:0,unexpectedCalls:0,deployable:50,goal:{intent:'scope'},target:{projectId:'p',currency:'USD',remainingCents:500,daysLeft:30},offer:{opportunity:{id:'o',currency:'USD'}},facts:[]};
for(const key of ['price','capital','hours','daysToCash','directCost','volume','respond','close'])s.offer[key]={value:1,source:{kind:'OTHER',ref:'input'},provenance:'ASSUMPTION'};
const {loadRevisionModel,revisionEvidenceFingerprint,executionEvidenceValue}=await import(new URL('services/planning/revisionModel.ts',server));
const {evaluateRevision}=await import(new URL('services/planning/revisionForecast.ts',server));
const contract={digest:'d',terms:{windowDays:30,currency:'USD',metric:'NET_CASH',targetCents:500,preProofSpendCapCents:null}};
const revision={goalId:'g',stance:'EXECUTABLE',strategy:{opportunityIds:['o']},execution:{legs:[{opportunityId:'o',stepIds:[],startDay:0,lastContactDay:2,deliveryDay:5,settlesDay:6,priceCents:1000,targetCents:500,maxOrders:1,contactsPerDay:1}]},steps:[],cash:[{kind:'SPEND',day:0,amountCents:100}],proofDay:null,quantities:[]};
const read=()=>loadRevisionModel(revision,contract);
const evaluate=model=>evaluateRevision({revision,contract,model,digest:'r',required:.5});
const initial=await read();
assert.equal(s.balanceReads,0);
assert.equal(initial.actualFinancial.deployableCents,null);
assert.equal(initial.contactsPerDay,25);
assert.deepEqual(initial.gaps,[]);
assert.equal(initial.identity,(await read()).identity);
s.goal.executionStartedAt='2026-01-01T00:00:00Z';
const started=await read();
assert.equal(s.balanceReads,1);
assert.equal(started.actualFinancial.deployableCents,50);
assert.notEqual(initial.identity,started.identity);
assert.match(evaluate(started).gaps.join(' '),/current deployable position is 50 cents/);
s.deployable=100;
const funded=await read();
assert.notEqual(started.identity,funded.identity);
s.target.remainingCents=700;
const refund=await read();
assert.notEqual(refund.identity,funded.identity);
assert.match(evaluate(refund).gaps.join(' '),/remaining target of 700 cents/);
assert.doesNotMatch(evaluate(refund).gaps.join(' '),/current deployable/);
s.target.recurringAttribution={status:'UNRESOLVED'};
const held=await read();
assert.notEqual(refund.identity,held.identity);
assert.match(held.gaps.join(' '),/Monthly recurring objective/);
assert.equal(evaluate(held).financial.status,'CANDIDATE_ONLY');
s.target.currency='EUR';
assert.match(evaluate(await read()).gaps.join(' '),/different currency/);
s.target.currency='USD';delete s.target.recurringAttribution;
const beforeUnlinked=s.offer.price;
s.offer.price={source:{kind:'CARD_FACT',ref:'unlinked'},provenance:'EVIDENCE',value:1};
assert.match((await read()).gaps.join(' '),/unlinked/);
s.offer.price=beforeUnlinked;
const fp=await revisionEvidenceFingerprint('p');
s.facts=[{id:'orphan',projectId:'p',opportunityId:'o',kind:'EVIDENCE',field:'paymentFees',value:'{"basisPoints":250,"fixedCents":33}',claimId:null,needId:null}];
const noWitness=await read();
assert.equal(noWitness.legs[0].fees,null);
assert.deepEqual(noWitness.legs[0].sources,[]);
assert.deepEqual(s.quant,[]);
assert.notEqual(noWitness.identity,refund.identity);
assert.notEqual(fp,await revisionEvidenceFingerprint('p'));
assert.equal(executionEvidenceValue('paymentFees',s.facts[0].value),s.facts[0].value);
assert.equal(executionEvidenceValue('paymentFees','{"basisPoints":99,"basisPoints":250,"fixedCents":33}'),null);
assert.equal(s.unexpectedCalls,0);
console.log('Passed 26 controlled checks across the merged revision model and forecast.')
