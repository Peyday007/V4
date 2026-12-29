'use strict';
const fs=require('node:fs'),assert=require('node:assert/strict'),ts=require('typescript'),crypto=require('node:crypto');
const {DatabaseSync}=require('node:sqlite');
const L=require('./lineage-fixture.cjs'), F=require('./fee-fixture.cjs'), O=require('./outcome-fixture.cjs'), C=require('./capacity-fixture.cjs');
const [root,ledgerPath,nativeReport]=process.argv.slice(2);
const read=p=>fs.readFileSync(root+'/'+p,'utf8');
function extract(p,names,constants=[]){
 const sf=ts.createSourceFile(p,read(p),ts.ScriptTarget.Latest,true);assert.equal(sf.parseDiagnostics.length,0);
 const found=sf.statements.filter(x=>(ts.isFunctionDeclaration(x)&&names.includes(x.name?.text))||(ts.isVariableStatement(x)&&x.declarationList.declarations.some(d=>constants.includes(d.name.getText(sf))))).map(x=>x.getText(sf).replace(/^export /,''));
 assert.equal(found.length,names.length+constants.length);return found.join('\n');
}
const model='server/services/planning/revisionModel.ts',answers='server/services/cash/answers.ts',repo='server/repos/cashCardFacts.ts';
const optional=(p,ns,cs=[])=>extract(p,ns.filter(n=>read(p).includes('function '+n+'(')),cs.filter(n=>read(p).includes('const '+n)));
const domainPath='server/domain/executionAskTransport.ts';
const domain=fs.existsSync(root+'/'+domainPath)?read(domainPath).replace(/^import .*;$/gm,'').replace(/^export /gm,''):'';
const source=[domain,
optional(model,['validExecutionEvidence','canonicalExecutionRecord','assessedExecutionRecord','executionEvidenceValue','sourceValidity','directExecutionClaim','currentExecutionClaim','executionClaimEligible','executionSourceAttested','executionFragmentAttested','executionAskScopeSuffix','executionResearchQuestionCurrent','executionAskScopeMatches','executionScopeTerm','executionScopeHasTerm','executionRescopeTerms','differentExecutionAskScope','historicalNeedCandidates','executionAskWitnesses','executionEvidenceConflict','executionObsoleteAfter','boundExecutionRecord','executionRecordExcerptMatches'],['integer','EXECUTION_EVIDENCE_FIELDS','OUTCOME_DEFINITION','EXECUTION_RECORD_KEYS','EXECUTION_SOURCE_MAX_AGE_DAYS','EXECUTION_SCOPE_ORIGIN','EXECUTION_ASK_SCOPE_FIELDS','MATERIAL_ASK_SCOPE_FIELDS','EXECUTION_ASK_SCOPE_MARKER','EXECUTION_ASK_SCOPE_END']),
optional(repo,['mapFact','mayReplace','recordCardFact','recordEvidenceFact','replaceEvidenceFactIfStill','cardFact']),
optional(answers,['clamp','figureFor','isExecutionField','sameExecutionRefreshScope','executionRescopeEvidence','mayRefreshExecutionFact','scopeReplacementConflicts','executionReadConflicts','writeExecutionEvidenceAnswer','writeEvidenceAnswerOrWhy','applyOne','applyPathwayAnswers','applyResearchAnswers'],['BRAIN','COLUMN','MONEY_FIELD','MAX_COLUMN_CENTS','EVIDENCE_REFUSAL_TEXT','PATHWAY_ROUND_ASKED']),
'return {scopeReplacementConflicts:typeof scopeReplacementConflicts==="function"?scopeReplacementConflicts:null,executionReadConflicts:typeof executionReadConflicts==="function"?executionReadConflicts:null,executionAskWitnesses,writeEvidenceAnswerOrWhy,applyOne,applyPathwayAnswers,applyResearchAnswers,cardFact,recordEvidenceFact,replaceEvidenceFactIfStill:typeof replaceEvidenceFactIfStill==="function"?replaceEvidenceFactIfStill:null,EXECUTION_EVIDENCE_FIELDS};'
].join('\n').replace(/\bimport\(/g,'readModule(');
const tr=ts.transpileModule(source,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});assert.equal(tr.diagnostics.length,0);
const now=Date.now(),day=86400000,date=(d)=>new Date(now+d*day).toISOString();
const records={
 deliveryCapacity:{orders:10,withinDays:5,ownerHoursPerOrder:0,recurringCostAfterWindowCents:0,recurringPayer:'NONE'},
 paymentFees:{basisPoints:290,fixedCents:30},
 executionFixedCosts:{costCents:100,maxContacts:100,windowDays:14},
 executionSuccess:{successes:98,trials:100,unit:'ORDER',definition:'DELIVERED_ACCEPTED_SETTLED_NO_REFUND',withinDays:10,refundDays:30},
 executionDelivery:{successes:98,trials:100,unit:'ORDER',definition:'DELIVERED_ACCEPTED_ON_TIME',withinDays:10},
 executionPayment:{successes:98,trials:100,unit:'ORDER',definition:'SETTLED_ON_TIME',withinDays:10},
 executionRefund:{successes:98,trials:100,unit:'ORDER',definition:'NO_REFUND',refundDays:30}
};
const changed=(f)=>{let v={...records[f]},k=Object.keys(v)[0];v[k]++;return v};
const scope={geography:'MATCH',timeframe:'MATCH',population:'MATCH',definitions:'MATCH',basis:{geography:'CONTROLLED US-MI',timeframe:'CONTROLLED last month',population:'CONTROLLED exact buyer cohort',definitions:'CONTROLLED exact transaction scope'}};
const claim=(id,f,opts={})=>({id,orchestrationId:'round-'+id,claim:records[f]?JSON.stringify(id==='old'?records[f]:changed(f)):'USD 10',sourceUrl:'https://controlled.invalid/supplier',retrievalState:'RETRIEVED',evidenceExcerpt:f==='paymentFees'?F.fixtureQuote(opts.claim??JSON.stringify(id==='old'?records[f]:changed(f))):['deliveryCapacity','executionFixedCosts'].includes(f)?C.quote(f,opts.claim??JSON.stringify(id==='old'?records[f]:changed(f))):O.quote(f,opts.claim??JSON.stringify(id==='old'?records[f]:changed(f))),fragmentId:'fragment-'+id,geography:'CONTROLLED US-MI',timeframe:'CONTROLLED last month',population:'CONTROLLED exact buyer cohort',definition:'CONTROLLED exact transaction scope',scopeMatch:scope,sourcePublisher:'CONTROLLED supplier',sourceDate:date(id==='old'?-400:-1),accepted:true,sourced:true,derived:false,claimType:'SOURCED_FACT',validationState:'SOURCED',contradictionState:'UNCHALLENGED',route:'CONTROLLED offer',evidenceLane:f,measurementMethod:'CONTROLLED source record',validUntil:null,invalidationMetAt:null,...opts});
const defaultOp={id:'o',projectId:'p',currency:'USD',humanHours:null,duplicateOfId:null};
function fixture(field,opts={}) {
 const op={...defaultOp,...opts.op};
 const sqlite=new DatabaseSync(':memory:');
 sqlite.exec(`CREATE TABLE cash_card_facts(id TEXT PRIMARY KEY,project_id TEXT NOT NULL,opportunity_id TEXT NOT NULL,field TEXT NOT NULL,kind TEXT NOT NULL,value TEXT NOT NULL,claim_id TEXT,need_id TEXT,basis TEXT,assumptions TEXT,uncertainty TEXT,decided_by TEXT NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL,UNIQUE(opportunity_id,field));
 CREATE TABLE events(id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, detail TEXT NOT NULL);
 `);
 let counter=0,sqlCalls=[],claimReads=[],opUpdates=[],roundReads=[],settled=[],lockCalls=[],history=[];
 const prior=opts.old===null?null:claim('old',field,opts.old),incoming=claim('new',field,opts.incoming);
 const actual=opts.current===null?null:{...incoming,...opts.current};
 const claims=new Map();if(prior)claims.set(prior.id,prior);if(actual)claims.set(actual.id,actual);
 let beforeWrite=opts.beforeWrite??null,afterEvent=opts.afterEvent??null,throwEvent=opts.throwEvent??null;
 const row=(over={})=>({id:'row',project_id:'p',opportunity_id:'o',field,kind:'EVIDENCE',value:JSON.stringify(records[field]),claim_id:'old',need_id:'prior-need',basis:null,assumptions:null,uncertainty:null,decided_by:'BRAIN',created_at:date(-500),updated_at:date(-500),...over});
 const insert=r=>sqlite.prepare('INSERT INTO cash_card_facts VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)').run(...Object.values(r));
 if(opts.fact!==null)insert(row(opts.fact));
 const db={dialect:opts.dialect??'sqlite',
   async all(sql,params){if(sql.includes('FOR UPDATE')){lockCalls.push({sql,ids:[...params]});return params.filter(id=>claims.has(id)).map(id=>({id}))}return sqlite.prepare(sql).all(...params)},
   async run(sql,params){sqlCalls.push(sql);if(beforeWrite&&/^(?:INSERT INTO|UPDATE) cash_card_facts/.test(sql.trim())){const action=beforeWrite;beforeWrite=null;action(sqlite,claims)}const x=sqlite.prepare(sql).run(...params);return {changes:Number(x.changes)}},
   async transaction(fn){sqlite.exec('BEGIN');try{const v=await fn();sqlite.exec('COMMIT');return v}catch(e){sqlite.exec('ROLLBACK');throw e}}
 };
 const state=()=>sqlite.prepare('SELECT * FROM cash_card_facts').all();
 const events=()=>sqlite.prepare('SELECT * FROM events ORDER BY id').all().map(r=>({kind:r.kind,detail:JSON.parse(r.detail)}));
 const byRound=opts.pathways??{c1:[incoming]};
 for(const list of Object.values(byRound))for(const c of list)if(c.id!==incoming.id&&!claims.has(c.id))claims.set(c.id,c);
 const asks=Object.keys(byRound).map(candidateId=>L.event(field,candidateId));
 const missions=new Map(Object.keys(byRound).map(id=>[id,{latest:{state:'DONE',orchestrationId:id},orchestrationIds:[id]}]));
 const need={id:'need',opportunityId:'o',requestKey:'question:o:'+field};
 let mode='need';
 const fragmentFor=(id)=>{
  const c=[...claims.values()].find(x=>x.fragmentId===id);if(!c)return null;
  const selected=[...lineage.rounds].find(([cid,r])=>r.orchestrationIds.includes(c.orchestrationId)&&((mode==='need')===lineage.needs.some(n=>n.candidateId===cid)))??[...lineage.rounds].find(([cid,r])=>r.orchestrationIds.includes(c.orchestrationId));
  return opts.fragment===null?null:{question:lineage.captured.get(selected?.[0])?.statement??'',id,orchestrationId:c.orchestrationId,projectId:'p',geography:scope.basis.geography,timeframe:scope.basis.timeframe,population:scope.basis.population,definitions:scope.basis.definitions,...opts.fragmentByClaim?.(c),...opts.fragment};
 };
 const lineage={needs:[L.need(field)],events:Object.keys(byRound).map(id=>L.event(field,id)),rounds:new Map([
  ['need-candidate',L.round('need-candidate',actual?.orchestrationId??incoming.orchestrationId)],
  ...Object.entries(byRound).map(([id,values])=>[id,L.round(id,values[0]?.orchestrationId??'nothing',{orchestrationIds:values.map(x=>x.orchestrationId)})])
 ])};
 L.prepare(lineage,op,()=>({...op,...opts.currentOp}));
 if(opts.lineageMutation)opts.lineageMutation(lineage);
 // Keep the exact independent need/pathway round bindings visible to the
 // replacement conflict read; prior ordinary fixture phase ids stay intact.
 for(const [id,r] of lineage.rounds) if(!missions.has(id)) missions.set(id,{latest:r.latest,orchestrationIds:r.orchestrationIds});
 const lineageRead=L.reads(lineage);
 const deps={createHash:crypto.createHash,ANY_NAMED_MARKET:'the market this question names',getFragment:async id=>fragmentFor(id),getDb:()=>db,newId:()=>`generated-${++counter}`,nowIso:()=>new Date().toISOString(),getClaim:async id=>{claimReads.push(id);return claims.get(id)??null},
   getOpportunity:async()=>({...op,...opts.currentOp}),recordCashEvent:async e=>{if(throwEvent===e.kind)throw Error('CONTROLLED event failure');sqlite.prepare('INSERT INTO events(kind,detail) VALUES (?,?)').run(e.kind,JSON.stringify(e.detail));history.push({...JSON.parse(JSON.stringify(e)),id:'generated-event-'+history.length,createdAt:new Date().toISOString()});if(afterEvent)afterEvent(e,claims)},
   updateOpportunity:async (...x)=>{opUpdates.push(x)},COMPARABLE_DEMAND_FIELD:'comparableDemand',NEED_RESEARCHABLE_ENGINE_FIELDS:['directCosts'],readMoneyFigures:()=>[{cents:1000,perUnit:false}],readHours:()=>null,
   closeNeed:async x=>{settled.push(x);return {ok:true}},cashEventsOfKindInProject:async(project,kind)=>{assert.equal(project,'p');if(kind==='CASH_PATHWAY_ROUND_ASKED')return lineage.events;if(kind==='CASH_EXECUTION_ASK_RESCOPED')return lineage.rescopes??[];throw Error('unknown event kind')},
   cashEventsOfKind:async(opId,kind)=>{assert.equal(opId,'o');return [...(kind==='CASH_CARD_ANSWERED'?opts.answerEvents??[]:[]),...history.filter(e=>e.kind===kind)]},
   listNeeds:async({projectId})=>{assert.equal(projectId,'p');return lineage.needs},questionKey:L.key,
   missionsForRounds:async ids=>new Map(ids.map(id=>[id,missions.get(id)])),citableClaims:async id=>{roundReads.push(id);return opts.extraRound?.[id]??byRound[id]??(id===incoming.orchestrationId?[incoming]:id===prior?.orchestrationId?[prior]:[])},

   assessResearch:async()=>opts.assessed?opts.assessed({need,opportunity:op,field,incoming}):[],readModule:async p=>p.endsWith('/research.ts')?{getFragment:async id=>fragmentFor(id),getClaim:async id=>claims.get(id)??null}:p.endsWith('/needs.ts')?{executionForecastNeedBinding:async()=>opts.binding===false?null:{goalId:'g',quantity:'q',origin:'o',receiptId:'receipt'},executionForecastEvidenceAuthority:async n=>n.requestKey.includes(':goal=')?(opts.binding===false?null:{forecast:{goalId:'g',quantity:'q',origin:'o',receiptId:'receipt'}}):{}}:p.endsWith('/answers.ts')?{scopeReplacementConflicts:api.scopeReplacementConflicts,executionReadConflicts:api.executionReadConflicts}:(await lineageRead(p))??({purchasesOnly:async({claims})=>({allowed:claims,refused:[]}),consumedOnResearchPath:async()=>{}})};
 const api=new Function(...Object.keys(deps),tr.outputText)(...Object.values(deps));
 return {sqlite,api,claims,prior,incoming,state,events,history,sqlCalls,claimReads,opUpdates,roundReads,settled,lockCalls,lineage,
 write:(c=incoming,n='need')=>{mode=n===null?'path':'need';return api.writeEvidenceAnswerOrWhy({opportunity:op,field,claim:c,needId:n})},
 apply:()=>{mode='need';return api.applyOne({opportunity:op,field,claim:incoming,need})},
 path:()=>{mode='path';return api.applyPathwayAnswers('p',[])}};
}
let pass=0,fail=0;
async function test(name,fn){try{await fn();pass++;console.log('PASS',name)}catch(e){fail++;console.log('FAIL',name,e.message)}}
function close(f){f.sqlite.close()}
function noWrite(f,expectClaim='old'){assert.equal(f.state()[0]?.claim_id,expectClaim);assert.equal(f.events().length,0);assert.equal(f.opUpdates.length,0)}
function refreshed(f){assert.equal(f.state()[0].claim_id,'new');assert.equal(f.state()[0].value,JSON.stringify(changed(f.state()[0].field)));assert.deepEqual(f.events().map(e=>e.kind),['CASH_CARD_FACT_WITHDRAWN','CASH_CARD_ANSWERED']);assert.equal(f.events()[0].detail.claimId,'old');assert.equal(f.events()[0].detail.replacingClaimId,'new');assert.equal(f.events()[0].detail.value,JSON.stringify(records[f.state()[0].field]));assert.equal(f.opUpdates.length,0)}
async function refusal(field,opts={},reason='OUTRANKED'){let f=fixture(field,opts);try{assert.equal(await f.write(),reason);noWrite(f,opts.fact?.claim_id??'old')}finally{close(f)}}
(async()=>{
 for(const c of C.cases(JSON.parse(fs.readFileSync(ledgerPath)))) await test('capacity/cost excerpt '+c.field+' '+c.name,async()=>{const h=fixture(c.field,{fact:null,op:{currency:c.currency},incoming:{claim:JSON.stringify(c.record),evidenceExcerpt:c.quote}});try{assert.equal(await h.write(),c.ok?true:'EXECUTION_SOURCE_NOT_CURRENT');assert.equal(h.state().length,c.ok?1:0);assert.equal(h.events().length,c.ok?1:0)}finally{close(h)}});
 for(const field of ['deliveryCapacity','executionFixedCosts'])await test(field+' currency changes at write',async()=>{const h=fixture(field,{fact:null,currentOp:{currency:'CAD'}});try{assert.equal(await h.write(),'EXECUTION_SOURCE_NOT_CURRENT');assert.equal(h.state().length,0)}finally{close(h)}});
 for(const c of O.cases(JSON.parse(fs.readFileSync(ledgerPath)))) await test('outcome excerpt '+c.field+' '+c.name,async()=>{const f=fixture(c.field,{fact:null,incoming:{claim:JSON.stringify(c.record),evidenceExcerpt:c.quote}});try{assert.equal(await f.write(),c.ok?true:'EXECUTION_SOURCE_NOT_CURRENT');assert.equal(f.state().length,c.ok?1:0);assert.equal(f.events().length,c.ok?1:0)}finally{close(f)}});
 for(const c of F.cases(JSON.parse(fs.readFileSync(ledgerPath)))) await test('fee excerpt '+c.name,async()=>{const f=fixture('paymentFees',{fact:null,op:{currency:c.currency},incoming:{claim:JSON.stringify(c.record),evidenceExcerpt:c.quote}});try{assert.equal(await f.write(),c.ok?true:'EXECUTION_SOURCE_NOT_CURRENT');assert.equal(f.state().length,c.ok?1:0);assert.equal(f.events().length,c.ok?1:0)}finally{close(f)}});
 await test('fee currency changes before writer transaction',async()=>{const f=fixture('paymentFees',{fact:null,currentOp:{currency:'CAD'}});try{assert.equal(await f.write(),'EXECUTION_SOURCE_NOT_CURRENT');assert.equal(f.state().length,0)}finally{close(f)}});
 for(const field of Object.keys(records)){
  await test(field+' aged exact scope refresh and idempotent same claim',async()=>{let f=fixture(field);try{assert.equal(await f.write(),true);refreshed(f);assert.equal(f.state()[0].need_id,'need');assert.equal(await f.write(),true);refreshed(f);assert.equal(await f.apply(),true);assert.equal(f.settled.length,1);refreshed(f)}finally{close(f)}});
  for(const [label,old] of [['expired',{sourceDate:date(-30),validUntil:date(-2)}],['invalidated',{sourceDate:date(-30),invalidationMetAt:date(-2)}]]) await test(field+' '+label+' refresh after boundary',async()=>{let f=fixture(field,{old});try{assert.equal(await f.write(),true);refreshed(f)}finally{close(f)}});
  for(const [label,opts] of [
   ['current opposing',{old:{sourceDate:date(-3)}}],['current identical different claim',{old:{sourceDate:date(-3)},incoming:{claim:JSON.stringify(records[field])}}],
   ['current disputed',{old:{sourceDate:date(-3),contradictionState:'CONTESTED'}}],['stale disputed',{old:{contradictionState:'CONTESTED'}}],
   ['old rejected',{old:{accepted:false}}],['old unverified',{old:{sourced:false}}],['old absent',{old:null}],['old malformed date',{old:{sourceDate:'not a date'}}],
   ['old unbound',{fact:{value:'{}'}}],['old missing geography',{old:{geography:null}}],
   ['different source',{incoming:{sourceUrl:'https://controlled.invalid/other'}}],['different population',{incoming:{population:'different buyer'}}],
   ['different unit definition',{incoming:{definition:'different unit'}}],['different geography',{incoming:{geography:'elsewhere'}}],
   ['different offer route',{incoming:{route:'other offer'}}],['different method',{incoming:{measurementMethod:'other cohort method'}}],
   ['different publisher',{incoming:{sourcePublisher:'other publisher'}}],['new before expiry',{old:{sourceDate:date(-30),validUntil:date(-2)},incoming:{sourceDate:date(-3)}}],
   ['new at invalidation',{old:{sourceDate:date(-30),invalidationMetAt:date(-2)},incoming:{sourceDate:date(-2)}}],
   ['old future invalidation',{old:{sourceDate:date(-400),invalidationMetAt:date(2)}}],['old malformed expiry',{old:{validUntil:'bad'}}],
   ['person',{fact:{kind:'PERSON',decided_by:'PERSON'}}],['wrong project',{fact:{project_id:'other'}}],
  ]) await test(field+' holds '+label,()=>refusal(field,opts));
  // Input came from earlier citable snapshot; a fresh DB read is decisive.
  for(const [label,current] of [['missing',null],['withdrawn',{accepted:false}],['changed record',{claim:'{}'}],['changed source',{sourceUrl:'https://controlled.invalid/different'}],['disputed',{contradictionState:'CONTESTED'}],['expired',{validUntil:date(-2)}]]) await test(field+' current claim race '+label,()=>refusal(field,{current},'EXECUTION_SOURCE_NOT_CURRENT'));
  for(const [label,change] of [
    ['unretrieved',{retrievalState:'DISCOVERED'}],['missing passage',{evidenceExcerpt:null}],['whitespace passage',{evidenceExcerpt:'   '}],
    ['no fragment',{fragmentId:null}],['missing geography',{geography:null}],['missing timeframe',{timeframe:null}],
    ['missing population',{population:null}],['missing definition',{definition:null}],['missing verdict',{scopeMatch:null}],
    ['not applicable verdict',{scopeMatch:{...scope,geography:'NOT_APPLICABLE'}}],['mismatch verdict',{scopeMatch:{...scope,population:'MISMATCH'}}],
    ['missing basis',{scopeMatch:{...scope,basis:null}}],['missing basis dimension',{scopeMatch:{...scope,basis:{...scope.basis,definitions:' '}}}],
  ]) {
    await test(field+' refuses initial witness '+label,()=>refusal(field,{incoming:change},'EXECUTION_SOURCE_NOT_CURRENT'));
    await test(field+' refuses fresh DB witness '+label,()=>refusal(field,{current:change},'EXECUTION_SOURCE_NOT_CURRENT'));
  }
  for(const [label,fragment] of [
    ['absent',null],['wrong id',{id:'other-fragment'}],['wrong orchestration',{orchestrationId:'other-round'}],['wrong project',{projectId:'other-project'}],
    ['undeclared geography',{geography:null}],['undeclared timeframe',{timeframe:null}],['undeclared population',{population:null}],['undeclared definition',{definitions:null}],
    ['changed geography',{geography:'unrelated region'}],['changed timeframe',{timeframe:'unrelated period'}],['changed buyer',{population:'unrelated buyer'}],['changed unit',{definitions:'unrelated unit'}],
    ['wildcard geography',{geography:'the market this question names'}],
  ]) await test(field+' holds fragment '+label,()=>refusal(field,{fragment},'EXECUTION_SOURCE_NOT_CURRENT'));
  await test(field+' scope substring inside other word not a basis',()=>refusal(field,{fragment:{geography:'US'},incoming:{scopeMatch:{...scope,basis:{...scope.basis,geography:'industry'}}}},'EXECUTION_SOURCE_NOT_CURRENT'));
  await test(field+' basis for different fragment cannot write',()=>refusal(field,{incoming:{scopeMatch:{...scope,basis:{...scope.basis,definitions:'unrelated definition'}}}},'EXECUTION_SOURCE_NOT_CURRENT'));
  for(const [label,lineageMutation] of [...L.mutations,...L.scopeMutations]) await test(field+' refuses original question '+label,()=>refusal(field,{lineageMutation},'EXECUTION_SOURCE_NOT_CURRENT'));
  await test(field+' earlier accepted attempt stays usable after correct DONE redo',async()=>{const f=fixture(field,{fact:null,lineageMutation:x=>{x.rounds.get('need-candidate').latest.orchestrationId='newer'}});try{assert.equal(await f.write(),true);assert.equal(f.events().length,1)}finally{close(f)}});
  for(const [label,lineageMutation] of [
   ['no bucket receipt',x=>delete x.events[0].detail.bucketId],
   ['not brain ask',x=>x.events[0].actorRef='PERSON'],
   ['ambiguous pathway origins',x=>{x.events.push(L.event(field,'second'));x.rounds.set('second',L.round('second',x.rounds.get('c1').latest.orchestrationId))}],
  ]) await test(field+' refuses pathway '+label,async()=>{const f=fixture(field,{fact:null,lineageMutation});try{assert.equal(await f.write(f.incoming,null),'EXECUTION_SOURCE_NOT_CURRENT');assert.equal(f.state().length,0);assert.equal(f.events().length,0)}finally{close(f)}});
  await test(field+' unrelated pathway must not write',async()=>{const f=fixture(field,{fact:null,lineageMutation:x=>x.events.length=0});try{assert.equal(await f.write(f.incoming,null),'EXECUTION_SOURCE_NOT_CURRENT');assert.equal(f.state().length,0);assert.equal(f.events().length,0)}finally{close(f)}});
  await test(field+' new first write exact current claim and one answer event',async()=>{let f=fixture(field,{fact:null});try{assert.equal(await f.write(),true);assert.equal(f.state()[0].claim_id,'new');assert.equal(f.state()[0].need_id,'need');assert.equal(await f.write(),true);assert.deepEqual(f.events().map(e=>e.kind),['CASH_CARD_ANSWERED']);assert.equal(f.opUpdates.length,0)}finally{close(f)}});
  await test(field+' recommendation yields to current evidence',async()=>{let f=fixture(field,{fact:{kind:'RECOMMENDATION',claim_id:null}});try{assert.equal(await f.write(),true);assert.equal(f.state()[0].kind,'EVIDENCE');assert.equal(f.state()[0].claim_id,'new');assert.equal(f.events().length,1)}finally{close(f)}});
 }
 for(const scenario of ['person','new evidence','deleted','changed need','changed value']) await test('exact row CAS refuses concurrent '+scenario,async()=>{
  const f=fixture('paymentFees',{beforeWrite:db=>{
   if(scenario==='person')db.exec("UPDATE cash_card_facts SET kind='PERSON',decided_by='PERSON'");
   if(scenario==='new evidence')db.exec("UPDATE cash_card_facts SET claim_id='different',updated_at='later'");
   if(scenario==='deleted')db.exec('DELETE FROM cash_card_facts');
   if(scenario==='changed need')db.exec("UPDATE cash_card_facts SET need_id='other-need'");
   if(scenario==='changed value')db.exec("UPDATE cash_card_facts SET value='other-value'");
  }});try{assert.equal(await f.write(),'OUTRANKED');assert.equal(f.events().length,0);if(scenario==='person')assert.equal(f.state()[0].kind,'PERSON');if(scenario==='new evidence')assert.equal(f.state()[0].claim_id,'different');if(scenario==='deleted')assert.equal(f.state().length,0);if(scenario==='changed need')assert.equal(f.state()[0].need_id,'other-need');if(scenario==='changed value')assert.equal(f.state()[0].value,'other-value')}finally{close(f)}
 });
 for(const race of ['person','different evidence'])await test('first write authority race '+race,async()=>{
  const f=fixture('paymentFees',{fact:null,beforeWrite:db=>db.prepare("INSERT INTO cash_card_facts VALUES ('r','p','o','paymentFees',?,'{}','competing',NULL,NULL,NULL,NULL,?,'t','t')").run(race==='person'?'PERSON':'EVIDENCE',race==='person'?'PERSON':'BRAIN')});
  try{assert.equal(await f.write(),'OUTRANKED');noWrite(f,'competing')}finally{close(f)}
 });
 await test('transaction rolls back refresh and both history rows on answer event failure',async()=>{const f=fixture('paymentFees',{throwEvent:'CASH_CARD_ANSWERED'});try{await assert.rejects(()=>f.write(),/CONTROLLED event failure/);noWrite(f)}finally{close(f)}});
 await test('transaction rolls back first write on answer event failure',async()=>{const f=fixture('paymentFees',{fact:null,throwEvent:'CASH_CARD_ANSWERED'});try{await assert.rejects(()=>f.write(),/CONTROLLED event failure/);assert.equal(f.state().length,0);assert.equal(f.events().length,0)}finally{close(f)}});
 await test('Postgres branch requests ordered exact prior/current row locks',async()=>{const f=fixture('paymentFees',{dialect:'postgres'});try{assert.equal(await f.write(),true);const locks=f.lockCalls.filter(x=>x.sql.includes('research_claims'));assert.deepEqual(locks.map(x=>x.ids),[['new','old']]);assert.match(locks[0].sql,/ORDER BY id FOR UPDATE/);if(read(answers).includes('cash_opportunities WHERE id = ? AND project_id = ? FOR UPDATE')){assert.match(f.lockCalls[0].sql,/cash_opportunities/);assert.deepEqual(f.lockCalls[0].ids,['o','p']);assert.match(f.lockCalls[1].sql,/cash_needs/);assert.deepEqual(f.lockCalls[1].ids,['need','prior-need','p']);}refreshed(f)}finally{close(f)}});
 await test('finished pathway can refresh old record; old current record still skips',async()=>{let f=fixture('paymentFees');try{assert.equal((await f.path()).length,1);refreshed(f);assert.equal((await f.path()).length,0);refreshed(f);assert.deepEqual(f.roundReads,read(answers).includes('Every execution record is exposed')?['c1','round-new','c1']:['c1'])}finally{close(f)}let g=fixture('paymentFees',{old:{sourceDate:date(-10)}});try{assert.equal((await g.path()).length,0);noWrite(g);assert.deepEqual(g.roundReads,[])}finally{close(g)}});
 await test('two pathway candidates with current incompatible records hold before first write',async()=>{
  const field='paymentFees',a=claim('new',field),b=claim('other',field,{claim:JSON.stringify({basisPoints:100,fixedCents:50})});
  for(const fact of [null,undefined]){const f=fixture(field,{fact,pathways:{c1:[a],c2:[b]}});try{assert.equal((await f.path()).length,0);assert.equal(f.events().length,0);assert.deepEqual(f.roundReads.sort(),['c1','c2']);assert.equal(f.state()[0]?.claim_id,fact===null?undefined:'old')}finally{close(f)}}
 });
 await test('same-scope duplicate current pathway records are not a conflict or repeated write',async()=>{
  const field='paymentFees',a=claim('new',field),b=claim('other',field,{claim:a.claim});
  const f=fixture(field,{pathways:{c1:[a],c2:[b]}});try{assert.equal((await f.path()).length,1);refreshed(f);assert.deepEqual(f.roundReads.sort(),read(answers).includes('Every execution record is exposed')?['c1','c1','c2','c2','round-new']:['c1','c2'])}finally{close(f)}
 });
 await test('actual assessed need refreshes and settles via research caller',async()=>{
  const f=fixture('paymentFees',{pathways:{},assessed:x=>[{...x,state:'ANSWERED',supporting:[x.incoming]}]});try{const r=await f.api.applyResearchAnswers('p');assert.equal(r.applied.length,1);assert.equal(r.unanswered.length,0);assert.equal(f.settled.length,1);refreshed(f)}finally{close(f)}
 });
 await test('actual assessed need conflict refuses both and never settles',async()=>{
  const f=fixture('paymentFees',{pathways:{},assessed:x=>[{...x,state:'ANSWERED',supporting:[x.incoming,claim('other','paymentFees',{claim:JSON.stringify({basisPoints:100,fixedCents:50})})]}]});try{const r=await f.api.applyResearchAnswers('p');assert.equal(r.applied.length,0);assert.equal(r.unanswered.length,1);assert.equal(f.settled.length,0);noWrite(f)}finally{close(f)}
 });
 await test('legacy evidence repository replay preserves original value and authority',async()=>{
  const f=fixture('paymentFees',{fact:null});try{const v={projectId:'p',opportunityId:'o',field:'paymentFees',claimId:'new',value:'first'};assert.equal(await f.api.recordEvidenceFact(v),true);assert.equal(await f.api.recordEvidenceFact({...v,value:'second'}),true);assert.equal(f.state()[0].value,'first');assert.equal(await f.api.recordEvidenceFact({...v,claimId:'other'}),false);assert.equal(f.state()[0].claim_id,'new')}finally{close(f)}
 });
 await test('ordinary money writer unchanged',async()=>{const f=fixture('price',{fact:null,incoming:{claim:'USD 10'}});try{assert.equal(await f.write(),true);assert.equal(f.state()[0].kind,'EVIDENCE');assert.equal(f.opUpdates.length,1);assert.equal(f.events().length,1)}finally{close(f)}});

 // Controlled original scoped answer plus one different opening version.
 function scopedFixture(field,opts={}){
   const op={...defaultOp,payer:'CONTROLLED new buyer',offerScope:'CONTROLLED new order unit',priceCents:2000,...opts.op};
   const priorOp={...op,payer:'CONTROLLED original buyer',...opts.priorOp};
   const sameNeed=opts.sameNeed??false, pathOld=opts.pathOld??false, pathNew=opts.pathNew??false;
   const priorNeedId=pathOld?null:sameNeed?'need':'prior-need';
   const named=(o)=>({population:o.payer,definition:o.offerScope,scopeMatch:{...scope,basis:{...scope.basis,population:o.payer,definitions:o.offerScope}}});
   const oldId='prior-candidate',currentId='need-candidate',oldClaim=claim('old',field,{sourceDate:date(-3),...named(priorOp),...opts.old});
   const oldFact={need_id:priorNeedId,created_at:date(-2),updated_at:date(-2),...opts.fact};
   const answered={id:'answer-old',projectId:'p',opportunityId:'o',kind:'CASH_CARD_ANSWERED',actorRef:'BRAIN',createdAt:date(-1.9),
     detail:{field,claimId:'old',needId:priorNeedId,sourceUrl:oldClaim.sourceUrl}};
   const events=opts.answerEvents===undefined?[answered]:opts.answerEvents(answered);
   const paths=pathOld?{[oldId]:[oldClaim],...opts.pathways}:opts.pathways;
   const mutation=(x)=>{
      const dims=o=>({...L.dimensions,population:o.payer,definitions:o.offerScope});
      const current=x.needs[0];current.nextStep=L.declare('CONTROLLED exact quantitative question',dims(op));
      L.capture(x,currentId,op,field,current,dims(op));
      for(const e of x.events)L.capture(x,e.detail.candidateId,op,field,null,dims(op));
      if(pathOld){x.events.push(L.event(field,oldId));x.rounds.set(oldId,L.round(oldId,'round-old'));L.capture(x,oldId,priorOp,field,null,dims(priorOp));}
      else {
        const priorNeed=L.need(field,{id:priorNeedId,state:'RESOLVED',candidateId:oldId,nextStep:L.declare('CONTROLLED exact quantitative question',dims(priorOp))});
        if(!sameNeed)x.needs.push(priorNeed);
        x.rounds.set(oldId,L.round(oldId,'round-old'));
        L.capture(x,oldId,priorOp,field,priorNeed);
        if(sameNeed)x.rescopes=[{id:'rescope-1',projectId:'p',opportunityId:'o',kind:'CASH_EXECUTION_ASK_RESCOPED',actorRef:'BRAIN',createdAt:date(-1.5),
          detail:{needId:'need',requestKey:L.key('o',field),previousCandidateId:oldId,candidateId:currentId}}];
      }
      if(opts.historicalMutation)opts.historicalMutation(x,oldId,currentId);
   };
   return fixture(field,{...opts,op,old:{sourceDate:date(-3),...named(priorOp),...opts.old},
     incoming:{...named(op),...opts.incoming},fragmentByClaim:c=>({population:c.population,definitions:c.definition}),
     fact:oldFact,answerEvents:events,pathways:paths,lineageMutation:mutation});
 }
 for(const field of Object.keys(records)){
   for(const [name,opts] of [['new occurrence',{}],['same need CAS rescope',{sameNeed:true}],['known changed offer without changed payer',{priorOp:{payer:'CONTROLLED new buyer',offerScope:'CONTROLLED old order unit'}}],['pathway old to need new',{pathOld:true}]])
     await test(field+' explicit historical source replacement '+name,async()=>{const f=scopedFixture(field,opts);try{
       assert.equal(await f.write(),true);refreshed(f);const detail=f.events()[0].detail;assert.equal(detail.authority,'SCOPED_REPLACEMENT_NOT_PLAN_APPROVAL');
       assert(detail.confirmedChangedFields.length>0);assert(!('terms'in detail.priorAsk.historicalScope));assert.equal(detail.priorAnswerEventId,'answer-old');assert.equal(detail.priorAsk.candidateId,'prior-candidate');
       assert.deepEqual(detail.priorAsk.eventIds,opts.sameNeed?['rescope-1']:opts.pathOld?['event-prior-candidate']:[]);
       assert.equal(detail.replacingAsk.candidateId,'need-candidate');assert.equal(await f.write(),true);refreshed(f);
     }finally{close(f)}});
   for(const [name,opts] of [
      ['same scope',{priorOp:{payer:'CONTROLLED new buyer'}}],
      ['old unknown payer only',{priorOp:{payer:null}}],
      ['only old source id differs',{priorOp:{payer:'CONTROLLED new buyer',sourceClaimId:'old-origin'},op:{sourceClaimId:'new-origin'}}],
      ['only old demand wording differs',{priorOp:{payer:'CONTROLLED new buyer',buyingSignal:'old wording'},op:{buyingSignal:'new wording'}}],
      ['buyer capitalization and spacing only',{priorOp:{payer:' controlled NEW  buyer '}}],
      ['buyer substring overlap',{priorOp:{payer:'CONTROLLED new buyer inc'}}],
      ['old verifier fails to name changed buyer',{old:{population:'CONTROLLED unrelated buyer',scopeMatch:scope}}],
      ['incoming verifier names same old buyer',{incoming:{population:'CONTROLLED original buyer',scopeMatch:{...scope,basis:{...scope.basis,population:'CONTROLLED original buyer',definitions:'CONTROLLED new order unit'}}}}],
      ['incoming verdict basis names both buyers',{incoming:{scopeMatch:{...scope,basis:{...scope.basis,population:'CONTROLLED original buyer and CONTROLLED new buyer',definitions:'CONTROLLED new order unit'}}}}],
      ['future rescope receipt',{sameNeed:true,historicalMutation:x=>x.rescopes[0].createdAt=date(1)}],
      ['missing original answer',{answerEvents:()=>[]}],
      ['wrong answer author',{answerEvents:e=>[{...e,actorRef:'PERSON'}]}],
      ['wrong answer source',{answerEvents:e=>[{...e,detail:{...e.detail,sourceUrl:'https://controlled.invalid/wrong'}}]}],
      ['wrong answer claim',{answerEvents:e=>[{...e,detail:{...e.detail,claimId:'other'}}]}],
      ['wrong answer need',{answerEvents:e=>[{...e,detail:{...e.detail,needId:'other'}}]}],
      ['duplicate answer event',{answerEvents:e=>[e,{...e,id:'second'}]}],
      ['answer predates written row',{answerEvents:e=>[{...e,createdAt:date(-4)}]}],
      ['late answer after rescope',{sameNeed:true,answerEvents:e=>[{...e,createdAt:date(-1)}]}],
      ['missing rescope receipt',{sameNeed:true,historicalMutation:x=>x.rescopes=[]}],
      ['wrong rescope actor',{sameNeed:true,historicalMutation:x=>x.rescopes[0].actorRef='PERSON'}],
      ['wrong rescope need',{sameNeed:true,historicalMutation:x=>x.rescopes[0].detail.needId='other'}],
      ['wrong rescope key',{sameNeed:true,historicalMutation:x=>x.rescopes[0].detail.requestKey='question:o:wrong'}],
      ['forked rescope',{sameNeed:true,historicalMutation:x=>x.rescopes.push({...x.rescopes[0],id:'fork',detail:{...x.rescopes[0].detail,candidateId:'other'}})}],
      ['duplicate rescope',{sameNeed:true,historicalMutation:x=>x.rescopes.push({...x.rescopes[0],id:'duplicate'})}],
      ['cyclic rescope',{sameNeed:true,historicalMutation:x=>x.rescopes.push({...x.rescopes[0],id:'cycle',detail:{...x.rescopes[0].detail,previousCandidateId:'need-candidate',candidateId:'prior-candidate'}})}],
      ['old legacy scope',{historicalMutation:(x,id)=>x.captured.get(id).statement='unscoped'}],
      ['old duplicated scope',{historicalMutation:(x,id)=>x.captured.get(id).statement+=x.captured.get(id).statement}],
      ['old incomplete scope',{historicalMutation:(x,id)=>x.captured.get(id).statement=x.captured.get(id).statement.replace(/,"payer":"CONTROLLED original buyer"/,'')}],
      ['old scope wrong field',{historicalMutation:(x,id)=>x.captured.get(id).statement=x.captured.get(id).statement.replace('"field":"'+field+'"','"field":"other"')}],
      ['old candidate foreign project',{historicalMutation:(x,id)=>x.captured.get(id).projectId='other'}],
      ['old source mission foreign project',{historicalMutation:(x,id)=>x.rounds.get(id).latest.projectId='other'}],
      ['old original claim rejected',{old:{accepted:false}}],
      ['old original claim disputed',{old:{contradictionState:'CONTESTED'}}],
      ['old original quote unsupported',{old:{evidenceExcerpt:'unrelated retained quote'}}],
      ['old original claim unscoped',{old:{scopeMatch:null}}],
      ['old original claim unbound',{fact:{value:'{}'}}],
      ['old person decision',{fact:{kind:'PERSON',decided_by:'PERSON'}}],
      ['old nonbrain evidence',{fact:{decided_by:'PERSON'}}],
   ]) await test(field+' fail closed historical replacement '+name,async()=>{const f=scopedFixture(field,opts);try{
      const result=await f.write();assert.notEqual(result,true);noWrite(f);
   }finally{close(f)}});
 }
 await test('current newer pathway record conflicts with new need record',async()=>{const field='paymentFees',other=claim('other',field,{claim:JSON.stringify({basisPoints:100,fixedCents:50})});const f=scopedFixture(field,{pathways:{c1:[other]}});try{assert.equal(await f.write(),'OUTRANKED');noWrite(f)}finally{close(f)}});
 await test('different opening old pathway does not prevent current need write, competing current need remains a conflict',async()=>{const field='paymentFees',other=claim('other',field,{claim:JSON.stringify({basisPoints:100,fixedCents:50})});const f=scopedFixture(field,{pathOld:true,extraRound:{'round-other':[other]},historicalMutation:x=>{const n=L.need(field,{id:'other-need',candidateId:'other-candidate'});x.needs.push(n);L.capture(x,n.candidateId,x.opening(),field,n);x.rounds.set(n.candidateId,L.round(n.candidateId,'round-other'));}});try{assert.equal(await f.write(),'OUTRANKED');noWrite(f)}finally{close(f)}});
 await test('current pathway can replace proved old pathway record without hiding current rival',async()=>{const field='paymentFees',a=claim('new',field),b=claim('other',field,{claim:JSON.stringify({basisPoints:100,fixedCents:50})});for(const conflict of [false,true]){
   const newScoped={...a,population:'CONTROLLED new buyer',definition:'CONTROLLED new order unit',scopeMatch:{...scope,basis:{...scope.basis,population:'CONTROLLED new buyer',definitions:'CONTROLLED new order unit'}}};const f=scopedFixture(field,{pathOld:true,pathways:{c1:[newScoped],...(conflict?{c2:[b]}:{})}});try{const found=await f.path();assert.equal(found.length,conflict?0:1);if(conflict)noWrite(f);else refreshed(f)}finally{close(f)}
 }});
 await test('same-field older predecessor returned to current opening is not silently discarded',async()=>{const field='paymentFees',other=claim('other',field,{claim:JSON.stringify({basisPoints:100,fixedCents:50})});const f=scopedFixture(field,{sameNeed:true,extraRound:{'round-other':[other]},historicalMutation:(x,oldId)=>{x.rescopes.unshift({id:'older-rescope',projectId:'p',opportunityId:'o',kind:'CASH_EXECUTION_ASK_RESCOPED',actorRef:'BRAIN',createdAt:date(-4),detail:{needId:'need',requestKey:L.key('o',field),previousCandidateId:'earliest-candidate',candidateId:oldId}});x.rounds.set('earliest-candidate',L.round('earliest-candidate','round-other'));L.capture(x,'earliest-candidate',x.opening(),field,x.needs[0]);}});try{assert.equal(await f.write(),'OUTRANKED');noWrite(f)}finally{close(f)}});
 await test('historical replacement event rollback and original row CAS still hold',async()=>{for(const opts of [{throwEvent:'CASH_CARD_ANSWERED'},{beforeWrite:db=>db.exec("UPDATE cash_card_facts SET kind='PERSON',decided_by='PERSON'")}]){const f=scopedFixture('paymentFees',opts);try{if(opts.throwEvent)await assert.rejects(()=>f.write(),/CONTROLLED event failure/);else assert.equal(await f.write(),'OUTRANKED');noWrite(f)}finally{close(f)}}});
 for(const [label,conflict] of [['agree',false],['conflict',true]])await test('first generic card write across scoped sibling '+label,async()=>{const field='paymentFees',other=claim('other',field,{claim:JSON.stringify(conflict?{basisPoints:100,fixedCents:50}:changed(field))});const f=fixture(field,{fact:null,extraRound:{'round-other':[other]},lineageMutation:x=>{const n=L.need(field,{id:'other-need',requestKey:'question:o:goal=g2:'+field,candidateId:'other-candidate'});x.needs.push(n);L.capture(x,n.candidateId,x.opening(),field,n);x.rounds.set(n.candidateId,L.round(n.candidateId,'round-other'))}});try{assert.equal(await f.write(),conflict?'OUTRANKED':true);assert.equal(f.state().length,conflict?0:1);const ref={projectId:'p',opportunityId:'o',field,claimId:f.incoming.id,needId:'need',orchestrationId:f.incoming.orchestrationId,fragmentId:f.incoming.fragmentId};assert.equal(!!(await f.api.executionAskWitnesses('p',[ref],'READ_CURRENT'))[0],!conflict)}finally{close(f)}});
 for(const [label,binding,alias,expect] of [['own binding',true,false,true],['no current binding',false,false,false],['candidate linked to another goal',true,true,false]])await test('scoped writer '+label,async()=>{const field='paymentFees';const f=fixture(field,{fact:null,binding,lineageMutation:x=>{const n=x.needs[0];n.requestKey='question:o:goal=g:'+field;if(alias)x.needs.push({...n,id:'other',requestKey:'question:o:goal=other:'+field})}});try{assert.equal((await f.write())===true,expect);assert.equal(f.state().length,expect?1:0)}finally{close(f)}});
 const newScopedFixture=(extra={})=>scopedFixture('paymentFees',{...extra,historicalMutation:(x,oldId,currentId)=>{const n=x.needs[0];n.requestKey='question:o:goal=g:paymentFees';L.capture(x,currentId,x.opening(),'paymentFees',n,{...L.dimensions,population:x.opening().payer,definitions:x.opening().offerScope});extra.historicalMutation?.(x,oldId,currentId)}});
 const readNow=async f=>!!(await f.api.executionAskWitnesses('p',[{projectId:'p',opportunityId:'o',field:'paymentFees',needId:'need',claimId:f.incoming.id,orchestrationId:f.incoming.orchestrationId,fragmentId:f.incoming.fragmentId}],'READ_CURRENT'))[0];
 await test('exact scope replacement followed by current read and idempotent repeated write does not revive old scope',async()=>{const f=newScopedFixture();try{assert.equal(await f.write(),true);refreshed(f);assert.equal(await readNow(f),true);assert.equal(await f.write(),true);assert.equal(f.events().length,2)}finally{close(f)}});
 for(const [label,mutate] of [
  ['missing legacy fact id',e=>delete e.detail.previousFactId],['wrong fact id',e=>e.detail.previousFactId='other'],['wrong old fact value',e=>e.detail.value='{}'],['wrong old need',e=>e.detail.previousNeedId='other'],['wrong old answer receipt',e=>e.detail.priorAnswerEventId='other'],['wrong new witness',e=>e.detail.replacingAsk.candidateId='other'],['wrong scope change',e=>e.detail.confirmedChangedFields=['currency']],['wrong actor',e=>e.actorRef='PERSON'],['wrong replacing value',e=>e.detail.replacingValue='{}'],['wrong chronology',e=>e.createdAt=date(-10)]
 ])await test('corrupt correction never excludes current old conflicting row: '+label,async()=>{const f=newScopedFixture();try{assert.equal(await f.write(),true);mutate(f.history[0]);assert.equal(await readNow(f),false);assert.equal(await f.write(),'OUTRANKED')}finally{close(f)}});
 await test('stored JSON object key order does not change correction authority',async()=>{const f=newScopedFixture();try{assert.equal(await f.write(),true);const reorder=x=>Array.isArray(x)?x.map(reorder):x&&typeof x==='object'?Object.fromEntries(Object.entries(x).reverse().map(([k,v])=>[k,reorder(v)])):x;f.history[0].detail=reorder(f.history[0].detail);assert.equal(await readNow(f),true);assert.equal(await f.write(),true)}finally{close(f)}});
 await test('ambiguous correction history holds',async()=>{const f=newScopedFixture();try{assert.equal(await f.write(),true);f.history.push({...f.history[0],id:'duplicate'});assert.equal(await readNow(f),false);assert.equal(await f.write(),'OUTRANKED')}finally{close(f)}});
 await test('later independent sibling conflict still blocks corrected card',async()=>{const extra={'round-rival':[]},rival=claim('rival','paymentFees',{claim:JSON.stringify({basisPoints:100,fixedCents:50})});const f=newScopedFixture({extraRound:extra,historicalMutation:x=>{const n=L.need('paymentFees',{id:'rival-need',requestKey:'question:o:goal=rival:paymentFees',candidateId:'rival-candidate'});x.needs.push(n);L.capture(x,n.candidateId,x.opening(),'paymentFees',n);x.rounds.set(n.candidateId,L.round(n.candidateId,'round-rival'))}});try{assert.equal(await f.write(),true);assert.equal(await readNow(f),true);extra['round-rival'].push(rival);assert.equal(await readNow(f),false);assert.equal(await f.write(),'OUTRANKED')}finally{close(f)}});
 // Ordinary unstamped need or pathway: current accepted rival with different
 // value must block on first write or later read/retry, not merely scoped keys.
 for(const route of ['need','pathway'])for(const timing of ['first','later'])for(const outcome of ['agree','different','stale','disputed']){
   await test('ordinary cross-route conflict '+route+' '+timing+' '+outcome,async()=>{
    const field='paymentFees',first=claim('new',field),other=claim('rival',field,{claim:JSON.stringify(outcome==='agree'||outcome==='disputed'?changed(field):{basisPoints:100,fixedCents:50}),...(outcome==='stale'?{sourceDate:date(-500)}:{}),...(outcome==='disputed'?{contradictionState:'CONTESTED'}:{})});
    const extra={'round-rival':timing==='first'?[other]:[]};
    const f=fixture(field,{fact:null,extraRound:extra,lineageMutation:x=>{
      // separate ordinary need and ordinary pathway are both actual owned records
      if(route==='need'){x.events.push(L.event(field,'rival-candidate'));x.rounds.set('rival-candidate',L.round('rival-candidate','round-rival'))}
      else {const n=L.need(field,{id:'rival-need',requestKey:'question:o:'+field,candidateId:'rival-candidate'});x.needs.push(n);L.capture(x,n.candidateId,x.opening(),field,n);x.rounds.set(n.candidateId,L.round(n.candidateId,'round-rival'));x.needs.shift();x.rounds.delete('need-candidate')}
    }});
    try{
      const needed=route==='need'?'need':null,blocked=outcome==='different'||outcome==='disputed';
      const read=async()=>!!(await f.api.executionAskWitnesses('p',[{projectId:'p',opportunityId:'o',field,claimId:f.incoming.id,needId:needed,orchestrationId:f.incoming.orchestrationId,fragmentId:f.incoming.fragmentId}],'READ_CURRENT'))[0];
      assert.equal(await f.write(f.incoming,needed),timing==='first'&&blocked?'OUTRANKED':true);
      if(timing==='first'&&blocked){assert.equal(f.events().length,0);return}
      if(timing==='later'){assert.equal(await read(),true);extra['round-rival'].push(other)}
      assert.equal(await read(),!blocked);
      assert.equal(await f.write(f.incoming,needed),blocked?'OUTRANKED':true);
      assert.equal(f.events().length,1);
    }finally{close(f)}
   });
 }
 for(const mode of ['temporal','recommendation']) for(const conflict of [false,true])await test('ordinary cross-route '+mode+' rival '+(conflict?'conflicts':'agrees'),async()=>{
   const field='paymentFees',rival=claim('rival',field,{claim:JSON.stringify(conflict?{basisPoints:100,fixedCents:50}:changed(field))});
   const f=fixture(field,{...(mode==='recommendation'?{fact:{kind:'RECOMMENDATION',claim_id:null}}:{}),extraRound:{'round-rival':[rival]},lineageMutation:x=>{x.events.push(L.event(field,'rival-candidate'));x.rounds.set('rival-candidate',L.round('rival-candidate','round-rival'))}});
   try{assert.equal(await f.write(),conflict?'OUTRANKED':true);assert.equal(f.events().length,conflict?0:mode==='temporal'?2:1)}finally{close(f)}
 });
 const latestRaw=fs.readFileSync(__dirname+'/native-latest.json');assert.equal(crypto.createHash('sha256').update(latestRaw).digest('hex'),'f78502fb09352729743f35a7fdd8b345dca817c72bf7f1a251315bfaae62a403');
 const latest=JSON.parse(latestRaw);assert.equal(latest.globalAccepted,0);assert.equal(latest.requiredLane,'demand_signal');const displayed=latest.claimDisplayLine.split(' — · ')[1];assert(displayed);
 for(const field of Object.keys(records))await test(field+' current actual native deliverability display cannot replace a scoped fact',async()=>{for(const mode of ['raw','wrapped']){const f=scopedFixture(field,{incoming:mode==='raw'?{claim:displayed}:{evidenceExcerpt:displayed}});try{assert.equal(await f.write(),mode==='raw'?'NO_EXECUTION_RECORD':'EXECUTION_SOURCE_NOT_CURRENT');noWrite(f)}finally{close(f)}}});
 const ledgerRaw=fs.readFileSync(ledgerPath),nativeRaw=fs.readFileSync(nativeReport,'utf8');
 const hash=x=>crypto.createHash('sha256').update(x).digest('hex');assert.equal(hash(ledgerRaw),'d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295');assert.equal(hash(nativeRaw),'e857ac1d160f746bc107bfd107036b8704bb8f29e2ff82d8658e73dfcd67d4a8');
 const ledger=JSON.parse(ledgerRaw),texts=Object.values(ledger.claims).flatMap(c=>['statement','quote'].filter(k=>typeof c[k]==='string').map(k=>c[k]));assert.equal(texts.length,458);
 assert.match(nativeRaw,/aud_1ab09d6ad88c4962962b.*REDO/);
 const actual=[...nativeRaw.matchAll(/^\s+claim\s+(clm_[0-9a-f]+) economics signal — · (.+)$/gm)].map(([,id,t])=>t);assert.equal(actual.length,2);
 for(const [label,rows] of [['D9',texts],['native REDO',actual]]) await test(label+' actual source text fails current structured refresh on all fields',async()=>{for(const field of Object.keys(records)){const f=fixture(field);try{for(const row of rows){const incoming={...f.incoming,claim:row};f.claims.set(incoming.id,incoming);assert.equal(await f.write(incoming),'NO_EXECUTION_RECORD');noWrite(f)}}finally{close(f)}}});
 console.log('REAL_NEGATIVES',JSON.stringify({D9_sha256:hash(ledgerRaw),native_sha256:hash(nativeRaw),D9_text_rows:458,native_display_rows:2,fields:7,negative_attempts:3220}));
 console.log(JSON.stringify({pass,fail}));if(fail)process.exitCode=1;
})().catch(e=>{console.error(e);process.exitCode=1});
