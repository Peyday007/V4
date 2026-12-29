/* Offline diagnostic: actual captured lease times/routes/call metadata; controlled
 * DB identity/column bindings and reconstructed route-guard state from recorded
 * reason. Not a live model run or a claim that the alternate succeeds. */
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const { DatabaseSync } = require('node:sqlite');
const ts = require(process.env.TYPESCRIPT_MODULE || 'typescript');
const obs = JSON.parse(fs.readFileSync(path.join(__dirname,'observations.json')));
const worker = fs.readFileSync(process.argv[2], 'utf8');
const report = fs.readFileSync(process.argv[3], 'utf8');
const ast = ts.createSourceFile('worker.ts', worker, ts.ScriptTarget.Latest, true);
let block, helper, traceCap;
function visit(n) {
  if (ts.isIfStatement(n) && n.expression.getText(ast)==='standingFragment' &&
      n.thenStatement.getText(ast).includes('standingProducerRoutes.set')) block = n.thenStatement.getText(ast);
  if (ts.isFunctionDeclaration(n) && n.name?.text==='previousStandingOutputLimit') helper=n.getText(ast);
  if (ts.isVariableDeclaration(n) && n.name.getText(ast)==='MAX_STANDING_COMPLETION_TRACE') traceCap=n.getText(ast);
  ts.forEachChild(n,visit);
}
visit(ast);
assert(block && traceCap);
const source = ts.transpileModule(`
const ${traceCap};
${helper||''}
async function run(){let defaultRoute=preferredRoute; ${block}
return standingProducerRoutes.get(item.id)}
`,{compilerOptions:{target:ts.ScriptTarget.ES2022}}).outputText;
const pref='groq/openai/gpt-oss-120b', alt='auto/best-coding';
const project='controlled-project', workerId='controlled-prior-worker';
const db = new DatabaseSync(':memory:');
db.exec(`CREATE TABLE work_leases (work_item_id text, project_id text, lease_generation integer,
worker_id text, ended_at text, outcome text, UNIQUE(work_item_id,lease_generation));
CREATE TABLE bin_events (event_type text, at text, project_id text, work_item_id text, worker_id text,
workload_class text, evidence_class text, outcome text, measures text);
CREATE INDEX idx_bin_events_type ON bin_events(event_type,at);`);
const insertLease=db.prepare('INSERT INTO work_leases VALUES (?,?,?,?,?,?)');
const insertEvent=db.prepare('INSERT INTO bin_events VALUES (?,?,?,?,?,?,?,?,?)');
let failures=[], checks=0, pairs=[];
function check(label,actual,expected){checks++; if(actual!==expected) failures.push({label,actual,expected});}
const ev=(item,gen)=>obs.events.find(e=>e.item===item && e.route.leaseGeneration===gen);
const prior=(item,gen)=>obs.leaseRows.find(r=>r.item===item && r.gen===gen);
const eventOutcome=o=>o==='RELEASED'?'RELEASED_TRANSIENT':o==='FAILED'?'FAILED_RETRYABLE':'SUBMITTED';
function insert(l,e,change={}){
  if(l&&!change.noLease) insertLease.run(l.item,change.leaseProject??project,l.gen,workerId,change.end??l.ended,change.leaseOutcome??l.outcome);
  if(e&&!change.noEvent) {
    const m={standingProducerRoute:structuredClone(e.route),standingCompletion:structuredClone(e.completion)};
    change.edit?.(m);
    const args=[change.eventType??'FREE_LANE_ITEM',change.at??e.at,change.eventProject??project,
      change.eventItem??e.item,change.eventWorker??workerId,change.workload??'RESEARCH_FRAGMENT',
      change.evidence??'MEASURED',change.outcome??eventOutcome(l?.outcome),change.measures??JSON.stringify(m)];
    insertEvent.run(...args);
    if(change.duplicate) insertEvent.run(...args);
  }
}
async function run(item, gen, now, reason, change={}) {
  const held = new Set(), cool = new Set(), unfit=new Set(), failed=new Set();
  let peer=alt, previousPref=0, previousAlt=0;
  switch(reason){
    case 'NO_INDEPENDENT_ROUTE':peer=undefined;break;
    case 'PREFERRED_CHECKER_ROUTE_HELD':held.add(pref);break;
    case 'PREFERRED_CHECKER_UNFIT':unfit.add(pref+'|RESEARCH_VERIFY');break;
    case 'ALTERNATE_PRODUCER_UNFIT':unfit.add(alt+'|RESEARCH_FRAGMENT');break;
    case 'ALTERNATE_HELD_OR_COOLING':held.add(alt);break;
    case 'ALTERNATE_PROVIDER_FAILURE_MEMORY':cool.add(alt);break;
    case 'PREFERRED_COOLING':cool.add('hold:'+pref);break;
    case 'PREFERRED_PROVIDER_FAILURE_MEMORY':cool.add(pref);break;
    case 'PREFERRED_PREVIOUS_ITEM_FAILURE':failed.add(pref);break;
    case 'PREFERRED_PREVIOUS_LINEAGE_EMPTY':previousPref=1;break;
    case 'ALTERNATE_PREVIOUS_LINEAGE_EMPTY':previousPref=previousAlt=1;break;
    case 'ALTERNATE_PREVIOUS_ITEM_FAILURE':failed.add(pref);failed.add(alt);break;
  }
  if(change.alternateFailed) failed.add(alt);
  if(change.alternateLineage) previousAlt=1;
  let reads=0;
  const sandbox={
    item:{id:item, project_id:project, state:change.state??'QUEUED', lease_generation:gen},
    preferredRoute:change.preferred??pref, standingVerifyRoute:peer,
    standingProducerRoutes:new Map(), unfit,
    routeHold:m=>held.has(m)?'held':null,
    otherHold:m=>held.has(m)||cool.has('hold:'+m)?'held':null,
    routeCooled:cool,cooldownKey:m=>m,
    failedHereBefore:async(i,m)=>failed.has(m),
    STANDING_PRODUCER_EXACT_FAILURE_SQL:'1', chargedFailureDetail:()=>'', refuse:(why)=>{throw Error(why)},
    Date:class extends Date{static now(){return Date.parse(now)}},
    getDb:()=>({
      get:async(sql,params)=>{
        if(sql.includes('FROM work_items replacement')) return {preferred_empty:previousPref,alternate_empty:previousAlt};
        reads++;if(change.dbError)throw Error('controlled unavailable read');
        return db.prepare(sql).get(...params);
      },
      all:async(sql,params)=>{reads++;return db.prepare(sql).all(...params)}
    })
  };
  vm.createContext(sandbox);
  const route=await vm.runInContext(source+'\nrun()',sandbox);
  return {route,reads};
}
const expectedChanges=new Set(['wki_96ac1d29c38948cf815f/4','wki_5664cd2cdd8840519868/8']);
async function main(){
  for(const current of obs.leaseRows){
    const event=ev(current.item,current.gen);
    if(!event)continue;
    const prev=prior(current.item,current.gen-1), previous=ev(current.item,current.gen-1);
    db.exec('DELETE FROM work_leases; DELETE FROM bin_events;');
    insert(prev,previous);
    const result=await run(current.item,current.gen-1,current.claimed,event.route.reason);
    const id=current.item+'/'+current.gen, shouldChange=expectedChanges.has(id);
    const expectedReason=shouldChange?'PREFERRED_PREVIOUS_LEASE_EMPTY':event.route.reason;
    const expectedRoute=shouldChange?alt:event.route.selected;
    check(id+' reason',result.route.reason,expectedReason);
    check(id+' selection',result.route.selected,expectedRoute);
    pairs.push({id,prior:prev?.gen??null,previousMetadata:!!previous,priorOutcome:prev?.outcome??null,recordedReason:event.route.reason,actual:result.route,expectedReason,expectedRoute,reads:result.reads,observedLeaseMs:Date.parse(current.ended)-Date.parse(current.claimed)});
  }
  // Use the real first red pair, mutate only one receipt or guard at a time.
  const l=prior('wki_96ac1d29c38948cf815f',3),e=ev(l.item,l.gen);
  const now=prior(l.item,4).claimed;
  const controls=[
    ['positive exact prior',{},'PREFERRED_PREVIOUS_LEASE_EMPTY'],
    ['missing lease',{noLease:true}],['missing metadata',{noEvent:true}],['duplicate',{duplicate:true}],
    ['expired lease',{leaseOutcome:'EXPIRED'}],['successful lease',{leaseOutcome:'SUCCEEDED'}],
    ['foreign project lease',{leaseProject:'other'}],['foreign project event',{eventProject:'other'}],
    ['foreign worker',{eventWorker:'other'}],['foreign item',{eventItem:'other'}],
    ['wrong event type',{eventType:'OTHER'}],['wrong workload',{workload:'RESEARCH_VERIFY'}],
    ['proxy evidence',{evidence:'PROXY'}],['wrong outcome',{outcome:'SUBMITTED'}],
    ['early event',{at:new Date(Date.parse(l.ended)-1).toISOString()}],
    ['delayed event',{at:new Date(Date.parse(l.ended)+120001).toISOString()}],
    ['future lease end',{end:new Date(Date.parse(now)+1).toISOString()}],
    ['wrong generation',{edit:m=>m.standingProducerRoute.leaseGeneration--}],
    ['wrong selected',{edit:m=>m.standingProducerRoute.selected=alt}],
    ['changed alternate',{edit:m=>m.standingProducerRoute.alternate='other'}],
    ['changed preferred',{edit:m=>m.standingProducerRoute.preferred='other'}],
    ['truncated trace',{edit:m=>m.standingCompletion.total++}],
    ['ordinal duplicate',{edit:m=>m.standingCompletion.calls[2].itemCallOrdinal=2}],
    ['wrong phase',{edit:m=>m.standingCompletion.calls[2].phase='standing source discovery'}],
    ['wrong attempt',{edit:m=>m.standingCompletion.calls[2].askAttempt=1}],
    ['nonempty',{edit:m=>m.standingCompletion.calls[2].result='nonempty'}],
    ['thrown',{edit:m=>m.standingCompletion.calls[2].result='thrown'}],
    ['wrong tokens',{edit:m=>m.standingCompletion.calls[2].metadata.completionTokens=4095}],
    ['wrong stop',{edit:m=>m.standingCompletion.calls[2].metadata.finishReason='stop'}],
    ['wrong wire format',{edit:m=>m.standingCompletion.calls[2].metadata.wireResponseFormat='plain'}],
    ['malformed measures',{measures:'{'}],['DB unavailable',{dbError:true}],
    ['active rather than queued',{state:'LEASED'}],
    ['alternate known item failure',{alternateFailed:true},'ALTERNATE_PREVIOUS_ITEM_FAILURE'],
    ['alternate lineage failure',{alternateLineage:true},'ALTERNATE_PREVIOUS_LINEAGE_EMPTY'],
  ];
  for(const [label,c,expect='PREFERRED_NO_ITEM_FAILURE'] of controls){
    db.exec('DELETE FROM work_leases; DELETE FROM bin_events;');insert(l,e,c);
    const result=await run(l.item,l.gen,now,'PREFERRED_NO_ITEM_FAILURE',c);
    check(label+' reason',result.route.reason,expect);
    check(label+' selected',result.route.selected,expect==='PREFERRED_PREVIOUS_LEASE_EMPTY'?alt:pref);
  }
  db.exec('DELETE FROM work_leases; DELETE FROM bin_events;');insert(l,e);
  for(const reason of ['NO_INDEPENDENT_ROUTE','PREFERRED_CHECKER_ROUTE_HELD','PREFERRED_CHECKER_UNFIT','ALTERNATE_PRODUCER_UNFIT','ALTERNATE_HELD_OR_COOLING','ALTERNATE_PROVIDER_FAILURE_MEMORY','PREFERRED_COOLING','PREFERRED_PROVIDER_FAILURE_MEMORY','PREFERRED_PREVIOUS_ITEM_FAILURE','PREFERRED_PREVIOUS_LINEAGE_EMPTY','ALTERNATE_PREVIOUS_LINEAGE_EMPTY','ALTERNATE_PREVIOUS_ITEM_FAILURE']){
    const result=await run(l.item,l.gen,now,reason);
    check('guard '+reason,result.route.reason,reason);
    check('guard skips new read '+reason,result.reads,0);
  }
  const result=await run(l.item,0,now,'PREFERRED_NO_ITEM_FAILURE');
  check('first generation no read',result.reads,0);
  check('new reason accepted by report',report.match(/const routeReasons = new Set\(([^\n]*)\)/)?.[1]?.includes("'PREFERRED_PREVIOUS_LEASE_EMPTY'"),true);
  console.log(JSON.stringify({source:process.argv[2],observations:obs.run,checks,failures,pairs,observedLeaseMsForChangedPairs:pairs.filter(p=>expectedChanges.has(p.id)).reduce((s,p)=>s+p.observedLeaseMs,0)},null,2));
  process.exitCode=failures.length?1:0;
}
main().catch(err=>{console.error(err);process.exitCode=2});
