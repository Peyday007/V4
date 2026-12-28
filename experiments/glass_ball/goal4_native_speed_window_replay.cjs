'use strict';
// NODE_PATH=<typescript node_modules> node speed-replay.cjs BASE_TREE PATCHED_TREE RAW_JOB_LOG
const assert=require('node:assert/strict'), fs=require('node:fs'), path=require('node:path'), ts=require('typescript'), crypto=require('node:crypto');
const {DatabaseSync}=require('node:sqlite');
const [base,patch,raw]=process.argv.slice(2);
const log=fs.readFileSync(raw,'utf8');
assert.equal(crypto.createHash('sha256').update(log).digest('hex'),'ba2f9d38b8354b8ce118c0385d95ba1575c260fbe89cddbd328ad542ca601a09');
const counts=[...log.matchAll(/^\S+   speed concurrency    free-lane jobs at once: .*?\((\d+) jobs\)/gm)].map(x=>Number(x[1]));
assert.equal(counts.length,70);assert.deepEqual(counts.slice(0,2),[803,976]);assert.deepEqual(counts.slice(-2),[912,976]);
assert(counts.filter((x,i)=>i%2===1).every(x=>x===976));
console.log('Real 35-goal comparison: current 803→912 jobs; prior 976 throughout. Timestamp-pinned replay controls below, not actual historical row reconstruction.');
const get=(dir,file)=>fs.readFileSync(path.join(dir,file),'utf8');
function func(src,names){
 const ast=ts.createSourceFile('native.ts',src,ts.ScriptTarget.Latest,true);
 assert.equal(ast.parseDiagnostics.length,0);
 return names.map(n=>{
  const f=ast.statements.find(x=>ts.isFunctionDeclaration(x)&&x.name?.text===n);assert(f,n);
  return ts.transpileModule(f.getText(ast).replace(/^export /,''),{compilerOptions:{target:ts.ScriptTarget.ES2022}}).outputText;
 }).join('\n');
}
const fields='server/services/goals/researchYield.ts';
const orig=get(base,fields), fixed=get(patch,fields), names=['modelOfReason','overlap','waitsUntilNext','percentile','goalPipelineSpeed'];
const d=new DatabaseSync(':memory:');
d.exec(`CREATE TABLE workstreams(id TEXT, created_at TEXT,target_set_at TEXT);
CREATE TABLE goal_plan_readings(workstream_id TEXT,created_at TEXT,verdict TEXT);
CREATE TABLE russell_missions(orchestration_id TEXT,candidate_id TEXT);
CREATE TABLE cash_discovery_rounds(candidate_id TEXT,project_id TEXT,bucket_id TEXT);
CREATE TABLE bin_events(at TEXT,duration_ms INTEGER,reason TEXT,work_item_id TEXT,event_type TEXT,outcome TEXT);
CREATE TABLE work_items(id TEXT,orchestration_id TEXT);
CREATE TABLE research_claims(orchestration_id TEXT,accepted INTEGER,created_at TEXT);
CREATE TABLE cash_opportunities(project_id TEXT,duplicate_of_id TEXT,created_at TEXT);
CREATE TABLE scenario_runs(project_id TEXT,label TEXT,started_at TEXT,elapsed_ms INTEGER);`);
const t=(h,m=0,s=0)=>new Date(Date.UTC(2026,11,28,h,m,s)).toISOString();
const t0=t(0),t1=t(6),t2=t(12);
d.prepare('INSERT INTO workstreams VALUES (?,?,?)').run('g',t0,t0);
d.prepare('INSERT INTO russell_missions VALUES (?,?)').run('orch','cand');
d.prepare('INSERT INTO cash_discovery_rounds VALUES (?,?,?)').run('cand','p','goal-g');
d.prepare('INSERT INTO work_items VALUES (?,?)').run('item','orch');
for(const at of [t(2),t1,t(8),t2]){
 d.prepare('INSERT INTO bin_events VALUES (?,?,?,?,?,?)').run(at,500,'model runpod/sample','item','FREE_LANE_ITEM','ACCEPTED');
 d.prepare('INSERT INTO research_claims VALUES (?,?,?)').run('orch',1,at);
}
const open=d.prepare('INSERT INTO cash_opportunities VALUES (?,?,?)');
for(const at of [t(1),t(5),t1,t(11),t2])open.run('p',null,at);
const run=d.prepare('INSERT INTO scenario_runs VALUES (?,?,?,?)');
run.run('p','goal g',t(2),1000);
run.run('p','goal g',t1,2000);
run.run('p','goal g',t(11,59,59),2000); // duration ends outside cutoff
run.run('p','goal g',t2,100000);
d.prepare('INSERT INTO goal_plan_readings VALUES (?,?,?)').run('g',t(7),'RECOMMENDABLE');
const db={all:async(q,p)=>d.prepare(q).all(...p),get:async(q,p)=>d.prepare(q).get(...p)};
function make(s){return new Function('getDb',func(s,names)+'\nreturn goalPipelineSpeed;')(()=>db);}
const prior={goalId:'g',projectId:'p',since:t0,until:t1},current={...prior,since:t1,until:t2};
(async()=>{
 const old=await make(orig)(prior), a=await make(fixed)(prior), b=await make(fixed)(current);
 assert.equal(old.jobs.total,2);assert.equal(old.planRunMs.runs,4);assert.equal(old.evidenceToPlan.unread,0);assert.equal(old.firstRecommendableAt,t(7));
 assert.equal(a.jobs.total,1);assert.equal(a.jobs.goal,1);assert.equal(a.planRunMs.runs,1);
 assert.equal(a.firstRecommendableAt,null);assert.equal(a.firstReadingAt,null);
 assert.deepEqual(a.evidenceToPlan,{openings:2,unread:1,medianMs:3600000,p90Ms:3600000,maxMs:3600000});
 assert.equal(b.jobs.total,2);assert.equal(b.jobs.goal,2);assert.equal(b.evidenceToPlan.openings,2);
 assert.equal(b.evidenceToPlan.unread,0);assert.equal(b.planRunMs.runs,1);assert.equal(b.firstRecommendableAt,t(7));
 assert.equal(b.planRunMs.medianMs,2000);assert.equal(a.jobs.total+b.jobs.total,3);
 // Late inserted data after cutoff must not change a fixed time window.
 d.prepare('INSERT INTO bin_events VALUES (?,?,?,?,?,?)').run(t(13),500,'model runpod/sample','item','FREE_LANE_ITEM','ACCEPTED');
 run.run('p','goal g',t(13),5000);
 assert.deepEqual(await make(fixed)(prior),a); assert.deepEqual(await make(fixed)(current),b);
 // No explicit cutoff still includes data written in the same millisecond as the call.
 const realNow=Date.now;
 try{
  Date.now=()=>Date.parse(t2);
  const immediate=await make(fixed)({goalId:'g',projectId:'p',since:t1});
  assert.equal(immediate.jobs.total,3); // t1, t(8), and exactly t2; t(13) excluded.
 }finally{Date.now=realNow;}
 const src=get(patch,'scripts/runpod-report.ts');
 const native=func(src,['goalSection']);
 assert.match(native,/const until = new Date\(Date.parse\(since\) \+ hours \* 3_600_000\)\.toISOString\(\)/);
 assert.match(native,/goalPipelineSpeed\(\{ goalId: goal.id, projectId: reading.target.projectId, since, until \}\)/);
 assert.match(native,/since: earlier, until: since/);
 console.log('PASS: old prior window double counts shared boundary, 4 duration rows (future leakage), wrongly marks all openings read and future verdict; new prior 1 job, 1 run, one unread, no future verdict; current 2 jobs, 1 completed duration, 2 openings, future data unchanged; exact shared bound caller.');
})().catch(e=>{console.error(e);process.exitCode=1}).finally(()=>d.close());
