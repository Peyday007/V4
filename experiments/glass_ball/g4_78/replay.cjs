'use strict';
const fs=require('node:fs'), path=require('node:path'), ts=require(process.env.TYPESCRIPT_MODULE||'typescript'), assert=require('node:assert/strict'), {DatabaseSync}=require('node:sqlite'), crypto=require('node:crypto');
const root=process.argv[2], fixture=JSON.parse(fs.readFileSync(process.argv[3],'utf8'));
const src=p=>fs.readFileSync(path.join(root,'scripts',p),'utf8');
const ast=ts.createSourceFile('packet-report.ts',src('packet-report.ts'),ts.ScriptTarget.Latest,true);
const node=ast.statements.find(n=>ts.isFunctionDeclaration(n)&&n.name?.text==='reportStandingProducerMetadata');
assert(node);
function compile(source){const res=ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022},reportDiagnostics:true});assert.equal(res.diagnostics.length,0);return res.outputText}
const exportsObj={};new Function('exports',compile(src('standing-completion-summary.ts')))(exportsObj);
const reporter=new Function('getDb','console',...Object.keys(exportsObj),compile(node.getText(ast))+'\nreturn reportStandingProducerMetadata;');
const current=fixture.events.find(e=>e.id==='bev_20ade67262ec42dda1bd'), packet=fixture.packet, bin=fixture.bin;
assert(current&&current.safe.completion.total===2&&current.safe.completion.calls.every(c=>c.result==='thrown'));
const worker='CONTROLLED_MATCHING_WORKER', project='CONTROLLED_EXACT_PROJECT';
const key=e=>JSON.stringify([e.item,e.safe.route.leaseGeneration]);
const byKey=new Map(fixture.leases.map(l=>[JSON.stringify([l.item,l.gen]),l]));
const metadata=e=>JSON.stringify({standingProducerRoute:e.safe.route,standingCompletion:e.safe.completion});
const outcome=l=>l.outcome==='RELEASED'?'RELEASED_TRANSIENT':l.outcome==='FAILED'?'FAILED_RETRYABLE':'OTHER';
const routestr=current.safe.route.selected, marker='CONTROLLED_PRIVATE_DETAIL_NOT_FOR_OUTPUT';
const reason=(tag,words)=>'model '+routestr+': model call failed ['+tag+']: '+words;
let checks=0,failed=[];
async function run({event={},lease={},extra=[],reasonText=null}={}){
 const db=new DatabaseSync(':memory:');
 db.exec(`CREATE TABLE work_items(id TEXT,project_id TEXT,orchestration_id TEXT,work_type TEXT);
 CREATE TABLE bin_events(id TEXT,at TEXT,work_item_id TEXT,measures TEXT,outcome TEXT,reason TEXT,worker_id TEXT,evidence_class TEXT,workload_class TEXT,bin_id TEXT,project_id TEXT,event_type TEXT);
 CREATE TABLE work_leases(work_item_id TEXT,project_id TEXT,attempt_number INTEGER,lease_generation INTEGER,claimed_at TEXT,last_heartbeat_at TEXT,heartbeat_count INTEGER,expires_at TEXT,ended_at TEXT,outcome TEXT,worker_id TEXT);`);
 const addItem=db.prepare('INSERT INTO work_items VALUES (?,?,?,?)');
 const addLease=db.prepare('INSERT INTO work_leases VALUES (?,?,?,?,?,?,?,?,?,?,?)');
 const addEvent=db.prepare('INSERT INTO bin_events VALUES (?,?,?,?,?,?,?,?,?,?,?,?)');
 for(const id of new Set(fixture.leases.map(l=>l.item)))addItem.run(id,project,packet,'RESEARCH_FRAGMENT');
 for(const l of fixture.leases){
 const x=l.item===current.item&&l.gen===current.safe.route.leaseGeneration?{...l,...lease}:l;
 addLease.run(x.item,project,x.attempt,x.gen,x.claimed,null,0,x.expires,x.ended,x.outcome,x.worker??worker);
 }
 const rows=fixture.events.map(e=>{
 const l=byKey.get(key(e));assert(l);
 const x={id:e.id,at:e.at,item:e.item,measures:metadata(e),outcome:outcome(l),reason:null,worker,evidence:'MEASURED',workload:'RESEARCH_FRAGMENT',bin,project,eventType:'FREE_LANE_ITEM'};
 return e.id===current.id?{...x,reason:reasonText,...event}:x;
 });
 for(const x of [...rows,...extra.map(e=>({...rows.find(x=>x.id===current.id),...e}))]){
 addEvent.run(x.id,x.at,x.item,x.measures,x.outcome,x.reason,x.worker,x.evidence,x.workload,x.bin,x.project,x.eventType);
 }
 let output=[];
 const report=reporter(()=>({all:async(q,params)=>db.prepare(q).all(...params)}),{log:m=>output.push(m)},...Object.values(exportsObj));
 await report({id:packet,projectId:project},bin);
 db.close();
 const reports=output.flatMap(l=>{const m=/^      producer metadata (\S+) event=(\S+) at=(\S+) (\{.*\})$/.exec(l);return m?[{item:m[1],id:m[2],at:m[3],safe:JSON.parse(m[4])}]:[]});
 return {reports,raw:output.join('\n')};
}
function item(r){return r.reports.find(x=>x.id===current.id)?.safe.itemFailure}
async function test(name,fn){checks++;try{await fn()}catch(e){failed.push({name,error:String(e.message).slice(0,450)})}}
(async()=>{
 await test('actual archived rows: unchanged, no missing reason inferred',async()=>{const r=await run();assert.deepEqual(r.reports,fixture.events);assert(!r.raw.includes('itemFailure'))});
 for(const [tag,status] of [['provider availability',429],['credentials',401],['task routing',404],['unclassified',413],['provider availability',503],['unclassified',422]])await test('exact current actual event controlled status '+status,async()=>{const r=await run({reasonText:reason(tag,'cheap lane HTTP '+status+' (standing claims extraction)')});assert.deepEqual(item(r),{itemOutcome:'RELEASED_TRANSIENT',routeCause:tag,cheapLaneHttpStatus:status});assert.deepEqual(r.reports.find(e=>e.id===current.id).safe.completion,current.safe.completion);assert.equal(r.reports.filter(e=>e.safe.itemFailure).length,1)});
 await test('exact existing 413 bounded phase wording',async()=>{assert.equal(item(await run({reasonText:reason('unclassified','cheap lane HTTP 413 (standing claims extraction; 10240 input characters; 8000 requested completion tokens before fitting)')})).cheapLaneHttpStatus,413)});
 for(const [label,words] of [['timeout','fetch timed out '+marker],['secret embedded status','request failed '+marker+' cheap lane HTTP 429'],['fake prefix','cheap lane HTTP 429 '+marker],['non HTTP range','cheap lane HTTP 200'],['status suffix injection','cheap lane HTTP 401 (standing claims extraction) '+marker],['fallback words',"GPU slot's own calls failing; the fallback then said: cheap lane HTTP 401"]])await test('only safe tag '+label,async()=>{const r=await run({reasonText:reason('provider availability',words)});assert.deepEqual(item(r),{itemOutcome:'RELEASED_TRANSIENT',routeCause:'provider availability'});assert(!r.raw.includes(marker));assert(!r.raw.includes(words))});
 const standard=reason('provider availability','cheap lane HTTP 429');
 for(const [label,change] of [['missing', {reasonText:null}],['wrong route',{reasonText:standard.replace(routestr,'different/model')}],['bad tag',{reasonText:reason(marker,'cheap lane HTTP 429')}],['nonmodel reason',{reasonText:'model '+routestr+': no readable source '+marker}],['wrong event outcome',{event:{outcome:'SUBMITTED'}}],['wrong worker',{event:{worker:'different-worker'}}],['missing worker',{event:{worker:null}}],['nonmeasured',{event:{evidence:'INFERRED'}}],['different workload',{event:{workload:'RESEARCH_VERIFY'}}],['wrong lease outcome',{lease:{outcome:'FAILED'}}],['missing end',{lease:{ended:null}}],['bad time',{event:{at:'invalid'}}],['before lease end',{event:{at:'2026-12-29T23:42:55.580Z'}}],['after allowed window',{event:{at:'2026-12-29T23:44:56.581Z'}}],['dup event',{extra:[{id:'duplicate'}]}]])await test('holds '+label,async()=>{const r=await run({reasonText:standard,...change});assert.equal(item(r),undefined);assert(!r.raw.includes(marker))});
 for(const [label,extra] of [['wrong project',{project:'other'}],['other bin',{bin:'other'}],['wrong eventType',{eventType:'OTHER'}]])await test('irrelevant event does not contaminate exact scope '+label,async()=>{const r=await run({reasonText:standard,extra:[{id:'wrong-scope',...extra}]});assert.equal(item(r).cheapLaneHttpStatus,429);assert(!r.reports.some(x=>x.id==='wrong-scope'))});
 await test('failed lease exact outcome',async()=>{const r=await run({reasonText:standard,event:{outcome:'FAILED_RETRYABLE'},lease:{outcome:'FAILED'}});assert.equal(item(r).itemOutcome,'FAILED_RETRYABLE')});
 console.log(JSON.stringify({fixtureHash:crypto.createHash('sha256').update(fs.readFileSync(process.argv[3])).digest('hex'),actualEventRows:fixture.events.length,actualLeaseRows:fixture.leases.length,checks,passed:checks-failed.length,failed},null,2));process.exitCode=failed.length?1:0;
})();
