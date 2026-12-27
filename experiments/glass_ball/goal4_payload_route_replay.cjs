const fs = require('node:fs'), assert = require('node:assert/strict'), crypto = require('node:crypto');
const { DatabaseSync } = require('node:sqlite');
const ts = require(process.env.TYPESCRIPT_MODULE || 'typescript');
const [workerPath, mode, receiptPath] = process.argv.slice(2);
const source = fs.readFileSync(workerPath,'utf8'), input = JSON.parse(fs.readFileSync(receiptPath,'utf8'));
const rows = input.observed.rows;
const names = ['BRAIN_UNAVAILABLE','PROVIDER_BUSY','LEASE_LOST','isFailing','RouteFailureCause','ROUTE_FAILURE_CAUSES','classifyRouteFailure','causeOfReason','ROUTE_FAILURE_LIMIT','ROUTE_REPROBE_MS','routeHealth','ROUTE_WINDOW_MS','ROUTE_WINDOW_MAX','routeWindow','routeRestored','restoreRouteHealth','routeWindowFailing','noteRouteCall','routeHold','takeRouteProbe','recordRouteOutcome','resetRouteHealth','failingModels','PROVIDER_OUTAGE_CAUSES','GPU_SLOT_DOWN_PREFIX','providerOwnCause','classifyItemFailure','MAX_REFUNDED_RELEASES','refundsFailure'];
const ast = ts.createSourceFile('worker.ts',source,ts.ScriptTarget.Latest,true,ts.ScriptKind.TS);
function decl(name) {return ast.statements.find(n=>n.name?.text===name||n.declarationList?.declarations.some(d=>d.name?.text===name));}
const extra=decl('directPayloadTooLarge'); if(extra) names.push('directPayloadTooLarge');
const extracted=names.map(n=>{const d=decl(n);assert(d,n);return d.getText()}).join('\n');
const exportsSrc=extracted+'\nexport { failingModels }; export const inspect=(model,now)=>({window:(routeWindow.get(model)??[]).filter(e=>now-e.at<ROUTE_WINDOW_MS), state:routeHealth.get(model)??null});';
const compiled=ts.transpileModule(exportsSrc,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022},reportDiagnostics:true});
assert.equal(compiled.diagnostics.filter(d=>d.category===ts.DiagnosticCategory.Error).length,0);
const model='groq/openai/gpt-oss-120b', alternate='auto/best-coding';
const decode=r=>{const prefix=r.reason?.startsWith('model '+model+': ')||r.reason==='model '+model?model:r.reason?.startsWith('model '+alternate+': ')||r.reason==='model '+alternate?alternate:null;return prefix?{model:prefix,at:Date.parse(r.at),ok:r.outcome==='SUBMITTED',why:r.reason.slice(('model '+prefix+': ').length)}:null};
const failures413=rows.filter(r=>r.reason==='model '+model+': model call failed [unclassified]: cheap lane HTTP 413');
assert.equal(failures413.length,2); const exact413=decode(failures413[0]).why;
const exact429=decode(rows.find(r=>r.reason==='model '+model+': model call failed [provider availability]: cheap lane HTTP 429')).why;
const green=mode==='green'; assert(green||mode==='red');
const t=Date.parse('2026-12-14T22:01:37.069Z');
const mk=(at,why,outcome='FAILED_RETRYABLE')=>({at:new Date(at).toISOString(),outcome,reason:'model '+model+(outcome==='SUBMITTED'?'':': '+why)});
const seq=(reasons)=>reasons.map((why,i)=>mk(t+i*1000,why,why===null?'SUBMITTED':'FAILED_RETRYABLE'));
function gate() {
 const db=new DatabaseSync(':memory:');db.exec('CREATE TABLE bin_events(id INTEGER PRIMARY KEY, at TEXT, outcome TEXT, reason TEXT, event_type TEXT)');
 const ex={};new Function('exports','getDb',compiled.outputText)(ex,()=>({all:async(sql,params)=>db.prepare(sql).all(...params)}));
 return {ex,db,add:r=>db.prepare('INSERT INTO bin_events(at,outcome,reason,event_type) VALUES (?,?,?,?)').run(r.at,r.outcome,r.reason,'FREE_LANE_ITEM')};
}
function info(ex,m,at) {const x=ex.inspect(m,at);return {hold:ex.routeHold(m,at),ratioFailing:ex.routeWindowFailing(m,at),windowBad:x.window.filter(e=>!e.ok).length,windowOK:x.window.filter(e=>e.ok).length,failures:x.state?.failures??0,cause:x.state?.cause??null};}
async function runSeries(series,keepAll=false) {
 const live=gate(), result=[];
 for(const row of series) {
  const d=decode(row);assert(d,row.reason);live.add(row);live.ex.recordRouteOutcome(d.model,d,d.at);
  const cold=gate();for(const history of series.filter(r=>Date.parse(r.at)<=d.at)) cold.add(history);
  const restored=await cold.ex.restoreRouteHealth([model,alternate],d.at);
  const liveView=info(live.ex,d.model,d.at),coldView=info(cold.ex,d.model,d.at);
  const down=(await live.ex.failingModels(d.at)).has(d.model);
  const downCold=(await cold.ex.failingModels(d.at)).has(d.model);assert.equal(down,downCold);
  result.push({at:row.at,reason:row.reason,live:liveView,cold:coldView,down,restored});
  cold.db.close();
 }
 live.db.close();return keepAll?result:result.at(-1);
}
(async()=>{
 const actual=await runSeries(rows,true);
 // These two exact historical timestamps changed on a cold-start projection;
 // the original 57 rows are only this packet, not a full fleet history.
 for (const at of ['2026-12-14T22:12:04.391Z','2026-12-14T22:23:15.718Z']) {
  const x=actual.find(r=>r.at===at);assert(x);
  assert.equal(Boolean(x.cold.hold),!green,at+' exact cold projection');
  assert.equal(Boolean(x.live.hold),false,at+' exact chronological projection');
  assert.equal(x.down,false,at+' historical tick filter');
 }
 const isolated=[];
 for(const row of failures413) isolated.push(await runSeries([row]));
 // Actual payload rejection remains non-success and consumes the original bounded item-failure budget.
 const g=gate(), classification=g.ex.classifyItemFailure({ok:false,why:exact413,workType:'RESEARCH_FRAGMENT',touched:true,webSearchRefusing:false,searchStarved:false});
 assert.equal(classification.providerFailure,false);assert.equal(classification.transient,true);
 assert.equal(g.ex.refundsFailure({...classification,strikes:3,releasesSoFar:6}),false);g.db.close();
 for(const x of isolated) {assert.equal(x.live.windowBad,green?0:1);assert.equal(x.cold.windowBad,green?0:1);assert.equal(x.live.windowOK,0);assert.equal(x.cold.windowOK,0);assert.equal(x.restored,1);}
 const cases=[];
 for(const [name,reasons,wantHold,wantDown,expectedBad] of [
  ['two exact captured 413 + exact 429', [exact413,exact413,exact429], !green,false,green?1:3],
  ['four payload failures only', Array(4).fill(exact413), !green,!green,green?0:4],
  ['two payload failures + two actual 429', [exact413,exact429,exact413,exact429], !green,!green,green?2:4],
  ['healthy reply after 2 payload failures + 2 actual 429', [exact413,exact429,exact413,exact429,null], false,false,green?2:4],
  ['real outage must remain held', Array(4).fill(exact429), true,true,4],
  ['held route must not be cleared by payload rejection', [exact429,exact429,exact429,exact429,exact413], true,true,green?4:5],
  ['GPU fallback still broken', Array(4).fill("model call failed [broken GPU]: GPU slot's own calls failing; the fallback then said: cheap lane HTTP 413"),true,true,4],
  ['credential rejection still charged to route', Array(4).fill('model call failed [credentials]: cheap lane HTTP 401'),true,true,4],
  ['routing failure still held', Array(4).fill('model call failed [task routing]: cheap lane HTTP 404'),true,true,4],
  ['adjacent status must not be mistaken for HTTP 413', Array(4).fill('model call failed [unclassified]: cheap lane HTTP 4130'),true,true,4],
  ['standing dimensions on exact transport reason', Array(4).fill(exact413+' (standing claims extraction; 52256 input characters; 8000 requested completion tokens before fitting)'),!green,!green,green?0:4],
  ['arbitrary source text not a transport reason', Array(4).fill('the answer did not survive Brain checks: '+exact413),false,true,0],
 ]) {
  const x=await runSeries(seq(reasons));assert.equal(Boolean(x.live.hold),wantHold,name+' live hold');assert.equal(Boolean(x.cold.hold),wantHold,name+' restart hold');assert.equal(x.down,wantDown,name+' tick filter');assert.equal(x.live.windowBad,expectedBad,name+' live window');assert.equal(x.cold.windowBad,expectedBad,name+' cold window');cases.push({name,...x});
 }
 console.log(JSON.stringify({mode,workerSha:crypto.createHash('sha256').update(source).digest('hex'),observedCount:rows.length,classification,actual,isolated,cases},null,2));
})().catch(e=>{console.error(e);process.exitCode=1});
