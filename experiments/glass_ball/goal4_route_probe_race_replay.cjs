const fs=require('node:fs'),assert=require('node:assert/strict'),crypto=require('node:crypto');
const ts=require(process.env.TYPESCRIPT_MODULE||'typescript');
const [workerPath,mode,receiptPath]=process.argv.slice(2),s=fs.readFileSync(workerPath,'utf8');
const rows=JSON.parse(fs.readFileSync(receiptPath,'utf8')).observed.rows;
const model='groq/openai/gpt-oss-120b',alternate='auto/best-coding',prefix='model '+model+': ';
const seed=rows.filter(r=>r.reason===prefix+'model call failed [provider availability]: cheap lane HTTP 429').slice(0,3);
assert.deepEqual(seed.map(r=>r.at),['2026-12-14T19:43:42.954Z','2026-12-14T19:50:04.473Z','2026-12-14T20:01:03.606Z']);
const start=Date.parse(seed.at(-1).at),due=start+5*60_000,green=mode==='green';assert(green||mode==='red');
const ast=ts.createSourceFile(workerPath,s,ts.ScriptTarget.Latest,true);
const decl=name=>{const a=ast.statements.find(n=>n.name?.text===name||n.declarationList?.declarations.some(d=>d.name?.text===name));assert(a,name);return a.getText()};
const names=['BRAIN_UNAVAILABLE','PROVIDER_BUSY','isFailing','RouteFailureCause','ROUTE_FAILURE_CAUSES','classifyRouteFailure','causeOfReason','ROUTE_FAILURE_LIMIT','ROUTE_REPROBE_MS','routeHealth','ROUTE_WINDOW_MS','ROUTE_WINDOW_MAX','routeWindow','routeRestored','routeWindowFailing','noteRouteCall','routeHold','takeRouteProbe','recordRouteOutcome'];
if(ast.statements.some(x=>x.name?.text==='directPayloadTooLarge'))names.push('directPayloadTooLarge');
const take=decl('takeOneWith'),i=take.indexOf("    // Only an item that passed every filter spends a held route's re-probe slot."),j=take.indexOf('    return admitted;',i);
assert(i>=0&&j>i);
const body=take.slice(i,j)+'    return admitted;';assert(body.includes('takeRouteProbe('));
const extracted=names.map(decl).join('\n')+`
export function runFinal(p, calls) {
 const {admitted,defaultRoute,route,isFragment,pairProbe}=p;
 const fragmentSlot={held:false}, item={work_type:'RESEARCH_FRAGMENT'};
 let fragmentsInFlight=0;
 const standingFragmentOpportunity={active:()=>p.roomHeld===true};
 const fragmentAdmissible=()=>p.room!==false;
 const fragmentSearchRoom=()=>0;
 const systemCommercial=true;
 const SEARCH_CANNOT_FEED='search cannot feed';
 const refuse=(reason,witness,route)=>{calls.push({reason,witness,route});return {ok:false,reason}};
 const takePairProbe=(model,workType)=>calls.push({pair:model,workType});
 const observe=(decision,route)=>calls.push({decision,route,fragmentReserved:fragmentSlot.held,count:fragmentsInFlight});
 ${body}
}
`;
const transpiled=ts.transpileModule(extracted,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022},reportDiagnostics:true});assert.equal(transpiled.diagnostics.filter(x=>x.category===ts.DiagnosticCategory.Error).length,0);
function gate({health=true,route=model,now=due}={}) {
 const fakeDate=class extends Date {static now(){return now}};
 const ex={}; new Function('exports','Date',transpiled.outputText)(ex,fakeDate);
 if(health)for(const x of seed) ex.recordRouteOutcome(route,{ok:false,why:x.reason.slice(prefix.length)},Date.parse(x.at));
 return {ex,now};
}
function admit(g,route=model,defaultRoute=route,opts={}) {
 const calls=[];let result=g.ex.runFinal({admitted:{ok:true},route,defaultRoute,isFragment:true,pairProbe:true,...opts},calls);return {ok:result.ok,calls};
}
const cases=[];
{
 const g=gate();const seen=[g.ex.routeHold(model,due),g.ex.routeHold(model,due)];assert.deepEqual(seen,[null,null]);
 const a=admit(g),b=admit(g);assert.equal(a.ok,true);assert.equal(b.ok,!green);
 assert(g.ex.routeHold(model,due));if(green){assert(!b.calls.some(c=>c.pair||c.fragmentReserved));assert.equal(b.calls[0].witness,'ROUTE_HELD_OR_COOLING');}
 cases.push({name:'actual three 429s, two prechecked concurrent admissions at due cutoff',seen,a,b});
}
{
 const g=gate({route:alternate});const a=admit(g,alternate,model,{isFragment:false}),b=admit(g,alternate,model,{isFragment:false});
 assert.equal(a.ok,true);assert.equal(b.ok,!green);assert.equal(Boolean(g.ex.routeHold(alternate,due)),green);assert.equal(g.ex.routeHold(model,due),null);
 cases.push({name:'selected alternate owns probe (controlled generic independent role)',a,b});
}
{
 const g=gate({health:false});const a=admit(g),b=admit(g);assert(a.ok&&b.ok);assert.equal(g.ex.routeHold(model,due),null);cases.push({name:'healthy route still accepts both',a,b});
}
for(const opts of [{room:false},{roomHeld:true},{admitted:{ok:false}}]){
 const g=gate();const a=admit(g,model,model,opts),b=admit(g);assert(!a.ok&&b.ok);assert(g.ex.routeHold(model,due));cases.push({name:'refused before probe '+JSON.stringify(opts),a,b});
}
{
 const g=gate({now:start+1});const a=admit(g);assert.equal(a.ok,!green);assert(g.ex.routeHold(model,start+1));cases.push({name:'route became held while eligibility awaited',a});
}
{
 const g=gate();assert(admit(g).ok);assert(g.ex.routeHold(model,due));assert.equal(g.ex.routeHold(model,due+5*60_000),null);
 cases.push({name:'normal five-minute due interval preserved'});
}
console.log(JSON.stringify({mode,sha256:crypto.createHash('sha256').update(s).digest('hex'),seed,due:new Date(due).toISOString(),cases},null,2));
