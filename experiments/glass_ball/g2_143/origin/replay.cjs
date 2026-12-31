'use strict';
const fs=require('node:fs'),assert=require('node:assert/strict'),ts=require('typescript'),crypto=require('node:crypto');
const {DatabaseSync}=require('node:sqlite'); const createHash=crypto.createHash; const L=require('../g2-142-writer-owned/lineage-fixture.cjs'), F=require('../g2-142-writer-owned/fee-fixture.cjs'), O=require('../g2-142-writer-owned/outcome-fixture.cjs'), C=require('../g2-142-writer-owned/capacity-fixture.cjs');
const [root,ledgerPath,nativeRoot]=process.argv.slice(2);
const initialArgs=process.argv;process.argv=[...initialArgs.slice(0,2),nativeRoot];const N=require('./commercial_slice.cjs');process.argv=initialArgs;
if(!root||!ledgerPath)throw Error('usage: node replay.cjs source-root actual-ledger.json');
const read=p=>fs.readFileSync(root+'/'+p,'utf8');
function extract(path,names,constants=[]){
 const src=ts.createSourceFile(path,read(path),ts.ScriptTarget.Latest,true);
 assert.equal(src.parseDiagnostics.length,0);
 const selected=src.statements.filter(x=>(ts.isFunctionDeclaration(x)&&names.includes(x.name?.text))||(ts.isVariableStatement(x)&&x.declarationList.declarations.some(d=>constants.includes(d.name.getText(src))))).map(x=>x.getText(src).replace(/^export /,''));
 for(const name of names)assert(selected.some(x=>x.includes('function '+name+'(')),'missing '+name);
 return selected.join('\n');
}
function compile(src){const r=ts.transpileModule(src,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});if(r.diagnostics.length)console.error(r.diagnostics.map(d=>[d.start,ts.flattenDiagnosticMessageText(d.messageText,' ')]));assert.equal(r.diagnostics.length,0);return r.outputText;}
const path='server/services/planning/revisionModel.ts';
const names=['validExecutionEvidence','executionEvidenceValue','operationalEstimate','loadRevisionModel','revisionEvidenceFingerprint','claimStates'];
for(const n of ['canonicalExecutionRecord','boundExecutionRecord','executionRecordExcerptMatches','sourceValidity','arrangementAggregate','assessedExecutionRecord','currentExecutionClaim','executionClaimEligible','directExecutionClaim','executionSourceAttested','executionFragmentAttested','executionAskScopeSuffix','executionAskScopeMatches','executionAskWitnesses','parseExecutionScope'])if(read(path).includes('function '+n+'('))names.push(n);
names.push(...['numericResearchVerdictCurrent','ordinaryNumericValueMatches','historicalNeedCandidates','differentExecutionAskScope','executionScopeTerm','executionScopeHasTerm','executionRescopeTerms','executionResearchQuestionCurrent','executionResearchOrigin','executionResearchQuestion','scopeExecutionAsk','heldObsoleteProjectionWitnesses','executionObsoleteAfter','executionEvidenceConflict','ordinaryNumericRefreshBoundary']);
const transportCode=extract('server/domain/executionAskTransport.ts',['executionNeedKey','executionNeedIdentity','executionNeedReserved','mentionsExecutionAsk','explicitDimensions','executionDimensionsDeclaration','executionAskTransport','executionQuestionMatchesFragment','executionQuestionDigest'],['EXECUTION_ASK_SCOPE_MARKER','EXECUTION_ASK_SCOPE_END','DIMENSIONS_MARKER','DIMENSIONS_END','EXECUTION_DIMENSIONS','EXECUTION_EVIDENCE_FIELDS','unknown']);
const modelCode=extract(path,names,['integer','OUTCOME_DEFINITION','EXECUTION_RECORD_KEYS','EXECUTION_SOURCE_MAX_AGE_DAYS',...(read(path).includes('const EXECUTION_ASK_SCOPE_FIELDS')?['EXECUTION_ASK_SCOPE_FIELDS','EXECUTION_RESEARCH_DEFINITIONS','EXECUTION_SCOPE_ORIGIN','EXECUTION_SCOPE_CLARIFICATION','MATERIAL_ASK_SCOPE_FIELDS']:[])]).replace(/await import\(/g,'await readModule(');
const writerCode=extract('server/services/cash/answers.ts',['isExecutionField','writeExecutionEvidenceAnswer','writeEvidenceAnswerOrWhy','scopeReplacementConflicts','executionReadConflicts','sameExecutionRefreshScope','executionRescopeEvidence','heldDeliveryProjectionWitnesses','deliveryReading'],['BRAIN','COLUMN','PATHWAY_ROUND_ASKED','RESEARCH_ONLY_DELIVERY','RESEARCH_ONLY_FULFILMENT'])
 + '\n' + extract('server/repos/cashCardFacts.ts',['mapFact','cardFact','recordEvidenceFact','replaceEvidenceFactIfStill']) 
 + '\n' + extract('server/services/cash/needs.ts',['executionForecastEvidenceAuthority','forecastNeedReceipts','forecastNeedReceipt','executionForecastNeedBinding','forecastStamp','forecastOrigin','currentForecastRequirement','refuse','sameForecastStamp','raiseNeed','raiseExecutionForecastNeed','executionForecastNeedCurrent']);
const forecastCode=extract('server/services/planning/revisionForecast.ts',['executionRequestedQuantity','forecastExecutionRevision','raiseOrdinaryForecastNeed','meetsRequirement']).replace(/await import\(/g,'await readModule(');
const conditionCode=extract('server/services/cash/conditions.ts',['readNeedCondition','executionQuestionField']).replace(/await import\(/g,'await readModule(');
const allocationCode=extract('server/services/cash/operate.ts',['executionNeedQuestionReady']).replace(/await import\(/g,'await readModule(');
const observationCode=extract('server/services/quant/knowledge.ts',['factObservations','lineageOf'],['CASH_QUANTITIES','factObservationCache']);
const factObservations=new Function(compile(observationCode+'\nreturn factObservations;'))();
const scopePath='server/domain/sessionPlanning.ts';
const executionOutcomeScope=fs.existsSync(root+'/'+scopePath)?new Function(compile(extract(scopePath,['executionOutcomeScope'])+'\nreturn executionOutcomeScope;'))():undefined;
const arrangementCode=extract('server/services/cash/goalScenario.ts',['arrangementTarget','openingsByPayer'],['payerIndexCache','ARRANGEMENT_ID_PREFIX']);
const source=compile(conditionCode+'\n'+allocationCode+'\n'+forecastCode+'\n'+arrangementCode+'\n'+transportCode+'\n'+modelCode+'\n'+writerCode.replace(/await import\(/g,'await readModule(')+'\nreturn {readNeedCondition,executionNeedQuestionReady,executionForecastNeedBinding,boundExecutionRecord,executionClaimEligible,executionFragmentAttested,executionAskWitnesses,forecastExecutionRevision,executionRequestedQuantity,executionResearchQuestion,executionResearchQuestionCurrent,raiseNeed,raiseExecutionForecastNeed,executionForecastNeedCurrent,executionEvidenceValue,executionRecordExcerptMatches,loadRevisionModel,revisionEvidenceFingerprint,EXECUTION_EVIDENCE_FIELDS,arrangementTarget,writeEvidenceAnswerOrWhy,scopeExecutionAsk,executionDimensionsDeclaration,executionReadConflicts,executionForecastEvidenceAuthority,heldDeliveryProjectionWitnesses,mapFact};');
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
const date=new Date(Date.now()-86400000).toISOString(), status={accepted:1,sourced:1,derived:0,claim_type:'SOURCED_FACT',validation_state:'SOURCED',contradiction_state:'UNCHALLENGED',retrieval_state:'RETRIEVED',evidence_excerpt:'CONTROLLED retained source passage',fragment_id:'controlled-fragment',orchestration_id:'controlled-round',witness_id:'controlled-fragment',witness_orchestration_id:'controlled-round',witness_project_id:'p',witness_geography:scope.basis.geography,witness_timeframe:scope.basis.timeframe,witness_population:scope.basis.population,witness_definitions:scope.basis.definitions,geography:'CONTROLLED US-MI',timeframe:'CONTROLLED last month',population:'CONTROLLED exact buyer cohort',definition:'CONTROLLED exact transaction scope',scope_match:JSON.stringify(scope)}, mappedStatus={accepted:true,sourced:true,derived:false,claimType:'SOURCED_FACT',validationState:'SOURCED',contradictionState:'UNCHALLENGED'}, defaultOpportunity={id:'o',projectId:'p',currency:'USD',title:'Controlled opening',humanHours:null};
const revision={goalId:'g',strategy:{opportunityIds:['o']},execution:{legs:[{opportunityId:'o',lastContactDay:1,deliveryDay:11,settlesDay:11}]}};
const contract={digest:'controlled',terms:{windowDays:30}};
function fixture(){
 const opportunity={...defaultOpportunity};let arrangement=null;let selection=revision;
 const controlled=N.fixture();controlled.model.legs[0].fees=null;const committed={...controlled.r,revisionId:'rev-1',digest:N.revisionDigest(controlled.r)}; let history=[committed], currentContract=controlled.contract, goal={id:'g',projectId:'p',intent:'controlled'};const raised=[];
 const facts=[],claims=new Map(),fragments=new Map(),sources=new Map(),states=new Map(),writes=[],events=[],observations=[];
 const lineage={needs:[],events:[],rounds:new Map()};
 const sqlite=new DatabaseSync(':memory:'); sqlite.exec('CREATE TABLE cash_card_facts(id TEXT PRIMARY KEY,project_id TEXT NOT NULL,opportunity_id TEXT NOT NULL,field TEXT NOT NULL,kind TEXT NOT NULL,value TEXT NOT NULL,claim_id TEXT,need_id TEXT,basis TEXT,assumptions TEXT,uncertainty TEXT,decided_by TEXT NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL,UNIQUE(opportunity_id,field))');
 let counter=0;
 const db={dialect:'sqlite',all:async(q,ids)=>sqlite.prepare(q).all(...ids),run:async(q,ids)=>({changes:Number(sqlite.prepare(q).run(...ids).changes)}),transaction:async fn=>{sqlite.exec('BEGIN');try{const v=await fn();sqlite.exec('COMMIT');return v;}catch(e){sqlite.exec('ROLLBACK');throw e}}};
 const getClaim=async id=>claims.get(id)??null,getFragment=async id=>fragments.get(id)??null;
 const cashEventsOfKindInProject=async(p,k)=>k==='CASH_PATHWAY_ROUND_ASKED'?lineage.events:events.filter(e=>e.kind===k);
 const cashEventsOfKind=async(o,k)=>events.filter(e=>e.opportunityId===o&&e.kind===k);
 const listNeeds=async()=>lineage.needs;
 const missionsForRounds=async ids=>new Map(ids.map(id=>[id,lineage.rounds.get(id)]));
 const citableClaims=async orch=>[...claims.values()].filter(c=>c.orchestrationId===orch);
 const getOpportunity=async id=>id==='o'?opportunity:null;
 const recordCashEvent=async e=>events.push({...e,id:'ce-'+(++counter),createdAt:new Date().toISOString()});
 const rows=()=>sqlite.prepare('SELECT * FROM cash_card_facts').all().map(api.mapFact);
 const sync=()=>{facts.splice(0,facts.length,...rows())};
 L.prepare(lineage,opportunity);
 const lineageRead=L.reads(lineage);
 const knowledge={facts,sources,opportunities:new Map([['o',opportunity]]),estimates:new Map(),watermark:'controlled'};
 const digestOf=x=>crypto.createHash('sha256').update(JSON.stringify(x)).digest('hex');
 const readModule=async p=>{
 switch(p){
 case '../../repos/register.ts':return {getWorkstream:async id=>id==='g'?goal:id==='another-goal'?{id,projectId:'p',intent:'controlled'}:null};
 case '../planning/sessionPlanning.ts':return {currentContract:async()=>currentContract,revisions:async()=>history};
 case './revisionForecast.ts':
 case '../planning/revisionForecast.ts':return {executionRequestedQuantity:api.executionRequestedQuantity};
 case '../planning/revisionModel.ts':return api;
 case './revisionModel.ts':return {loadRevisionModel:async()=>controlled.model,executionResearchQuestion:api.executionResearchQuestion};
 case '../goals/reasoning/evaluatorPool.ts':return {sharedEvaluator:()=>({revision:async job=>N.evaluateRevision({...job,worlds:100}),close:async()=>{}})};
 case '../goals/committeeSpecialists.ts':return {committeeContextOf:async()=>({answers:[],degraded:[],reviews:[]}),startSpecialistReview:async()=>{throw Error('unexpected paid specialist')}};
 case '../goals/target.ts':return {readTarget:async()=>({projectId:'p',daysLeft:30,resources:'x'})};
 case '../cash/goalScenario.ts':return {composeGoalModel:async()=>({considered:[{opportunity:arrangement?{...opportunity,id:'arr_controlled'}:opportunity,...priceModel}],estimates:[]}),arrangementTarget:api.arrangementTarget,ARRANGEMENT_ID_PREFIX:'arr_'};
 case '../quant/knowledge.ts':return {loadCashKnowledge:async()=>knowledge,forgetKnowledge:()=>{}};
 case '../../db/database.ts':return {getDb:()=>({all:async(q,ids)=>ids.flatMap(id=>states.has(id)?[states.get(id)]:[])})};
 case '../cash/providers/instantly.ts':return {instantlyCapacity:async()=>({perDay:20}),instantlyMeasuredRates:async()=>null};
 case '../goals/portfolio.ts':return {statedContactsPerDay:()=>20,measuredReplyInterval:()=>null,withMeasuredReply:()=>{throw Error('unexpected outreach')}};
 case '../goals/evidenceAuthority.ts':return {assessOutreachRecord:()=>{throw Error('unexpected outreach')}};
 case '../goals/plan.ts':return {missingPermissions:async()=>[],goalArrangements:async()=>arrangement?[arrangement]:[]};
 case '../../repos/cashCardFacts.ts':return {cardFact:async()=>null,cardFactsForProject:async()=>rows(),cardFactsForMany:async()=>new Map([['o',rows()]])};
 case '../../repos/research.ts':return {getClaim,getFragment,claimSources:async ids=>new Map(ids.filter(id=>sources.has(id)).map(id=>[id,sources.get(id)]))};
 case '../../repos/cashMode.ts':return {cashEventsOfKindInProject,cashEventsOfKind};
 case '../cash/conditions.ts':return {questionKey:L.key,ordinaryEconomicField:()=>false};
 case './needs.ts':
 case '../cash/needs.ts':return {executionForecastEvidenceAuthority:api.executionForecastEvidenceAuthority,executionForecastNeedCurrent:api.executionForecastNeedCurrent,raiseExecutionForecastNeed:api.raiseExecutionForecastNeed,raiseNeed:api.raiseNeed};
 case '../cash/answers.ts':return {COLUMN:{},heldDeliveryProjectionWitnesses:api.heldDeliveryProjectionWitnesses,executionReadConflicts:api.executionReadConflicts};
 case '../cash/construct.ts':return {PRICE_SHOWN_FIELDS:[]};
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
 const deps={cashNow:()=>new Date(),reviewPlan:N.reviewPlan,evaluateRevision:N.evaluateRevision,
 openNeedForKey:async(p,key)=>lineage.needs.find(n=>n.projectId===p&&n.requestKey===key&&n.state==='OPEN')??null,
 occurrencesOf:async(p,key)=>lineage.needs.filter(n=>n.projectId===p&&n.requestKey===key).length,
 createNeedOnce:async input=>{const need={...input,id:'generated-'+(++counter),createdAt:new Date().toISOString(),state:'OPEN'};lineage.needs.push(need);raised.push(need);return {need,created:true}},
 ANY_NAMED_MARKET:'the market this question names',OUTREACH_EVIDENCE_POLICY:'CONTROLLED',readModule,digestOf,createHash,executionOutcomeScope,grounded:(kind,detail)=>({kind,detail}),inferCashQuantity,nodeFor,reconstruct,MONEY_FIELD:{},COMPARABLE_DEMAND_FIELD:'comparableDemand',NEED_RESEARCHABLE_ENGINE_FIELDS:[],getDb:()=>db,newId:()=>String(++counter),nowIso:()=>new Date().toISOString(),getClaim,getFragment,getOpportunity,listNeeds,cashEventsOfKindInProject,cashEventsOfKind,missionsForRounds,citableClaims,recordCashEvent,clamp:(s,n)=>s.slice(0,n),ageOf:()=>{throw Error('unexpected graph observation')},operatingFactsOf:()=>({}),operatingFit:()=>({kind:'UNKNOWN'}),breaksOperatingModel:()=>false,listWorkflows:async()=>[],readCapabilities:async()=>[],payerKey:x=>x??'',buyerPopulationName:x=>x};
 const api=new Function(...Object.keys(deps),source)(...Object.values(deps));
 async function write(field,record,excerpt,{mutate,legacy=false,generated=null}={}){
  const orch='round-'+field,candidate='candidate-'+field,claimId=field,fragmentId='frag-'+field;
  const text=JSON.stringify(record);
  const dims=generated?{...scope.basis,definitions:'Payment processing fee per collected order in the stated currency'}:scope.basis;
  const claimScope={...scope,basis:dims};
  const need=generated??L.need(field,{id:'need-'+field,candidateId:candidate,nextStep:'CONTROLLED exact question'+(legacy?'':api.executionDimensionsDeclaration(dims))});
  const statement=api.scopeExecutionAsk(need.nextStep,opportunity,field,need);
  if(!generated)lineage.needs.push(need);else need.candidateId=candidate;lineage.rounds.set(candidate,L.round(candidate,orch));
  lineage.captured.set(candidate,{id:candidate,projectId:'p',statement});
  const claim={id:claimId,claim:text,...mappedStatus,retrievalState:'RETRIEVED',evidenceExcerpt:excerpt,fragmentId,orchestrationId:orch,geography:dims.geography,timeframe:dims.timeframe,population:dims.population,definition:dims.definitions,scopeMatch:claimScope,sourceUrl:'https://controlled.invalid/'+field,sourceDate:date};
  claims.set(claimId,claim); fragments.set(fragmentId,{id:fragmentId,orchestrationId:orch,projectId:'p',status:'ACCEPTED',question:statement,...dims});
  sources.set(claimId,{sourceUrl:claim.sourceUrl,sourceDate:date});
  states.set(claimId,{id:claimId,...status,claim:text,evidence_excerpt:excerpt,fragment_id:fragmentId,witness_id:fragmentId,orchestration_id:orch,witness_orchestration_id:orch,witness_status:'ACCEPTED',scope_match:JSON.stringify(claimScope),witness_definitions:dims.definitions,definition:dims.definitions});
  if(mutate)mutate({need,claim,fragment:fragments.get(fragmentId),lineage,states});
  const result=await api.writeEvidenceAnswerOrWhy({opportunity,field,needId:need.id,claim});
  sync();return result;
 }
 function heldDelivery(asArrangement=false){
   const value='Researched and assembled by Brain, reviewed before it is sent.';
   opportunity.deliveryMethod=value;
   sqlite.prepare('INSERT INTO cash_card_facts VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)').run('delivery-projection','p','o','delivery','RECOMMENDATION',value,null,null,'prior unsupported recommendation',null,null,'BRAIN',date,date);
   sync();if(asArrangement){arrangement={key:'controlled',relatedOpenings:['o'],demand:{name:'',from:'OPENING',ref:'o'}};selection={...revision,strategy:{opportunityIds:['arr_controlled']},execution:null}};
 }
 async function generate() {
  const claim={id:'origin',claim:'Controlled original source: buyer demand',...mappedStatus,retrievalState:'RETRIEVED',evidenceExcerpt:'Controlled source buyer demand passage',fragmentId:'origin-fragment',orchestrationId:'origin-round',geography:scope.basis.geography,timeframe:scope.basis.timeframe,population:scope.basis.population,definition:scope.basis.definitions,scopeMatch:scope,sourceUrl:'https://controlled.invalid/origin',sourceDate:date};
  Object.assign(opportunity,{sourceClaimId:claim.id,fragmentId:claim.fragmentId,orchestrationId:claim.orchestrationId,source:claim.sourceUrl,buyingSignal:claim.claim,payer:'Controlled buyer',priceCents:100000});claims.set(claim.id,claim);fragments.set(claim.fragmentId,{id:claim.fragmentId,orchestrationId:claim.orchestrationId,projectId:'p',status:'ACCEPTED',...scope.basis});
  selection=controlled.r;const val=await api.forecastExecutionRevision({revision:controlled.r,contract:controlled.contract,digest:committed.digest,revisionId:committed.revisionId,required:.99});
  const need=raised.find(n=>n.requestKey.endsWith(':paymentFees'));
  assert(need,'native forecast did not generate fee need '+JSON.stringify(val.grounds));
  return {need,val};
 }
 return {api,generate,controlled,committed,raised,changeHistory:(x)=>{history=x},changeContract:(x)=>{currentContract=x},changeGoal:(x)=>{goal=x},opportunity,facts,states,observations,claims,fragments,events,lineage,write,heldDelivery,sqlite,readFor:(rev,con)=>api.loadRevisionModel(rev,con),load:()=>api.loadRevisionModel(selection,raised.length?currentContract:contract),fingerprint:()=>api.revisionEvidenceFingerprint('p')};
}
let pass=0,fail=0;
async function test(name,fn){try{await fn();pass++;console.log('PASS',name)}catch(e){fail++;console.log('FAIL',name,e.stack)}}
const quote=(field)=>field==='paymentFees'?F.fixtureQuote(rec(field)):['deliveryCapacity','executionFixedCosts'].includes(field)?C.quote(field,rec(field)):O.quote(field,rec(field));
const readRecord=(h,f,result)=>{const l=result.legs[0];if(f==='paymentFees')return l.fees;if(f==='deliveryCapacity')return l.capacity;if(f==='executionFixedCosts')return l.fixedCosts;return h.observations.filter(([n])=>n===f).flatMap(([,o])=>o).length>0;};

(async()=>{
 await test('native forecast missing fee generates raised receipt and current authority',async()=>{const h=fixture();try{
  const {need,val}=await h.generate();console.log('FORECAST',JSON.stringify({gap:val.grounds.find(g=>g.detail.includes('paymentFees')),needID:need.id,requestKey:need.requestKey,question:need.nextStep,receipt:h.events.find(e=>e.detail.needId===need.id)}));
  assert.equal(need.requestKey,'question:o:goal=g:paymentFees'); assert.equal(await h.api.executionForecastNeedCurrent(need,'paymentFees'),true);assert.equal(await h.api.executionNeedQuestionReady(h.opportunity,need),true);assert.equal((await h.api.readNeedCondition(need)).holds,false);
  const authority=await h.api.executionForecastEvidenceAuthority(need,'paymentFees');assert.equal(authority.forecast.goalId,'g');
  assert.equal(await h.write('paymentFees',records.paymentFees,quote('paymentFees'),{generated:need}),true);
  assert.equal(h.facts.length,1);assert.equal((await h.api.readNeedCondition(need)).holds,true);const v=await h.load();assert.deepEqual(v.legs[0].fees,records.paymentFees);console.log('AUTHORITY',JSON.stringify(authority));
 }finally{h.sqlite.close()}});
 for(const [name,mutation] of [
 ['later revision changes quantity',(h,n)=>{const r=structuredClone(h.committed);r.execution.legs[0].priceCents++;r.revisionId='rev-2';r.digest=N.revisionDigest(r);h.changeHistory([h.committed,r])}],
 ['wrong-goal need key',(h,n)=>{n.requestKey='question:o:goal=foreign:paymentFees'}],
 ['receipt absent',(h,n)=>{h.events.splice(h.events.findIndex(e=>e.detail.needId===n.id),1)}],
 ['receipt wrong project',(h,n)=>{h.events.find(e=>e.detail.needId===n.id).projectId='foreign'}],
 ['origin source changed',(h,n)=>{h.claims.get('origin').evidenceExcerpt+=' changed'}],
 ['receipt duplicate',(h,n)=>{h.events.push({...h.events.find(e=>e.detail.needId===n.id),id:'duplicate'})}],
 ['goal cancelled',(h,n)=>{h.changeGoal({id:'g',projectId:'p',cancelledAt:date})}],
 ['foreign fragment',(h,n)=>{h.fragments.get('origin-fragment').projectId='foreign'}]
 ])await test('native generated ask writer rejects '+name,async()=>{const h=fixture();try{const {need}=await h.generate();mutation(h,need);assert.equal(await h.write('paymentFees',records.paymentFees,quote('paymentFees'),{generated:need}),'EXECUTION_SOURCE_NOT_CURRENT');assert.equal(h.facts.length,0);}finally{h.sqlite.close()}});
 
 await test('native generated written fact does not transfer to different objective quantity; same quantity retained',async()=>{const h=fixture();try{
  const {need}=await h.generate();assert.equal(await h.write('paymentFees',records.paymentFees,quote('paymentFees'),{generated:need}),true);
  const foreign=structuredClone(h.controlled.r);foreign.goalId='another-goal';const contract={...h.controlled.contract,goalId:'another-goal'};
  assert.deepEqual((await h.readFor(foreign,contract)).legs[0].fees,records.paymentFees);
  foreign.execution.legs[0].priceCents++;
  assert.equal((await h.readFor(foreign,contract)).legs[0].fees,null);
 }finally{h.sqlite.close()}});
 await test('native current source after write is invalidated across allocation, need close, loader and fingerprint',async()=>{const h=fixture();try{
  const {need}=await h.generate();assert.equal(await h.write('paymentFees',records.paymentFees,quote('paymentFees'),{generated:need}),true);
  const v=await h.load(),fp=await h.fingerprint();h.claims.get('origin').evidenceExcerpt+=' changed';
  assert.equal(await h.api.executionNeedQuestionReady(h.opportunity,need),false);
  assert.equal((await h.api.readNeedCondition(need)).holds,false);const after=await h.load();
  assert.equal(after.legs[0].fees,null);assert.notEqual(v.identity,after.identity);assert.notEqual(fp,await h.fingerprint());assert.equal(h.facts.length,1);
 }finally{h.sqlite.close()}});
 await test('native same goal later unchanged requirement reuses exact occurrence, not new receipt',async()=>{const h=fixture();try{
  const {need}=await h.generate();const r={...h.committed,revisionId:'rev-2'};h.changeHistory([h.committed,r]);assert.equal(await h.api.executionForecastNeedCurrent(need,'paymentFees'),true);
  await h.api.forecastExecutionRevision({revision:h.controlled.r,contract:h.controlled.contract,digest:r.digest,revisionId:r.revisionId,required:.99});
  assert.equal(h.raised.filter(n=>n.requestKey.endsWith(':paymentFees')).length,1);assert.equal(h.events.filter(e=>e.detail.needId===need.id).length,1);
 }finally{h.sqlite.close()}});
 console.log(JSON.stringify({passed:pass,failed:fail,scope:'controlled native forecast orchestration, native forecast evaluator, exact rendered question, native raiseNeed/receipt, test-double repository backing the need/receipt, native writer and SQLite cash fact and native loader'}));if(fail)process.exitCode=1;
})().catch(e=>{console.error(e);process.exitCode=1});
