'use strict';
const fs=require('node:fs'),assert=require('node:assert/strict'),ts=require('typescript'),crypto=require('node:crypto');
const {DatabaseSync}=require('node:sqlite'); const createHash=crypto.createHash; const L=require('./lineage-fixture.cjs'), F=require('./fee-fixture.cjs'), O=require('./outcome-fixture.cjs'), C=require('./capacity-fixture.cjs');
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
for(const n of ['canonicalExecutionRecord','boundExecutionRecord','executionRecordExcerptMatches','sourceValidity','arrangementAggregate','assessedExecutionRecord','currentExecutionClaim','executionClaimEligible','directExecutionClaim','executionSourceAttested','executionFragmentAttested','executionAskScopeSuffix','executionAskScopeMatches','executionAskWitnesses','parseExecutionScope'])if(read(path).includes('function '+n+'('))names.push(n);
names.push(...['numericResearchVerdictCurrent','ordinaryNumericValueMatches','historicalNeedCandidates','differentExecutionAskScope','executionScopeTerm','executionScopeHasTerm','executionRescopeTerms','executionResearchQuestionCurrent','executionResearchOrigin','scopeExecutionAsk','heldObsoleteProjectionWitnesses','executionObsoleteAfter','executionEvidenceConflict','ordinaryNumericRefreshBoundary']);
const transportCode=extract('server/domain/executionAskTransport.ts',['executionNeedKey','executionNeedIdentity','mentionsExecutionAsk','explicitDimensions','executionDimensionsDeclaration','executionAskTransport','executionQuestionMatchesFragment','executionQuestionDigest'],['EXECUTION_ASK_SCOPE_MARKER','EXECUTION_ASK_SCOPE_END','DIMENSIONS_MARKER','DIMENSIONS_END','EXECUTION_DIMENSIONS','EXECUTION_EVIDENCE_FIELDS','unknown']);
const modelCode=extract(path,names,['integer','OUTCOME_DEFINITION','EXECUTION_RECORD_KEYS','EXECUTION_SOURCE_MAX_AGE_DAYS',...(read(path).includes('const EXECUTION_ASK_SCOPE_FIELDS')?['EXECUTION_ASK_SCOPE_FIELDS','EXECUTION_RESEARCH_DEFINITIONS','EXECUTION_SCOPE_ORIGIN','MATERIAL_ASK_SCOPE_FIELDS']:[])]).replace(/\bimport\(/g,'readModule(');
const writerCode=extract('server/services/cash/answers.ts',['isExecutionField','writeExecutionEvidenceAnswer','writeEvidenceAnswerOrWhy','scopeReplacementConflicts','executionReadConflicts','sameExecutionRefreshScope','executionRescopeEvidence','heldDeliveryProjectionWitnesses','deliveryReading'],['BRAIN','COLUMN','PATHWAY_ROUND_ASKED','RESEARCH_ONLY_DELIVERY','RESEARCH_ONLY_FULFILMENT'])
 + '\n' + extract('server/repos/cashCardFacts.ts',['mapFact','cardFact','recordEvidenceFact','replaceEvidenceFactIfStill']) 
 + '\n' + extract('server/services/cash/needs.ts',['executionForecastEvidenceAuthority','forecastNeedReceipts','forecastNeedReceipt','executionForecastNeedBinding','forecastStamp','forecastOrigin','currentForecastRequirement']);
const observationCode=extract('server/services/quant/knowledge.ts',['factObservations','lineageOf'],['CASH_QUANTITIES','factObservationCache']);
const factObservations=new Function(compile(observationCode+'\nreturn factObservations;'))();
const scopePath='server/domain/sessionPlanning.ts';
const executionOutcomeScope=fs.existsSync(root+'/'+scopePath)?new Function(compile(extract(scopePath,['executionOutcomeScope'])+'\nreturn executionOutcomeScope;'))():undefined;
const arrangementCode=extract('server/services/cash/goalScenario.ts',['arrangementTarget','openingsByPayer'],['payerIndexCache','ARRANGEMENT_ID_PREFIX']);
const source=compile(arrangementCode+'\n'+transportCode+'\n'+modelCode+'\n'+writerCode.replace(/\bimport\(/g,'readModule(')+'\nreturn {executionEvidenceValue,executionRecordExcerptMatches,loadRevisionModel,revisionEvidenceFingerprint,EXECUTION_EVIDENCE_FIELDS,arrangementTarget,writeEvidenceAnswerOrWhy,scopeExecutionAsk,executionDimensionsDeclaration,executionReadConflicts,executionForecastEvidenceAuthority,heldDeliveryProjectionWitnesses,mapFact};');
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
 case '../../repos/register.ts':return {getWorkstream:async()=>({intent:'controlled'})};
 case '../goals/target.ts':return {readTarget:async()=>({projectId:'p',daysLeft:30,resources:'x'})};
 case '../cash/goalScenario.ts':return {composeGoalModel:async()=>({considered:[{opportunity:arrangement?{...opportunity,id:'arr_controlled'}:opportunity,...priceModel}],estimates:[]}),arrangementTarget:api.arrangementTarget,ARRANGEMENT_ID_PREFIX:'arr_'};
 case '../quant/knowledge.ts':return {loadCashKnowledge:async()=>knowledge,forgetKnowledge:()=>{}};
 case '../../db/database.ts':return {getDb:()=>({all:async(q,ids)=>ids.flatMap(id=>states.has(id)?[states.get(id)]:[])})};
 case '../cash/providers/instantly.ts':return {instantlyCapacity:async()=>({perDay:20}),instantlyMeasuredRates:async()=>null};
 case '../goals/portfolio.ts':return {statedContactsPerDay:()=>20,measuredReplyInterval:()=>null,withMeasuredReply:()=>{throw Error('unexpected outreach')}};
 case '../goals/evidenceAuthority.ts':return {assessOutreachRecord:()=>{throw Error('unexpected outreach')}};
 case '../goals/plan.ts':return {missingPermissions:async()=>[],goalArrangements:async()=>arrangement?[arrangement]:[]};
 case '../../repos/cashCardFacts.ts':return {cardFactsForProject:async()=>rows(),cardFactsForMany:async()=>new Map([['o',rows()]])};
 case '../../repos/research.ts':return {getClaim,getFragment,claimSources:async ids=>new Map(ids.filter(id=>sources.has(id)).map(id=>[id,sources.get(id)]))};
 case '../../repos/cashMode.ts':return {cashEventsOfKindInProject,cashEventsOfKind};
 case '../cash/conditions.ts':return {questionKey:L.key,ordinaryEconomicField:()=>false};
 case '../cash/needs.ts':return {executionForecastEvidenceAuthority:api.executionForecastEvidenceAuthority};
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
 const deps={ANY_NAMED_MARKET:'the market this question names',OUTREACH_EVIDENCE_POLICY:'CONTROLLED',readModule,digestOf,createHash,executionOutcomeScope,grounded:(kind,detail)=>({kind,detail}),inferCashQuantity,nodeFor,reconstruct,MONEY_FIELD:{},COMPARABLE_DEMAND_FIELD:'comparableDemand',NEED_RESEARCHABLE_ENGINE_FIELDS:[],getDb:()=>db,newId:()=>String(++counter),nowIso:()=>new Date().toISOString(),getClaim,getFragment,getOpportunity,listNeeds,cashEventsOfKindInProject,cashEventsOfKind,missionsForRounds,citableClaims,recordCashEvent,clamp:(s,n)=>s.slice(0,n),ageOf:()=>{throw Error('unexpected graph observation')},operatingFactsOf:()=>({}),operatingFit:()=>({kind:'UNKNOWN'}),breaksOperatingModel:()=>false,listWorkflows:async()=>[],readCapabilities:async()=>[],payerKey:x=>x??'',buyerPopulationName:x=>x};
 const api=new Function(...Object.keys(deps),source)(...Object.values(deps));
 async function write(field,record,excerpt,{mutate,legacy=false}={}){
  const orch='round-'+field,candidate='candidate-'+field,claimId=field,fragmentId='frag-'+field;
  const text=JSON.stringify(record);
  const dims=scope.basis;
  const need=L.need(field,{id:'need-'+field,candidateId:candidate,nextStep:'CONTROLLED exact question'+(legacy?'':api.executionDimensionsDeclaration(dims))});
  const statement=api.scopeExecutionAsk(need.nextStep,opportunity,field,need);
  lineage.needs.push(need);lineage.rounds.set(candidate,L.round(candidate,orch));
  lineage.captured.set(candidate,{id:candidate,projectId:'p',statement});
  const claim={id:claimId,claim:text,...mappedStatus,retrievalState:'RETRIEVED',evidenceExcerpt:excerpt,fragmentId,orchestrationId:orch,geography:dims.geography,timeframe:dims.timeframe,population:dims.population,definition:dims.definitions,scopeMatch:scope,sourceUrl:'https://controlled.invalid/'+field,sourceDate:date};
  claims.set(claimId,claim); fragments.set(fragmentId,{id:fragmentId,orchestrationId:orch,projectId:'p',status:'ACCEPTED',question:statement,...dims});
  sources.set(claimId,{sourceUrl:claim.sourceUrl,sourceDate:date});
  states.set(claimId,{id:claimId,...status,claim:text,evidence_excerpt:excerpt,fragment_id:fragmentId,witness_id:fragmentId,orchestration_id:orch,witness_orchestration_id:orch,witness_status:'ACCEPTED'});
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
 return {api,opportunity,facts,states,observations,claims,fragments,events,lineage,write,heldDelivery,sqlite,load:()=>api.loadRevisionModel(selection,contract),fingerprint:()=>api.revisionEvidenceFingerprint('p')};
}
let pass=0,fail=0;
async function test(name,fn){try{await fn();pass++;console.log('PASS',name)}catch(e){fail++;console.log('FAIL',name,e.stack)}}
const quote=(field)=>field==='paymentFees'?F.fixtureQuote(rec(field)):['deliveryCapacity','executionFixedCosts'].includes(field)?C.quote(field,rec(field)):O.quote(field,rec(field));
const readRecord=(h,f,result)=>{const l=result.legs[0];if(f==='paymentFees')return l.fees;if(f==='deliveryCapacity')return l.capacity;if(f==='executionFixedCosts')return l.fixedCosts;return h.observations.filter(([n])=>n===f).flatMap(([,o])=>o).length>0;};
(async()=>{
 const ledger=JSON.parse(fs.readFileSync(ledgerPath));
 for(const c of [...F.cases(ledger).map(x=>({...x,field:'paymentFees'})),...C.cases(ledger),...O.cases(ledger)].filter(x=>x.name.startsWith('actual')&&!x.ok)){
  // D9 is unqualified historical evidence. Never add an invented accepted
  // fragment/ask to its source; independently challenge the retained passage
  // with the native parser, then verify empty storage/read remains closed.
  await test('real D9 negative native quote parser (no metadata retrofit) '+c.name,async()=>{const h=fixture();try{
    assert.equal(h.api.executionRecordExcerptMatches(c.field,JSON.stringify(c.record),c.quote,['deliveryCapacity','paymentFees','executionFixedCosts'].includes(c.field)?c.currency??'USD':null),false);assert.equal(h.facts.length,0);
    assert.equal(h.events.length,0);const l=await h.load();assert.equal(readRecord(h,c.field,l),c.field.startsWith('execution')&&c.field!=='executionFixedCosts'?false:null);
  }finally{h.sqlite.close()}});
 }
 for(const f of Object.keys(records)){
  await test('controlled exact writer -> native loader '+f,async()=>{const h=fixture();try{
    assert.equal(await h.write(f,records[f],quote(f)),true);assert.equal(h.facts.length,1);assert.equal(h.events.length,1);
    const v=await h.load();const expected=f.startsWith('execution')&&f!=='executionFixedCosts'?true:records[f];assert.deepEqual(readRecord(h,f,v),expected);assert(v.legs[0].sources.includes(f));
    const fp=await h.fingerprint();
    h.fragments.get('frag-'+f).question+=' alteration'; h.observations.length=0;
    const lost=await h.load();assert.equal(readRecord(h,f,lost),typeof expected==='boolean'?false:null);assert(!lost.legs[0].sources.includes(f));assert.notEqual(lost.identity,v.identity);assert.notEqual(await h.fingerprint(),fp);
  }finally{h.sqlite.close()}});
 }
 for(const [name,mutate] of [
 ['fragment missing original question',({fragment})=>{fragment.question='legacy text'}],
 ['fragment altered dimension',({fragment})=>{fragment.population='different population'}],
 ['fragment noncitable',({fragment})=>{fragment.status='RUNNING'}],
 ['need goal-generated without authority',({need})=>{need.requestKey='question:o:goal=g:paymentFees'}],
 ['need repointed',({need})=>{need.candidateId='missing'}],
 ['need changed terms',({need})=>{need.nextStep+=' changed'}],
 ['candidate exact scope missing',({lineage})=>{lineage.captured.get('candidate-paymentFees').statement='no immutable scope'}],
 ]) await test('controlled refusal '+name,async()=>{const h=fixture();try{assert.equal(await h.write('paymentFees',records.paymentFees,quote('paymentFees'),{mutate}),'EXECUTION_SOURCE_NOT_CURRENT');assert.equal(h.facts.length,0);assert.equal(h.events.length,0);}finally{h.sqlite.close()}});
 await test('controlled legacy ask without original dimensions refuses writer',async()=>{const h=fixture();try{assert.equal(await h.write('paymentFees',records.paymentFees,quote('paymentFees'),{legacy:true}),'EXECUTION_SOURCE_NOT_CURRENT');assert.equal(h.facts.length,0);}finally{h.sqlite.close()}});
 for(const arrangement of [false,true])await test('native loader holds unsupported retained delivery '+(arrangement?'arrangement member':'direct opening'),async()=>{const h=fixture();try{h.heldDelivery(arrangement);const result=await h.load();assert(result.gaps.some(x=>x.includes('retained RES-6 delivery recommendation')&&x.includes('Nothing records what delivering this requires')));const fp=await h.fingerprint();h.opportunity.deliveryMethod='corrected different unsupported text';assert(!(await h.load()).gaps.some(x=>x.includes('retained RES-6 delivery recommendation')));assert.notEqual(await h.fingerprint(),fp);}finally{h.sqlite.close()}});
 await test('post-write observed contradiction holds read and fingerprint',async()=>{const h=fixture();try{assert.equal(await h.write('paymentFees',records.paymentFees,quote('paymentFees')),true);const before=await h.load(),fp=await h.fingerprint();const c=h.claims.get('paymentFees');const revised={...c,id:'opposing',claim:'{"basisPoints":990,"fixedCents":30}'};h.claims.set(revised.id,revised);const after=await h.load();assert.equal(after.legs[0].fees,null);assert.notEqual(before.identity,after.identity);assert.notEqual(fp,await h.fingerprint());}finally{h.sqlite.close()}});
 console.log(JSON.stringify({passed:pass,failed:fail,scope:'captured native functions with controlled storage/repo boundaries; D9 negatives no admission; not whole app or GB2 qualification'}));if(fail)process.exitCode=1;
})().catch(e=>{console.error(e);process.exitCode=1});
