'use strict';
const fs=require('node:fs'),assert=require('node:assert/strict'),ts=require('typescript'),crypto=require('node:crypto');
const L=require('./lineage-fixture.cjs'), F=require('./fee-fixture.cjs'), O=require('./outcome-fixture.cjs'), C=require('./capacity-fixture.cjs');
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
for(const n of ['canonicalExecutionRecord','boundExecutionRecord','executionRecordExcerptMatches','sourceValidity','arrangementAggregate','assessedExecutionRecord','currentExecutionClaim','executionClaimEligible','directExecutionClaim','executionSourceAttested','executionFragmentAttested','executionAskScopeSuffix','executionResearchQuestionCurrent','executionAskScopeMatches','executionScopeTerm','executionScopeHasTerm','executionRescopeTerms','differentExecutionAskScope','historicalNeedCandidates','executionAskWitnesses','parseExecutionScope'])if(read(path).includes('function '+n+'('))names.push(n);
const domainPath='server/domain/executionAskTransport.ts';
const domain=fs.existsSync(root+'/'+domainPath)?read(domainPath).replace(/^import .*;$/gm,'').replace(/^export /gm,''):'';
const modelCode=domain+'\n'+extract(path,names,['integer','EXECUTION_EVIDENCE_FIELDS','OUTCOME_DEFINITION','EXECUTION_RECORD_KEYS','EXECUTION_SOURCE_MAX_AGE_DAYS',...(read(path).includes('const EXECUTION_ASK_SCOPE_FIELDS')?['EXECUTION_SCOPE_ORIGIN','EXECUTION_ASK_SCOPE_FIELDS','MATERIAL_ASK_SCOPE_FIELDS','EXECUTION_ASK_SCOPE_MARKER','EXECUTION_ASK_SCOPE_END']:[])]).replace(/\bimport\(/g,'readModule(');
const writerCode='';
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
const date=new Date(Date.now()-86400000).toISOString(), status={accepted:1,sourced:1,derived:0,claim_type:'SOURCED_FACT',validation_state:'SOURCED',contradiction_state:'UNCHALLENGED',retrieval_state:'RETRIEVED',evidence_excerpt:'CONTROLLED retained source passage',fragment_id:'controlled-fragment',orchestration_id:'controlled-round',witness_id:'controlled-fragment',witness_orchestration_id:'controlled-round',witness_project_id:'p',witness_geography:scope.basis.geography,witness_timeframe:scope.basis.timeframe,witness_population:scope.basis.population,witness_definitions:scope.basis.definitions,geography:'CONTROLLED US-MI',timeframe:'CONTROLLED last month',population:'CONTROLLED exact buyer cohort',definition:'CONTROLLED exact transaction scope',scope_match:JSON.stringify(scope)}, mappedStatus={accepted:true,sourced:true,derived:false,claimType:'SOURCED_FACT',validationState:'SOURCED',contradictionState:'UNCHALLENGED'}, defaultOpportunity={id:'o',projectId:'p',currency:'USD',title:'Controlled opening',humanHours:null};
const revision={goalId:'g',strategy:{opportunityIds:['o']},execution:{legs:[{opportunityId:'o',startDay:1,lastContactDay:1,deliveryDay:11,settlesDay:11,contactsPerDay:12,maxOrders:5,priceCents:3000}]}};
const contract={digest:'controlled',terms:{windowDays:30,currency:'USD'}};
const executionRequestedQuantity=new Function('executionOutcomeScope',compile(extract('server/services/planning/revisionForecast.ts',['executionRequestedQuantity'],['integer'])+'\nreturn executionRequestedQuantity;'))(executionOutcomeScope);
function fixture(){
 const opportunity={...defaultOpportunity};
 const facts=[],sources=new Map(),states=new Map(),fragments=new Map(),writes=[],events=[],observations=[];
 const lineage={needs:[],events:[],rounds:new Map()}; let binding={goalId:'other',quantity:executionRequestedQuantity('paymentFees',revision.execution.legs[0],contract.terms),origin:'origin',receiptId:'receipt'}, conflict=false, genericStamped=false;
 L.prepare(lineage,opportunity);
 const lineageRead=L.reads(lineage);
 const knowledge={facts,sources,opportunities:new Map([['o',opportunity]]),estimates:new Map(),watermark:'controlled'};
 const digestOf=x=>crypto.createHash('sha256').update(JSON.stringify(x)).digest('hex');
 const readModule=async p=>{
 switch(p){
 case '../../repos/register.ts':return {getWorkstream:async()=>({intent:'controlled'})};
 case '../goals/target.ts':return {readTarget:async()=>({projectId:'p',daysLeft:30,resources:'x'})};
 case '../cash/goalScenario.ts':return {composeGoalModel:async()=>({considered:[{opportunity,...priceModel}],estimates:[]})};
 case '../quant/knowledge.ts':return {loadCashKnowledge:async()=>knowledge,forgetKnowledge:()=>{}};
 case '../../db/database.ts':return {getDb:()=>({all:async(q,ids)=>ids.flatMap(id=>states.has(id)?[Object.fromEntries(Object.entries(states.get(id)).filter(([key])=>new RegExp('\\b'+key+'\\b').test(q.split('FROM')[0])))]:[])})};
 case '../cash/providers/instantly.ts':return {instantlyCapacity:async()=>({perDay:20}),instantlyMeasuredRates:async()=>null};
 case '../goals/portfolio.ts':return {statedContactsPerDay:()=>20,measuredReplyInterval:()=>null,withMeasuredReply:()=>{throw Error('unexpected outreach')}};
 case '../goals/evidenceAuthority.ts':return {assessOutreachRecord:()=>{throw Error('unexpected outreach')}};
 case '../goals/plan.ts':return {missingPermissions:async()=>[]};
 case '../../repos/cashCardFacts.ts':return {cardFactsForProject:async()=>facts};
 case './revisionForecast.ts':return {executionRequestedQuantity};
 case '../cash/needs.ts':return {executionForecastNeedBinding:async()=>binding, executionForecastEvidenceAuthority:async n=>genericStamped||n.requestKey.includes(':goal=')?(binding?{forecast:binding}:null):{}};
 case '../cash/answers.ts':return {scopeReplacementConflicts:async()=>conflict,executionReadConflicts:async()=>conflict};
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
 const deps={createHash:crypto.createHash,ANY_NAMED_MARKET:'the market this question names',readModule,digestOf,executionOutcomeScope,grounded:(kind,detail)=>({kind,detail}),inferCashQuantity,nodeFor,reconstruct,COLUMN:{},MONEY_FIELD:{},COMPARABLE_DEMAND_FIELD:'comparableDemand',NEED_RESEARCHABLE_ENGINE_FIELDS:[],cardFact:async()=>null,mayReplace:()=>true,recordCardFact:async x=>{writes.push(x);facts.push({...x,id:x.field,createdAt:date,updatedAt:date})},recordCashEvent:async x=>events.push(x),BRAIN:'BRAIN',clamp:(s,n)=>s.slice(0,n),ageOf:()=>{throw Error('unexpected graph observation')}};
 const api=new Function(...Object.keys(deps),source)(...Object.values(deps));
 function add(field,text=rec(field),value=rec(field),kind='EVIDENCE'){
  const orch='round-'+field, candidate='candidate-'+field;
  states.set(field,{id:field,...status,evidence_excerpt:field==='paymentFees'?F.fixtureQuote(text):['deliveryCapacity','executionFixedCosts'].includes(field)?C.quote(field,text):O.quote(field,text),orchestration_id:orch,witness_orchestration_id:orch,fragment_id:'fragment-'+field,witness_id:'fragment-'+field,claim:text});
  lineage.needs.push(L.need(field,{id:'need-'+field,candidateId:candidate}));
  lineage.rounds.set(candidate,L.round(candidate,orch));
  L.capture(lineage,candidate,opportunity,field,lineage.needs.at(-1));
  fragments.set('fragment-'+field,{id:'fragment-'+field,projectId:'p',orchestrationId:orch,question:lineage.captured.get(candidate).statement,...L.dimensions});
  sources.set(field,{sourceUrl:'https://controlled.invalid/'+field,sourceDate:date});
  facts.push({id:field,opportunityId:'o',projectId:'p',field,kind,value,claimId:field,needId:'need-'+field,createdAt:date,updatedAt:date});
 }
 async function write(field,claimText){
  states.set(field,{id:field,...status,claim:claimText});sources.set(field,{sourceUrl:'https://controlled.invalid/'+field,sourceDate:date});
  return api.writeEvidenceAnswerOrWhy({opportunity,field,needId:null,claim:{id:field,claim:claimText,...mappedStatus,sourceUrl:'https://controlled.invalid/'+field,sourceDate:date}});
 }
 return {setGenericStamped:x=>genericStamped=x,setBinding:x=>binding=x,setConflict:x=>conflict=x,api,opportunity,facts,sources,states,fragments,writes,events,observations,lineage,add,write,load:()=>api.loadRevisionModel(revision,contract),fingerprint:()=>api.revisionEvidenceFingerprint('p')};
}
let pass=0,fail=0;
async function test(name,fn){try{await fn();pass++;console.log('PASS',name)}catch(e){fail++;console.log('FAIL',name,e.message)}}
async function writerReject(field,claimText){const h=fixture();assert.equal(await h.write(field,claimText),'NO_EXECUTION_RECORD');assert.equal(h.writes.length,0);assert.equal(h.events.length,0)}
(async()=>{
 for(const c of C.cases(JSON.parse(fs.readFileSync(ledgerPath)))) await test('capacity/cost excerpt '+c.field+' '+c.name,async()=>{const h=fixture();h.opportunity.currency=c.currency;h.add(c.field,JSON.stringify(c.record),JSON.stringify(c.record));h.states.get(c.field).evidence_excerpt=c.quote;assert.deepEqual((await h.load()).legs[0][c.field==='deliveryCapacity'?'capacity':'fixedCosts'],c.ok?c.record:null)});
 await test('fixed costs currency correction invalidates both identities',async()=>{const h=fixture();h.add('executionFixedCosts');const a=await h.load(),af=await h.fingerprint();h.opportunity.currency='CAD';const b=await h.load();assert.equal(b.legs[0].fixedCosts,null);assert.notEqual(a.identity,b.identity);assert.notEqual(af,await h.fingerprint())});
 for(const c of O.cases(JSON.parse(fs.readFileSync(ledgerPath)))) await test('outcome excerpt '+c.field+' '+c.name,async()=>{const h=fixture();h.add(c.field,JSON.stringify(c.record),JSON.stringify(c.record));h.states.get(c.field).evidence_excerpt=c.quote;await h.load();const obs=h.observations.filter(x=>x[0]===c.field).flatMap(x=>x[1]);assert.equal(obs.length>0,c.ok);if(c.ok)assert.deepEqual(obs[0].value,{kind:'COUNT',successes:c.record.successes,trials:c.record.trials})});
 await test('outcome quote correction invalidates both identities before quant admission',async()=>{const h=fixture();h.add('executionSuccess');const a=await h.load(),af=await h.fingerprint();h.states.get('executionSuccess').evidence_excerpt='Refund policy only';h.observations.length=0;const b=await h.load();assert.equal(b.legs[0].executionSuccess,null);assert.equal(h.observations.flatMap(x=>x[1]).length,0);assert.notEqual(a.identity,b.identity);assert.notEqual(af,await h.fingerprint())});
 for(const c of F.cases(JSON.parse(fs.readFileSync(ledgerPath)))) await test('fee excerpt '+c.name,async()=>{const h=fixture();h.opportunity.currency=c.currency;h.add('paymentFees',JSON.stringify(c.record),JSON.stringify(c.record));h.states.get('paymentFees').evidence_excerpt=c.quote;assert.deepEqual((await h.load()).legs[0].fees,c.ok?c.record:null)});
 await test('fee currency correction invalidates both fingerprints even without opening price',async()=>{const h=fixture();h.add('paymentFees');const a=await h.load(),af=await h.fingerprint();h.opportunity.currency='CAD';const b=await h.load();assert.equal(b.legs[0].fees,null);assert.notEqual(a.identity,b.identity);assert.notEqual(af,await h.fingerprint())});
 await test('fee excerpt correction invalidates both fingerprints',async()=>{const h=fixture();h.add('paymentFees');const a=await h.load(),af=await h.fingerprint();h.states.get('paymentFees').evidence_excerpt='Unrelated text';const b=await h.load();assert.equal(b.legs[0].fees,null);assert.notEqual(a.identity,b.identity);assert.notEqual(af,await h.fingerprint())});
 const fee=rec('paymentFees');
 await test('loader preserves all explicitly attested execution inputs',async()=>{const h=fixture();for(const f of ['paymentFees','deliveryCapacity','executionFixedCosts','executionSuccess'])h.add(f);const result=await h.load(),l=result.legs[0];assert.deepEqual(l.fees,records.paymentFees);assert.deepEqual(l.capacity,records.deliveryCapacity);assert.deepEqual(l.fixedCosts,records.executionFixedCosts);assert.equal(l.executionSuccess.distributionJustified,true);assert.deepEqual(h.observations[0][1][0].value,{kind:'COUNT',successes:99,trials:100})});
 await test('loader rejects persisted valid but altered fee under same accepted claim',async()=>{const h=fixture();h.add('paymentFees',fee,'{"basisPoints":0,"fixedCents":0}');const l=(await h.load()).legs[0];assert.equal(l.fees,null);assert(!l.sources.includes('paymentFees'))});
 await test('loader rejects old first-record fee against ambiguous claim',async()=>{const h=fixture();h.add('paymentFees',fee+' and {"basisPoints":900,"fixedCents":30}',fee);assert.equal((await h.load()).legs[0].fees,null)});
 await test('loader rejects structured capacity under unrelated source text',async()=>{const h=fixture();h.add('deliveryCapacity','Supplier terms unspecified');assert.equal((await h.load()).legs[0].capacity,null)});
 await test('loader rejects altered success count before actual quant observation',async()=>{const h=fixture();h.add('executionSuccess',rec('executionSuccess'),JSON.stringify({...records.executionSuccess,successes:100}));const l=(await h.load()).legs[0];assert.equal(l.executionSuccess,null);assert.equal(h.observations.flatMap(x=>x[1]).length,0)});
 await test('loader rejects recommendation with current sourced claim before quant observation',async()=>{const h=fixture();h.add('executionSuccess',rec('executionSuccess'),rec('executionSuccess'),'RECOMMENDATION');assert.equal((await h.load()).legs[0].executionSuccess,null);assert.equal(h.observations.flatMap(x=>x[1]).length,0)});
 await test('loader rejects duplicate-key stored fee even if last value matches claim',async()=>{const h=fixture();h.add('paymentFees',fee,'{"basisPoints":999,"basisPoints":290,"fixedCents":30}');assert.equal((await h.load()).legs[0].fees,null)});
 await test('loader permits canonical key reordering and retains accepted claim',async()=>{const h=fixture();h.add('paymentFees',fee,'{"fixedCents":30,"basisPoints":290}');const l=(await h.load()).legs[0];assert.deepEqual(l.fees,records.paymentFees);assert(l.sources.includes('paymentFees'))});
 await test('claim-only contradiction changes review identity and retained fingerprint',async()=>{const h=fixture();h.add('paymentFees');const a=await h.load(),af=await h.fingerprint();h.states.get('paymentFees').claim+=' conflicting {"basisPoints":0,"fixedCents":0}';const b=await h.load();assert.equal(b.legs[0].fees,null);assert.notEqual(a.identity,b.identity);assert.notEqual(af,await h.fingerprint())});
 await test('withdrawn source still rejects previously exact record',async()=>{const h=fixture();h.add('paymentFees');h.states.get('paymentFees').accepted=0;assert.equal((await h.load()).legs[0].fees,null)});
 for(const [label,change] of [['contested',{contradiction_state:'CONTESTED'}],['refuted',{contradiction_state:'REFUTED'}],['unverified',{validation_state:'NO_EVIDENCE'}],['derived',{derived:1}],['forecast',{claim_type:'FORECAST'}],['missing derived status',{derived:null}]])await test('loader rejects still accepted '+label+' operational claim and changes both identities',async()=>{const h=fixture();h.add('paymentFees');h.add('executionSuccess');const a=await h.load(),af=await h.fingerprint();Object.assign(h.states.get('paymentFees'),change);Object.assign(h.states.get('executionSuccess'),change);h.observations.length=0;const b=await h.load();assert.equal(b.legs[0].fees,null);assert.equal(b.legs[0].executionSuccess,null);assert.equal(h.observations.flatMap(x=>x[1]).length,0);assert.notEqual(a.identity,b.identity);assert.notEqual(af,await h.fingerprint())});
 await test('loader accepts current exact quotation with supported status',async()=>{const h=fixture();h.add('paymentFees');Object.assign(h.states.get('paymentFees'),{claim_type:'QUOTATION',contradiction_state:'SUPPORTED'});assert.deepEqual((await h.load()).legs[0].fees,records.paymentFees)});
 await test('source expires without any card or claim text change and changes both identities',async()=>{const h=fixture();h.add('paymentFees');const a=await h.load(),af=await h.fingerprint();h.sources.get('paymentFees').validUntil=new Date(Date.now()-1000).toISOString();const b=await h.load();assert.equal(b.legs[0].fees,null);assert.notEqual(a.identity,b.identity);assert.notEqual(af,await h.fingerprint())});
 for(const [label,change] of [
 ['unretrieved',{retrieval_state:'DISCOVERED'}],['missing passage',{evidence_excerpt:null}],['blank passage',{evidence_excerpt:' '}],['missing fragment',{fragment_id:null}],['missing geography',{geography:null}],['missing timeframe',{timeframe:null}],['missing population',{population:null}],['missing definition',{definition:null}],['missing scope verdict',{scope_match:null}],['malformed scope verdict',{scope_match:'{'}],
 ['fragment absent',{witness_id:null}],['fragment wrong id',{witness_id:'other'}],['fragment wrong project',{witness_project_id:'other'}],
 ['fragment wrong orchestration',{witness_orchestration_id:'other'}],['fragment missing timeframe',{witness_timeframe:null}],['fragment changed geography',{witness_geography:'unrelated geography'}],
 ['fragment changed unit',{witness_definitions:'different unit'}],['fragment wildcard',{witness_geography:'the market this question names'}],
 ['fragment basis substring only',{witness_geography:'US',scope_match:JSON.stringify({...scope,basis:{...scope.basis,geography:'industry'}})}],
 ['fragment basis mismatched',{scope_match:JSON.stringify({...scope,basis:{...scope.basis,definitions:'different unit'}})}],
 ['scope mismatch',{scope_match:JSON.stringify({...scope,population:'MISMATCH'})}],['scope NA',{scope_match:JSON.stringify({...scope,geography:'NOT_APPLICABLE'})}],['missing basis',{scope_match:JSON.stringify({...scope,basis:{...scope.basis,definitions:null}})}]
 ]) await test('loader holds '+label+' and changes both identities',async()=>{const h=fixture();h.add('paymentFees');h.add('executionSuccess');const a=await h.load(),af=await h.fingerprint();Object.assign(h.states.get('paymentFees'),change);Object.assign(h.states.get('executionSuccess'),change);h.observations.length=0;const b=await h.load();assert.equal(b.legs[0].fees,null);assert.equal(b.legs[0].executionSuccess,null);assert.equal(h.observations.flatMap(x=>x[1]).length,0);assert.notEqual(a.identity,b.identity);assert.notEqual(af,await h.fingerprint())});
 for(const [label,mutate] of [...L.mutations,...L.scopeMutations]) await test('loader lineage refuses '+label+' and invalidates both identities',async()=>{const h=fixture();h.add('paymentFees');const a=await h.load(),af=await h.fingerprint();assert.deepEqual(a.legs[0].fees,records.paymentFees);mutate(h.lineage);const b=await h.load();assert.equal(b.legs[0].fees,null);assert.notEqual(a.identity,b.identity);assert.notEqual(af,await h.fingerprint())});
 await test('loader detects copied already admitted record on another card',async()=>{const h=fixture();h.add('paymentFees');h.facts[0].needId='other';const b=await h.load();assert.equal(b.legs[0].fees,null)});
 await test('loader after exact rescope admits only new scoped source, corrupt chain invalidates both identities',async()=>{const h=fixture();h.add('paymentFees');L.rescope(h.lineage,'paymentFees','need-paymentFees');const a=await h.load(),af=await h.fingerprint();assert.deepEqual(a.legs[0].fees,records.paymentFees);
 h.lineage.rescopes.push({...h.lineage.rescopes[0],id:'fork',detail:{...h.lineage.rescopes[0].detail,candidateId:'other'}});const b=await h.load();assert.equal(b.legs[0].fees,null);assert.notEqual(a.identity,b.identity);assert.notEqual(af,await h.fingerprint())});
 await test('loader old fact retained after legitimate rescope is not current evidence',async()=>{const h=fixture();h.add('paymentFees');const a=await h.load(),af=await h.fingerprint();assert.deepEqual(a.legs[0].fees,records.paymentFees);
 const {oldRound}=L.rescope(h.lineage,'paymentFees','need-paymentFees');h.states.get('paymentFees').orchestration_id=oldRound;h.states.get('paymentFees').witness_orchestration_id=oldRound;const b=await h.load();assert.equal(b.legs[0].fees,null);assert.notEqual(a.identity,b.identity);assert.notEqual(af,await h.fingerprint())});
 await test('loader exact pathway receipt can bind null need',async()=>{const h=fixture();h.add('paymentFees');h.facts[0].needId=null;h.lineage.events.push(L.event('paymentFees','candidate-paymentFees'));L.capture(h.lineage,'candidate-paymentFees',h.opportunity,'paymentFees',null);h.fragments.get('fragment-paymentFees').question=h.lineage.captured.get('candidate-paymentFees').statement;assert.deepEqual((await h.load()).legs[0].fees,records.paymentFees);const a=await h.fingerprint();h.lineage.events.length=0;assert.equal((await h.load()).legs[0].fees,null);assert.notEqual(a,await h.fingerprint())});
 await test('actual fragment question mutation invalidates forecast and approval identity',async()=>{const h=fixture();h.add('paymentFees');const a=await h.load(),af=await h.fingerprint();assert.deepEqual(a.legs[0].fees,records.paymentFees);h.fragments.get('fragment-paymentFees').question='rewritten quantity';const b=await h.load();assert.equal(b.legs[0].fees,null);assert.notEqual(a.identity,b.identity);assert.notEqual(af,await h.fingerprint());});
 await test('scoped fee can bind a different goal only at exact actual declared quantity',async()=>{const h=fixture();h.add('paymentFees');h.lineage.needs[0].requestKey='question:o:goal=other:paymentFees';const a=await h.load(),af=await h.fingerprint();assert.deepEqual(a.legs[0].fees,records.paymentFees);h.setBinding({goalId:'other',quantity:executionRequestedQuantity('paymentFees',{...revision.execution.legs[0],priceCents:9000},contract.terms),origin:'origin',receiptId:'receipt'});const b=await h.load();assert.equal(b.legs[0].fees,null);assert.notEqual(a.identity,b.identity);assert.notEqual(af,await h.fingerprint());});
 await test('scoped current source falls out of plan and approval fingerprint on late sibling conflict',async()=>{const h=fixture();h.add('paymentFees');h.lineage.needs[0].requestKey='question:o:goal=other:paymentFees';const a=await h.load(),af=await h.fingerprint();assert.deepEqual(a.legs[0].fees,records.paymentFees);h.setConflict(true);const b=await h.load();assert.equal(b.legs[0].fees,null);assert.notEqual(a.identity,b.identity);assert.notEqual(af,await h.fingerprint());});
 await test('scoped missing forecast binding is not an admitted source',async()=>{const h=fixture();h.add('paymentFees');h.lineage.needs[0].requestKey='question:o:goal=other:paymentFees';h.setBinding(null);assert.equal((await h.load()).legs[0].fees,null)});
 await test('stamped legacy generic exact quantity is admitted but changed quantity is not',async()=>{const h=fixture();h.add('paymentFees');h.setGenericStamped(true);const a=await h.load(),af=await h.fingerprint();assert.deepEqual(a.legs[0].fees,records.paymentFees);h.setBinding({goalId:'other',quantity:executionRequestedQuantity('paymentFees',{...revision.execution.legs[0],priceCents:9000},contract.terms),origin:'origin',receiptId:'receipt'});const b=await h.load();assert.equal(b.legs[0].fees,null);assert.notEqual(a.identity,b.identity);assert.notEqual(af,await h.fingerprint())});
 await test('stamped generic refused binding never falls back to historical source-only',async()=>{const h=fixture();h.add('paymentFees');h.setGenericStamped(true);const a=await h.load(),af=await h.fingerprint();h.setBinding(null);const b=await h.load();assert.equal(b.legs[0].fees,null);assert.notEqual(a.identity,b.identity);assert.notEqual(af,await h.fingerprint())});
 await test('fresh native Communication services report has zero claims, cannot furnish a quantitative plan input',async()=>{const raw=fs.readFileSync(__dirname+'/current-report.txt','utf8');assert.equal(crypto.createHash('sha256').update(raw).digest('hex'),'e0aaca64a1db645a4e876f1ddd469c36c45d92004da84e7d632edc47b1be3e0f');assert.match(raw,/claims\s+0 stored, 0 accepted/);assert.match(raw,/market-signal\s+MANDATORY\s+RESEARCH\s+coverage MISSING/);assert.match(raw,/PACKET-REPORT: OK status=RESEARCHING claimable=1 synth=0 audits=0 bytes=0/);const h=fixture();const m=await h.load();assert.equal(m.legs[0].fees,null);assert.equal(m.legs[0].fixedCosts,null);assert.equal(m.legs[0].capacity,null);assert.equal(m.legs[0].executionSuccess,null);assert.equal(h.observations.flatMap(x=>x[1]).length,0)});
 console.log(JSON.stringify({pass,fail}));if(fail)process.exitCode=1;
})().catch(e=>{console.error(e);process.exitCode=1});
