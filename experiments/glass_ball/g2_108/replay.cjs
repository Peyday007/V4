'use strict';
const fs=require('node:fs'),assert=require('node:assert/strict'),ts=require('typescript'),crypto=require('node:crypto');
const fixtures=process.env.G2_104_FIXTURES??require('node:path').join(__dirname,'../g2_104');
const previous=process.env.G2_107_FIXTURES??require('node:path').join(__dirname,'../g2_107');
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
const arrSource=fs.readFileSync(previous+'/arrangement-target-source.ts','utf8').replace(/^export /gm,'');
const arrTarget=new Function('payerKey','buyerPopulationName','STRUCTURES','ARRANGEMENT_ID_PREFIX',compile(arrSource+'\nreturn arrangementTarget;'))(
  s=>(s??'').toLowerCase().trim(),s=>s,{},'arr_');
const answersPath='server/services/cash/answers.ts';
const deliveryNames=['deliveryReading',...(read(answersPath).includes('function heldDeliveryProjectionWitnesses(')?['heldDeliveryProjectionWitnesses']:[])];
const deliverySource=compile(extract(answersPath,deliveryNames,['RESEARCH_ONLY_DELIVERY','RESEARCH_ONLY_FULFILMENT','PHYSICAL','BRAIN'])+
  '\nreturn {deliveryReading,heldDeliveryProjectionWitnesses:typeof heldDeliveryProjectionWitnesses==="function"?heldDeliveryProjectionWitnesses:undefined};');
