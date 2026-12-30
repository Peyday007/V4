'use strict';
const fs=require('node:fs'),assert=require('node:assert/strict'),ts=require('typescript'),crypto=require('node:crypto');
const fixtures=process.env.G2_104_FIXTURES??require('node:path').join(__dirname,'../g2_104');
const L=require(fixtures+'/lineage-fixture.cjs'), F=require(fixtures+'/fee-fixture.cjs'), O=require(fixtures+'/outcome-fixture.cjs'), C=require(fixtures+'/capacity-fixture.cjs');
const [root,ledgerPath,nativeReport]=process.argv.slice(2);
if(!root||!ledgerPath)throw Error('usage: node replay.cjs source-root actual-ledger.json');
const read=p=>fs.readFileSync(root+'/'+p,'utf8');
function extract(path,names,constants=[]){
 const src=ts.createSourceFile(path,read(path),ts.ScriptTarget.Latest,true);
 assert.equal(src.parseDiagnostics.length,0);
 const selected=src.statements.filter(x=>(ts.isFunctionDeclaration(x)&&names.includes(x.name?.text))||(ts.isVariableStatement(x)&&x.declarationList.declarations.some(d=>constants.includes(d.name.getText(src))))).map(x=>x.getText(src).replace(/^export /,''));
 for(const name of names)assert(selected.some(x=>x.includes('function '+name+'(')),'missing '+name);
 return selected.join('\n');
}
function compile(src){const r=ts.transpileModule(src,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});assert.equal(r.diagnostics.length,0);return r.outputText;}
const path='server/services/planning/revisionModel.ts';
const names=['validExecutionEvidence','executionEvidenceValue','operationalEstimate','loadRevisionModel','revisionEvidenceFingerprint','claimStates'];
for(const n of ['canonicalExecutionRecord','boundExecutionRecord','executionRecordExcerptMatches','sourceValidity','numericResearchVerdictCurrent','ordinaryNumericValueMatches','arrangementAggregate','assessedExecutionRecord','currentExecutionClaim','executionClaimEligible','directExecutionClaim','executionSourceAttested','executionFragmentAttested','executionAskScopeSuffix','executionResearchQuestionCurrent','executionAskScopeMatches','executionScopeTerm','executionScopeHasTerm','executionRescopeTerms','differentExecutionAskScope','historicalNeedCandidates','executionAskWitnesses','parseExecutionScope','heldObsoleteProjectionWitnesses'])if(read(path).includes('function '+n+'('))names.push(n);
const domainPath='server/domain/executionAskTransport.ts';
const domain=fs.existsSync(root+'/'+domainPath)?read(domainPath).replace(/^import .*;$/gm,'').replace(/^export /gm,''):'';
const figuresPath=fixtures+'/figures.ts';
const modelCode=fs.readFileSync(figuresPath,'utf8').replace(/^export /gm,'')+'\n'+domain+'\n'+extract(path,names,['integer','EXECUTION_EVIDENCE_FIELDS','OUTCOME_DEFINITION','EXECUTION_RECORD_KEYS','EXECUTION_SOURCE_MAX_AGE_DAYS',...(read(path).includes('const EXECUTION_ASK_SCOPE_FIELDS')?['EXECUTION_SCOPE_ORIGIN','EXECUTION_ASK_SCOPE_FIELDS','MATERIAL_ASK_SCOPE_FIELDS','EXECUTION_ASK_SCOPE_MARKER','EXECUTION_ASK_SCOPE_END']:[])]).replace(/\bimport\(/g,'readModule(');
const writerCode='';
const answersPath='server/services/cash/answers.ts';
const deliveryNames=['deliveryReading',...(read(answersPath).includes('function heldDeliveryProjectionWitnesses(')?['heldDeliveryProjectionWitnesses']:[])];
const deliverySource=compile(extract(answersPath,deliveryNames,['RESEARCH_ONLY_DELIVERY','RESEARCH_ONLY_FULFILMENT','PHYSICAL','BRAIN'])+
  '\nreturn {deliveryReading,heldDeliveryProjectionWitnesses:typeof heldDeliveryProjectionWitnesses==="function"?heldDeliveryProjectionWitnesses:undefined};');
const observationCode=extract('server/services/quant/knowledge.ts',['factObservations','lineageOf'],['CASH_QUANTITIES','factObservationCache']);
const factObservations=new Function(compile(observationCode+'\nreturn factObservations;'))();
const scopePath='server/domain/sessionPlanning.ts';
const executionOutcomeScope=fs.existsSync(root+'/'+scopePath)?new Function(compile(extract(scopePath,['executionOutcomeScope'])+'\nreturn executionOutcomeScope;'))():undefined;
const source=compile(modelCode+'\n'+writerCode+'\nreturn {executionEvidenceValue,loadRevisionModel,revisionEvidenceFingerprint,EXECUTION_EVIDENCE_FIELDS};');
const priceModel=Object.fromEntries(['price','capital','hours','daysToCash','directCost','volume','respond','close'].map(f=>[f,{source:null,provenance:'ASSUMPTION'}]));
const records={
 deliveryCapacity:{orders:10,withinDays:5,ownerHoursPerOrder:0,recurringCostAfterWindowCents:0,recurringPayer:'NONE'},
 paymentFees:{basisPoints:290,fixedCents:30},
 executionFixedCosts:{costCents:10000,maxContacts:2000,windowDays:30},
 executionSuccess:{successes:99,trials:100,unit:'ORDER',definition:'DELIVERED_ACCEPTED_SETTLED_NO_REFUND',withinDays:10,refundDays:30},
 executionDelivery:{successes:99,trials:100,unit:'ORDER',definition:'DELIVERED_ACCEPTED_ON_TIME',withinDays:10},
 executionPayment:{successes:99,trials:100,unit:'ORDER',definition:'SETTLED_ON_TIME',withinDays:10},
 executionRefund:{successes:99,trials:100,unit:'ORDER',definition:'NO_REFUND',refundDays:30}
};
const rec=f=>JSON.stringify(records[f]);
const scope={geography:'MATCH',timeframe:'MATCH',population:'MATCH',definitions:'MATCH',basis:{geography:'CONTROLLED US-MI',timeframe:'CONTROLLED last month',population:'CONTROLLED exact buyer cohort',definitions:'CONTROLLED exact transaction scope'}};
const date=new Date(Date.now()-86400000).toISOString(), status={accepted:1,sourced:1,derived:0,claim_type:'SOURCED_FACT',validation_state:'SOURCED',contradiction_state:'UNCHALLENGED',retrieval_state:'RETRIEVED',evidence_excerpt:'CONTROLLED retained source passage',fragment_id:'controlled-fragment',orchestration_id:'controlled-round',witness_id:'controlled-fragment',witness_orchestration_id:'controlled-round',witness_project_id:'p',witness_status:'ACCEPTED',witness_geography:scope.basis.geography,witness_timeframe:scope.basis.timeframe,witness_population:scope.basis.population,witness_definitions:scope.basis.definitions,geography:'CONTROLLED US-MI',timeframe:'CONTROLLED last month',population:'CONTROLLED exact buyer cohort',definition:'CONTROLLED exact transaction scope',scope_match:JSON.stringify(scope)}, mappedStatus={accepted:true,sourced:true,derived:false,claimType:'SOURCED_FACT',validationState:'SOURCED',contradictionState:'UNCHALLENGED'}, defaultOpportunity={id:'o',projectId:'p',currency:'USD',title:'Controlled opening',humanHours:null};
const revision={goalId:'g',strategy:{opportunityIds:['o']},execution:{legs:[{opportunityId:'o',startDay:1,lastContactDay:1,deliveryDay:11,settlesDay:11,contactsPerDay:12,maxOrders:5,priceCents:3000}]}};
const contract={digest:'controlled',terms:{windowDays:30,currency:'USD'}};
const executionRequestedQuantity=new Function('executionOutcomeScope',compile(extract('server/services/planning/revisionForecast.ts',['executionRequestedQuantity'],['integer'])+'\nreturn executionRequestedQuantity;'))(executionOutcomeScope);
// Evaluate the exact native forecast and chronological cash gate against each
// rejected model. No execution probability, committee or external IO stub.
const forecastSource=extract('server/services/planning/revisionForecast.ts',['evaluateRevision'],['integer','sum']);
const domainForecast=extract(scopePath,['cashTrace','grounded'],['BASIS_RESPONSE','SOFTWARE_LIMIT_NOTE']);
const forecastGate=new Function(compile(domainForecast+'\n'+forecastSource+'\nreturn {evaluateRevision,grounded};'))();
function assertForecastHeld(model) {
 const r={...revision,stance:'EXECUTABLE',validation:null,quantities:[],steps:[],cash:[],proofDay:1,execution:{legs:[{...revision.execution.legs[0],stepIds:[],targetCents:15000}]}};
 const terms={...contract.terms,metric:'COLLECTED_CASH',targetCents:15000,totalSpendCapCents:1000,preProofSpendCapCents:1000,exposureCapCents:1000};
 const checked=forecastGate.evaluateRevision({revision:r,contract:{...contract,terms},digest:'controlled',model,required:.9});
 assert.deepEqual(checked.gaps,model.gaps);
 assert.equal(checked.financial.status,'CANDIDATE_ONLY');
 assert.equal(checked.financial.probability,null);
 assert.equal(checked.financial.acceptedIds,null);
 assert.equal(checked.committeeInput,undefined);
}

function fixture(){
 const opportunity={...defaultOpportunity};
 const numeric={...priceModel};
 const deliveryState={required:[{id:'PRODUCE_DOCUMENT',state:'MISSING'}],tasks:[],allocations:[],fit:'DIGITAL',calls:0,fail:false};
 opportunity.requiredCapabilities=['PRODUCE_DOCUMENT'];
 const deliveryDeps={
  operatingFit:()=>({kind:deliveryState.fit,because:'CONTROLLED physical constraint'}),operatingFactsOf:o=>o,
  openingOwnerLabour:async()=>null,breaksOperatingModel:fit=>fit.kind==='OWNER_PHYSICAL',
  listWorkflows:async()=>{if(deliveryState.fail)throw Error('CONTROLLED delivery read failure');deliveryState.calls++;return deliveryState.tasks.length?[{id:'wf',opportunityId:'o',retiredAt:null}]:[]},
  listTasks:async()=>deliveryState.tasks,listAllocations:async()=>deliveryState.allocations,
  readCapabilities:async()=>deliveryState.required,DELIVERABLE_CAPABILITY_PREFIX:'PRODUCE_',NON_HUMAN_LAYERS:['BRAIN']
 };
 const delivery=new Function(...Object.keys(deliveryDeps),deliverySource)(...Object.values(deliveryDeps));
 const facts=[],sources=new Map(),states=new Map(),fragments=new Map(),writes=[],events=[],observations=[];
 const lineage={needs:[],events:[],rounds:new Map()}; let binding={goalId:'other',quantity:executionRequestedQuantity('paymentFees',revision.execution.legs[0],contract.terms),origin:'origin',receiptId:'receipt'}, conflict=false, genericStamped=false;
 L.prepare(lineage,opportunity);
 const lineageRead=L.reads(lineage);
 const knowledge={get facts(){return facts.filter(f=>f.kind==='EVIDENCE')},sources,opportunities:new Map([['o',opportunity]]),estimates:new Map(),watermark:'controlled'};
 const digestOf=x=>crypto.createHash('sha256').update(JSON.stringify(x)).digest('hex');
 const readModule=async p=>{
 switch(p){
 case '../../repos/register.ts':return {getWorkstream:async()=>({intent:'controlled'})};
 case '../goals/target.ts':return {readTarget:async()=>({projectId:'p',daysLeft:30,resources:'x'})};
 case '../cash/conditions.ts':return {questionKey:(id,f)=>'question:'+id+':'+f,ordinaryEconomicField: f=>['revenueRange','directCosts','requiredCapital','timeToFirstCash','buyerVolume','conversionRates','hours'].includes(f)};
 case '../cash/goalScenario.ts':return {composeGoalModel:async()=>({considered:[{opportunity,...numeric}],estimates:[]})};
 case '../quant/knowledge.ts':return {loadCashKnowledge:async()=>knowledge,forgetKnowledge:()=>{}};
 case '../../db/database.ts':return {getDb:()=>({all:async(q,ids)=>ids.flatMap(id=>states.has(id)?[Object.fromEntries(Object.entries(states.get(id)).filter(([key])=>new RegExp('\\b'+key+'\\b').test(q.split('FROM')[0])))]:[])})};
 case '../cash/providers/instantly.ts':return {instantlyCapacity:async()=>({perDay:20}),instantlyMeasuredRates:async()=>null};
 case '../goals/portfolio.ts':return {statedContactsPerDay:()=>20,measuredReplyInterval:()=>null,withMeasuredReply:()=>{throw Error('unexpected outreach')}};
 case '../goals/evidenceAuthority.ts':return {assessOutreachRecord:()=>{throw Error('unexpected outreach')}};
 case '../goals/plan.ts':return {missingPermissions:async()=>[]};
 case '../../repos/cashCardFacts.ts':return {cardFactsForProject:async()=>facts,cardFactsForMany:async ids=>new Map(ids.map(id=>[id,facts.filter(f=>f.opportunityId===id)]))};
 case './revisionForecast.ts':return {executionRequestedQuantity};
 case '../cash/needs.ts':return {executionForecastNeedBinding:async()=>binding, executionForecastEvidenceAuthority:async n=>genericStamped||n.requestKey.includes(':goal=')?(binding?{forecast:binding}:null):{}};
 case '../cash/answers.ts':return {heldDeliveryProjectionWitnesses:delivery.heldDeliveryProjectionWitnesses,COLUMN:{payer:'payer',price:'price_cents',offer:'offer_scope',delivery:'delivery_method',exposure:'peak_funding_cents'},scopeReplacementConflicts:async()=>conflict,executionReadConflicts:async()=>conflict};
 case '../../repos/research.ts':return {getClaim:async id=>states.has(id)?{id,orchestrationId:states.get(id).orchestration_id,fragmentId:states.get(id).fragment_id}:null,getFragment:async id=>fragments.get(id)??null,claimSources:async ids=>new Map(ids.filter(id=>sources.has(id)).map(id=>[id,sources.get(id)]))};
 case '../../repos/construction.ts':return {listProjectConstructionFacts:async()=>[]};
 case '../../repos/cashPortfolio.ts':return {listOpportunities:async()=>[opportunity],listNeeds:async()=>lineage.needs,getOpportunity:async id=>id==='o'?lineage.opening():null};
 case '../../repos/industry.ts':return {listNodes:async()=>[]};
 default: {const linked=await lineageRead(p);if(linked)return linked;throw Error('unexpected import '+p);}
 }};
 // Keep production factObservations at the exact input boundary; quant posterior and
 // surrounding provider/repo effects are controlled doubles. Count actual admitted observations.
 const inferCashQuantity=(k,q)=>{const o=factObservations(k,q);observations.push([q,o.map(x=>x.obs)]);return o.length?{distributionJustified:true,contested:false,used:o.map(x=>x.obs),sources:o.map(x=>x.obs.source)}:null};
 const nodeFor=(k,q)=>{const o=factObservations(k,q);observations.push([q,o.map(x=>x.obs)]);return {key:q,observations:o}};
 const reconstruct=({nodes},key)=>({estimates:Object.fromEntries(nodes.map(x=>[x.key,{distributionJustified:false,samples:[]}]))});
 const deps={createHash:crypto.createHash,ANY_NAMED_MARKET:'the market this question names',readModule,digestOf,executionOutcomeScope,grounded:forecastGate.grounded,inferCashQuantity,nodeFor,reconstruct,COLUMN:{},MONEY_FIELD:{},COMPARABLE_DEMAND_FIELD:'comparableDemand',NEED_RESEARCHABLE_ENGINE_FIELDS:[],cardFact:async()=>null,mayReplace:()=>true,recordCardFact:async x=>{writes.push(x);facts.push({...x,id:x.field,createdAt:date,updatedAt:date})},recordCashEvent:async x=>events.push(x),BRAIN:'BRAIN',clamp:(s,n)=>s.slice(0,n),ageOf:()=>{throw Error('unexpected graph observation')}};
 const api=new Function(...Object.keys(deps),source)(...Object.values(deps));
 function add(field,text=rec(field),value=rec(field),kind='EVIDENCE'){
  const orch='round-'+field, candidate='candidate-'+field;
  states.set(field,{id:field,...status,evidence_excerpt:field==='paymentFees'?F.fixtureQuote(text):['deliveryCapacity','executionFixedCosts'].includes(field)?C.quote(field,text):O.quote(field,text),orchestration_id:orch,witness_orchestration_id:orch,fragment_id:'fragment-'+field,witness_id:'fragment-'+field,claim:text});
  lineage.needs.push(L.need(field,{id:'need-'+field,candidateId:candidate}));
  lineage.rounds.set(candidate,L.round(candidate,orch));
  L.capture(lineage,candidate,opportunity,field,lineage.needs.at(-1));
  fragments.set('fragment-'+field,{id:'fragment-'+field,projectId:'p',orchestrationId:orch,status:'ACCEPTED',question:lineage.captured.get(candidate).statement,...L.dimensions});
  sources.set(field,{sourceUrl:'https://controlled.invalid/'+field,sourceDate:date});
  facts.push({id:field,opportunityId:'o',projectId:'p',field,kind,value,claimId:field,needId:'need-'+field,createdAt:date,updatedAt:date});
 }
 async function write(field,claimText){
  states.set(field,{id:field,...status,claim:claimText});sources.set(field,{sourceUrl:'https://controlled.invalid/'+field,sourceDate:date});
  return api.writeEvidenceAnswerOrWhy({opportunity,field,needId:null,claim:{id:field,claim:claimText,...mappedStatus,sourceUrl:'https://controlled.invalid/'+field,sourceDate:date}});
 }
 function bindNumeric(field, mode='direct', id='numeric-'+field) {
  states.set(id,{id,...status,claim:'CONTROLLED numeric source '+field});
  sources.set(id,{sourceUrl:'https://controlled.invalid/'+id,sourceDate:date});
  facts.push({id,opportunityId:'o',projectId:'p',field:'economics',kind:'EVIDENCE',value:'CONTROLLED numeric source '+field,claimId:id,needId:null,createdAt:date,updatedAt:date});
  const ref={kind:'CLAIM',ref:id};
  numeric[field]= mode==='inferred' ? {source:null,provenance:'EVIDENCE',inferred:{sources:[ref]}} : {source:ref,provenance:'EVIDENCE'};
  return id;
 }
 return {delivery,deliveryState,bindNumeric,numeric,setGenericStamped:x=>genericStamped=x,setBinding:x=>binding=x,setConflict:x=>conflict=x,api,opportunity,facts,sources,states,fragments,writes,events,observations,lineage,add,write,load:()=>api.loadRevisionModel(revision,contract),fingerprint:()=>api.revisionEvidenceFingerprint('p')};
}
let pass=0,fail=0;
async function test(name,fn){try{await fn();pass++;console.log('PASS',name)}catch(e){fail++;console.log('FAIL',name,e.message)}}
async function writerReject(field,claimText){const h=fixture();assert.equal(await h.write(field,claimText),'NO_EXECUTION_RECORD');assert.equal(h.writes.length,0);assert.equal(h.events.length,0)}
(async()=>{
 const legacy={delivery:'Researched and assembled by Brain, reviewed before it is sent.',fulfillment:'Brain, with a person reviewing'};
 const rawField={delivery:'deliveryMethod',fulfillment:'fulfillmentOwner'};
 function seed(h,field,opts={}) {
   const f={id:'legacy-'+field,opportunityId:'o',projectId:'p',field,kind:'RECOMMENDATION',decidedBy:'BRAIN',value:legacy[field],claimId:null,needId:null,basis:'Historical RESEARCH_A_QUESTION alone',createdAt:date,updatedAt:date,...opts};
   h.opportunity[rawField[field]]=legacy[field];h.facts.push(f);return f;
 }
 async function held(h,bar) {
   const reading=await h.delivery.deliveryReading(h.opportunity);assert.equal(reading.kind,'WITHHOLD');assert.equal(reading.bar,bar);
   const m=await h.load(); assert(m.gaps.some(x=>x.includes('retained RES-6')),JSON.stringify(m.gaps));
   assertForecastHeld(m);return m;
 }
 async function clear(h) {const model=await h.load();assert(!model.gaps.some(x=>x.includes('retained RES-6')),JSON.stringify(model.gaps));return model}
 for(const field of Object.keys(legacy)) await test('historical RES-6 '+field+' retained raw under missing production proof',async()=>{
   const h=fixture();const f=seed(h,field);h.bindNumeric('directCost');
   await held(h,'PRODUCTION_MISSING');assert.equal(h.facts.includes(f),true);assert.equal(h.opportunity[rawField[field]],legacy[field]);assert.equal(h.events.length,0);assert.equal(h.writes.length,0);
 });
 for(const [bar,mutate] of [
   ['CAPABILITY_NOT_PRESENT',h=>h.deliveryState.required=[{id:'PRODUCE_DOCUMENT',state:'UNKNOWN'}]],
   ['CAPABILITY_NOT_PRESENT',h=>h.deliveryState.required=[{id:'SEND_A_MESSAGE',state:'MISSING'}]],
   ['UNRECORDED',h=>h.deliveryState.required=[]],
   ['UNALLOCATED',h=>{h.deliveryState.required=[{id:'PRODUCE_DOCUMENT',state:'PRESENT'}];h.deliveryState.tasks=[{id:'task',workflowId:'wf',retiredAt:null,name:'CONTROLLED required task'}]}],
   ['PHYSICAL',h=>h.deliveryState.fit='OWNER_PHYSICAL']
 ]) await test('current '+bar+' hold (no expired source)',async()=>{const h=fixture();seed(h,'delivery');mutate(h);await held(h,bar)});
 await test('both legacy fields share one current read per loader/fingerprint',async()=>{
   const h=fixture();seed(h,'delivery');seed(h,'fulfillment');await h.load();assert.equal(h.deliveryState.calls,1);await h.fingerprint();assert.equal(h.deliveryState.calls,2);
 });
 await test('valid present capability may propose exact fulfillment literal, no false hold',async()=>{
   const h=fixture();seed(h,'fulfillment');h.deliveryState.required=[{id:'PRODUCE_DOCUMENT',state:'PRESENT'}];
   const reading=await h.delivery.deliveryReading(h.opportunity);assert.equal(reading.kind,'PROPOSE');assert.equal(reading.fulfillment,legacy.fulfillment);await clear(h);
 });
 await test('same-watermark denial and recovery bind both identities and leave old fact untouched',async()=>{
   const h=fixture();const f=seed(h,'fulfillment');h.deliveryState.required=[{id:'PRODUCE_DOCUMENT',state:'PRESENT'}];
   const a=await clear(h),af=await h.fingerprint();
   h.deliveryState.required=[{id:'PRODUCE_DOCUMENT',state:'MISSING'}];
   const b=await held(h,'PRODUCTION_MISSING'),bf=await h.fingerprint();assert.notEqual(a.identity,b.identity);assert.notEqual(af,bf);
   h.deliveryState.required=[{id:'PRODUCE_DOCUMENT',state:'PRESENT'}];assert.equal((await clear(h)).identity,a.identity);assert.equal(await h.fingerprint(),af);assert.equal(h.facts.includes(f),true);
 });
 await test('same denial with changed recommendation body/snapshot changes both witnesses',async()=>{
   const h=fixture();const f=seed(h,'fulfillment');const a=await held(h,'PRODUCTION_MISSING'),af=await h.fingerprint();f.basis='CONTROLLED other retained provenance';
   assert.notEqual((await held(h,'PRODUCTION_MISSING')).identity,a.identity);assert.notEqual(await h.fingerprint(),af);
 });
 for(const [name,opts,edit] of [
   ['PERSON',{kind:'PERSON',decidedBy:'owner'}],['EVIDENCE',{kind:'EVIDENCE',claimId:'different'}],['other actor',{decidedBy:'owner'}],['foreign fact project',{projectId:'foreign'}],['other opening',{opportunityId:'foreign'}],['changed literal',{value:'CONTROLLED other proposal'}],
   ['raw changed',{},h=>h.opportunity.fulfillmentOwner='CONTROLLED current owner'],['raw cleared',{},h=>h.opportunity.fulfillmentOwner=null],
 ]) await test(name+' not mistaken for retained RES-6 projection',async()=>{const h=fixture();seed(h,'fulfillment',opts);if(edit)edit(h);await clear(h);await h.fingerprint();assert.equal(h.deliveryState.calls,0)});
 await test('no matching fact: raw literal alone not retroactively assigned',async()=>{const h=fixture();h.opportunity.fulfillmentOwner=legacy.fulfillment;await clear(h);assert.equal(h.deliveryState.calls,0)});
 await test('current reader failure cannot silently clear a retained recommendation',async()=>{const h=fixture();seed(h,'delivery');h.deliveryState.fail=true;await assert.rejects(h.load(),/controlled delivery read failure/i);await assert.rejects(h.fingerprint(),/controlled delivery read failure/i)});
 console.log(JSON.stringify({pass,fail}));if(fail)process.exitCode=1;
})().catch(e=>{console.error(e);process.exitCode=1});
