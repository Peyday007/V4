'use strict';
// Execute exact canonical/combined producer and reporter declarations with
// controlled adapter outcomes; archived production rows remain cause-unknown.
// No network, new provider calls, or authenticated actual-route inference.
const fs=require('node:fs'),assert=require('node:assert/strict'),ts=require(process.env.TYPESCRIPT_MODULE||'typescript');
const [before,after,obsPath]=process.argv.slice(2);
const obs=JSON.parse(fs.readFileSync(obsPath,'utf8'));
let checks=0; const failures=[];
function eq(label,a,b){checks++;try{assert.deepEqual(a,b)}catch{failures.push({label,actual:a,expected:b})}}
function src(path,names,output,args,values) {
 const ast=ts.createSourceFile(path,fs.readFileSync(path,'utf8'),ts.ScriptTarget.Latest,true);
 const selected=ast.statements.filter(x=>(ts.isFunctionDeclaration(x)&&names.includes(x.name?.text))||
  (ts.isVariableStatement(x)&&x.declarationList.declarations.some(d=>names.includes(d.name.getText(ast)))));
 assert.equal(selected.length,names.length);
 const tr=ts.transpileModule(selected.map(x=>x.getText(ast).replace(/^export /,'')).join('\n')+'\nreturn '+output,
  {compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});
 assert.equal(tr.diagnostics.length,0);
 return new Function(...args,tr.outputText)(...values);
}
const worker=['ask','boundedCompletionMetadata','firstJson','replyShape','noJsonRepair','lastJsonValue','asAnswer','closingBracket','modelCallFailure','providerOwnCause','causeOfReason','classifyRouteFailure','redactSecrets','SYSTEM','BRAIN_UNAVAILABLE','PROVIDER_BUSY','GPU_SLOT_DOWN_PREFIX','ROUTE_FAILURE_CAUSES'];
const summary=['standingCompletionSummary','throwCategories'];
const loadSummary=root=>src(root+'/scripts/standing-completion-summary.ts',summary,'standingCompletionSummary',[],[]);
const loadAsk=(root,down)=>src(root+'/server/services/freeLane/worker.ts',worker,'ask',['gpuDown'],[()=>down]);
const baseline=loadSummary(before),combined=loadSummary(after);
const phase='standing claims extraction',prompt='Original scope, source and schema';
const oldRows=obs.events.filter(e=>e.safe.completion);
for (const e of oldRows) {
 const archived=e.safe.completion;
 eq(e.id+' old summary canonical',baseline(archived),archived);
 eq(e.id+' old summary composed',combined(archived),archived);
 eq(e.id+' no invented throw cause',combined(archived)?.calls.some(c=>c.result==='thrown'&&c.failure!==undefined),false);
}
const safeTrace=(failure,result='thrown')=>({total:1,calls:[{phase,askAttempt:1,itemCallOrdinal:1,result,failure}]});
const allowed=['credentials','task routing','broken GPU','provider availability','database','unclassified'];
for(const c of allowed){
 for(const status of [399,400,401,413,429,500,599,600,403.5,'401',undefined]){
  const expected={category:c,...(Number.isInteger(status)&&status>=400&&status<=599?{httpStatus:status}:{})};
  const raw=safeTrace({category:c,httpStatus:status,message:'private-controlled-sentinel',token:'private-controlled-sentinel'});
  eq('allowlisted reporter '+c+' '+status,combined(raw).calls[0].failure,expected);
  eq('baseline diagnostic parity '+c+' '+status,combined(raw),baseline(raw));
 }
 for(const result of ['empty','nonempty'])eq('no synthetic failure on '+result+' '+c,combined(safeTrace({category:c,httpStatus:401},result)).calls[0].failure,undefined);
}
for(const failure of [undefined,null,{},'credentials',{category:'private-controlled-sentinel'},{category:'Credentials',httpStatus:401},{category:['credentials'],httpStatus:401}]){
 eq('untrusted failure removed '+JSON.stringify(failure),combined(safeTrace(failure)).calls[0].failure,undefined);
 eq('untrusted failure canonical parity '+JSON.stringify(failure),combined(safeTrace(failure)),baseline(safeTrace(failure)));
}
const requestCases=[
 ['cheap lane HTTP 401 Bearer private-controlled-sentinel',false,'credentials',401,2],
 ['cheap lane HTTP 403 private-controlled-sentinel',false,'credentials',403,2],
 ['cheap lane HTTP 404 missing model',false,'task routing',404,2],
 ['cheap lane HTTP 413 request too large',false,'unclassified',413,1],
 ['cheap lane HTTP 429 overloaded',false,'provider availability',429,1],
 ['cheap lane HTTP 503 overloaded',false,'provider availability',503,1],
 ['cheap lane timeout',false,'provider availability',undefined,1],
 ['runpod HTTP 500',false,'broken GPU',undefined,2],
 ['database pool had no free connection',false,'database',undefined,2],
 ['private-controlled-sentinel',false,'unclassified',undefined,2],
 ['cheap lane HTTP 401 Bearer private-controlled-sentinel',true,'credentials',401,2],
 ['cheap lane HTTP 404 missing model',true,'task routing',404,2],
 ['cheap lane HTTP 429 overloaded',true,'provider availability',429,1],
 ['cheap lane HTTP 599 overloaded',false,'provider availability',599,1],
 ];
