'use strict';
// Exact projected native modules; controlled in-memory event adapter; actual candidate-only statuses replayed separately.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),ts=require('typescript');
const root=process.argv[2],goals=process.argv[3], modules=new Map(), fallback=process.argv[4];
let state, next, reads, rows, workEvents, held, reviewFor, driftOn, unavailable;
const G='wst_controlled',P='prj_controlled',A={kind:'APP_SESSION',id:'author/s',model:'a'},R={kind:'APP_SESSION',id:'reviewer/s',model:'b'};
const prob={basis:'EVIDENCED_PORTFOLIO',value:.95,lowerBound:.92,sample:2000,note:'controlled'};
const rev={goalId:G,revisionId:'r1',digest:'d1',contractDigest:'c1',author:A,stance:'EXECUTABLE',strategy:{title:'controlled exact plan',why:'controlled',opportunityIds:['a']},members:[],cash:[{day:1,kind:'RECEIPT',amountCents:1e6,label:'controlled'}],sources:[],steps:[],alternatives:[]};
const check={revisionId:'r1',digest:'d1',contractDigest:'c1',checkId:'check1',checkedAt:'2026-12-20T12:00:00Z',problems:[],basis:{},brain:{completed:true,error:null,financial:{status:'ACCEPTED',probability:prob,acceptedIds:['a'],revisionForecast:{scope:'WHOLE_PLAN',revisionDigest:'d1',contractDigest:'c1'}}},trace:{totalSpentCents:10,preProofCents:10,maxExposureCents:10,collectedInWindowCents:1e6,refundsCents:0,netCents:999990}};
const review={revisionId:'r1',revisionDigest:'d1',checkId:'check1',author:A,reviewer:R,at:'2026-12-20T12:01:00Z',verdict:'PASS',reasons:'controlled',findings:[]};
const eligible={current:rev,currentCheck:check,contract:{goalId:G,digest:'c1',terms:{targetCents:1e6,currency:'USD',metric:'collected revenue',windowDays:30,totalSpendCapCents:2e5,preProofSpendCapCents:3e4,exposureCapCents:2e5}},final:{revisionId:'r1',digest:'d1',contractDigest:'c1',plan:rev,review,qualification:{qualifies:true,probability:prob,required:.9}},satisfiesGoal:true,reviews:[review]};
// Preserve the earlier controlled row mutation seams, but use actual SQLite to
// read the notice event history, including cursor pagination and LIMIT/sort.
const {DatabaseSync}=require('node:sqlite');
function query(q,args,one=false){
 if(q.includes('goal_plan_readings'))return [{forecast:JSON.stringify({acceptance:{status:'ACCEPTED',accepted:{opportunityIds:['a']}}}),created_at:'2026-12-20T10:00:00Z'}];
 if(q.includes('OPERATOR_DECISION'))return rows.filter(r=>r.event_type==='OPERATOR_DECISION');
 const db=new DatabaseSync(':memory:');db.exec('CREATE TABLE project_events(id TEXT PRIMARY KEY,project_id TEXT NOT NULL,entity_type TEXT NOT NULL,entity_id TEXT,event_type TEXT,payload TEXT,created_at TEXT);');
 try {
   const insert=db.prepare('INSERT INTO project_events VALUES(?,?,?,?,?,?,?)');
   rows.forEach((r,i)=>insert.run('evt_fixture_'+String(i).padStart(6,'0'),r.project_id,'PROJECT',r.entity_id,r.event_type,r.payload,r.created_at));
   return one?db.prepare(q).get(...args):db.prepare(q).all(...args);
 } finally {db.close()}
}
const driver={all:async(q,args)=>query(q,args),get:async(q,args)=>query(q,args,true)};
const deps={
 'db/database.ts':{getDb:()=>driver},'repos/register.ts':{getWorkstream:async id=>({id,projectId:P,title:'controlled goal'}),recordWorkstreamEvent:async v=>workEvents.push(v)},'repos/events.ts':{recordEvent:async v=>{rows.push({entity_id:v.entityId,project_id:v.projectId,event_type:v.eventType,payload:JSON.stringify(v.payload),created_at:'2026-12-20T13:00:00Z'});if(v.payload.status===driftOn)state.currentCheck.checkId='check-replaced';}},
 'services/goals/stepExecutor.ts':{executorLine:()=>''},'services/goals/plan.ts':{currentHeldReading:async()=>held,currentMeasuredAcceptance:async()=>false},'services/planning/sessionPlanning.ts':{planningState:async()=>{if(unavailable)throw Error('controlled reader down');return ++reads===1?state:next??state;},sessionReviewFor:async()=>reviewFor}
};
function load(rel){if(modules.has(rel))return modules.get(rel);if(deps[rel])return deps[rel];const wanted=path.join(root,'server',rel),abs=fs.existsSync(wanted)?wanted:path.join(fallback,'server',rel),src=fs.readFileSync(abs,'utf8');const out=ts.transpileModule(src,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});assert.equal(out.diagnostics.length,0);const m={exports:{}};modules.set(rel,m.exports);new Function('require','module','exports',out.outputText)(id=>id.startsWith('.')?load(path.posix.normalize(path.posix.join(path.posix.dirname(rel),id))):require(id),m,m.exports);return m.exports}
const D=load('domain/planReady.ts'),S=load('services/goals/planReady.ts'),N=load('services/ownerNotices.ts');
const reader={type:'WORKER',id:'reader',project:P,scopes:['project:read','checkpoints:write']};
const principal=(changes={})=>({...reader,...changes});
const toolkit={READ_ONLY:{},MUTATING:{},requiredString:(a,k)=>{if(typeof a[k]!=='string'||!a[k])throw Error('invalid '+k);return a[k]},authorize:async(p,project,_action,scope)=>{if(p.project!==project||!p.scopes.includes(scope))throw Error('denied')}};
deps['mcp/toolkit.ts']=toolkit;deps['mcp/errors.ts']={invalidInput:m=>Error(m),notFoundError:()=>Error('not found')};
deps['services/stateEngine.ts']={withProjectExistence:async(_id,f)=>f()};
deps['services/identity/policy.ts']={decideProjectAccess:(principal,project,_action,scope)=>({allowed:principal.project===project&&principal.scopes.includes(scope)})};
const mcp=load('mcp/ownerNoticeTools.ts').OWNER_NOTICE_TOOLS;
const call=async(name,a,p=reader)=>(await mcp.find(t=>t.name===name).run(a,{principal:p})).value;
// Exact legacy tool declarations (AST extraction avoids unrelated application imports).
const toolSrc=fs.readFileSync(path.join(fallback,'server/mcp/tools.ts'),'utf8');
const parsed=ts.createSourceFile('tools.ts',toolSrc,ts.ScriptTarget.Latest,true);
const selected=['listProjectsTool','getPlanTool'];
const declarations=parsed.statements.filter(n=>ts.isVariableStatement(n)&&n.declarationList.declarations.some(d=>selected.includes(d.name.getText(parsed)))).map(n=>n.getText(parsed));
assert.equal(declarations.length,2);
const legacySource=ts.transpileModule(declarations.join('\n')+'\nexport {listProjectsTool,getPlanTool}',{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS}}).outputText;
const legacyExports={};
new Function('require','exports','READ_ONLY','requiredString','authorize','withProjectExistence','listProjects','visibleProjectIds','buildPlan',legacySource)(id=>load(path.posix.normalize(path.posix.join('mcp',id))),legacyExports,toolkit.READ_ONLY,toolkit.requiredString,toolkit.authorize,deps['services/stateEngine.ts'].withProjectExistence,async()=>[{id:P,name:'controlled',slug:'controlled'}],(p,ids)=>ids.filter(id=>id===p.project),async()=>({now:[],next:[],later:[],blocked:[]}));
const legacy=async(key,args,p=reader)=>(await legacyExports[key].run(args,{principal:p})).value;

