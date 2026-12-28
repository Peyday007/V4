const fs = require('node:fs'), ts = require('typescript'), assert = require('node:assert/strict'), crypto = require('node:crypto');
const { DatabaseSync } = require('node:sqlite');
const [sourcePath, observationsPath, mode] = process.argv.slice(2);
const bytes = fs.readFileSync(observationsPath);
assert.equal(crypto.createHash('sha256').update(bytes).digest('hex'), 'f53a5fd9cbee66c89699713ec21a9a3cc128a4163b1904327942d4cff55d24db');
const rows = JSON.parse(bytes), source = fs.readFileSync(sourcePath, 'utf8');
const tree = ts.createSourceFile('stageCapacity.ts', source, ts.ScriptTarget.Latest, true);
const wanted = new Set(['standingOutputLimits','gateGrowth','diagnoseThroughput','routeOfReason','routeFailingNow','gpuPodReading','readPodRows']);
const ast = tree.statements.filter(s => ts.isFunctionDeclaration(s) && wanted.has(s.name?.text)).map(s => s.getText(tree)).join('\n');
const js = ts.transpileModule(ast, {compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022}}).outputText;
const db = new DatabaseSync(':memory:');
db.exec(`CREATE TABLE bin_events(id TEXT PRIMARY KEY, event_type TEXT, at TEXT, workload_class TEXT, work_item_id TEXT, orchestration_id TEXT, outcome TEXT, reason TEXT, measures TEXT);
CREATE TABLE work_items(id TEXT PRIMARY KEY, work_type TEXT NOT NULL, orchestration_id TEXT, fragment_id TEXT);`);
const insert = db.prepare('INSERT INTO bin_events VALUES (?,?,?,?,?,?,?,?,?)');
const work = db.prepare('INSERT OR IGNORE INTO work_items VALUES (?,?,?,?)');
const statements = [];
const wrap = {all:async(sql,args)=>{statements.push(sql);return db.prepare(sql).all(...args);},get:async(sql,args)=>{statements.push(sql);return db.prepare(sql).get(...args);}};
const moduleObj = {exports:{}};
// For this fixed receipt set, only explicitly typed provider-availability and no-JSON
// outcomes exist. This stub is not a provider classifier test.
const causeOfReason = reason => {
  if (/model call failed \[provider availability\]/.test(reason??'')) return 'provider availability';
  assert(!/model call failed/.test(reason??''));
  return null;
};
new Function('exports','module','getDb','n','isRunpodSlot','causeOfReason','ROUTE_RECENT_MS','LANE_STAGES','gpuGain','freeGain','round2',js)(
  moduleObj.exports,moduleObj,()=>wrap,x=>Number(x??0)||0,()=>false,causeOfReason,1800000,
  ()=>[{id:'model-interpretation'}],()=>({measured:true,value:{acceptedFactsPerHour:1,dollars:1}}),
  ()=>({measured:true,value:{acceptedFactsPerHour:1,dollars:0}}),x=>x);
