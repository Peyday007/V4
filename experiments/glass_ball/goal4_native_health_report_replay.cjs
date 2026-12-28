'use strict';
// Usage: NODE_PATH=<typescript node_modules> node replay.cjs <baseline tree> <patched tree> <raw job log>
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const cp = require('node:child_process');
const crypto = require('node:crypto');
const { DatabaseSync } = require('node:sqlite');
const ts = require('typescript');
const [baseline, patched, logPath] = process.argv.slice(2);
const log = fs.readFileSync(logPath, 'utf8');
const hash = crypto.createHash('sha256').update(log).digest('hex');
assert.equal(hash, 'ba2f9d38b8354b8ce118c0385d95ba1575c260fbe89cddbd328ad542ca601a09');
const headers = [...log.matchAll(/^(\S+) GOAL (wst_[a-f0-9]+) (.*)$/gm)];
assert.equal(headers.length, 35);
assert.equal(new Set(headers.map(x => x[2])).size, 35);
assert.equal([...log.matchAll(/^\S+ SPEED_JOBS_PEAK /gm)].length, 35);
assert(!/^\S+ RUNPOD-REPORT: OK\s*$/m.test(log));
assert(!/^\S+ RUNPOD_GOAL_OPENINGS /m.test(log));
assert.match(log, /The operation was canceled/);
console.log('Captured run 52294841528 job 161727026711: 35 distinct goal headers, 35 speed markers, cancelled; no full footer; observed span',
  (Date.parse(headers.at(-1)[1])-Date.parse(headers[0][1]))/1000, 'sec; sha256', hash);
