/* Offline exact-source SQL/report replay; no production DB, network or model. */
const fs = require('node:fs');
const assert = require('node:assert/strict');
const { DatabaseSync } = require('node:sqlite');
const ts = require(process.env.TYPESCRIPT_MODULE || 'typescript');
const crypto = require('node:crypto');
const [reportPath, workerPath, queuePath, receiptPath, mode] = process.argv.slice(2);
assert(['red','green'].includes(mode));
const input = JSON.parse(fs.readFileSync(receiptPath,'utf8'));
const observed = input.observed || input;
const read = path => fs.readFileSync(path, 'utf8');
function extract(path, names) {
  const source = ts.createSourceFile(path, read(path), ts.ScriptTarget.Latest, true);
  const found = new Map();
  for (const statement of source.statements) {
    if (statement.name?.text && names.includes(statement.name.text)) found.set(statement.name.text, statement.getText(source));
    if (ts.isVariableStatement(statement)) for (const dec of statement.declarationList.declarations) {
      if (names.includes(dec.name.getText(source))) found.set(dec.name.getText(source), statement.getText(source));
    }
  }
  for (const name of names) assert(found.has(name), 'Missing exact source '+name);
  return names.map(n => found.get(n)).join('\n');
}
const w=extract(workerPath, ['BRAIN_UNAVAILABLE','LEASE_LOST','INDEPENDENCE_LOST','PROVIDER_BUSY','ROUTE_FAILURE_CAUSES','GPU_SLOT_DOWN_PREFIX','classifyRouteFailure','causeOfReason','providerOwnCause','itemFailureClass']);
const q=extract(queuePath,['CLAIMABLE_SQL','standingProducerExhaustionSql','STANDING_REPLACEMENT_EXHAUSTION_SQL']);
const green=read(reportPath).includes('function producerReleaseObservation(');
const r=extract(reportPath, green?['producerReleaseObservation','reportStandingProducerQueue']:['reportStandingProducerQueue']);
const compiled=ts.transpileModule([w,q,r].join('\n')+'\nexports.reportStandingProducerQueue=reportStandingProducerQueue;', {compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022},reportDiagnostics:true});
assert.equal((compiled.diagnostics||[]).filter(d=>d.category===ts.DiagnosticCategory.Error).length,0);
const lines=observed.producerLines;
const project='controlled-project-scope'; // actual receipt did not print project ID
const sample=observed.sampledAt;
const packet={id:observed.packet,projectId:project};
const items=[],leases=[];
for(let i=1;i<lines.length;){
  const queue=lines[i++].match(/producer queue (\S+) (\S+) · queue ready (?:yes|no) · created (\S+) · available (\S+)/);
  const fragment=lines[i++].match(/fragment (\S+) · attempts (\d+)\/(\d+) · failure category (\S+)/);
  if(lines[i].includes('same-fragment'))i++;
  const itemLease=lines[i++].match(/producer lease (\S+) item generation (\d+) · item heartbeat (\S+) expires (\S+)/);
  const latest=lines[i++].match(/latest lease generation (\d+) worker (\S+) claimed (\S+) · heartbeat (\S+) count (\d+) expires (\S+) · ended (\S+) outcome (\S+)/);
  const nullable=x=>x==='—'?null:x;
  items.push([queue[1],project,packet.id,'RESEARCH_FRAGMENT',fragment[1],+fragment[2],+fragment[3],nullable(fragment[4]),queue[3],nullable(latest[7])||queue[4],queue[4],+itemLease[2],nullable(itemLease[3]),nullable(itemLease[4]),queue[2]]);
  leases.push(['lease-'+latest[1]+'-'+queue[1],queue[1],project,+latest[1],latest[2],latest[3],nullable(latest[4]),+latest[5],latest[6],nullable(latest[7]),nullable(latest[8]),null]);
}
async function run(detail, {scopePoison=false, oldPoison=false, active=false, fence=false}={}) {
  const db=new DatabaseSync(':memory:'); let queries=0, output=[];
  db.exec('CREATE TABLE work_items(id TEXT, project_id TEXT, orchestration_id TEXT, work_type TEXT, fragment_id TEXT, attempt_count INTEGER, max_attempts INTEGER, failure_category TEXT, created_at TEXT, updated_at TEXT, available_at TEXT, lease_generation INTEGER, heartbeat_at TEXT, lease_expires_at TEXT, state TEXT); CREATE TABLE work_leases(id TEXT,work_item_id TEXT,project_id TEXT,lease_generation INTEGER,worker_id TEXT,claimed_at TEXT,last_heartbeat_at TEXT,heartbeat_count INTEGER,expires_at TEXT,ended_at TEXT,outcome TEXT,detail TEXT);');
  let allItems=structuredClone(items),allLeases=structuredClone(leases);
  allLeases[0][11]=detail;
  // Negative controls on same exact projection and join, not historical assertions.
  if(scopePoison) {const poison=[...allLeases[0]];poison[0]='other-project-lease';poison[2]='other-project';poison[3]=100;poison[11]='free lane: model call failed [provider availability]: cheap lane HTTP 429 PRIVATE_CROSS_PROJECT';allLeases.push(poison);}
  if(oldPoison) {const poison=[...allLeases[0]];poison[0]='old-lease';poison[3]=1;poison[11]='free lane: model call failed [provider availability]: cheap lane HTTP 429 PRIVATE_OLDER';allLeases.push(poison);}
  if(active) {allItems[0][14]='LEASED';allItems[0][12]=allLeases[0][5];allItems[0][13]=allLeases[0][8];allLeases[0][9]=null;allLeases[0][10]=null;}
  if(fence) {allItems[0][11]=7;}
  // Every other terminal lease carries arbitrary private text, which must not be printed.
  for(let j=1;j<allLeases.length;j++)allLeases[j][11]='PRIVATE_TERMINAL free lane: model call failed [provider availability]: cheap lane HTTP 429';
  for(let v of allItems)db.prepare('INSERT INTO work_items VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)').run(...v);
  for(let v of allLeases)db.prepare('INSERT INTO work_leases VALUES (?,?,?,?,?,?,?,?,?,?,?,?)').run(...v);
  const exports={};
  const getDb=()=>({all:async(sql,params)=>{queries++;assert(/^WITH producers AS/.test(sql));return db.prepare(sql).all(...params);}});
  new Function('exports','getDb','queueNow','console',compiled.outputText)(exports,getDb,()=>sample,{log:x=>output.push(x)});
  await exports.reportStandingProducerQueue(packet);
  db.close();
  assert.equal(queries,1);
  assert(!output.join('\n').includes('PRIVATE_'));
  assert(!output.join('\n').includes('generation 100'));
  return {queries,output,classification:output.filter(l=>l.includes('latest lease recorded release class')).map(l=>l.split('class ')[1])};
}
(async()=>{
  const reconstructed = observed.actualHistoricalReasons.map(why=>('free lane: '+why).slice(0,300));
  const cases=[
    ['actual_projection_DETAIL_NOT_OBSERVED',null,{},'DETAIL_ABSENT'],
    ['actual_historical_timeout_reason_reconstruction',reconstructed[0],{},'MODEL_CALL_FAILED / provider availability TIMEOUT'],
    ['actual_historical_429_reason_reconstruction',reconstructed[1],{},'MODEL_CALL_FAILED / provider availability HTTP_429'],
    ['actual_historical_db_reason_reconstruction',reconstructed[2],{},'BRAIN_UNAVAILABLE'],
    ['controlled_unknown_private','PRIVATE_USER_TEXT',{},'UNCLASSIFIED_DETAIL'],
    ['controlled_shutdown','free lane: Brain shut down before this item was answered; handed back unworked',{},'SHUTDOWN_HAND_BACK'],
    ['controlled_authority','System commercial discovery authority ended before the next provider action.',{},'AUTHORITY_STOP'],
    ['controlled_source_unknown','free lane: no readable source among 6 candidate page(s): PRIVATE_SOURCE',{},'NO_READABLE_SOURCE'],
    ['controlled_older_cross_project_poison',reconstructed[2],{scopePoison:true,oldPoison:true},'BRAIN_UNAVAILABLE'],
    ['controlled_active_no_release',reconstructed[2],{active:true},null],
    ['controlled_item_fence_lease_generation_disambiguation',reconstructed[2],{fence:true},'BRAIN_UNAVAILABLE'],
  ];
  const result={mode,observedGeneration6Cause:'NOT_OBSERVED',cases:[]};
  for(let [name,detail,options,want] of cases){
    const got=await run(detail,options);
    const retained=got.output.filter(l=>!l.includes('latest lease recorded release class'));
    if(!options.active&&!options.fence)assert.deepEqual(retained,lines);
    if(mode==='green') assert.deepEqual(got.classification,want?[want]:[],name);
    else assert.deepEqual(got.classification,[],name);
    result.cases.push({name,queryCount:got.queries,classifications:got.classification,retainedOutputSha256:crypto.createHash('sha256').update(retained.join('\n')).digest('hex'),receiptParity:!options.active&&!options.fence});
  }
  console.log(JSON.stringify(result,null,2));
})().catch(e=>{console.error(e);process.exitCode=1});