const {standingOutputLimits,gateGrowth,diagnoseThroughput} = moduleObj.exports;
const now = Date.parse('2026-12-28T01:02:31.759Z'), route = 'groq/openai/gpt-oss-120b';
const pairs = rows.filter(r=>JSON.parse(r.measures).standingCompletion.calls.filter(c=>c.phase==='standing claims extraction'&&c.result==='empty').length===2);
const throws = rows.filter(r=>r.reason.includes('HTTP 429'));
assert.equal(rows.length,11); assert.equal(pairs.length,8); assert.equal(throws.length,3);
const first = pairs.at(-2), last = pairs.at(-1);
const current = (rs,at=now)=>standingOutputLimits?.(rs,at)??[];
const growth = (limits,model=route,proposed=3,reportPrimary=null,answering=true) => gateGrowth({model,gpu:false,current:2,stableHigh:2,proposed,answering,recorded:{at:new Date(now).toISOString(),ageMinutes:0,stale:false,report:{diagnosis:{primary:reportPrimary,standingOutputLimits:limits},constrained:{stage:'model-interpretation'},stages:[{stage:'model-interpretation'}],windowHours:6}}});
function change(row,fn){const r=structuredClone(row),m=JSON.parse(r.measures);fn(r,m);r.measures=JSON.stringify(m);return r;}
const recovered = (row, item='wki_control_recovery', at=now-1000, gen=1) =>change(row,(r,m)=>{
  r.work_item_id=item;r.at=new Date(at).toISOString();r.outcome='SUBMITTED';r.reason='model '+route;
  m.standingProducerRoute.leaseGeneration=gen;
  m.standingCompletion={total:2,calls:[m.standingCompletion.calls[0],{...m.standingCompletion.calls[1],result:'nonempty',metadata:{maxTokens:8000,finishReason:'stop',completionTokens:700}}]};
});
const candidate = current(rows);
const tests = {
  actualSuccessor: growth(candidate),
  actualOtherRoute: growth(candidate,'auto/best-coding'),
  stableCapacity: growth(candidate,route,2),
  actualOnly429: growth(current(throws)),
  actualDuplicate: growth(current([last,last,last])),
  aged: growth(current(rows,Date.parse(last.at)+1800001)),
  missingFragment: growth(current(rows.map(r=>({...r,fragment_id:null})))),
  missingOrchestration: growth(current(rows.map(r=>({...r,orchestration_id:null})))),
  differentFragment: growth(current([first,{...last,fragment_id:'other'}])),
  differentOrchestration: growth(current([first,{...last,orchestration_id:'other'}])),
  changedBudget: growth(current([first,change(last,(_r,m)=>m.standingCompletion.calls.slice(1).forEach(c=>c.metadata.maxTokens=8100))])),
  changedRoute: growth(current([first,change(last,(r,m)=>{r.reason=r.reason.replace(route,'other');m.standingProducerRoute.selected='other';})])),
  invalidTrace: growth(current([first,change(last,(_r,m)=>m.standingCompletion.total=999)])),
  laterSameScopeSuccess: growth(current([...rows,recovered(last)])),
  sameItemLowerGeneration: growth(current([...rows,recovered(last,last.work_item_id,now-1000,1)])),
  otherFragmentSuccess: growth(current([...rows,{...recovered(last),fragment_id:'other'}])),
  otherOrchestrationSuccess: growth(current([...rows,{...recovered(last),orchestration_id:'other'}])),
  olderSuccessBetweenFailures: growth(current([...rows,recovered(last,'control-between',Date.parse(last.at)-1000)])),
  contradictedRecovery: growth(current([...rows,recovered(last),change(last,(r,m)=>{r.work_item_id='wki_control_recovery';r.at=new Date(now-1000).toISOString();m.standingProducerRoute.leaseGeneration=1;})])),
  outOfWindowHistory: growth(current([change(first,r=>r.at=new Date(now-10800001).toISOString()),last])),
  unexpectedSameGenerationAcrossItems: growth(current([first,change(last,(_r,m)=>m.standingProducerRoute.leaseGeneration=JSON.parse(first.measures).standingProducerRoute.leaseGeneration)])),
};
async function main(){
  rows.forEach((r,i)=>{work.run(r.work_item_id,'RESEARCH_FRAGMENT',r.orchestration_id,r.fragment_id);insert.run('row-'+i,'FREE_LANE_ITEM',r.at,'RESEARCH_FRAGMENT',r.work_item_id,r.orchestration_id,r.outcome,r.reason,r.measures);});
  const since='2026-12-27T18:00:00.000Z';
  const sqlActual=await diagnoseThroughput(since,now);
  db.prepare('UPDATE work_items SET fragment_id=? WHERE id=?').run('other',last.work_item_id);
  const sqlMismatch=await diagnoseThroughput(since,now);
  db.prepare('UPDATE work_items SET fragment_id=? WHERE id=?').run(last.fragment_id,last.work_item_id);
  db.prepare('UPDATE bin_events SET orchestration_id=? WHERE work_item_id=?').run('other',last.work_item_id);
  const sqlEventMismatch=await diagnoseThroughput(since,now);
  db.prepare('UPDATE bin_events SET orchestration_id=? WHERE work_item_id=?').run(last.orchestration_id,last.work_item_id);
  const sqlShortWindow=await diagnoseThroughput('2026-12-28T00:00:00.000Z',now);
  db.prepare('UPDATE work_items SET work_type=? WHERE id=?').run('RESEARCH_VERIFY',last.work_item_id);
  const sqlWrongWorkType=await diagnoseThroughput(since,now);
  db.prepare('UPDATE work_items SET work_type=? WHERE id=?').run('RESEARCH_FRAGMENT',last.work_item_id);
  const earlier=await diagnoseThroughput(since,Date.parse(rows[2].at));
  const expired=await diagnoseThroughput(since,Date.parse('2026-12-27T22:02:04.121Z'));
  const result={sourceGitBlob:crypto.createHash('sha1').update('blob '+Buffer.byteLength(source)+'\0'+source).digest('hex'),actual:{events:rows.length,distinctWorkItems:new Set(rows.map(r=>r.work_item_id)).size,logicalCalls:rows.reduce((n,r)=>n+JSON.parse(r.measures).standingCompletion.total,0),emptyLengthCalls:pairs.length*2,reportedEmptyCompletionTokens:pairs.length*2*4096,thrownCalls:throws.length*2,observed429Extraction:throws.length},candidate,tests,sql:{actual:sqlActual.standingOutputLimits??[],ordinaryPrimary:sqlActual.primary,ordinaryRoutes:sqlActual.routes,mismatchedFragment:sqlMismatch.standingOutputLimits??[],mismatchedEventOrchestration:sqlEventMismatch.standingOutputLimits??[],shortWindow:sqlShortWindow.standingOutputLimits??[],wrongWorkType:sqlWrongWorkType.standingOutputLimits??[],earlier:earlier.standingOutputLimits??[],expired:expired.standingOutputLimits??[],boundedQueries:statements.filter(q=>q.includes('LIMIT 5001')).length}};
  console.log(JSON.stringify(result,null,2));
  if(mode==='green'){
    assert.equal(candidate.length,1);assert.equal(candidate[0].fragmentId,last.fragment_id);assert.equal(candidate[0].orchestrationId,last.orchestration_id);
    assert.deepEqual(candidate[0].workItemIds,[first.work_item_id,last.work_item_id]);assert.equal(candidate[0].generations,2);assert.equal(candidate[0].emptyLengthCalls,4);
    for(const k of ['actualSuccessor','sameItemLowerGeneration','otherFragmentSuccess','otherOrchestrationSuccess','contradictedRecovery','unexpectedSameGenerationAcrossItems'])assert.equal(tests[k].held,true,k);
    for(const [k,v] of Object.entries(tests))if(!['actualSuccessor','sameItemLowerGeneration','otherFragmentSuccess','otherOrchestrationSuccess','contradictedRecovery','unexpectedSameGenerationAcrossItems'].includes(k)) assert.equal(v.held,false,k);
    assert.deepEqual(result.sql.actual,candidate);assert.deepEqual(result.sql.mismatchedFragment,[]);assert.deepEqual(result.sql.mismatchedEventOrchestration,[]);assert.deepEqual(result.sql.shortWindow,[]);assert.equal(result.sql.ordinaryPrimary,null);assert.equal(result.sql.ordinaryRoutes[0].cause,'provider availability');assert.equal(result.sql.ordinaryRoutes[0].providerFailures,3);assert.equal(result.sql.ordinaryRoutes[0].recentFailures,0);assert.deepEqual(result.sql.wrongWorkType,[]);assert.equal(result.sql.earlier.length,1);assert.equal(result.sql.earlier[0].generations,3);assert.equal(result.sql.earlier[0].emptyLengthCalls,6);assert.deepEqual(result.sql.expired,[]);assert.equal(result.sql.boundedQueries,7);
  }
}
main().catch(e=>{console.error(e);process.exitCode=1;});
