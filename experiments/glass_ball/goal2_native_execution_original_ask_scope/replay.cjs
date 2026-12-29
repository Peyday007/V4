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
const source=[
optional(model,['validExecutionEvidence','canonicalExecutionRecord','assessedExecutionRecord','executionEvidenceValue','sourceValidity','directExecutionClaim','currentExecutionClaim','executionClaimEligible','executionSourceAttested','executionFragmentAttested','executionAskScopeSuffix','executionAskScopeMatches','executionAskWitnesses','executionEvidenceConflict','executionObsoleteAfter','boundExecutionRecord','executionRecordExcerptMatches'],['integer','EXECUTION_EVIDENCE_FIELDS','OUTCOME_DEFINITION','EXECUTION_RECORD_KEYS','EXECUTION_SOURCE_MAX_AGE_DAYS','EXECUTION_ASK_SCOPE_FIELDS','EXECUTION_ASK_SCOPE_MARKER','EXECUTION_ASK_SCOPE_END']),
optional(repo,['mapFact','mayReplace','recordCardFact','recordEvidenceFact','replaceEvidenceFactIfStill','cardFact']),
optional(answers,['clamp','figureFor','isExecutionField','sameExecutionRefreshScope','mayRefreshExecutionFact','writeExecutionEvidenceAnswer','writeEvidenceAnswerOrWhy','applyOne','applyPathwayAnswers','applyResearchAnswers'],['BRAIN','COLUMN','MONEY_FIELD','MAX_COLUMN_CENTS','EVIDENCE_REFUSAL_TEXT','PATHWAY_ROUND_ASKED']),
'return {writeEvidenceAnswerOrWhy,applyOne,applyPathwayAnswers,applyResearchAnswers,cardFact,recordEvidenceFact,replaceEvidenceFactIfStill:typeof replaceEvidenceFactIfStill==="function"?replaceEvidenceFactIfStill:null,EXECUTION_EVIDENCE_FIELDS};'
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
 let counter=0,sqlCalls=[],claimReads=[],opUpdates=[],roundReads=[],settled=[],lockCalls=[];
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
 const asks=Object.keys(byRound).map(candidateId=>({opportunityId:'o',detail:{field,candidateId,bucketId:'b'}}));
 const missions=new Map(Object.keys(byRound).map(id=>[id,{latest:{state:'DONE',orchestrationId:id},orchestrationIds:[id]}]));
 const need={id:'need',opportunityId:'o',requestKey:'question:o:'+field};
 const fragmentFor=(id)=>{
  const c=[...claims.values()].find(x=>x.fragmentId===id);if(!c)return null;
  return opts.fragment===null?null:{id,orchestrationId:c.orchestrationId,projectId:'p',geography:scope.basis.geography,timeframe:scope.basis.timeframe,population:scope.basis.population,definitions:scope.basis.definitions,...opts.fragment};
 };
 const lineage={needs:[L.need(field)],events:Object.keys(byRound).map(id=>L.event(field,id)),rounds:new Map([
  ['need-candidate',L.round('need-candidate',actual?.orchestrationId??incoming.orchestrationId)],
  ...Object.entries(byRound).map(([id,values])=>[id,L.round(id,values[0]?.orchestrationId??'nothing',{orchestrationIds:values.map(x=>x.orchestrationId)})])
 ])};
 L.prepare(lineage,op,()=>({...op,...opts.currentOp}));
 if(opts.lineageMutation)opts.lineageMutation(lineage);
 const lineageRead=L.reads(lineage);
 const deps={ANY_NAMED_MARKET:'the market this question names',getFragment:async id=>fragmentFor(id),getDb:()=>db,newId:()=>`generated-${++counter}`,nowIso:()=>new Date(now+counter++).toISOString(),getClaim:async id=>{claimReads.push(id);return claims.get(id)??null},
   getOpportunity:async()=>({...op,...opts.currentOp}),recordCashEvent:async e=>{if(throwEvent===e.kind)throw Error('CONTROLLED event failure');sqlite.prepare('INSERT INTO events(kind,detail) VALUES (?,?)').run(e.kind,JSON.stringify(e.detail));if(afterEvent)afterEvent(e,claims)},
   updateOpportunity:async (...x)=>{opUpdates.push(x)},COMPARABLE_DEMAND_FIELD:'comparableDemand',NEED_RESEARCHABLE_ENGINE_FIELDS:['directCosts'],readMoneyFigures:()=>[{cents:1000,perUnit:false}],readHours:()=>null,
   closeNeed:async x=>{settled.push(x);return {ok:true}},cashEventsOfKindInProject:async()=>asks,missionsForRounds:async ids=>new Map(ids.map(id=>[id,missions.get(id)])),citableClaims:async id=>{roundReads.push(id);return byRound[id]??[]},
   assessResearch:async()=>opts.assessed?opts.assessed({need,opportunity:op,field,incoming}):[],readModule:async p=>(await lineageRead(p))??({purchasesOnly:async({claims})=>({allowed:claims,refused:[]}),consumedOnResearchPath:async()=>{}})};
 const api=new Function(...Object.keys(deps),tr.outputText)(...Object.values(deps));
 return {sqlite,api,claims,prior,incoming,state,events,sqlCalls,claimReads,opUpdates,roundReads,settled,lockCalls,
 write:(c=incoming,n='need')=>api.writeEvidenceAnswerOrWhy({opportunity:op,field,claim:c,needId:n}),
 apply:()=>api.applyOne({opportunity:op,field,claim:incoming,need}),
 path:()=>api.applyPathwayAnswers('p',[])};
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
 await test('Postgres branch requests ordered exact prior/current row locks',async()=>{const f=fixture('paymentFees',{dialect:'postgres'});try{assert.equal(await f.write(),true);assert.deepEqual(f.lockCalls.map(x=>x.ids),[['new','old']]);assert.match(f.lockCalls[0].sql,/ORDER BY id FOR UPDATE/);refreshed(f)}finally{close(f)}});
 await test('finished pathway can refresh old record; old current record still skips',async()=>{let f=fixture('paymentFees');try{assert.equal((await f.path()).length,1);refreshed(f);assert.equal((await f.path()).length,0);refreshed(f);assert.deepEqual(f.roundReads,['c1'])}finally{close(f)}let g=fixture('paymentFees',{old:{sourceDate:date(-10)}});try{assert.equal((await g.path()).length,0);noWrite(g);assert.deepEqual(g.roundReads,[])}finally{close(g)}});
 await test('two pathway candidates with current incompatible records hold before first write',async()=>{
  const field='paymentFees',a=claim('new',field),b=claim('other',field,{claim:JSON.stringify({basisPoints:100,fixedCents:50})});
  for(const fact of [null,undefined]){const f=fixture(field,{fact,pathways:{c1:[a],c2:[b]}});try{assert.equal((await f.path()).length,0);assert.equal(f.events().length,0);assert.deepEqual(f.roundReads.sort(),['c1','c2']);assert.equal(f.state()[0]?.claim_id,fact===null?undefined:'old')}finally{close(f)}}
 });
 await test('same-scope duplicate current pathway records are not a conflict or repeated write',async()=>{
  const field='paymentFees',a=claim('new',field),b=claim('other',field,{claim:a.claim});
  const f=fixture(field,{pathways:{c1:[a],c2:[b]}});try{assert.equal((await f.path()).length,1);refreshed(f);assert.deepEqual(f.roundReads.sort(),['c1','c2'])}finally{close(f)}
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
 const ledgerRaw=fs.readFileSync(ledgerPath),nativeRaw=fs.readFileSync(nativeReport,'utf8');
 const hash=x=>crypto.createHash('sha256').update(x).digest('hex');assert.equal(hash(ledgerRaw),'d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295');assert.equal(hash(nativeRaw),'e857ac1d160f746bc107bfd107036b8704bb8f29e2ff82d8658e73dfcd67d4a8');
 const ledger=JSON.parse(ledgerRaw),texts=Object.values(ledger.claims).flatMap(c=>['statement','quote'].filter(k=>typeof c[k]==='string').map(k=>c[k]));assert.equal(texts.length,458);
 assert.match(nativeRaw,/aud_1ab09d6ad88c4962962b.*REDO/);
 const actual=[...nativeRaw.matchAll(/^\s+claim\s+(clm_[0-9a-f]+) economics signal — · (.+)$/gm)].map(([,id,t])=>t);assert.equal(actual.length,2);
 for(const [label,rows] of [['D9',texts],['native REDO',actual]]) await test(label+' actual source text fails current structured refresh on all fields',async()=>{for(const field of Object.keys(records)){const f=fixture(field);try{for(const row of rows){const incoming={...f.incoming,claim:row};f.claims.set(incoming.id,incoming);assert.equal(await f.write(incoming),'NO_EXECUTION_RECORD');noWrite(f)}}finally{close(f)}}});
 console.log('REAL_NEGATIVES',JSON.stringify({D9_sha256:hash(ledgerRaw),native_sha256:hash(nativeRaw),D9_text_rows:458,native_display_rows:2,fields:7,negative_attempts:3220}));
 console.log(JSON.stringify({pass,fail}));if(fail)process.exitCode=1;
})().catch(e=>{console.error(e);process.exitCode=1});
