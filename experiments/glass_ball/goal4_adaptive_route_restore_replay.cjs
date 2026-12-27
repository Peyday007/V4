const fs = require('node:fs'), crypto = require('node:crypto'), assert = require('node:assert/strict');
const { DatabaseSync } = require('node:sqlite');
const ts = require(process.env.TYPESCRIPT_MODULE || 'typescript');
const [capPath, workerPath, mode, receiptPath] = process.argv.slice(2);
const hash = s => crypto.createHash('sha256').update(s).digest('hex');
const cap=fs.readFileSync(capPath,'utf8'), worker=fs.readFileSync(workerPath,'utf8');
const input=JSON.parse(fs.readFileSync(receiptPath,'utf8')); const observed=input.observed || input;
const node=s=>ts.createSourceFile('input.ts',s,ts.ScriptTarget.Latest,true,ts.ScriptKind.TS);
const decl=(s,name)=>{const n=node(s).statements.find(n=>n.name?.text===name||n.declarationList?.declarations.some(d=>d.name?.text===name)); if(!n)throw Error(name);return n.getText()};
function compile(s, env) {
 const res=ts.transpileModule(s,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022},reportDiagnostics:true});
 assert.equal(res.diagnostics?.filter(x=>x.category===ts.DiagnosticCategory.Error).length,0);
 const exports={};new Function('exports',...Object.keys(env),res.outputText)(exports,...Object.values(env));return exports;
}
const names=['BRAIN_UNAVAILABLE','PROVIDER_BUSY','isFailing','RouteFailureCause','ROUTE_FAILURE_CAUSES','classifyRouteFailure','causeOfReason','ROUTE_FAILURE_LIMIT','ROUTE_REPROBE_MS','routeHealth','ROUTE_WINDOW_MS','ROUTE_WINDOW_MAX','routeWindow','routeRestored','restoreRouteHealth','routeWindowFailing','noteRouteCall','routeHold','takeRouteProbe','recordRouteOutcome'];
const exactWorker=names.map(n=>decl(worker,n)).join('\n');
const entire=decl(cap,'runControlStep'), marker='  const persisted = new Map((await readCapacity())';
assert(entire.includes(marker)); const prefix=entire.slice(0,entire.indexOf(marker))+'return "before-pools";\n}';
const sourceRows=observed.rows.map(r=>{const m=r.line.match(/(2026-12-27T\d\d:\d\d:\d\d\.\d{3}Z)\s+FREE_LANE_ITEM.*?RELEASED_TRANSIENT\s+(model .*)$/);assert(m);return {at:m[1],outcome:'RELEASED_TRANSIENT',reason:m[2]};});
const preferred=observed.rows[0].route.preferred,alternate=observed.rows[0].route.alternate;
const t=Date.parse('2026-12-27T05:04:26Z'), t6=Date.parse('2026-12-27T05:19:08Z');
const extra=(at,route,outcome,why='')=>({at:new Date(at).toISOString(),outcome,reason:'model '+route+why});
async function run(name,rows,when,opts={}) {
 const db=new DatabaseSync(':memory:');db.exec('CREATE TABLE bin_events(id INTEGER PRIMARY KEY, at TEXT, outcome TEXT, reason TEXT, event_type TEXT)');
 for(const r of rows)db.prepare('INSERT INTO bin_events(at,outcome,reason,event_type) VALUES (?,?,?,?)').run(r.at,r.outcome,r.reason,'FREE_LANE_ITEM');
 let reads=0, fail=opts.fail?1:0, stop=opts.stop?true:false, controller;
 const fakeDate=class extends Date {static now(){return when}};
 const gate=compile(exactWorker,{Date:fakeDate,getDb:()=>({all:async(sql,params)=>{reads++;if(fail-- > 0)throw Error('controlled DB failure');if(stop){stop=false;controller.bumpGeneration();}return db.prepare(sql).all(...params)}})});
 controller=compile('let generation=1; let workersCache=[]; export const bumpGeneration=()=>{generation++;};\nexport '+prefix,{poolOptions:{config:{models:opts.alias?[preferred,'slot-B']:[preferred,alternate],alternateModel:alternate}},laneConfig:()=>null,ensureFreeWorkers:async config=>config.models.map(model=>({model})),restoreRouteHealth:gate.restoreRouteHealth});
 const a=await controller.runControlStep(1);const first=[gate.routeHold(preferred,when),gate.routeHold(alternate,when)].map(Boolean);
 const b=await controller.runControlStep(opts.stop?2:1);const second=[gate.routeHold(preferred,when),gate.routeHold(alternate,when)].map(Boolean);
 const later=[gate.routeHold(preferred,when+6*60_000),gate.routeHold(alternate,when+6*60_000)].map(Boolean);
 db.close();
 return {name,first,second,later,reads,a,b};
}
(async()=>{
 const cases=[];
 cases.push(await run('actual-generations-2-4 cutoff',sourceRows,t));
 cases.push(await run('actual-generations-2-6 cutoff',sourceRows,t6));
 cases.push(await run('actual-first-two only',sourceRows.slice(0,2),Date.parse('2026-12-27T04:51:58Z')));
 cases.push(await run('same route success then hold clears', [...sourceRows,extra(t-500,preferred,'SUBMITTED'),extra(t-400,preferred,'SUBMITTED'),extra(t-300,preferred,'SUBMITTED')],t));
 cases.push(await run('expired old failures',sourceRows,t+95*60_000));
 cases.push(await run('controlled configured alternate alias',sourceRows.slice(0,3).map(r=>({...r,reason:r.reason.replace(preferred,alternate)})),t,{alias:true}));
 cases.push(await run('controlled transient restore read then retry',sourceRows,t,{fail:true}));
 cases.push(await run('controlled stop during restore read',sourceRows,t,{stop:true}));
 const want=mode==='green';
 const desired=[[true,false],[true,false],[false,false],[false,false],[false,false],[false,true],[false,false],[true,false]];
 for(let i=0;i<cases.length;i++){const c=cases[i];assert.deepEqual(c.first,want?desired[i]:[false,false]);assert.deepEqual(c.second,want?(i===6?[true,false]:desired[i]):[false,false]);assert.deepEqual(c.later,[false,false]);assert.equal(c.reads,want?(i===6?2:1):0);assert.equal(c.a, want&&i===7?null:'before-pools');}
 console.log(JSON.stringify({mode,capSha:hash(cap),workerSha:hash(worker),sourceRows,cases},null,2));
})().catch(e=>{console.error(e);process.exitCode=1});
