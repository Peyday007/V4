'use strict';
const fs=require('fs'),assert=require('assert/strict'),ts=require('typescript'),{createHash}=require('crypto'),{DatabaseSync}=require('node:sqlite');
const [root,ledgerPath,nativePath]=process.argv.slice(2),read=p=>fs.readFileSync(root+'/'+p,'utf8');
function extract(p,ns,cs=[]){
 const source=read(p);ns=ns.filter(n=>source.includes('function '+n+'('));cs=cs.filter(n=>source.includes('const '+n));
 const sf=ts.createSourceFile(p,source,ts.ScriptTarget.Latest,true);assert.equal(sf.parseDiagnostics.length,0);
 const out=sf.statements.filter(x=>ts.isFunctionDeclaration(x)&&ns.includes(x.name?.text)||ts.isVariableStatement(x)&&x.declarationList.declarations.some(d=>cs.includes(d.name.getText(sf)))).map(x=>x.getText(sf).replace(/^export /,''));
 assert.equal(out.length,ns.length+cs.length);return out.join('\n');
}
const src=[read('server/domain/executionAskTransport.ts').replace(/^import .*;$/gm,'').replace(/^export /gm,''),
 extract('server/services/planning/revisionModel.ts',['executionAskScopeSuffix','executionAskScopeMatches','scopeExecutionAsk','executionResearchQuestionCurrent'],['EXECUTION_SCOPE_ORIGIN','EXECUTION_ASK_SCOPE_FIELDS','EXECUTION_ASK_SCOPE_MARKER','EXECUTION_ASK_SCOPE_END']),
 extract('server/repos/cashPortfolio.ts',['setNeedCandidate','replaceNeedCandidate']),
 extract('server/services/cash/operate.ts',['dependentQuestion','scopedDependentQuestion','executionNeedQuestionReady','executionNeedScopeWork','repointExecutionNeed','captureExecutionNeed','startDependentWork','ideaAlive','acquisitionAsk','marketHistoryAsk','startNeedWork','askedWithoutTheOpening'],['BRAIN','OPENING_NAMED','MARKET_HISTORY_KEY','EXECUTION_NEED_SCOPE_REFUSAL']),
 'return {startDependentWork,startNeedWork,scopeExecutionAsk,executionAskScopeMatches,setNeedCandidate,replaceNeedCandidate,EXECUTION_EVIDENCE_FIELDS};'
].join('\n').replace(/\bimport\(/g,'readModule(');
const tr=ts.transpileModule(src,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});assert.equal(tr.diagnostics.length,0);
const original={id:'o',projectId:'p',title:'CONTROLLED named opening',buyingSignal:'CONTROLLED specific request',offerScope:'old offer',payer:'buyer A',priceCents:3000,currency:'USD',paymentTerms:'net 10'};
function fixture(field,opts={}){
 const db=new DatabaseSync(':memory:');db.exec('CREATE TABLE cash_needs(id TEXT,state TEXT,candidate_id TEXT,updated_at TEXT);CREATE TABLE candidates(id TEXT,projectId TEXT,state TEXT,statement TEXT);CREATE TABLE events(detail TEXT);');
 const need={id:'need',state:'OPEN',projectId:'p',opportunityId:'o',requestKey:opts.scoped?'question:o:goal=g:'+field:'question:o:'+field,blockedAction:'CONTROLLED blocked',whyItMatters:'CONTROLLED reason',nextStep:'CONTROLLED exact quantity\nExecution research dimensions v1: '+JSON.stringify({geography:'Michigan',timeframe:'2026-11',population:'CONTROLLED orders',definitions:'CONTROLLED exact metric'})+'\nEnd execution research dimensions v1.',completionCondition:'CONTROLLED complete',recommendedPath:'CONTROLLED route',candidateId:opts.unallocated?null:'old'};
 const opening={...original,...opts.opening};let serial=0;
 const sibling=opts.sibling?{...need,id:'sibling',requestKey:opts.scoped?'question:o:'+field:'question:o:goal=other:'+field, candidateId:'siblingCandidate',state:opts.siblingState??'OPEN'}:null;
 const readNeed=()=>{const n=db.prepare('SELECT * FROM cash_needs').get();return {...need,state:n.state,candidateId:n.candidate_id}};
 const candidate=id=>db.prepare('SELECT * FROM candidates WHERE id=?').get(id)??null;
 const mission=id=>id==='old'&&!opts.unallocated&&opts.mission!==null?{state:opts.mission??'DONE',projectId:'p',candidateId:'old',...opts.missionOver}:null;
 const getDb=()=>({run:async(sql,p)=>db.prepare(sql).run(...p),transaction:async fn=>{db.exec('BEGIN');try{const v=await fn();db.exec('COMMIT');return v}catch(e){db.exec('ROLLBACK');throw e}}});
 const deps={createHash,questionKey:(id,f)=>'question:'+id+':'+f,getDb,portfolioNow:()=>new Date().toISOString(),getCashMode:async()=>({}),listNeeds:async({states}={})=>[readNeed(),...(sibling?[sibling]:[])].filter(n=>!states||states.includes(n.state)),getNeed:async()=>readNeed(),
 getOpportunity:async()=>opts.missingOpening?null:{...opening},getCandidate:async id=>candidate(id),latestMissionForCandidate:async id=>mission(id),diveOwnsItsQuestions:()=>!!opts.dive,notWorthResearching:async()=>opts.notWorth?'not viable':null,cashNow:()=>new Date(),describeNotWorthResearching:x=>x,cardFactsFor:async()=>[],cashEngineCard:()=>({disqualifiedBy:opts.disqualified?'held':null}),needQuestionUnanswerable:async()=>opts.unanswerable?'unknown':null,
 cashEventsOfKindInProject:async()=>opts.historical?[{projectId:'p',opportunityId:'o',detail:{needId:'sibling',previousCandidateId:'historical',candidateId:'siblingCandidate'}}]:[],
 readModule:async()=>({missionsForCandidates:async ids=>new Map(ids.map(id=>[id,(id==='historical'?['RUNNING']:opts.siblingMissions??['DONE']).map(state=>({state,projectId:opts.siblingMissionProject??'p',candidateId:id}))])),executionForecastNeedBinding:async n=>({goalId:n.id,quantity:n.id==='sibling'&&!opts.sameRequirement?'distinct':'exact',origin:'a',receiptId:'receipt-'+n.id}),executionForecastNeedCurrent:async()=>true,goalTermsRefusal:async()=>opts.byGoal?{kind:'HELD',reason:'controlled grant'}:null,recordGoalTermsRefusal:async()=>{}}),
 createCandidate:async x=>{const id='new-'+(++serial);db.prepare('INSERT INTO candidates VALUES (?,?,?,?)').run(id,x.projectId,'CAPTURED',x.statement);if(opts.race==='closed')db.prepare("UPDATE cash_needs SET state='RESOLVED'").run();if(opts.race==='other')db.prepare("UPDATE cash_needs SET candidate_id='other'").run();return candidate(id);},
 transitionCandidate:async({candidateId,from,to})=>db.prepare('UPDATE candidates SET state=? WHERE id=? AND state=?').run(to,candidateId,from),
 recordCashEvent:async e=>{if(opts.eventError)throw Error('CONTROLLED event failure');db.prepare('INSERT INTO events VALUES (?)').run(JSON.stringify(e))},closeNeed:async()=>{throw Error('unexpected close')},statedMarket:()=>null,historyKindOf:()=>null,historyQuestion:()=>'',};
 const api=new Function(...Object.keys(deps),tr.outputText)(...Object.values(deps));
 if(sibling&&!opts.siblingMissing)db.prepare('INSERT INTO candidates VALUES (?,?,?,?)').run('siblingCandidate',opts.siblingProject??'p',opts.siblingCandidateState??'DONE','CONTROLLED sibling');
 if(opts.historical)db.prepare('INSERT INTO candidates VALUES (?,?,?,?)').run('historical','p','DONE','CONTROLLED older sibling');
 db.prepare('INSERT INTO cash_needs VALUES (?,?,?,?)').run(need.id,opts.needState??'OPEN',need.candidateId,'old');
 if(!opts.unallocated&&!opts.missingCandidate)db.prepare('INSERT INTO candidates VALUES (?,?,?,?)').run('old',opts.candidateProject??'p',opts.candidateState??'DONE',opts.legacy?'For this specific opening — CONTROLLED older unscoped question':api.scopeExecutionAsk(need.nextStep,original,field,need));
 return {api,db,need:readNeed,opening,rows:()=>db.prepare('SELECT * FROM candidates ORDER BY id').all(),events:()=>db.prepare('SELECT detail FROM events').all().map(r=>JSON.parse(r.detail)),run:route=>route==='dependent'?api.startDependentWork('p'):api.startNeedWork(readNeed(),'RESEARCH')};
}
let pass=0,fail=0;async function test(label,fn){try{await fn();pass++;console.log('PASS',label)}catch(e){fail++;console.log('FAIL',label,e.message)}}
const fields=['deliveryCapacity','paymentFees','executionFixedCosts','executionSuccess','executionDelivery','executionPayment','executionRefund'];
const allocated=(r,route)=>route==='dependent'?r.length>0:r.kind==='ALLOCATED';
(async()=>{
 for(const field of fields)for(const route of ['dependent','acquire']){
   for(const [label,opts] of [['old offer changed',{opening:{offerScope:'new offer'}}],['changed payer',{opening:{payer:'buyer B'}}],['legacy without scope',{legacy:true}],['missing candidate',{missingCandidate:true}]]){
     await test(field+' '+route+' '+label+' terminal replacement once',async()=>{const f=fixture(field,opts);try{assert.equal(allocated(await f.run(route),route),true);assert.equal(f.need().candidateId,'new-1');assert.equal(f.events().length,1);assert.equal(f.events()[0].detail.previousCandidateId,'old');const n=f.rows().find(r=>r.id==='new-1');assert.ok(f.api.executionAskScopeMatches(n.statement,f.opening,field,f.need()));await f.run(route);assert.equal(f.rows().filter(r=>r.id.startsWith('new')).length,1);assert.equal(f.events().length,1)}finally{f.db.close()}});
   }
   for(const [label,opts] of [['live RUNNING',{mission:'RUNNING',candidateState:'QUEUED'}],['queued without mission',{mission:null,candidateState:'CAPTURED'}],['terminal attempt candidate still runnable',{mission:'DONE',candidateState:'PROMOTED'}],['foreign project',{candidateProject:'other'}],['foreign mission',{missionOver:{projectId:'other'}}]]){
     await test(field+' '+route+' stale '+label+' neither reused nor duplicated',async()=>{const f=fixture(field,{opening:{payer:'buyer B'},...opts});try{assert.equal(allocated(await f.run(route),route),false);assert.equal(f.need().candidateId,'old');assert.equal(f.rows().length,1);assert.equal(f.events().length,0)}finally{f.db.close()}});
   }
   for(const [label,opts] of [['goal held',{byGoal:true}],['own dive',{dive:true}],['opening disqualified',{disqualified:true}],['unanswerable',{unanswerable:true}]]){
     await test(field+' '+route+' '+label+' gates remain',async()=>{const f=fixture(field,{opening:{priceCents:7000},...opts});try{assert.equal(allocated(await f.run(route),route),false);assert.equal(f.rows().length,1);assert.equal(f.events().length,0)}finally{f.db.close()}});
   }
   await test(field+' '+route+' closed race cannot repoint or leave active orphan',async()=>{const f=fixture(field,{opening:{offerScope:'new'},race:'closed'});try{assert.equal(allocated(await f.run(route),route),false);assert.equal(f.need().candidateId,'old');assert.equal(f.need().state,'RESOLVED');assert.equal(f.rows().find(c=>c.id==='new-1').state,'REJECTED');assert.equal(f.events().length,0)}finally{f.db.close()}});
   await test(field+' '+route+' failed audit receipt rolls back candidate and pointer',async()=>{const f=fixture(field,{opening:{offerScope:'new'},eventError:true});try{await assert.rejects(f.run(route),/CONTROLLED event failure/);assert.equal(f.need().candidateId,'old');assert.equal(f.rows().length,1);assert.equal(f.events().length,0)}finally{f.db.close()}});
 }
 await test('current scoped live acquisition reuses only its original candidate',async()=>{const f=fixture('paymentFees',{candidateState:'QUEUED',mission:'RUNNING'});try{assert.deepEqual(await f.run('acquire'),{kind:'ALLOCATED',needId:'need',candidateId:'old',reused:true});assert.equal(f.rows().length,1)}finally{f.db.close()}});
 await test('ordinary live nonexecution acquisition remains reusable',async()=>{const f=fixture('price',{candidateState:'QUEUED',mission:'RUNNING'});try{assert.equal((await f.run('acquire')).reused,true)}finally{f.db.close()}});
 await test('actual new allocation CAS refuses closed needs',async()=>{const f=fixture('paymentFees',{unallocated:true,needState:'RESOLVED'});try{assert.equal(await f.api.setNeedCandidate('need','new'),false);assert.equal(f.need().candidateId,null)}finally{f.db.close()}});
 for(const route of ['acquire','dependent'])for(const scoped of [true,false])for(const [label,opts,expect] of [
 ['active sibling',{siblingCandidateState:'QUEUED',siblingMissions:['RUNNING']},false],
 ['earlier active mission',{siblingMissions:['RUNNING','DONE']},false],
 ['historical active mission',{historical:true},false],
 ['unknown sibling',{siblingMissing:true},false],
 ['foreign sibling',{siblingProject:'foreign'},false],
 ['foreign mission',{siblingMissionProject:'foreign'},false],
 ['parked sibling',{siblingCandidateState:'PARKED'},false],
 ['same terminal requirement',{sameRequirement:true},false],
 ['distinct terminal requirement',{},true]
 ])await test(route+' '+(scoped?'scoped':'generic')+' '+label,async()=>{const f=fixture('paymentFees',{unallocated:true,scoped,sibling:true,siblingState:'WITHDRAWN',...opts});try{const r=await f.run(route);assert.equal(allocated(r,route),expect);assert.equal(f.rows().filter(c=>c.id.startsWith('new')).length,expect?1:0);assert.equal(f.need().candidateId,expect?'new-1':null);if(expect){await f.run(route);assert.equal(f.rows().filter(c=>c.id.startsWith('new')).length,1)}}finally{f.db.close()}});
 const crypto=require('crypto'),hash=p=>crypto.createHash('sha256').update(fs.readFileSync(p)).digest('hex');
 assert.equal(hash(ledgerPath),'d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295');assert.equal(hash(nativePath),'e857ac1d160f746bc107bfd107036b8704bb8f29e2ff82d8658e73dfcd67d4a8');
 console.log('ACTUAL_INPUT_HASHES_REUSED (G2-81 numeric negatives, no real historical reask row)',hash(ledgerPath),hash(nativePath));
 console.log(JSON.stringify({pass,fail}));if(fail)process.exitCode=1;
})().catch(e=>{console.error(e);process.exitCode=1});