async function run(root,scenario,telemetryThrows=false,ordinary=false){
 const [message,down]=scenario;const ask=loadAsk(root,down);
 const attempts=[],fails=[],wire=[];
 const reply=await ask(async(_cfg,_model,_sys,actualPrompt,opts)=>{
   wire.push({actualPrompt,maxTokens:opts.maxTokens,json:opts.json??false,strictJson:opts.strictJson??false});
   throw Error(message);
  },{},'groq/openai/gpt-oss-120b',prompt,r=>fails.push(r),ordinary?{}:{
   standingResearchPhase:phase,standingSourceCount:2,standingRepairKind:'DROPPED',
   onStandingAttempt:a=>{attempts.push(a);if(telemetryThrows)throw Error('observer failure')}
 });
 return {reply,attempts,wire,fails};
}
(async()=>{
 for(const scenario of requestCases){
  const [message,down,category,httpStatus,calls]=scenario,label=message.split(' ').slice(0,4).join(' ')+' '+down;
  const [b,a]=await Promise.all([run(before,scenario),run(after,scenario)]);
  eq(label+' native request/decision unchanged',[a.wire,a.fails,a.reply],[b.wire,b.fails,b.reply]);
  eq(label+' bounded calls',a.wire.length,calls);
  const failure={category,...(httpStatus===undefined?{}:{httpStatus})};
  eq(label+' exact producer failure',a.attempts.map(x=>x.failure),Array(calls).fill(failure));
  eq(label+' preserves native diagnostic',a.attempts.map(x=>x.failure),b.attempts.map(x=>x.failure));
  eq(label+' bounded new fields',a.attempts.every(x=>Number.isSafeInteger(x.elapsedMs)&&x.elapsedMs>=0&&x.inputCharacters>=prompt.length&&x.sourceCount===2&&x.repairKind==='DROPPED'),true);
  const trace={total:a.attempts.length,calls:a.attempts.map((x,i)=>({...x,itemCallOrdinal:i+1}))};
  const sanitized=combined(trace);
  eq(label+' reporter producer parity',sanitized.calls.map(x=>x.failure),Array(calls).fill(failure));
  eq(label+' no raw error in trace',JSON.stringify(sanitized).includes('private-controlled-sentinel'),false);
  const busted=await run(after,scenario,true);
  eq(label+' telemetry failure cannot alter work',[busted.wire,busted.fails,busted.reply],[a.wire,a.fails,a.reply]);
  const ordinaryBefore=await run(before,scenario,false,true),ordinaryAfter=await run(after,scenario,false,true);
  eq(label+' ordinary request and decisions unchanged',ordinaryAfter,ordinaryBefore);
 }
 console.log(JSON.stringify({checks,passed:checks-failures.length,failures,actualArchivedRows:oldRows.length,controlledProviderCases:requestCases.length,limitation:'Actual 2075 event still has two unclassified-in-archive throws; nothing here imputes cause or proves improved real throughput.'},null,2));
 process.exitCode=failures.length?1:0;
})().catch(e=>{console.error(e);process.exitCode=2});