function reset(s={current:null,final:null,satisfiesGoal:false}){state=structuredClone(s);next=null;reads=0;rows=[];workEvents=[];reviewFor={review,planDigest:'d1'};held=null;driftOn=null;unavailable=false;}
const spread=v=>({p10:v,p50:v,p90:v});
function reading(status='ACCEPTED',ids=['a']){return {goalId:G,target:{targetCents:1e6,remainingCents:1e6,currency:'USD',daysLeft:30,achieved:false,capitalCeilingCents:3e5},verdict:status==='ACCEPTED'?'RECOMMENDABLE':'NEEDS_EVIDENCE',acceptance:{status,required:.9,probability:prob,accepted:status==='ACCEPTED'?{label:'generic unrelated',opportunityIds:ids}:null,sentence:'controlled'},portfolio:{basis:'PROBABILITY',worlds:2000,best:{members:[{opportunityId:'b',title:'different portfolio'}],reach:.95,settledP10:11000,settledP50:12000,settledP90:13000},limits:{correlation:.3},missing:[],demand:ids.map(id=>({opportunityId:id,title:id,revenue:spread(12000),price:spread(12000),deals:spread(1),spend:spread(10),days:spread(5),capitalAtStart:0,justified:true,unestablished:[]}))},summary:'generic',steps:[],sales:[{title:'test',test:{test:'test',by:'BRAIN',blocker:null}}],integrity:[]}}
async function adoption(verdict='REVISE',chosen=0){rows.push({entity_id:'opd',project_id:P,event_type:'OPERATOR_DECISION',payload:JSON.stringify({input:{kind:'ADOPT_PLAN',goalId:G,chosen,options:[{action:'adopt'}],answeredChallenge:'self resolution',prediction:{outcome:'cash',probability:.95,horizonDays:30}},challenge:{verdict,model:'label',reasons:'controlled',hiddenAssumptions:[],missingVariables:[]},committedAt:'2026-12-20T12:02:00Z'})});}
let pass=0,fail=0;async function test(n,f){try{await f();console.log('PASS '+n);pass++}catch(e){console.log('FAIL '+n+' '+e.message);fail++}}
const events=(status)=>rows.filter(r=>JSON.parse(r.payload).status===status);
async function create(){reset(eligible);const v=await S.notifyPublishedPlanReady(G);assert.equal(v.status,'RECORDED');return (await N.undeliveredOwnerNotices([P]))[0].noticeId;}
const list=()=>call('brain_owner_notices',{project_id:P});
const deliver=(id,over={},p=reader)=>call('brain_owner_notice_delivered',{project_id:P,notice_id:id,where:'original-conversation',...over},p);
const prep=(id,p=reader)=>deliver(id,{status:'PREPARE'},p);
const hold=x=>{assert.equal(x.status,'HELD');assert.equal(x.text,undefined);assert.equal(x.preparationId,undefined)};
const ready=x=>{assert.equal(x.status,'PREPARED');assert.match(x.text,/controlled exact plan/);assert.match(x.text,/Qualification revalidated as of /);assert.ok(x.preparationId);assert.ok(x.validatedAt)};
const safeListing=x=>{assert.equal(x.kind,'PLAN_READY');assert.equal(x.requiresPreparation,true);assert.ok(!x.subject.includes('COMPLETE'));assert.ok(!x.text.includes('controlled exact plan'));assert.match(x.text,/PREPARE/)};
async function main(){
 await test('native dedicated bulk listing does not export staleable completion',async()=>{await create();safeListing((await list()).notices[0])});
 await test('native legacy project listing has same pointer',async()=>{await create();safeListing((await legacy('listProjectsTool',{})).ownerNotices[0])});
 await test('native legacy plan listing has same pointer',async()=>{await create();safeListing((await legacy('getPlanTool',{project_id:P})).ownerNotices[0])});
 await test('actual captured candidate-only tokens cannot be prepared',async()=>{reset();const xs=fs.readFileSync(goals,'utf8').split('\n').filter(l=>/^INTEGRITY .* CANDIDATE_ONLY /.test(l));assert.equal(xs.length,11);for(const x of xs){const r=reading(x.match(/OK (\S+)/)[1]);assert.equal((await S.notifyPlanReady(G,r)).status,'NOT_READY')}assert.equal((await list()).notices.length,0);assert.equal(events('PREPARED').length,0)});
 await test('stale after discovery holds prior notice and does not return content',async()=>{const id=await create();await list();state.currentCheck.checkId='changed';hold(await prep(id));assert.ok(await N.readOwnerNotice(id));assert.equal(events('PREPARED').length,0)});
 await test('changed check while recording PREPARE is held, receipt marked withheld',async()=>{const id=await create();driftOn='PREPARED';hold(await prep(id));assert.equal(events('PREPARATION_WITHHELD').length,1)});
 await test('unavailable authority after discovery holds',async()=>{const id=await create();unavailable=true;hold(await prep(id));assert.equal(events('PREPARED').length,0)});
 await test('current authoritative snapshot (not tampered stored READY text)',async()=>{const id=await create();const row=events('READY')[0],p=JSON.parse(row.payload);p.text='WRONG FORGED CONTENT';p.subject='WRONG HEADER';row.payload=JSON.stringify(p);const x=await prep(id);ready(x);assert.ok(!x.text.includes('WRONG'));assert.ok(!x.subject.includes('WRONG'));assert.equal(events('PREPARED').length,1)});
 await test('matched prepare then actual current delivery assertion, same actor+where',async()=>{const id=await create();const x=await prep(id);ready(x);const y=await deliver(id,{preparation_id:x.preparationId});assert.equal(y.planDelivery.preparation,'MATCHED');assert.equal(y.planDelivery.qualification,'CURRENT_AT_RECEIPT_CHECK');assert.ok(y.deliveredAt);assert.equal(y.correction,undefined);assert.equal((await list()).notices.length,0);assert.equal(events('DELIVERED').length,1);assert.equal((await deliver(id,{preparation_id:x.preparationId})).deliveredAt,y.deliveredAt);assert.equal(events('DELIVERED').length,1)});
 await test('stale after PREPARE: actual assertion preserved, corrective response',async()=>{const id=await create();const x=await prep(id);ready(x);state.final=null;const y=await deliver(id,{preparation_id:x.preparationId});assert.ok(y.deliveredAt);assert.equal(y.planDelivery.preparation,'MATCHED');assert.equal(y.planDelivery.qualification,'STALE_OR_UNPROVEN_AT_RECEIPT_CHECK');assert.match(y.correction,/Correct the owner/);assert.equal(events('DELIVERED').length,1);assert.ok(await N.readOwnerNotice(id))});
 await test('drift while saving delivery: append-only recheck flags corrective response',async()=>{const id=await create();const x=await prep(id);ready(x);driftOn='DELIVERED';const y=await deliver(id,{preparation_id:x.preparationId});assert.equal(y.planDelivery.qualification,'STALE_OR_UNPROVEN_AT_RECEIPT_CHECK');assert.ok(y.correction);assert.equal(events('DELIVERY_RECHECK').length,1);assert.equal(events('DELIVERED').length,1)});
 for(const [name,alter] of Object.entries({missing:x=>[{},reader],wrongActor:x=>[{preparation_id:x.preparationId},principal({id:'other'})],wrongConversation:x=>[{preparation_id:x.preparationId,where:'different-conversation'},reader],fakeReceipt:x=>[{preparation_id:'00000000-0000-0000-0000-000000000000'},reader]}))await test('unverified '+name+' preserves assertion without consuming current notice',async()=>{const id=await create();const x=await prep(id);const [args,p]=alter(x);const y=await deliver(id,args,p);assert.equal(y.deliveredAt,null);assert.ok(y.unverifiedDeliveryAt);assert.equal(y.planDelivery.preparation,'UNVERIFIED');assert.ok(y.correction);assert.equal(events('DELIVERY_UNVERIFIED').length,1);assert.equal(events('DELIVERED').length,0);assert.equal((await list()).notices.length,1);await deliver(id,args,p);assert.equal(events('DELIVERY_UNVERIFIED').length,1);const fresh=await prep(id);const done=await deliver(id,{preparation_id:fresh.preparationId});assert.ok(done.deliveredAt);assert.equal(done.planDelivery.preparation,'MATCHED')});
 await test('withheld prepare ID cannot be reused',async()=>{const id=await create();driftOn='PREPARED';hold(await prep(id));const token=JSON.parse(events('PREPARED')[0].payload).preparationId;state=structuredClone(eligible);driftOn=null;const r=await deliver(id,{preparation_id:token});assert.equal(r.deliveredAt,null);assert.equal(r.planDelivery.preparation,'UNVERIFIED');});
 await test('prepare needs both scopes and exact project',async()=>{const id=await create();for(const p of [principal({scopes:['project:read']}),principal({scopes:['checkpoints:write']}),principal({project:'other'})])await assert.rejects(()=>prep(id,p));assert.equal(events('PREPARED').length,0)});
 await test('cross-project receipt cannot resolve a different notice',async()=>{const id=await create();await assert.rejects(()=>deliver(id,{project_id:'other'},principal({project:'other'})));assert.equal(events('DELIVERED').length,0)});
 await test('nonplan read and delivery shape unchanged',async()=>{reset();const id='owner-improvement.controlled';await N.recordOwnerNotice({kind:'IMPROVEMENT',projectId:P,noticeId:id,subject:'improve',text:'safe unrelated message'});assert.deepEqual((await list()).notices,[{noticeId:id,kind:'IMPROVEMENT',readyAt:'2026-12-20T13:00:00Z',subject:'improve',text:'safe unrelated message'}]);const r=await deliver(id);assert.ok(r.deliveredAt);assert.equal(r.planDelivery,undefined);assert.equal(r.correction,undefined)});
 await test('legacy undelivered generic READY remains historical',async()=>{reset();const id='plan-ready.legacy';await N.recordOwnerNotice({kind:'PLAN_READY',projectId:P,noticeId:id,subject:'old',text:'old'});assert.equal((await list()).notices.length,0);hold(await prep(id));assert.ok(await N.readOwnerNotice(id))});
 await test('old client announces pointer, no prepare: genuine current notice stays available',async()=>{const id=await create();const y=await deliver(id);assert.equal(y.deliveredAt,null);assert.equal(y.planDelivery.preparation,'UNVERIFIED');assert.equal((await list()).notices.length,1);assert.equal(events('DELIVERY_UNVERIFIED').length,1)});
 await test('same-process concurrent matched delivery receipts append once',async()=>{const id=await create();const x=await prep(id);ready(x);const results=await Promise.all([deliver(id,{preparation_id:x.preparationId}),deliver(id,{preparation_id:x.preparationId})]);assert.ok(results.every(r=>r.deliveredAt));assert.equal(events('DELIVERED').length,1)});
 await test('stale measured generic reading is rejected before diagnosis, never announces',async()=>{reset();const r=reading();r.acceptance.probability={...prob,basis:'MEASURED_RECORD',evidenceId:'stale'};const x=await S.notifyPlanReady(G,r);assert.equal(x.status,'NOT_READY');assert.match(x.detail,/measured outcome cohort changed/);assert.equal(events('READY').length,0)});
 await test('measured acceptance identity stays distinct in the historical key',async()=>{assert.notEqual(S.planReadyKey(G,['a'],'old'),S.planReadyKey(G,['a'],'new'));assert.notEqual(S.planReadyKey(G,['a'],'old'),S.planReadyKey(G,['a']))});
 console.log(JSON.stringify({pass,fail}));if(fail)process.exitCode=1;
}
main().catch(e=>{console.error(e);process.exitCode=1});
