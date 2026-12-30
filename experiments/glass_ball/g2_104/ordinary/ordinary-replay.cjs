'use strict';
const fs=require('node:fs'),assert=require('node:assert/strict'),crypto=require('node:crypto'),ts=require('typescript');
const {DatabaseSync}=require('node:sqlite');
const root=process.argv[2],read=p=>fs.readFileSync(root+'/'+p,'utf8');
function extract(p,ns=[],cs=[]){const sf=ts.createSourceFile(p,read(p),ts.ScriptTarget.Latest,true);assert.equal(sf.parseDiagnostics.length,0);const out=sf.statements.filter(x=>(ts.isFunctionDeclaration(x)&&ns.includes(x.name?.text))||(ts.isVariableStatement(x)&&x.declarationList.declarations.some(d=>cs.includes(d.name.getText(sf))))).map(x=>x.getText(sf).replace(/^export /,''));assert.equal(out.length,ns.length+cs.length);return out.join('\n')}
function optional(p,names){return names.filter(n=>read(p).includes('function '+n+'('))}
const c='server/services/cash/',m='server/services/planning/revisionModel.ts',forecast='server/services/planning/revisionForecast.ts',repo='server/repos/cashCardFacts.ts',portfolio='server/repos/cashPortfolio.ts';
const s=[extract(m,['sourceValidity','numericResearchVerdictCurrent','ordinaryNumericClaimCurrent','directExecutionClaim','executionSourceAttested','executionFragmentAttested','executionObsoleteAfter',...optional(m,['ordinaryNumericValueMatches','ordinaryNumericRefreshBoundary'])],['EXECUTION_SOURCE_MAX_AGE_DAYS']),
 extract(c+'conditions.ts',['ordinaryEconomicField','ordinaryEconomicQuestionField','questionKey'],['ORDINARY_ECONOMIC_FIELDS']),
 extract(repo,['mapFact','recordEvidenceFact','replaceEvidenceFactIfStill','withdrawRecommendationsResting','cardFact','cardFactMap','cardFactList','cardFactsFor','mayReplace','ownedRecommendationProjection','withdrawOwnedRecommendationProjection']),
 extract(portfolio,['mapNeed','getNeed','listNeeds','rawProjectionEditIds'],['RAW_PROJECTION_COLUMNS']),
 extract('server/services/quant/knowledge.ts',['readHours']),
 extract(c+'answers.ts',['clamp','writeOrdinaryEconomicAnswer','writeEvidenceAnswerOrWhy','isExecutionField',...optional(c+'answers.ts',['ordinaryEconomicRefreshOf','ordinaryEconomicRefreshQuestion','sameOrdinaryRefreshScope'])],['BRAIN','COLUMN','MONEY_FIELD']),
 extract(forecast,['forecastExecutionRevision',...optional(forecast,['raiseOrdinaryForecastNeed'])]),
 'return {writeEvidenceAnswerOrWhy,forecastExecutionRevision,cardFact,listNeeds,questionKey};'].join('\n').replace(/Parameters<typeof import\([^)]*\)\.raiseNeed>\[0\]/g,'any').replace(/\bimport\(/g,'readModule(');
const tr=ts.transpileModule(s,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});assert.equal(tr.diagnostics.length,0);
const currentTime=Date.now(),date=d=>new Date(currentTime+d*86400000).toISOString();
const dims={geography:'CONTROLLED Michigan',timeframe:'CONTROLLED recently published',population:'CONTROLLED contractor buyers',definitions:'CONTROLLED per contract'};
const scopeMatch={geography:'MATCH',timeframe:'MATCH',population:'MATCH',definitions:'MATCH',basis:dims};
const base={sourceUrl:'https://controlled.invalid/source',sourcePublisher:'CONTROLLED publisher',geography:dims.geography,timeframe:dims.timeframe,population:dims.population,definition:dims.definitions,scopeMatch,retrievalState:'RETRIEVED',evidenceExcerpt:'CONTROLLED published passage',claimType:'SOURCED_FACT',accepted:true,sourced:true,derived:false,validationState:'SOURCED',contradictionState:'UNCHALLENGED',invalidationMetAt:null,route:'route',measurementMethod:'method'};
const fieldMap={revenueRange:'price',directCosts:'directCost',requiredCapital:'capital',timeToFirstCash:'daysToCash',buyerVolume:'volume',conversionRates:'respond',hours:'hours'};
function fixture(field,opts={}){
 const q=new DatabaseSync(':memory:');
 q.exec(`CREATE TABLE cash_card_facts(id TEXT PRIMARY KEY,project_id TEXT NOT NULL,opportunity_id TEXT NOT NULL,field TEXT NOT NULL,kind TEXT NOT NULL,value TEXT NOT NULL,claim_id TEXT,need_id TEXT,basis TEXT,assumptions TEXT,uncertainty TEXT,decided_by TEXT NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL,UNIQUE(opportunity_id,field));
 CREATE TABLE cash_opportunities(id TEXT PRIMARY KEY,project_id TEXT,human_hours REAL,offer_scope TEXT,peak_funding_cents INTEGER);
 INSERT INTO cash_opportunities VALUES('o','p',NULL,'CONTROLLED offer',425);
 CREATE TABLE events(id INTEGER PRIMARY KEY AUTOINCREMENT,kind TEXT,detail TEXT);
 CREATE TABLE cash_needs(id TEXT PRIMARY KEY,project_id TEXT,opportunity_id TEXT,request_key TEXT,state TEXT,candidate_id TEXT,next_step TEXT,created_at TEXT,verified_by TEXT,blocks_state TEXT,blocker_key TEXT);`);
 if(opts.hours!==undefined)q.prepare('UPDATE cash_opportunities SET human_hours=?').run(opts.hours);
 const old={...base,id:'clm_old',claim:field==='hours'?'CONTROLLED 4–8 hours':'CONTROLLED published 12 units for '+field,sourceDate:date(-400),validUntil:date(-2),orchestrationId:'old-round',fragmentId:'old-fragment',...opts.old};
 const incoming={...base,id:'clm_new',claim:field==='hours'?'CONTROLLED 5–9 hours':'CONTROLLED published 19 units for '+field,sourceDate:date(-1),validUntil:date(20),orchestrationId:'new-round',fragmentId:'new-fragment',reconciliation:'UPDATES_STALE',reconciledClaimId:old.id,...opts.incoming};
 const oldF={id:'old-fragment',orchestrationId:'old-round',projectId:'p',status:'ACCEPTED',...dims,...opts.oldFragment};
 const newF={id:'new-fragment',orchestrationId:'new-round',projectId:'p',status:'ACCEPTED',...dims,...opts.newFragment};
 const updatedAt=date(-20),marker='[ordinary-refresh:fact:'+updatedAt+':'+old.id+':'+Math.max(Date.parse(old.sourceDate),Number.isFinite(Date.parse(old.validUntil))?Date.parse(old.validUntil):0,Number.isFinite(Date.parse(old.invalidationMetAt))?Date.parse(old.invalidationMetAt):0)+']';
 const seed=(f,kind='EVIDENCE',value=old.claim,claimId=old.id,basis=null,project='p',id='fact')=>q.prepare('INSERT OR REPLACE INTO cash_card_facts VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)').run(id,project,'o',f,kind,value,claimId,kind==='RECOMMENDATION'?null:'old-need',basis,'assumptions','uncertainty',kind==='PERSON'?'OWNER':'BRAIN',updatedAt,updatedAt);
 if(!opts.blank)seed(field,opts.kind??'EVIDENCE',opts.oldValue??old.claim,old.id,null,opts.factProject??'p');
 if(opts.dependent)seed(opts.dependent,'RECOMMENDATION','CONTROLLED proposed value',null,opts.basis??'claim clm_old.', 'p','dep');
 if(opts.multi){
  seed('offer','RECOMMENDATION','CONTROLLED offer',null,'claim clm_old.','p','offer');
  seed('exposure','RECOMMENDATION','425',null,'claim clm_old.','p','exposure');
  seed('margin','RECOMMENDATION','CONTROLLED card only',null,'claim clm_old.','p','margin');
  const rec=(field,column,value)=>{
   const row=q.prepare('SELECT * FROM cash_card_facts WHERE field=?').get(field);
   return {fact:{id:row.id,projectId:row.project_id,opportunityId:row.opportunity_id,field:row.field,kind:row.kind,value:row.value,claimId:row.claim_id,needId:row.need_id,basis:row.basis,assumptions:row.assumptions,uncertainty:row.uncertainty,decidedBy:row.decided_by,createdAt:row.created_at,updatedAt:row.updated_at},column,value};
  };
  const detail={projectionOwnership:'RAW_EDIT_EVENT_V1',rawEditIds:[],projections:[rec('offer','offer_scope','CONTROLLED offer'),...(opts.partial?[]:[rec('exposure','peak_funding_cents',425)])]};
  q.prepare('INSERT INTO events(kind,detail) VALUES(?,?)').run('CASH_TERMS_PROPOSED',JSON.stringify(detail));
  if(opts.marker)q.prepare('INSERT INTO events(kind,detail) VALUES(?,?)').run('CASH_PROJECTION_RAW_EDITED','{}');
 }
 const needKey='question:o:'+field;
 const insertNeed=(id,project,op,key,state,candidate,nextStep)=>q.prepare('INSERT INTO cash_needs VALUES(?,?,?,?,?,?,?,?,?,?,?)').run(id,project,op,key,state,candidate,nextStep,date(-1),null,null,null);
 if(opts.seedNeed)insertNeed('new-need',opts.need?.projectId??'p',opts.need?.opportunityId??'o',opts.need?.requestKey??needKey,opts.need?.state??'OPEN',opts.need?.candidateId===null?null:opts.need?.candidateId??'candidate',opts.need?.nextStep??('CONTROLLED correction '+marker));
 let race=opts.race,raises=0,closed=0;const requests=[];
 const op=()=>({id:'o',projectId:'p',currency:'USD',duplicateOfId:null,humanHours:q.prepare('SELECT human_hours FROM cash_opportunities').get().human_hours,...opts.opening});
 const db={dialect:'sqlite',all:async(sql,args=[])=>q.prepare(sql).all(...args),run:async(sql,args)=>{if(race&&sql.includes('UPDATE cash_card_facts')){seed(field,race,'CONTROLLED newer decision','other');race=null}if(opts.failSecond&&sql.includes('UPDATE cash_opportunities SET peak_funding_cents = NULL'))return {changes:0};return {changes:Number(q.prepare(sql).run(...args).changes)}},transaction:async(fn)=>{q.exec('BEGIN');try{const v=await fn();q.exec('COMMIT');return v}catch(e){q.exec('ROLLBACK');throw e}}};
 const modules=async p=>{
  if(p==='./revisionModel.ts')return {loadRevisionModel:async()=>({legs:[]})};
  if(p.includes('evaluatorPool.ts'))return {sharedEvaluator:()=>({revision:async()=>({unestablished:opts.committeeOnly?[]:[{opportunityId:'o',field:fieldMap[field]},...(field==='conversionRates'?[{opportunityId:'o',field:'close'}]:[])],committee:opts.committeeOnly?{roles:[{role:'MARKET_EXPERT',open:[{fact:({revenueRange:'price',directCosts:'economics',requiredCapital:'capital',timeToFirstCash:'payment',buyerVolume:'volume'})[field],opportunityId:'o',subject:'CONTROLLED commercial fact',question:'CONTROLLED decisive question'}]}]}:undefined,gaps:[],grounds:[],financial:{status:'CANDIDATE_ONLY',acceptedIds:null}}),close:async()=>{closed++}})};
  if(p.includes('/needs.ts'))return {raiseNeed:async n=>{requests.push(n);raises++;insertNeed('raised-'+raises,n.projectId,n.opportunityId,n.requestKey,'OPEN','candidate',n.nextStep);return {ok:true}},raiseExecutionForecastNeed:async()=>{throw Error('unexpected execution need')}};
  if(p.includes('/conditions.ts'))return {questionKey:(id,f)=>'question:'+id+':'+f,ordinaryEconomicField:f=>Object.hasOwn(fieldMap,f)};
  if(p.includes('/register.ts'))return {getWorkstream:async()=>({projectId:'p'})};
  if(p.includes('/cashCardFacts.ts'))return {cardFact:api.cardFact};
  if(p.includes('/database.ts'))return {getDb:()=>db};
  if(p.includes('/cashPortfolio.ts'))return {listNeeds:api.listNeeds,getOpportunity:async()=>op()};
  if(p.includes('/answers.ts'))return {ordinaryEconomicRefreshQuestion:refresh};
  throw Error('unexpected import '+p);
 };
 // Need the same extracted function via the dynamic module boundary.
 const exposed=s.replace('return {writeEvidenceAnswerOrWhy,forecastExecutionRevision,cardFact,listNeeds,questionKey};','return {writeEvidenceAnswerOrWhy,forecastExecutionRevision,cardFact,listNeeds,questionKey,refresh:typeof ordinaryEconomicRefreshQuestion==="function"?ordinaryEconomicRefreshQuestion:null};');
 const code=ts.transpileModule(exposed,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS}}).outputText;
 const deps={readModule:modules,getDb:()=>db,newId:()=>crypto.randomUUID(),nowIso:()=>date(0),inReadScope:()=>false,scopedRead:()=>{throw Error('unexpected scope')},getOpportunity:async()=>op(),getClaim:async id=>id===old.id?(opts.missingOld?null:old):id===incoming.id?incoming:null,getFragment:async id=>id===oldF.id?(opts.missingOldFragment?null:oldF):id===newF.id?(opts.missingNewFragment?null:newF):null,missionsForRounds:async ids=>new Map(ids.map(id=>[id,{latest:{state:'DONE',orchestrationId:'new-round',...opts.mission}}])),parseBlockerKey:()=>null,ANY_NAMED_MARKET:'the market this question names',EXECUTION_EVIDENCE_FIELDS:[],COMPARABLE_DEMAND_FIELD:'comparableDemand',NEED_RESEARCHABLE_ENGINE_FIELDS:[],updateOpportunity:async(id,cols)=>{for(const [k,v] of Object.entries(cols))q.prepare('UPDATE cash_opportunities SET '+k+'=?').run(v)},cashEventsOfKind:async(id,kind)=>q.prepare('SELECT * FROM events WHERE kind=?').all(kind).map(e=>({id:String(e.id),projectId:'p',opportunityId:'o',actorRef:'BRAIN',detail:JSON.parse(e.detail)})),recordCashEvent:async e=>{if(opts.throwEvent===e.kind)throw Error('CONTROLLED receipt failure');q.prepare('INSERT INTO events(kind,detail) VALUES(?,?)').run(e.kind,JSON.stringify(e.detail))}};
 const api=new Function(...Object.keys(deps),code)(...Object.values(deps)),refresh=api.refresh;
 return {q,marker,old,incoming,field,op,requests,insertNeed,forecast:()=>api.forecastExecutionRevision({revision:{goalId:'g',stance:'EXECUTABLE',strategy:{opportunityIds:['o']},execution:{legs:[{opportunityId:'o'}]}},digest:'d',contract:{digest:'c',terms:{}},required:0.9}),write:(id='new-need',claim=incoming)=>api.writeEvidenceAnswerOrWhy({opportunity:op(),field,needId:id,claim}),fact:()=>q.prepare('SELECT * FROM cash_card_facts WHERE field=?').get(field),rows:()=>q.prepare('SELECT * FROM cash_needs').all(),events:()=>q.prepare("SELECT * FROM events WHERE kind NOT IN ('CASH_TERMS_PROPOSED','CASH_PROJECTION_RAW_EDITED')").all().map(r=>({...r,detail:JSON.parse(r.detail)})),raises:()=>raises,close:()=>q.close()};
}
let pass=0,fail=0;async function test(name,fn){try{await fn();console.log('PASS',name);pass++}catch(e){console.log('FAIL',name,e.message);fail++}}
async function withF(field,opts,fn){const h=fixture(field,opts);try{await fn(h)}finally{h.close()}}
const retained=async h=>{assert.notEqual(await h.write(),true);assert.equal(h.fact().claim_id,h.old.id);assert.equal(h.events().length,0)}
async function corrected(h,id='new-need'){assert.equal(await h.write(id),true);assert.equal(h.fact().claim_id,h.incoming.id);assert.equal(h.fact().id,'fact');assert.equal(h.fact().need_id,id);const e=h.events();assert.deepEqual(e.map(x=>x.kind),['CASH_CARD_FACT_WITHDRAWN','CASH_CARD_ANSWERED']);assert.equal(e[0].detail.claimId,h.old.id);assert.equal(e[0].detail.value,h.old.claim);assert.equal(e[0].detail.replacingClaimId,h.incoming.id);assert.equal(e[0].detail.authority,'ORDINARY_EXPLICIT_TEMPORAL_REFRESH_NOT_PLAN_APPROVAL');assert.equal(await h.write(id),'OUTRANKED');assert.equal(h.events().length,2)}
(async()=>{
 const raw=h=>h.q.prepare('SELECT offer_scope,peak_funding_cents FROM cash_opportunities').get();
 const deps=h=>h.q.prepare("SELECT field FROM cash_card_facts WHERE kind='RECOMMENDATION' ORDER BY field").all().map(x=>x.field);
 const unchanged=h=>{assert.equal(h.fact().claim_id,h.old.id);assert.deepEqual(deps(h),['exposure','margin','offer']);assert.equal(raw(h).offer_scope,'CONTROLLED offer');assert.equal(raw(h).peak_funding_cents,425);assert.equal(h.events().length,0)};
 for(const field of ['directCosts','timeToFirstCash','buyerVolume']){
  await test(field+' ordinary expiry with two proved raw projections and one card-only dependent',()=>withF(field,{seedNeed:true,multi:true},async h=>{await corrected(h);assert.deepEqual(deps(h),[]);assert.equal(raw(h).offer_scope,null);assert.equal(raw(h).peak_funding_cents,null);assert.equal(h.events()[0].detail.withdrawnProjections.length,2);assert.equal(h.events()[0].detail.withdrawnRecommendations.length,3)}));
 }
 await test('unproved second dependent holds all',()=>withF('directCosts',{seedNeed:true,multi:true,partial:true},async h=>{assert.equal(await h.write(),'OUTRANKED');unchanged(h)}));
 await test('generic raw edit event conservatively holds both',()=>withF('directCosts',{seedNeed:true,multi:true,marker:true},async h=>{assert.equal(await h.write(),'OUTRANKED');unchanged(h)}));
 await test('second projection clear loses CAS; rollback all',()=>withF('directCosts',{seedNeed:true,multi:true,failSecond:true},async h=>{await assert.rejects(h.write(),/Recommendation projection changed/);unchanged(h)}));
 for(const throwEvent of ['CASH_CARD_FACT_WITHDRAWN','CASH_CARD_ANSWERED'])await test('atomic rollback on '+throwEvent,()=>withF('directCosts',{seedNeed:true,multi:true,throwEvent},async h=>{await assert.rejects(h.write(),/CONTROLLED receipt failure/);unchanged(h)}));
 console.log(JSON.stringify({pass,fail}));if(fail)process.exitCode=1;
})().catch(e=>{console.error(e);process.exitCode=1});
