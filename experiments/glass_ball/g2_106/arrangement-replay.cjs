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
const arrSource=fs.readFileSync(__dirname+'/arrangement-target-source.ts','utf8').replace(/^export /gm,'');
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
 case '../quant/knowledge.ts':return {loadCashKnowledge:async()=>knowledge,forgetKnowledge:()=>{}};
 case '../../db/database.ts':return {getDb:()=>({all:async(q,ids)=>ids.flatMap(id=>states.has(id)?[Object.fromEntries(Object.entries(states.get(id)).filter(([key])=>new RegExp('\\b'+key+'\\b').test(q.split('FROM')[0])))]:[])})};
 case '../cash/providers/instantly.ts':return {instantlyCapacity:async()=>({perDay:20}),instantlyMeasuredRates:async()=>null};
 case '../goals/portfolio.ts':return {statedContactsPerDay:()=>20,measuredReplyInterval:()=>null,withMeasuredReply:()=>{throw Error('unexpected outreach')}};
 case '../goals/evidenceAuthority.ts':return {assessOutreachRecord:()=>{throw Error('unexpected outreach')}};
 case '../goals/plan.ts':return {missingPermissions:async()=>[],goalArrangements:async()=>arrs};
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
 async function hold(h,pattern='retained obsolete'){const m=await h.load();assert(m.gaps.some(g=>g.includes(pattern)),JSON.stringify(m.gaps));assertForecastHeld(m);return m}
 async function clear(h){const m=await h.load();assert(!m.gaps.some(g=>/retained obsolete|retained RES-6|selected construction references/.test(g)),JSON.stringify(m.gaps));return m}
 for(const [role,props] of [['precedent',{precedent:{opportunityId:'o'}}],['related opening',{relatedOpenings:['o']}],['demand',{demand:part('OPENING','o')}],['need',{need:part('OPENING','o')}],['supply',{supply:part('OPENING','o')}]])await test('historical negative payer retained on selected '+role,async()=>{const h=fixture();root(h,'payer','NEGATIVE_EXISTENCE','No payer was found',{payer:'No payer was found'});choose(h,props);await hold(h)});
 await test('implicit native same-buyer member exposes historical rate misread',async()=>{const h=fixture();root(h,'price','SOURCED_FACT','$0.01 to $0.05 per email',{priceCents:1,payer:'CONTROLLED buyer'});choose(h);await hold(h)});
 await test('selected related member RES-6 denial without expired claim',async()=>{const h=fixture();const value='Brain, with a person reviewing';h.opportunity.fulfillmentOwner=value;h.facts.push({id:'legacy',projectId:'p',opportunityId:'o',field:'fulfillment',kind:'RECOMMENDATION',decidedBy:'BRAIN',value,claimId:null,needId:null});choose(h,{relatedOpenings:['o']});await hold(h,'retained RES-6')});
 await test('unselected arrangement does not poison selected unrelated one',async()=>{const h=fixture();root(h,'payer','NEGATIVE_EXISTENCE','No payer was found',{payer:'No payer was found'});choose(h);h.arrs.push({...h.arrs[0],key:'other',relatedOpenings:['o']});await clear(h)});
 await test('selected missing and foreign members held without foreign fact use',async()=>{const h=fixture();h.openings.set('foreign',{id:'foreign',projectId:'foreign'});choose(h,{relatedOpenings:['foreign','missing']});await hold(h,'selected construction references')});
 await test('member removal changes model identity and clears specific stale hold',async()=>{const h=fixture();root(h,'payer','NEGATIVE_EXISTENCE','No payer was found',{payer:'No payer was found'});const a=choose(h,{relatedOpenings:['o']}),before=await hold(h);a.relatedOpenings=[];const after=await clear(h);assert.notEqual(before.identity,after.identity)});
 await test('current valid member mapping changes identity even with same watermark and numeric inputs',async()=>{const h=fixture();h.opportunity.payer='OTHER';const a=choose(h),before=await clear(h);a.relatedOpenings=['o'];const after=await clear(h);assert.notEqual(before.identity,after.identity)});
 await test('direct selected card behavior still holds',async()=>{const h=fixture();root(h,'payer','NEGATIVE_EXISTENCE','No payer was found',{payer:'No payer was found'});await hold(h)});
 console.log(JSON.stringify({pass,fail}));if(fail)process.exitCode=1;
})().catch(e=>{console.error(e);process.exitCode=1});