const observationCode=extract('server/services/quant/knowledge.ts',['factObservations','lineageOf'],['CASH_QUANTITIES','factObservationCache']);
const factObservations=new Function(compile(observationCode+'\nreturn factObservations;'))();
const scopePath='server/domain/sessionPlanning.ts';
const executionOutcomeScope=fs.existsSync(root+'/'+scopePath)?new Function(compile(extract(scopePath,['executionOutcomeScope'])+'\nreturn executionOutcomeScope;'))():undefined;
const shownSource=fs.readFileSync(previous+'/shown-working-source.ts','utf8').replace(/^export /gm,'');
const precedent=new Function(compile(shownSource+'\nreturn {PRICE_SHOWN_FIELDS,shownWorking};'))();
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
 const arrs=[], openings=new Map([['o',opportunity]]); let selected='o';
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
 const knowledge={get facts(){return facts.filter(f=>f.kind==='EVIDENCE')},sources,opportunities:openings,estimates:new Map(),watermark:'controlled'};
 const digestOf=x=>crypto.createHash('sha256').update(JSON.stringify(x)).digest('hex');
 const readModule=async p=>{
 switch(p){
 case '../../repos/register.ts':return {getWorkstream:async()=>({intent:'controlled'})};
 case '../goals/target.ts':return {readTarget:async()=>({projectId:'p',daysLeft:30,resources:'x'})};
 case '../cash/conditions.ts':return {questionKey:(id,f)=>'question:'+id+':'+f,ordinaryEconomicField: f=>['revenueRange','directCosts','requiredCapital','timeToFirstCash','buyerVolume','conversionRates','hours'].includes(f)};
 case '../cash/goalScenario.ts':return {ARRANGEMENT_ID_PREFIX:'arr_',arrangementTarget:arrTarget,composeGoalModel:async()=>({considered:[{opportunity,...numeric},...arrs.map(a=>({opportunity:{id:'arr_'+a.key,projectId:'p',currency:'USD'},...numeric}))],estimates:[]})};
 case '../quant/knowledge.ts':return {loadCashKnowledge:async()=>({...knowledge,opportunities:new Map(openings)}),forgetKnowledge:()=>{}};
 case '../../db/database.ts':return {getDb:()=>({all:async(q,ids)=>ids.flatMap(id=>states.has(id)?[Object.fromEntries(Object.entries(states.get(id)).filter(([key])=>new RegExp('\\b'+key+'\\b').test(q.split('FROM')[0])))]:[])})};
 case '../cash/providers/instantly.ts':return {instantlyCapacity:async()=>({perDay:20}),instantlyMeasuredRates:async()=>null};
 case '../goals/portfolio.ts':return {statedContactsPerDay:()=>20,measuredReplyInterval:()=>null,withMeasuredReply:()=>{throw Error('unexpected outreach')}};
 case '../goals/evidenceAuthority.ts':return {assessOutreachRecord:()=>{throw Error('unexpected outreach')}};
 case '../goals/plan.ts':return {missingPermissions:async()=>[],goalArrangements:async()=>arrs};
 case '../../repos/cashCardFacts.ts':return {cardFactsForProject:async()=>facts,cardFactsForMany:async ids=>new Map(ids.map(id=>[id,facts.filter(f=>f.opportunityId===id)]))};
 case './revisionForecast.ts':return {executionRequestedQuantity};
 case '../cash/needs.ts':return {executionForecastNeedBinding:async()=>binding, executionForecastEvidenceAuthority:async n=>genericStamped||n.requestKey.includes(':goal=')?(binding?{forecast:binding}:null):{}};
 case '../cash/construct.ts':return {PRICE_SHOWN_FIELDS:precedent.PRICE_SHOWN_FIELDS};
 case '../cash/answers.ts':return {heldDeliveryProjectionWitnesses:delivery.heldDeliveryProjectionWitnesses,COLUMN:{payer:'payer',price:'price_cents',offer:'offer_scope',delivery:'delivery_method',exposure:'peak_funding_cents'},scopeReplacementConflicts:async()=>conflict,executionReadConflicts:async()=>conflict};
 case '../../repos/research.ts':return {getClaim:async id=>states.has(id)?{id,orchestrationId:states.get(id).orchestration_id,fragmentId:states.get(id).fragment_id}:null,getFragment:async id=>fragments.get(id)??null,claimSources:async ids=>new Map(ids.filter(id=>sources.has(id)).map(id=>[id,sources.get(id)]))};
 case '../../repos/construction.ts':return {listProjectConstructionFacts:async()=>[]};
 case '../../repos/cashPortfolio.ts':return {listOpportunities:async()=>[...openings.values()],listNeeds:async()=>lineage.needs,getOpportunity:async id=>id==='o'?lineage.opening():null};
 case '../../repos/industry.ts':return {listNodes:async()=>[]};
 default: {const linked=await lineageRead(p);if(linked)return linked;throw Error('unexpected import '+p);}
 }};
 // Keep production factObservations at the exact input boundary; quant posterior and
 // surrounding provider/repo effects are controlled doubles. Count actual admitted observations.
 const inferCashQuantity=(k,q)=>{const o=factObservations(k,q);observations.push([q,o.map(x=>x.obs)]);return o.length?{distributionJustified:true,contested:false,used:o.map(x=>x.obs),sources:o.map(x=>x.obs.source)}:null};
 const nodeFor=(k,q)=>{const o=factObservations(k,q);observations.push([q,o.map(x=>x.obs)]);return {key:q,observations:o}};
 const reconstruct=({nodes},key)=>({estimates:Object.fromEntries(nodes.map(x=>[x.key,{distributionJustified:false,samples:[]}]))});
 const deps={PRICE_SHOWN_FIELDS:precedent.PRICE_SHOWN_FIELDS,createHash:crypto.createHash,ANY_NAMED_MARKET:'the market this question names',readModule,digestOf,executionOutcomeScope,grounded:forecastGate.grounded,inferCashQuantity,nodeFor,reconstruct,COLUMN:{},MONEY_FIELD:{},COMPARABLE_DEMAND_FIELD:'comparableDemand',NEED_RESEARCHABLE_ENGINE_FIELDS:[],cardFact:async()=>null,mayReplace:()=>true,recordCardFact:async x=>{writes.push(x);facts.push({...x,id:x.field,createdAt:date,updatedAt:date})},recordCashEvent:async x=>events.push(x),BRAIN:'BRAIN',clamp:(s,n)=>s.slice(0,n),ageOf:()=>{throw Error('unexpected graph observation')}};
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
 return {arrs,openings,select:id=>{selected=id},delivery,deliveryState,bindNumeric,numeric,setGenericStamped:x=>genericStamped=x,setBinding:x=>binding=x,setConflict:x=>conflict=x,api,opportunity,facts,sources,states,fragments,writes,events,observations,lineage,add,write,load:()=>api.loadRevisionModel({...revision,strategy:{opportunityIds:[selected]},execution:{legs:[{...revision.execution.legs[0],opportunityId:selected}]}},contract),fingerprint:()=>api.revisionEvidenceFingerprint('p')};
}
let pass=0,fail=0;
async function test(name,fn){try{await fn();pass++;console.log('PASS',name)}catch(e){fail++;console.log('FAIL',name,e.message)}}
async function writerReject(field,claimText){const h=fixture();assert.equal(await h.write(field,claimText),'NO_EXECUTION_RECORD');assert.equal(h.writes.length,0);assert.equal(h.events.length,0)}
(async()=>{
 function root(h,field,kind,value,raw){
   const id='clm_old';h.states.set(id,{id,...status,claim_type:kind,claim:value});
   h.sources.set(id,{sourceUrl:'https://controlled.invalid/root',sourceDate:date});
   h.facts.push({id:'root',projectId:'p',opportunityId:'o',field,kind:'EVIDENCE',value,claimId:id,decidedBy:'BRAIN',needId:null,updatedAt:date});
   Object.assign(h.opportunity,raw);h.bindNumeric('directCost');
 }
 const part=(from='INDUSTRY_MAP',ref='map')=>({from,ref,name:'CONTROLLED buyer'});
 function choose(h,props={}) {const a={key:'test',structure:'test',relatedOpenings:[],demand:part(),need:null,supply:null,precedent:null,...props};h.arrs.push(a);h.select('arr_test');return a}
 async function hold(h,pattern='retained unverified'){const m=await h.load();assert(m.gaps.some(g=>g.includes(pattern)),JSON.stringify(m.gaps));assertForecastHeld(m);return m}
 async function clear(h){const m=await h.load();assert(!m.gaps.some(g=>/retained obsolete|retained unverified|retained RES-6|selected construction references/.test(g)),JSON.stringify(m.gaps));return m}
 for (const [label, mutate] of [
   ['missing claim and source',h=>{h.states.delete('clm_old');h.sources.delete('clm_old')}],
   ['missing fragment projection',h=>Object.assign(h.states.get('clm_old'),{witness_id:null,witness_project_id:null,witness_orchestration_id:null,witness_status:null})],
   ['foreign fragment project',h=>h.states.get('clm_old').witness_project_id='foreign'],
   ['changed exact retained root body',h=>Object.assign(h.states.get('clm_old'),{claim:'A payer was found',claim_type:'SOURCED_FACT'})],
 ]) await test('retained negative payer: '+label,async()=>{const h=fixture();root(h,'payer','NEGATIVE_EXISTENCE','No payer was found',{payer:'No payer was found'});choose(h,{relatedOpenings:['o']});mutate(h);await hold(h)});
 for (const [label, mutate] of [
   ['missing claim',h=>{h.states.delete('clm_old');h.sources.delete('clm_old')}],
   ['fragment no longer same project',h=>h.states.get('clm_old').witness_project_id='foreign'],
   ['mismatched rate claim body',h=>h.states.get('clm_old').claim='A whole purchase costs $0.01'],
 ]) await test('retained wrong whole price: '+label,async()=>{const h=fixture();root(h,'price','SOURCED_FACT','$0.01 to $0.05 per email',{priceCents:1});choose(h,{relatedOpenings:['o']});mutate(h);await hold(h)});
 await test('dependent projected raw term retained when ordinary root unavailable',async()=>{const h=fixture();root(h,'directCosts','SOURCED_FACT','Costs $500',{});h.opportunity.priceCents=400;h.facts.push({id:'dep',projectId:'p',opportunityId:'o',field:'price',kind:'RECOMMENDATION',decidedBy:'BRAIN',value:'$4',claimId:null,basis:'clm_old',updatedAt:date});choose(h,{relatedOpenings:['o']});h.states.delete('clm_old');h.sources.delete('clm_old');await hold(h)});
 await test('unselected missing claim remains unrelated',async()=>{const h=fixture();root(h,'payer','NEGATIVE_EXISTENCE','No payer was found',{payer:'No payer was found'});choose(h);h.states.delete('clm_old');h.sources.delete('clm_old');await clear(h)});
 await test('valid positive payer with matching scoped ACCEPTED provenance does not create held root',async()=>{const h=fixture();root(h,'payer','SOURCED_FACT','An identified payer',{payer:'An identified payer'});choose(h,{relatedOpenings:['o']});await clear(h)});
 for(const [name,modify] of [
 ['source missing',h=>h.sources.delete('clm_old')],
 ['missing join orchestration',h=>h.states.get('clm_old').witness_orchestration_id=null],
 ['wrong join orchestration',h=>h.states.get('clm_old').witness_orchestration_id='other'],
 ['wrong join fragment identity',h=>h.states.get('clm_old').witness_id='other'],
 ['noncitable fragment',h=>h.states.get('clm_old').witness_status='REJECTED'],
 ['current source invalidation',h=>h.sources.get('clm_old').invalidationMetAt=date],
 ['claim contradicted',h=>h.states.get('clm_old').contradiction_state='REFUTED'],
 ['claim no longer accepted',h=>h.states.get('clm_old').accepted=0],
 ])await test('selected direct positive payer provenance hold: '+name,async()=>{const h=fixture();root(h,'payer','SOURCED_FACT','An identified payer',{payer:'An identified payer'});modify(h);await hold(h)});
 for(const field of ['payer',...precedent.PRICE_SHOWN_FIELDS])await test('actual shownWorking badge with displaced/missing raw and unsupported '+field,async()=>{const h=fixture();root(h,field,'SOURCED_FACT','CONTROLLED historical fact',{payer:'OTHER',priceCents:999});h.facts.push({id:'other-badge',projectId:'p',opportunityId:'o',field:field==='payer'?'price':'payer',kind:'EVIDENCE',decidedBy:'PERSON',value:'CONTROLLED other supported badge'});assert(precedent.shownWorking(h.facts).has('o'));choose(h,{relatedOpenings:['o']});h.states.delete('clm_old');h.sources.delete('clm_old');await hold(h)});
 await test('direct unrelated displaced payer fact does not alone hold',async()=>{const h=fixture();root(h,'payer','SOURCED_FACT','CONTROLLED old',{payer:'CONTROLLED current'});h.states.delete('clm_old');h.sources.delete('clm_old');await clear(h)});
 await test('direct unproved nonmatching price does not alone hold',async()=>{const h=fixture();root(h,'price','SOURCED_FACT','$30',{priceCents:4000});h.states.delete('clm_old');h.sources.delete('clm_old');await clear(h)});
 await test('PERSON replacement remains not research projection',async()=>{const h=fixture();root(h,'payer','SOURCED_FACT','CONTROLLED person',{payer:'CONTROLLED person'});h.facts[0].kind='PERSON';h.facts[0].decidedBy='PERSON';choose(h,{relatedOpenings:['o']});h.states.delete('clm_old');h.sources.delete('clm_old');await clear(h)});
 await test('unclaimed local BRAIN exact payer projection held',async()=>{const h=fixture();root(h,'payer','SOURCED_FACT','CONTROLLED payer',{payer:'CONTROLLED payer'});h.facts[0].claimId=null;await hold(h)});
 await test('foreign root or foreign dependent cannot contaminate local opening',async()=>{const h=fixture();root(h,'directCosts','SOURCED_FACT','Cost $500',{});h.facts.push({id:'dep',projectId:'foreign',opportunityId:'o',field:'offer',kind:'RECOMMENDATION',basis:'clm_old',value:'control'});h.states.delete('clm_old');h.sources.delete('clm_old');await clear(h);h.facts[0].projectId='foreign';await clear(h)});
 await test('valid BLOCKED citable per-claim and dated historical no arbitrary age cutoff',async()=>{const h=fixture();root(h,'price','SOURCED_FACT','A whole purchase costs $30',{priceCents:3000});h.states.get('clm_old').witness_status='BLOCKED';h.sources.get('clm_old').sourceDate='2020-01-01T00:00:00Z';choose(h,{relatedOpenings:['o']});await clear(h)});
 await test('claim restoration clears only that hold and changes identities with same watermark',async()=>{const h=fixture();root(h,'payer','SOURCED_FACT','An identified payer',{payer:'An identified payer'});choose(h,{relatedOpenings:['o']});const before=await clear(h),fp0=await h.fingerprint();const old={...h.states.get('clm_old')};h.states.get('clm_old').witness_project_id='foreign';const denied=await hold(h),fp1=await h.fingerprint();assert.notEqual(denied.identity,before.identity);assert.notEqual(fp0,fp1);h.states.set('clm_old',old);const after=await clear(h),fp2=await h.fingerprint();assert.equal(after.identity,before.identity);assert.equal(fp2,fp0)});
 // Reuse affected historical negative and selected-arrangement controls.
 for(const [role,props] of [['precedent',{precedent:{opportunityId:'o'}}],['related',{relatedOpenings:['o']}],['demand',{demand:part('OPENING','o')}],['need',{need:part('OPENING','o')}],['supply',{supply:part('OPENING','o')}]])await test('previous exact negative payer still held: '+role,async()=>{const h=fixture();root(h,'payer','NEGATIVE_EXISTENCE','No payer was found',{payer:'No payer was found'});choose(h,props);await hold(h,'retained obsolete')});
 await test('previous exact rate on implicit same-buyer still held',async()=>{const h=fixture();root(h,'price','SOURCED_FACT','$0.01 to $0.05 per email',{priceCents:1,payer:'CONTROLLED buyer'});choose(h);await hold(h,'retained obsolete')});
 await test('previous ordinary dated expiry reason still held',async()=>{const h=fixture();root(h,'directCosts','SOURCED_FACT','Cost $500',{});h.facts.push({id:'dep',projectId:'p',opportunityId:'o',field:'offer',kind:'RECOMMENDATION',basis:'clm_old',value:'control'});h.sources.get('clm_old').validUntil=new Date(Date.now()-1000).toISOString();await hold(h,'retained obsolete')});
 await test('arrangement still consumes current negative payer evidence badge after raw displaced',async()=>{const h=fixture();root(h,'payer','NEGATIVE_EXISTENCE','No payer was found',{payer:'CONTROLLED new raw payer'});choose(h,{relatedOpenings:['o']});await hold(h,'retained obsolete')});
 await test('arrangement still consumes current rate evidence badge after raw price displaced',async()=>{const h=fixture();root(h,'price','SOURCED_FACT','$0.01 to $0.05 per email',{priceCents:3000});choose(h,{relatedOpenings:['o']});await hold(h,'retained obsolete')});
 await test('direct current raw displacement is not independently labelled obsolete',async()=>{const h=fixture();root(h,'payer','NEGATIVE_EXISTENCE','No payer was found',{payer:'CONTROLLED current raw payer'});await clear(h);choose(h,{relatedOpenings:['o']});await hold(h,'retained obsolete')});

 // The existing sessionPlanning read path compares the saved quant evidence,
 // not the newly computed model's identity. Exercise its exact function.
 const nativeBasis=compile(extract('server/services/planning/sessionPlanning.ts',['basisChanges','weighedBy']).replace(/\bimport\(/g,'readModule(')+'\nreturn basisChanges;');
 function currentBasis(h) {
   const parts={intent:'CONTROLLED',terms:'CONTROLLED',openings:{arr_test:'same-arrangement-id'}};
   const readModule=async p=>{assert.equal(p,'./revisionModel.ts');return {revisionEvidenceFingerprint:h.fingerprint}};
   return {parts,changes:new Function('planBasis','readModule',nativeBasis)(async()=>parts,readModule)};
 }
 const newContext=(h,props={})=>{
   const o={id:'context-only',projectId:'p',currency:'USD',title:'CONTROLLED context only',payer:'CONTROLLED unrelated',
       priceCents:null,peakFundingCents:null,mechanism:'OTHER',opportunitySignal:null,industry:'CONTROLLED industry',state:'OPEN',duplicateOfId:null,...props};
   h.openings.set(o.id,o);return o;
 };
 const membership=async (h,a)=>arrTarget(a,{projectId:'p',opportunities:new Map(h.openings)},priceModel.price,'USD').sameBuyer;
 async function checkDrift(h,mutate,reverse,modelChanged){
   const b=currentBasis(h),initial=await h.fingerprint(),saved={...b.parts,quantProjectId:'p',quantEvidence:initial};
   const plan={strategy:{opportunityIds:['arr_test']},chain:[]};
   assert.deepEqual(await b.changes('g',saved,plan,true),[]);
   await mutate();
   if(modelChanged)await modelChanged();
   assert.notEqual(await h.fingerprint(),initial,'same-watermark changed context left persisted evidence digest unchanged');
   assert((await b.changes('g',saved,plan,true)).some(x=>x.includes('quantitative evidence')),'stale published check did not invalidate');
   await reverse();
   assert.equal(await h.fingerprint(),initial);assert.deepEqual(await b.changes('g',saved,plan,true),[]);
 }
 await test('same-watermark unpriced membership changes the native model and invalidates saved review basis',async()=>{
   const h=fixture();root(h,'payer','NEGATIVE_EXISTENCE','No payer was found',{payer:'No payer was found'});
   const a=choose(h),o=newContext(h),before=await h.load(),m0=await membership(h,a);assert(!m0.includes(o.id));
   await checkDrift(h,async()=>{o.payer=a.demand.name},async()=>{o.payer='CONTROLLED unrelated'},async()=>{
     assert((await membership(h,a)).includes(o.id));assert.notEqual((await h.load()).identity,before.identity);
   });
 });
 await test('unpriced same-buyer duplicate change invalidates saved check',async()=>{
   const h=fixture(),a=choose(h),o=newContext(h,{payer:a.demand.name});assert((await membership(h,a)).includes(o.id));
   await checkDrift(h,async()=>{o.duplicateOfId='o'},async()=>{o.duplicateOfId=null},async()=>assert(!(await membership(h,a)).includes(o.id)));
 });
 await test('unpriced signal change with stable membership invalidates persisted check',async()=>{
   const h=fixture(),a=choose(h),o=newContext(h,{payer:a.demand.name});
   const target=()=>arrTarget(a,{projectId:'p',opportunities:new Map(h.openings)},priceModel.price,'USD');
   const m0=target().sameBuyer;
   await checkDrift(h,async()=>{o.opportunitySignal='CONTROLLED_SIGNAL'},async()=>{o.opportunitySignal=null},async()=>{
     assert.deepEqual(target().sameBuyer,m0);assert.equal(target().opportunitySignal,'CONTROLLED_SIGNAL');
   });
 });
 await test('priced mechanism same-watermark change invalidates persisted check',async()=>{
   const h=fixture(),a=choose(h),o=newContext(h,{payer:a.demand.name,priceCents:2500});
   await checkDrift(h,async()=>{o.mechanism='CONTROLLED_OTHER'},async()=>{o.mechanism='OTHER'});
 });
 await test('nonpriced construction source disappearance invalidates persisted check',async()=>{
   const h=fixture(),a=choose(h),o=newContext(h,{payer:a.demand.name,sourceClaimId:'context-claim'});
   const origin={sourceUrl:'https://controlled.invalid/context',sourceDate:date};h.sources.set('context-claim',origin);
   h.states.set('context-claim',{id:'context-claim',...status,claim:'CONTROLLED buyer source'});
   await checkDrift(h,async()=>{h.sources.delete('context-claim')},async()=>{h.sources.set('context-claim',origin)});
 });
 await test('unpriced title/payment terms change invalidates persisted check',async()=>{
   const h=fixture(),a=choose(h),o=newContext(h,{payer:a.demand.name,buyingSignal:'CONTROLLED prepaid'});
   await checkDrift(h,async()=>{o.buyingSignal='CONTROLLED payment in arrears'},async()=>{o.buyingSignal='CONTROLLED prepaid'});
 });

 for (const [name,field,from,to] of [
   ['unpriced delivery context','deliveryMethod','CONTROLLED digital','CONTROLLED in person'],
   ['unpriced settlement context','paymentTerms','CONTROLLED prepaid','CONTROLLED arrears'],
   ['unpriced construction eligibility','state','OPEN','ARCHIVED'],
 ]) await test(name+' invalidates persisted check',async()=>{
   const h=fixture(),a=choose(h),o=newContext(h,{payer:a.demand.name,[field]:from});
   await checkDrift(h,async()=>{o[field]=to},async()=>{o[field]=from});
 });
 await test('row order and nonsemantic activity do not invalidate unchanged context',async()=>{
   const h=fixture();choose(h);const o=newContext(h),before=await h.fingerprint();o.internalNote='not construction evidence';
   const first=h.openings.get('o');h.openings.delete('o');h.openings.set('o',first);
   assert.equal(await h.fingerprint(),before);
 });
 console.log(JSON.stringify({pass,fail}));if(fail)process.exitCode=1;
})().catch(e=>{console.error(e);process.exitCode=1});