function source(tree, file) { return fs.readFileSync(path.join(tree,file),'utf8'); }
function nativeFunctions(text, names) {
  const ast = ts.createSourceFile('report.ts', text, ts.ScriptTarget.Latest, true);
  assert.equal(ast.parseDiagnostics.length,0);
  return names.map(name => {
    const f = ast.statements.find(s=>ts.isFunctionDeclaration(s)&&s.name?.text===name);
    assert(f, name);
    const rendered=ts.transpileModule(f.getText(ast),{compilerOptions:{target:ts.ScriptTarget.ES2022},reportDiagnostics:true});
    assert.equal(rendered.diagnostics.length,0);
    return rendered.outputText;
  }).join('\n');
}
async function runReport(text, health, ids=headers.map(x=>x[2]), fail=false) {
  const sql = new DatabaseSync(':memory:');
  sql.exec('CREATE TABLE workstreams(id TEXT PRIMARY KEY,title TEXT,target_metric TEXT,archived_at TEXT,cancelled_at TEXT); CREATE TABLE goal_plan_readings(id TEXT PRIMARY KEY,workstream_id TEXT,created_at TEXT,verdict TEXT); CREATE INDEX readings_goal_time ON goal_plan_readings(workstream_id,created_at,id);');
  const insert = sql.prepare('INSERT INTO workstreams VALUES (?,?,?,?,?)');
  ids.forEach(id=>insert.run(id,'controlled replay','CASH',null,null));
  insert.run('archived','excluded','CASH','old',null);
  insert.run('cancelled','excluded','CASH',null,'old');
  insert.run('no-target','excluded',null,null,null);
  if(ids.length){
    const read = sql.prepare('INSERT INTO goal_plan_readings VALUES (?,?,?,?)');
    read.run('a',ids[0],'2026-12-25','INSUFFICIENT');
    read.run('b',ids[0],'2026-12-26','INSUFFICIENT');
    read.run('c',ids[0],'2026-12-26','RECOMMENDABLE');
  }
  const lines=[]; let reads=0, queries=0;
  const db={ all: async (q)=>{ queries++; if(fail)throw Error('database unavailable'); return sql.prepare(q).all(); } };
  const canHealth=text.includes('async function storedGoalSection');
  const fns=nativeFunctions(text,canHealth?['reportGoals','storedGoalSection','goalSection']:['goalSection']);
  const run=new Function('getDb','readGoalPlan','console',fns+'\nreturn async (since,hours,health)=>{'+(canHealth?'await reportGoals(since,hours,health);':"await goalSection(since,hours);console.log('RUNPOD-REPORT: OK');")+'};')(
    ()=>db,async ()=>{reads++;return null;},{log:x=>lines.push(x)});
  let error=null;
  try{await run('2026-12-28T06:00:00Z',6,health);}catch(e){error=e.message;}finally{sql.close();}
  return {reads,queries,lines,error};
}
function shellFunction(text) {
  const lines=text.split('\n');
  const start=lines.findIndex(x=>x.trim()==='gpu_report() {');
  const end=lines.findIndex((x,i)=>i>start&&x==='          }');
  assert(start>=0&&end>start);
  return lines.slice(start,end+1).map(x=>x.slice(10)).join('\n');
}
function shellCase(workflow, mode, response) {
  const dir=fs.mkdtempSync(path.join(os.tmpdir(),'g4-health-'));
  try{
    fs.writeFileSync(path.join(dir,'flyctl'),`#!/bin/bash
if [[ "$1" == logs ]]; then exit 0; fi
printf '%s\\n' "$*" >> "$CASE_DIR/remote-args"
case "$RESPONSE" in
 ok) printf 'RUNPOD_SUBMITTED 1\\nRUNPOD-REPORT: HEALTH_OK\\n';;
 old) printf 'RUNPOD_SUBMITTED 1\\nRUNPOD-REPORT: OK\\n';;
 partial) printf 'RUNPOD_SUBMITTED 1\\n';;
 failed) printf 'RUNPOD-REPORT: HEALTH_OK\\n'; exit 17;;
esac
`,{mode:0o755});
    fs.writeFileSync(path.join(dir,'timeout'),`#!/bin/bash
printf '%s\\n' "$*" > "$CASE_DIR/timeout-args"
if [[ "$RESPONSE" == timedout ]]; then exit 124; fi
shift 3; exec "$@"
`,{mode:0o755});
    const script='set -eu\nbrain=offline\n'+shellFunction(workflow)+'\ngpu_report '+mode+'\n';
    const syntax=cp.spawnSync('bash',['-n'],{input:script});
    assert.equal(syntax.status,0);
    const ret=cp.spawnSync('bash',['-c',script],{cwd:dir,env:{...process.env,PATH:dir+':'+process.env.PATH,CASE_DIR:dir,RESPONSE:response},encoding:'utf8'});
    const read=name=>fs.existsSync(path.join(dir,name))?fs.readFileSync(path.join(dir,name),'utf8'):'';
    return { status:ret.status,out:ret.stdout,timeout:read('timeout-args'),remote:read('remote-args') };
  }finally{fs.rmSync(dir,{recursive:true,force:true});}
}
(async()=>{
 const old=source(baseline,'scripts/runpod-report.ts'), fixed=source(patched,'scripts/runpod-report.ts');
 const red=await runReport(old,true);
 assert.equal(red.reads,35); assert(red.lines.includes('RUNPOD-REPORT: OK'));
 const green=await runReport(fixed,true);
 assert.equal(green.reads,0);assert.equal(green.queries,1);assert.equal(green.error,null);
 assert.equal(green.lines.filter(x=>x.startsWith('GOAL_STORED ')).length,35);
 assert(green.lines.some(x=>x.includes('reading c at 2026-12-26 historical verdict RECOMMENDABLE')&&x.includes('NOT_RECOMPUTED')));
 assert.equal(green.lines.filter(x=>x.includes('no stored reading; current status unknown')).length,34);
 assert(green.lines.includes('RUNPOD-REPORT: HEALTH_OK'));assert(!green.lines.some(x=>x==='RUNPOD-REPORT: OK'||x.startsWith('RUNPOD_GOAL_OPENINGS')));
 const manual=await runReport(fixed,false);
 assert.deepEqual(manual,red);
 const empty=await runReport(fixed,true,[]);
 assert.equal(empty.reads,0);assert.equal(empty.queries,1);assert(empty.lines.some(x=>x.startsWith('GOAL_STORED_COUNT 0')));
 const failed=await runReport(fixed,true,undefined,true);
 assert.equal(failed.error,'database unavailable');assert(!failed.lines.includes('RUNPOD-REPORT: HEALTH_OK'));
 assert.match(fixed,/await capacitySection\(\);\s+await queueSection\(since, hours\);\s+await pressureSection\(since, hours\);\s+await reportGoals\(since, hours, healthOnly\);/);
 console.log('PASS: native baseline 35 recompute calls; scheduled health 0, 1 metadata read, 35 goal IDs retained; manual parity; missing, latest-tie, excluded, empty and DB-fail controls');
 const w=source(patched,'.github/workflows/cheap-lane.yml');
 assert.match(w,/runpod-report\)\s+gpu_report\s+;;/);
 assert.match(w,/gpu_report health\s+# Refused starts/);
 const ok=shellCase(w,'health','ok');
 assert.equal(ok.status,0);assert.match(ok.timeout,/^--signal=TERM --kill-after=30 720 flyctl/);assert.match(ok.remote,/--health-only/);
 for(const c of ['old','partial','failed','timedout']){
   const reject=shellCase(w,'health',c);
   assert.equal(reject.status,1,c);assert.match(reject.out,/counts are partial/,c);
 }
 const full=shellCase(w,'','old');
 assert.equal(full.status,0);assert(!full.timeout);assert(!full.remote.includes('--health-only'));
 console.log('PASS: exact workflow shell health success; old serving marker, partial output, nonzero command with marker, timeout all red; explicit manual report remains full');
})().catch(e=>{console.error(e);process.exitCode=1;});
