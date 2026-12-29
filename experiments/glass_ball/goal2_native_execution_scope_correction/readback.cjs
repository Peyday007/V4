'use strict';
const fs=require('node:fs'),assert=require('node:assert/strict'),ts=require('typescript'),crypto=require('node:crypto');
const L=require('./lineage-fixture.cjs'), F=require('./fee-fixture.cjs'), O=require('./outcome-fixture.cjs'), C=require('./capacity-fixture.cjs');
const [root,ledgerPath,nativeReport]=process.argv.slice(2);
const read=p=>fs.readFileSync(root+'/'+p,'utf8');
function extract(p,names,constants=[]){const sf=ts.createSourceFile(p,read(p),ts.ScriptTarget.Latest,true);assert.equal(sf.parseDiagnostics.length,0);const chosen=sf.statements.filter(x=>(ts.isFunctionDeclaration(x)&&names.includes(x.name?.text))||(ts.isVariableStatement(x)&&x.declarationList.declarations.some(d=>constants.includes(d.name.getText(sf))))).map(x=>x.getText(sf).replace(/^export /,''));assert.equal(chosen.length,names.length+constants.length);return chosen.join('\n')}
const model='server/services/planning/revisionModel.ts',conditions='server/services/cash/conditions.ts',needs='server/services/cash/needs.ts',answers='server/services/cash/answers.ts';
const extractOptional=(p,names,constants=[])=>extract(p,names.filter(n=>read(p).includes('function '+n+'(')),constants.filter(n=>read(p).includes('const '+n)));
const domainPath='server/domain/executionAskTransport.ts';
const domain=fs.existsSync(root+'/'+domainPath)?read(domainPath).replace(/^import .*;$/gm,'').replace(/^export /gm,''):'';
const source=[domain,
extractOptional(model,['validExecutionEvidence','canonicalExecutionRecord','assessedExecutionRecord','executionEvidenceValue','sourceValidity','directExecutionClaim','currentExecutionClaim','executionClaimEligible','executionSourceAttested','executionFragmentAttested','executionAskScopeSuffix','executionResearchQuestionCurrent','executionAskScopeMatches','executionScopeTerm','executionScopeHasTerm','executionRescopeTerms','differentExecutionAskScope','historicalNeedCandidates','executionAskWitnesses','boundExecutionRecord','executionRecordExcerptMatches'],['integer','EXECUTION_EVIDENCE_FIELDS','OUTCOME_DEFINITION','EXECUTION_RECORD_KEYS','EXECUTION_SOURCE_MAX_AGE_DAYS','EXECUTION_SCOPE_ORIGIN','EXECUTION_ASK_SCOPE_FIELDS','MATERIAL_ASK_SCOPE_FIELDS','EXECUTION_ASK_SCOPE_MARKER','EXECUTION_ASK_SCOPE_END']),
extractOptional(conditions,['questionKey','quantitySlug','estimateQuestionKey','estimateQuestionField','executionQuestionField','readNeedCondition']),
extract(needs,['refuse','closeNeed']),
extract(answers,['clamp','applyOne'],['BRAIN']),
'return {readNeedCondition,closeNeed,applyOne,EXECUTION_EVIDENCE_FIELDS,boundExecutionRecord,executionRecordExcerptMatches:typeof executionRecordExcerptMatches==="function"?executionRecordExcerptMatches:null,executionClaimEligible,executionFragmentAttested:typeof executionFragmentAttested==="function"?executionFragmentAttested:null,executionAskWitnesses:typeof executionAskWitnesses==="function"?executionAskWitnesses:null};'].join('\n').replace(/\bimport\(/g,'readModule(');
const transpiled=ts.transpileModule(source,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});
assert.equal(transpiled.diagnostics.length,0);
const now=Date.now();const date=new Date(now-86400000).toISOString();
const records={
 deliveryCapacity:{orders:10,withinDays:5,ownerHoursPerOrder:0,recurringCostAfterWindowCents:0,recurringPayer:'NONE'},
 paymentFees:{basisPoints:290,fixedCents:30},
 executionFixedCosts:{costCents:100,maxContacts:100,windowDays:14},
 executionSuccess:{successes:99,trials:100,unit:'ORDER',definition:'DELIVERED_ACCEPTED_SETTLED_NO_REFUND',withinDays:10,refundDays:30},
 executionDelivery:{successes:99,trials:100,unit:'ORDER',definition:'DELIVERED_ACCEPTED_ON_TIME',withinDays:10},
 executionPayment:{successes:99,trials:100,unit:'ORDER',definition:'SETTLED_ON_TIME',withinDays:10},
 executionRefund:{successes:99,trials:100,unit:'ORDER',definition:'NO_REFUND',refundDays:30}
};
const textFor=field=>JSON.stringify(records[field]);
const scope={geography:'MATCH',timeframe:'MATCH',population:'MATCH',definitions:'MATCH',basis:{geography:'CONTROLLED US-MI',timeframe:'CONTROLLED last month',population:'CONTROLLED exact buyer cohort',definitions:'CONTROLLED exact transaction scope'}};
function fixture(field,options={}){
 let state={id:'need',projectId:'p',opportunityId:'o',requestKey:'question:o:'+field,completionCondition:'independently verified evidence resolves '+field,state:'OPEN',...options.need};
 const op=options.op===null?null:{id:'o',projectId:'p',currency:'USD',...options.op};
 const claim=options.claim===null?null:{id:'claim',claim:textFor(field),retrievalState:'RETRIEVED',evidenceExcerpt:field==='paymentFees'?F.fixtureQuote(options.claim?.claim??textFor(field)):['deliveryCapacity','executionFixedCosts'].includes(field)?C.quote(field,options.claim?.claim??textFor(field)):O.quote(field,options.claim?.claim??textFor(field)),fragmentId:'controlled-fragment',orchestrationId:'controlled-round',geography:'CONTROLLED US-MI',timeframe:'CONTROLLED last month',population:'CONTROLLED exact buyer cohort',definition:'CONTROLLED exact transaction scope',scopeMatch:scope,sourceUrl:'https://controlled.invalid/source',sourceDate:date,accepted:true,sourced:true,derived:false,claimType:'SOURCED_FACT',validationState:'SOURCED',contradictionState:'UNCHALLENGED',...options.claim};
 const fact=options.fact===null?null:{kind:'EVIDENCE',projectId:'p',opportunityId:'o',field,value:textFor(field),claimId:'claim',needId:'need',...options.fact};
 const settled=[],events=[];
 const fragment=options.fragment===null?null:{id:'controlled-fragment',orchestrationId:'controlled-round',projectId:'p',geography:scope.basis.geography,timeframe:scope.basis.timeframe,population:scope.basis.population,definitions:scope.basis.definitions,...options.fragment};
 const lineage={needs:[L.need(field)],events:[],rounds:new Map([['need-candidate',L.round('need-candidate',claim?.orchestrationId??'none')]])};
 L.prepare(lineage,op??{});
 if(options.lineageMutation)options.lineageMutation(lineage);
 if(fragment && !options.fragment?.question)fragment.question=lineage.captured.get('need-candidate')?.statement??'';
 const lineageRead=L.reads(lineage);
 const deps={createHash:crypto.createHash,ANY_NAMED_MARKET:'the market this question names',getFragment:async()=>fragment,getOpportunity:async()=>op,getNeed:async()=>state,cardFact:async()=>fact,getClaim:async()=>claim,evidenceCard:()=>({fields:[]}),NEED_RESEARCHABLE_ENGINE_FIELDS:['directCosts'],readCapability:async()=>({state:'MISSING',id:'cap'}),settleNeed:async input=>{settled.push(input);state={...state,state:input.to};return true},recordCashEvent:async input=>events.push(input),writeEvidenceAnswerOrWhy:async()=>true,readModule:async p=>{if(p.endsWith('/needs.ts'))return {executionForecastNeedBinding:async n=>options.authority?.[n.id]?.forecast??null,executionForecastEvidenceAuthority:async n=>options.authority&&Object.hasOwn(options.authority,n.id)?options.authority[n.id]:{}};if(p.includes('revisionModel.ts'))return api;if(p.endsWith('/answers.ts'))return {executionReadConflicts:async()=>false};if(p.includes('research.ts'))return {getClaim:async()=>claim,getFragment:async()=>fragment};const linked=await lineageRead(p);if(linked)return linked;throw Error('unexpected dynamic import '+p)}};
 const api=new Function(...Object.keys(deps),transpiled.outputText)(...Object.values(deps));
 return {api,settled,events,read:()=>api.readNeedCondition(state),apply:()=>api.applyOne({opportunity:op,field,need:state,claim:claim??{id:'claim',claim:'test'}}),close:extra=>api.closeNeed({needId:state.id,to:'RESOLVED',resolution:'done',actorUserId:'brain',...extra})};
}
let pass=0,fail=0;
async function test(name,fn){try{await fn();pass++;console.log('PASS',name)}catch(e){fail++;console.log('FAIL',name,e.message)}}
async function holds(field,opts){let f=fixture(field,opts);assert.equal((await f.read())?.holds,true);let r=await f.close({verifiedBy:'BRAIN_READ_THE_ROW'});assert.equal(r.ok,true);assert.equal(f.settled.length,1);assert.equal(f.settled[0].verifiedBy,'BRAIN_READ_THE_ROW');assert.equal(f.events.length,1)}
async function hold(field,opts,extra={}){let f=fixture(field,opts);let r=await f.close(extra);assert.equal(r.ok,false);assert.equal(f.settled.length,0);assert.equal(f.events.length,0);assert.equal((await f.read())?.holds,false)}
(async()=>{
 for(const c of C.cases(JSON.parse(fs.readFileSync(ledgerPath)))) await test('capacity/cost excerpt '+c.field+' '+c.name,()=>{const opts={op:{currency:c.currency},claim:{claim:JSON.stringify(c.record),evidenceExcerpt:c.quote},fact:{value:JSON.stringify(c.record)}};return c.ok?holds(c.field,opts):hold(c.field,opts,{verifiedBy:'BRAIN_READ_THE_ROW'})});
 for(const c of O.cases(JSON.parse(fs.readFileSync(ledgerPath)))) await test('outcome excerpt '+c.field+' '+c.name,()=>{const opts={claim:{claim:JSON.stringify(c.record),evidenceExcerpt:c.quote},fact:{value:JSON.stringify(c.record)}};return c.ok?holds(c.field,opts):hold(c.field,opts,{verifiedBy:'BRAIN_READ_THE_ROW'})});
 for(const c of F.cases(JSON.parse(fs.readFileSync(ledgerPath)))) await test('fee excerpt '+c.name,()=>{const opts={op:{currency:c.currency},claim:{claim:JSON.stringify(c.record),evidenceExcerpt:c.quote},fact:{value:JSON.stringify(c.record)}};return c.ok?holds('paymentFees',opts):hold('paymentFees',opts,{verifiedBy:'BRAIN_READ_THE_ROW'})});
 for(const field of Object.keys(records)){
  await test(field+' current source exact record can settle',()=>holds(field,{}));
  for(const [label,opts] of [
   ['no fact',{fact:null}],['person decision',{fact:{kind:'PERSON'}}],['recommendation',{fact:{kind:'RECOMMENDATION'}}],
   ['no claim',{claim:null}],['no claim id',{fact:{claimId:null}}],['detached claim id',{claim:{id:'other'}}],
   ['missing opportunity',{op:null}],['wrong opportunity project',{op:{projectId:'other'}}],
   ['wrong fact field',{fact:{field:'other'}}],['wrong fact project',{fact:{projectId:'other'}}],['wrong fact opportunity',{fact:{opportunityId:'other'}}],
   ['changed canonical record',{fact:{value:'{}'}}],['claim prose only',{claim:{claim:'No measured execution evidence.'}}],
   ['expired',{claim:{validUntil:new Date(now-1000).toISOString()}}],['invalidated',{claim:{invalidationMetAt:date}}],
   ['old',{claim:{sourceDate:new Date(now-366*86400000).toISOString()}}],['future',{claim:{sourceDate:new Date(now+86400000).toISOString()}}],
   ['undated',{claim:{sourceDate:null}}],['withdrawn',{claim:{accepted:false}}],['derived',{claim:{derived:true}}],
   ['unretrieved',{claim:{retrievalState:'DISCOVERED'}}],['missing passage',{claim:{evidenceExcerpt:null}}],['missing fragment',{claim:{fragmentId:null}}],
   ['missing timeframe',{claim:{timeframe:null}}],['missing verdict',{claim:{scopeMatch:null}}],
   ['scope mismatch',{claim:{scopeMatch:{...scope,definitions:'MISMATCH'}}}],['unscoped',{claim:{scopeMatch:{...scope,geography:'NOT_APPLICABLE'}}}],
   ['missing scope basis',{claim:{scopeMatch:{...scope,basis:{...scope.basis,population:null}}}}],
   ['fragment absent',{fragment:null}],['fragment wrong id',{fragment:{id:'other'}}],['fragment wrong orchestration',{fragment:{orchestrationId:'other'}}],
   ['fragment wrong project',{fragment:{projectId:'other'}}],['fragment changed buyer',{fragment:{population:'unrelated buyer'}}],
   ['fragment undeclared unit',{fragment:{definitions:null}}],['fragment wildcard geography',{fragment:{geography:'the market this question names'}}],
   ['scope substring inside another word',{fragment:{geography:'US'},claim:{scopeMatch:{...scope,basis:{...scope.basis,geography:'industry'}}}}],
   ['scope basis unrelated to fragment',{claim:{scopeMatch:{...scope,basis:{...scope.basis,timeframe:'some other period'}}}}],
   ['contested',{claim:{contradictionState:'CONTESTED'}}],['unverified',{claim:{validationState:'NO_EVIDENCE'}}],['unsourced',{claim:{sourced:false}}],
  ]) await test(field+' refuses '+label+' despite stated verification',()=>hold(field,opts,{verifiedBy:'BRAIN_READ_THE_ROW'}));
  for(const [label,lineageMutation] of [...L.mutations,...L.scopeMutations]) await test(field+' refuses original question '+label,()=>hold(field,{lineageMutation},{verifiedBy:'BRAIN_READ_THE_ROW'}));
  await test(field+' current replacement settles with exact committed chain',()=>holds(field,{lineageMutation:x=>L.rescope(x,field)}));
  for(const [name,change] of [['fork',x=>x.rescopes.push({...x.rescopes[0],id:'fork',detail:{...x.rescopes[0].detail,candidateId:'second'}})],['wrong actor',x=>x.rescopes[0].actorRef='PERSON'],['wrong field',x=>x.rescopes[0].detail.requestKey='wrong']])
    await test(field+' corrupt original rescope chain '+name,()=>hold(field,{lineageMutation:x=>{L.rescope(x,field);change(x)}},{verifiedBy:'BRAIN_READ_THE_ROW'}));
  await test(field+' old claim is not current after rescope',()=>hold(field,{claim:{orchestrationId:'old-round-'+field},fragment:{orchestrationId:'old-round-'+field},lineageMutation:x=>{x.rounds.set('need-candidate',L.round('need-candidate','current-round'));L.rescope(x,field)}},{verifiedBy:'BRAIN_READ_THE_ROW'}));
  await test(field+' refuses detached fact need reference',()=>hold(field,{fact:{needId:'other-need'}},{verifiedBy:'BRAIN_READ_THE_ROW'}));
  await test(field+' refuses unsupported person closure',()=>hold(field,{fact:null}));
  await test(field+' refuses unsupported manual substitute as exact evidence',()=>hold(field,{fact:null},{substitute:'manual alternative'}));
  await test(field+' may be withdrawn without claiming it was met',async()=>{const f=fixture(field,{fact:null});assert.equal((await f.close({to:'WITHDRAWN'})).ok,true);assert.equal(f.settled[0].verifiedBy,null)});
 }
 await test('actual research caller cannot mark applied when exact closure fails after write',async()=>{const f=fixture('paymentFees',{claim:{invalidationMetAt:date}});assert.equal(await f.apply(),'EXECUTION_NEED_NOT_CURRENT');assert.equal(f.settled.length,0);assert.equal(f.events.length,0)});
 await test('actual research caller retains successful read-back',async()=>{const f=fixture('paymentFees');assert.equal(await f.apply(),true);assert.equal(f.settled.length,1)});
 await test('generic capability substitute remains labelled',async()=>{const f=fixture('paymentFees',{need:{requestKey:'capability:o:cap'}});assert.equal((await f.close({substitute:'manual'})).ok,true);assert.equal(f.settled[0].verifiedBy,'PERSON_SUBSTITUTE')});
 await test('generic card field continues to settle',async()=>{const f=fixture('directCosts');assert.equal((await f.close()).ok,true);assert.equal(f.settled[0].verifiedBy,'BRAIN_READ_THE_ROW')});
 const bf={goalId:'g',quantity:'exact q',origin:'origin',receiptId:'receipt'};
 await test('stamped generic target does not settle from historical source-only sibling',()=>hold('paymentFees',{need:{id:'target'},authority:{target:{forecast:bf},need:{}}},{verifiedBy:'BRAIN_READ_THE_ROW'}));
 await test('stamped generic same exact source and independently matching target quantity settles',()=>holds('paymentFees',{need:{id:'target'},authority:{target:{forecast:{...bf,goalId:'other',receiptId:'other'}},need:{forecast:bf}}}));
 await test('stamped generic target different quantity is not settled',()=>hold('paymentFees',{need:{id:'target'},authority:{target:{forecast:{...bf,quantity:'different'}},need:{forecast:bf}}},{verifiedBy:'BRAIN_READ_THE_ROW'}));
 await test('stamped generic target different originating scope is not settled',()=>hold('paymentFees',{need:{id:'target'},authority:{target:{forecast:{...bf,origin:'different'}},need:{forecast:bf}}},{verifiedBy:'BRAIN_READ_THE_ROW'}));
 await test('stale target provenance cannot settle from source-only card',()=>hold('paymentFees',{need:{id:'target'},authority:{target:null,need:{}}},{verifiedBy:'BRAIN_READ_THE_ROW'}));
 const ledger=JSON.parse(fs.readFileSync(ledgerPath,'utf8'));const ledgerActual=Object.values(ledger.claims).flatMap(c=>['statement','quote'].filter(k=>typeof c[k]==='string').map(k=>c[k]));assert.equal(ledgerActual.length,458);
 const raw=fs.readFileSync(nativeReport,'utf8');assert.match(raw,/aud_1ab09d6ad88c4962962b.*REDO/);const actual=[...raw.matchAll(/^\s+claim\s+(clm_[0-9a-f]+) economics signal — · (.+)$/gm)].map(([,id,text])=>text);assert.equal(actual.length,2);
 for(const [label,rows] of [['D9',ledgerActual],['native REDO',actual]]) await test(label+' actual text cannot close any execution condition even when wrapped as accepted card record',async()=>{for(const field of Object.keys(records))for(const row of rows) await hold(field,{claim:{claim:row},fact:{value:row}},{verifiedBy:'BRAIN_READ_THE_ROW'})});
 console.log('REAL_NEGATIVES',JSON.stringify({D9_sha256:crypto.createHash('sha256').update(fs.readFileSync(ledgerPath)).digest('hex'),native_sha256:crypto.createHash('sha256').update(raw).digest('hex'),D9_text_rows:458,native_display_rows:2,fields:7}));
 console.log(JSON.stringify({pass,fail}));if(fail)process.exitCode=1;
})().catch(e=>{console.error(e);process.exitCode=1});
