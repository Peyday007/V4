const fs = require('node:fs'), crypto = require('node:crypto'), assert = require('node:assert/strict');
const { DatabaseSync } = require('node:sqlite');
const ts = require(process.env.TYPESCRIPT_MODULE || 'typescript');
const [capPath, workerPath, mode, receiptPath] = process.argv.slice(2);
assert(['red','green'].includes(mode));
const hash = s => crypto.createHash('sha256').update(s).digest('hex');
const cap=fs.readFileSync(capPath,'utf8'), worker=fs.readFileSync(workerPath,'utf8');
const receipt=JSON.parse(fs.readFileSync(receiptPath,'utf8')), observed=receipt.observed || receipt;
const sourceRows=observed.rows;
const node=s=>ts.createSourceFile('input.ts',s,ts.ScriptTarget.Latest,true,ts.ScriptKind.TS);
const decl=(s,name)=>{const n=node(s).statements.find(n=>n.name?.text===name||n.declarationList?.declarations.some(d=>d.name?.text===name));if(!n)throw Error(name);return n.getText()};
function compile(s, env={}) {
  const result=ts.transpileModule(s,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022},reportDiagnostics:true});
  assert.equal(result.diagnostics?.filter(x=>x.category===ts.DiagnosticCategory.Error).length,0);
  const exports={};new Function('exports',...Object.keys(env),result.outputText)(exports,...Object.values(env));return exports;
}
const workerNames=['BRAIN_UNAVAILABLE','PROVIDER_BUSY','RouteFailureCause','ROUTE_FAILURE_CAUSES','classifyRouteFailure','causeOfReason'];
const classifier=compile(workerNames.map(n=>decl(worker,n)).join('\n'));
const capNames=['WINDOW_MS','START_TARGET','MIN_TARGET','SAFETY_CEILING','LAG_SHRINK_MS','cpuReason','decideTarget','decideCore','answering','windowFor','gpuWindow'];
const exact=capNames.map(n=>{let s=decl(cap,n);return ['windowFor','gpuWindow'].includes(n)&&!s.startsWith('export ')?'export '+s:s}).join('\n');
const routeOf=r=>r.reason.match(/^model (.*?)(?:: |$)/)[1];
const routeA='groq/openai/gpt-oss-120b',routeB='auto/best-coding';
const aRows=sourceRows.filter(r=>routeOf(r)===routeA),bRows=sourceRows.filter(r=>routeOf(r)===routeB);
assert.equal(sourceRows.length,57);assert.equal(aRows.length+bRows.length,57);
const db=sourceRows.find(r=>/database pool had no free connection/.test(r.reason));
const provider=sourceRows.filter(r=>/^model .*: model call failed \[provider availability\]/.test(r.reason));
const submit=sourceRows.filter(r=>r.outcome==='SUBMITTED');assert.equal(provider.length,51);assert.equal(submit.length,2);
const knownContent=sourceRows.filter(r=>r.outcome==='FAILED_RETRYABLE');assert.equal(knownContent.length,3);assert(db);
const plain=w=>({ok:w.ok,content:w.content,transient:w.transient});
async function read(rows,route,when,pressure={db:false,lagMs:5,cpu:.1},waiting=100,gpuCalls={ok:0,failed:0}) {
  const disk=new DatabaseSync(':memory:');disk.exec('CREATE TABLE bin_events(id INTEGER PRIMARY KEY, at TEXT, outcome TEXT, reason TEXT, event_type TEXT)');
  for(const r of rows)disk.prepare('INSERT INTO bin_events(at,outcome,reason,event_type) VALUES (?,?,?,?)').run(r.at,r.outcome,r.reason,r.event_type||'FREE_LANE_ITEM');
  let reads=0;const f=compile(exact,{getDb:()=>({all:async(sql,params)=>{reads++;return disk.prepare(sql).all(...params)}}),BRAIN_UNAVAILABLE:classifier.BRAIN_UNAVAILABLE,causeOfReason:classifier.causeOfReason,runpodCallWindow:()=>gpuCalls});
  const window=await f.windowFor(route,when);const decision=f.decideTarget({target:16,active:16,waiting,window,pressure});
  const gpuWindow=f.gpuWindow(window);
  disk.close();return {window,decision,answering:f.answering(window),reads,gpuWindow};
}
function expected(rows,route,when) {
  const within=rows.filter(r=>r.event_type!=='OTHER'&&routeOf(r)===route&&Date.parse(r.at)>=when-180000&&Date.parse(r.at)<=when);
  return {ok:within.filter(r=>r.outcome==='SUBMITTED').length,content:within.filter(r=>r.outcome==='FAILED_RETRYABLE').length,
    transient:within.filter(r=>r.outcome==='RELEASED_TRANSIENT').length,
    providerTransient:within.filter(r=>r.outcome==='RELEASED_TRANSIENT'&&/^model .*: model call failed \[provider availability\]/.test(r.reason)).length,
    databaseTransient:within.filter(r=>r.outcome==='RELEASED_TRANSIENT'&&/database pool had no free connection/.test(r.reason)).length};
}
const when=Date.parse('2026-12-27T05:19:08Z');
const fixture=(i,route,outcome,why='',type='FREE_LANE_ITEM')=>({at:new Date(when-1000-i*100).toISOString(),outcome,reason:'model '+route+(why?': '+why:''),event_type:type});
const whyOf=r=>r.reason.slice(r.reason.indexOf(': ')+2);
const localProvider=provider.filter(r=>routeOf(r)===routeA);
const accepted=Array.from({length:2},(_,i)=>fixture(i,routeA,'SUBMITTED'));
const unknownWhy='no readable source among the selected source candidates; no route transport failure observed';
const rest=(why)=>Array.from({length:4},(_,i)=>fixture(i+2,routeA,'RELEASED_TRANSIENT',why));
const neg=[...accepted,...rest(unknownWhy)];
const dbBurst=[...accepted,...rest(whyOf(db))];
const pBurst=[...accepted,...localProvider.slice(0,4).map((r,i)=>fixture(i+2,routeA,'RELEASED_TRANSIENT',whyOf(r)))];
const mixed=[...accepted,fixture(3,routeA,'RELEASED_TRANSIENT',whyOf(localProvider[0])),fixture(4,routeA,'RELEASED_TRANSIENT',whyOf(db)),fixture(5,routeA,'RELEASED_TRANSIENT',unknownWhy),fixture(6,routeA,'RELEASED_TRANSIENT','source said "model call failed [provider availability]" but no model call was recorded')];
const recover=[...Array.from({length:8},(_,i)=>fixture(i,routeA,'SUBMITTED')),fixture(8,routeA,'RELEASED_TRANSIENT',whyOf(localProvider[1])),fixture(9,routeA,'RELEASED_TRANSIENT',unknownWhy)];
(async()=>{
 const chronological=[],isolated=[],controls=[];
 for(const r of sourceRows) {
   const at=Date.parse(r.at),route=routeOf(r),prefix=sourceRows.filter(x=>Date.parse(x.at)<=at),want=expected(prefix,route,at);
   const got=await read(prefix,route,at);assert.equal(got.reads,1);assert.deepEqual(plain(got.window),plain(want));
   if(mode==='green')assert.deepEqual(got.window,want);
   chronological.push({at,route,...got});
   const one=await read([r],route,at);const oneWant=expected([r],route,at);assert.deepEqual(plain(one.window),plain(oneWant));
   if(mode==='green')assert.deepEqual(one.window,oneWant);
   isolated.push({at,route,...one});
 }
 const attributed=isolated.reduce((a,c)=>{a.provider+=c.window.providerTransient??c.window.transient;a.database+=c.window.databaseTransient??0;a.transient+=c.window.transient;a.ok+=c.window.ok;a.content+=c.window.content;return a;},{provider:0,database:0,transient:0,ok:0,content:0});
 assert.deepEqual(attributed,mode==='green'?{provider:51,database:1,transient:52,ok:2,content:3}:{provider:52,database:0,transient:52,ok:2,content:3});
 const scenarios=[
  ['controlled unaffected provider overload',pBurst,routeA,{},[8,8],/provider overloaded/,/provider overloaded/],
  ['controlled database failure burst using actual reason',dbBurst,routeA,{},[8,8],/provider overloaded/,/shrinking on database failure/],
  ['controlled unattributed handbacks',neg,routeA,{},[8,16],/provider overloaded/,/holding without attributing/],
  ['controlled mixed causes (embedded text not a call)',mixed,routeA,{},[8,8],/provider overloaded/,/1 provider availability, 1 database, 2 other/],
  ['controlled live database saturation',neg,routeA,{pressure:{db:true,lagMs:5,cpu:.1}},[8,8],/database saturated/,/database saturated/],
  ['controlled no demand',neg,routeA,{waiting:0},[8,8],/provider overloaded/,/shrinking unused capacity/],
  ['controlled recovered route',recover,routeA,{},[32,32],/useful research waiting/,/useful research waiting/],
  ['controlled actual GPU call counter unaffected',dbBurst,routeA,{gpuCalls:{ok:7,failed:2}},[8,8],/provider overloaded/,/shrinking on database failure/],
  ['controlled other-route wildcard and prefix exclusion',[fixture(0,'other_route','SUBMITTED'),fixture(1,'otherXroute','RELEASED_TRANSIENT',whyOf(localProvider[0])),fixture(2,'other_route:free','RELEASED_TRANSIENT',whyOf(localProvider[1])),fixture(3,'other_route','RELEASED_TRANSIENT',whyOf(localProvider[2])),fixture(4,'other_route','RELEASED_TRANSIENT',whyOf(localProvider[3]),'OTHER')],'other_route',{},[8,32],/provider overloaded/,/useful research waiting/],
  ['controlled future timestamps excluded',[fixture(0,routeA,'SUBMITTED'),{...fixture(1,routeA,'RELEASED_TRANSIENT',whyOf(localProvider[0])),at:new Date(when+1).toISOString()}],routeA,{},[32,32],/useful research waiting/,/useful research waiting/],
 ];
 for(const [name,rows,route,opt,targets,redReason,greenReason] of scenarios) {
   const o=await read(rows,route,when,opt.pressure,opt.waiting,opt.gpuCalls);
   assert.equal(o.reads,1);assert.equal(o.decision.target,targets[mode==='green'?1:0]);assert.match(o.decision.reason,mode==='green'?greenReason:redReason);
   if(name.includes('GPU call counter'))assert.deepEqual(o.gpuWindow,{ok:7,content:0,transient:2});
   if(name.includes('wildcard'))assert.deepEqual(plain(o.window),{ok:1,content:0,transient:mode==='green'?1:3});
   if(name.includes('future'))assert.equal(o.window.transient,mode==='green'?0:1);
   controls.push({name,...o});
 }
 console.log(JSON.stringify({mode,capSha:hash(cap),workerSha:hash(worker),sourceRows:sourceRows.length,attributed,chronological,isolated,controls},null,2));
})().catch(e=>{console.error(e);process.exitCode=1});
