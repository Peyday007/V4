'use strict';
// Controlled in-memory SQLite event history. Actual ownerNotices + exact planReady
// projection, native SQL and recordEvent source; no production data or delivery.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const ts=require('typescript'),{DatabaseSync}=require('node:sqlite');
const projected=path.resolve(process.argv[2]), source=path.resolve(process.argv[3]), modules=new Map();
const G='wst_controlled',P='prj_controlled',other='prj_other';
const A={kind:'APP_SESSION',id:'author/s',model:'a'},R={kind:'APP_SESSION',id:'reviewer/s',model:'b'};
const probability={basis:'EVIDENCED_PORTFOLIO',value:.95,lowerBound:.92,sample:2000,note:'controlled'};
const rev={goalId:G,revisionId:'r1',digest:'d1',contractDigest:'c1',author:A,stance:'EXECUTABLE',strategy:{title:'controlled exact plan',why:'controlled',opportunityIds:['a']},members:[],cash:[{day:1,kind:'RECEIPT',amountCents:1e6,label:'controlled'}],sources:[],steps:[],alternatives:[]};
const check={revisionId:'r1',digest:'d1',contractDigest:'c1',checkId:'check1',checkedAt:'2026-12-20T12:00:00Z',problems:[],basis:{},brain:{completed:true,error:null,financial:{status:'ACCEPTED',probability,acceptedIds:['a'],revisionForecast:{scope:'WHOLE_PLAN',revisionDigest:'d1',contractDigest:'c1'}}},trace:{totalSpentCents:10,preProofCents:10,maxExposureCents:10,collectedInWindowCents:1e6,refundsCents:0,netCents:999990}};
const review={revisionId:'r1',revisionDigest:'d1',checkId:'check1',author:A,reviewer:R,at:'2026-12-20T12:01:00Z',verdict:'PASS',reasons:'controlled',findings:[]};
const eligible={current:rev,currentCheck:check,contract:{goalId:G,digest:'c1',terms:{targetCents:1e6,currency:'USD',metric:'collected revenue',windowDays:30,totalSpendCapCents:2e5,preProofSpendCapCents:3e4,exposureCapCents:2e5}},final:{revisionId:'r1',digest:'d1',contractDigest:'c1',plan:rev,review,qualification:{qualifies:true,probability,required:.9}},satisfiesGoal:true,reviews:[review]};
let db,state,sequence;
const driver={all:async(q,args)=>db.prepare(q).all(...(args??[])),get:async(q,args)=>db.prepare(q).get(...(args??[])),run:async(q,args)=>db.prepare(q).run(...(args??[]))};
const deps={
 'db/database.ts':{getDb:()=>driver},
 'repos/register.ts':{getWorkstream:async id=>id===G?{id,projectId:P,title:'controlled goal'}:null,recordWorkstreamEvent:async()=>{}},
 'services/goals/stepExecutor.ts':{executorLine:()=>''},'services/planning/sessionPlanning.ts':{planningState:async()=>state},
};
function load(rel){if(modules.has(rel))return modules.get(rel);if(deps[rel])return deps[rel];const wanted=path.join(projected,'server',rel),abs=fs.existsSync(wanted)?wanted:path.join(source,'server',rel),src=fs.readFileSync(abs,'utf8');const out=ts.transpileModule(src,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});assert.equal(out.diagnostics.length,0);const m={exports:{}};modules.set(rel,m.exports);new Function('require','module','exports',out.outputText)(id=>id.startsWith('.')?load(path.posix.normalize(path.posix.join(path.posix.dirname(rel),id))):require(id),m,m.exports);return m.exports}
const N=load('services/ownerNotices.ts'),S=load('services/goals/planReady.ts');
function reset(){db?.close();db=new DatabaseSync(':memory:');db.exec('CREATE TABLE project_events(id TEXT PRIMARY KEY,project_id TEXT NOT NULL,layer_id TEXT,entity_type TEXT NOT NULL,entity_id TEXT,event_type TEXT,payload TEXT,created_at TEXT);');state=structuredClone(eligible);sequence=0}
const kind=N.OWNER_NOTICE_EVENTS;
function row(noticeId,type,status,projectId=P,at='2026-12-01T00:00:00Z',extra={}){const id='evt_controlled_'+String(++sequence).padStart(6,'0');db.prepare('INSERT INTO project_events VALUES(?,?,NULL,?,?,?,?,?)').run(id,projectId,'PROJECT',noticeId,type,JSON.stringify({status,noticeId,subject:'historical fixture',text:'fixture',...extra}),at)}
async function current(){const notice=S.publishedPlanNotice(G,P,state);assert.ok(notice);assert.equal((await S.notifyPublishedPlanReady(G)).status,'RECORDED');return notice.noticeId}
const read=()=>N.undeliveredOwnerNotices([P]);const ids=async()=>[...(await read()).map(x=>x.noticeId)];
let pass=0,fail=0;async function test(n,f){try{await f();console.log('PASS '+n);pass++}catch(e){console.log('FAIL '+n+' '+e.message);fail++}}
async function main(){
 await test('200 unbound stale READY rows cannot hide current exact qualifying plan; PREPARE independently rechecks',async()=>{reset();for(let i=0;i<200;i++)row('plan-ready.old.'+i,kind.PLAN_READY,'READY');const id=await current();assert.deepEqual(await ids(),[id]);const prepared=await N.prepareOwnerPlanNotice({projectId:P,noticeId:id,by:'WORKER:controlled',where:'controlled'});assert.equal(prepared.status,'PREPARED');assert.match(prepared.text,/controlled exact plan/);});
 await test('200 already-delivered READY rows do not consume undelivered offering cap',async()=>{reset();for(let i=0;i<200;i++){row('owner-improvement.old.'+i,kind.IMPROVEMENT,'READY');row('owner-improvement.old.'+i,kind.IMPROVEMENT,'DELIVERED')}const id=await current();assert.deepEqual(await ids(),[id]);});
 await test('multiple obsolete pages, equal timestamps and duplicate historical row keys cannot starve/double-offer',async()=>{reset();for(let i=0;i<401;i++)row('plan-ready.old.'+(i%201),kind.PLAN_READY,'READY');const id=await current();row('owner-improvement.current',kind.IMPROVEMENT,'READY',P,'2026-12-02T00:00:00Z');row('owner-improvement.current',kind.IMPROVEMENT,'READY',P,'2026-12-02T00:00:00Z');assert.deepEqual(await ids(),['owner-improvement.current',id]);});
 await test('offering cap remains 200 actual undelivered notices, oldest first; next becomes eligible after delivery',async()=>{reset();for(let i=0;i<205;i++)row('owner-improvement.current.'+i,kind.IMPROVEMENT,'READY');const id=await current();assert.deepEqual(await ids(),Array.from({length:200},(_,i)=>'owner-improvement.current.'+i));for(let i=0;i<200;i++)row('owner-improvement.current.'+i,kind.IMPROVEMENT,'DELIVERED',P,'2026-12-02T00:00:00Z');assert.deepEqual(await ids(),[...Array.from({length:5},(_,i)=>'owner-improvement.current.'+(200+i)),id]);});
 await test('unrelated project and stale actual exact binding never surfaced; same valid plan later revalidated',async()=>{reset();for(let i=0;i<205;i++)row('owner-improvement.other.'+i,kind.IMPROVEMENT,'READY',other);const id=await current();assert.deepEqual(await ids(),[id]);state.currentCheck.checkId='replaced';assert.deepEqual(await ids(),[]);assert.equal((await N.prepareOwnerPlanNotice({projectId:P,noticeId:id,by:'WORKER:controlled',where:'controlled'})).status,'HELD');});
 await test('empty scope and no READY history remain empty, existing report behavior independent',async()=>{reset();assert.deepEqual(await N.undeliveredOwnerNotices([]),[]);assert.deepEqual(await ids(),[]);row('ops-report.controlled',kind.REPORT,'READY');assert.deepEqual(await ids(),['ops-report.controlled']);});
 console.log(JSON.stringify({pass,fail,backend:'node:sqlite, actual SQL on controlled in-memory fixtures; no external delivery'}));db.close();if(fail)process.exitCode=1;
}
main().catch(e=>{console.error(e);process.exitCode=1});
