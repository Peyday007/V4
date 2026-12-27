const fs=require('node:fs'), assert=require('node:assert/strict'), crypto=require('node:crypto');
const ts=require(process.env.TYPESCRIPT_MODULE||'typescript');
const [workerPath,lanePath,stepPath,mode,receiptPath]=process.argv.slice(2);
const worker=fs.readFileSync(workerPath,'utf8'),lane=fs.readFileSync(lanePath,'utf8'),step=fs.readFileSync(stepPath,'utf8'),receipt=JSON.parse(fs.readFileSync(receiptPath,'utf8'));
const hash=s=>crypto.createHash('sha256').update(s).digest('hex');
const gitHash=s=>crypto.createHash('sha1').update('blob '+Buffer.byteLength(s)+'\0').update(s).digest('hex');
assert.equal(gitHash(lane),receipt.laneBlob);
const observed=receipt.observed.find(x=>x.includes('[NO_JSON]'));
assert(observed.includes('attempt 2/2')&&observed.includes('gen')===false);
const actual=observed.slice(observed.indexOf('free lane ('));
assert(receipt.observed.some(x=>x.includes('item generation 9')));
assert(receipt.observed.some(x=>x.includes('4 stored, 0 accepted')));
assert(['red','green'].includes(mode));
const green=mode==='green',ast=(path,s)=>ts.createSourceFile(path,s,ts.ScriptTarget.Latest,true);
const w=ast(workerPath,worker),l=ast(lanePath,lane),st=ast(stepPath,step);
const lookup=(a,name)=>a.statements.find(n=>n.name?.text===name||n.declarationList?.declarations.some(d=>d.name?.text===name));
const decl=(a,name)=>{const n=lookup(a,name);assert(n,name);return n.getText()};
const names=['SYSTEM','closingBracket','asAnswer','lastJsonValue','firstJson','replyShape','noJsonRepair','ask','BRAIN_UNAVAILABLE','PROVIDER_BUSY','classifyRouteFailure','ROUTE_FAILURE_CAUSES','causeOfReason','redactSecrets','gpuDown','GPU_DOWN_WINDOW_MS','providerOwnCause','GPU_SLOT_DOWN_PREFIX','modelCallFailure','LEASE_LOST','INDEPENDENCE_LOST','itemFailureClass','chargedFailureDetail','classifyItemFailure','PROVIDER_OUTAGE_CAUSES','MAX_REFUNDED_RELEASES','refundedReleasesSoFar','refundsFailure','meteredIo','askFor'];
for(const name of ['MAX_STANDING_COMPLETION_TRACE','boundedCompletionMetadata','standingAskOptions'])if(lookup(w,name))names.push(name);
const native=names.map(n=>decl(w,n)).join('\n')+'\n'+['FREE_WINDOW_TOKENS','MIN_ANSWER_TOKENS','fitMaxTokens','windowTokens','openAiCompleter'].map(n=>decl(l,n)).join('\n');
let measure;
function visit(n){if(ts.isCallExpression(n)&&n.expression.getText()==='recordBinEvent'&&n.arguments[0]&&ts.isObjectLiteralExpression(n.arguments[0])){const obj=n.arguments[0],ev=obj.properties.find(p=>p.name?.getText()==='eventType');if(ev?.initializer?.getText()==="'FREE_LANE_ITEM'")measure=obj.properties.find(p=>p.name?.getText()==='measures')?.initializer?.getText();}ts.forEachChild(n,visit);}
visit(w);assert(measure);
const modeled=`
const isRunpodSlot=()=>false,runpodPaused=()=>false,runpodCallWindow=()=>({failed:0,ok:0});
const concreteReportedModel=()=>undefined;
const utf8Bytes=(s)=>typeof s==='string'?Buffer.byteLength(s):Buffer.byteLength(JSON.stringify(s));
${native}
exports.api={ask,askFor,meteredIo,openAiCompleter,chargedFailureDetail,classifyItemFailure,refundedReleasesSoFar,refundsFailure,
 phase:(ctx,phase)=>typeof standingAskOptions==='function'?standingAskOptions(ctx,phase):{standingResearchPhase:phase},
 measures:(ctx)=>{const used=ctx.usage,servedBy=new Set(),reportedModels=new Set(),standingProducerRoute=null,one={};return ${measure};}};
`;
const tr=ts.transpileModule(modeled,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022},reportDiagnostics:true});
assert.equal(tr.diagnostics.filter(x=>x.category===ts.DiagnosticCategory.Error).length,0);
const phase='standing claims extraction',discover='standing source discovery',model='groq/openai/gpt-oss-120b';
const cfg={url:'http://no-network.invalid',key:null,models:[model],dailyBudget:1,timeoutMs:1000};
const results=[];
function setup(script,{adapter=false}={}){
 const seen=[],net=[],ex={};
 const fakeFetch=async(url,opts)=>{
   assert.equal(url,cfg.url+'/chat/completions');
   const next=script[net.length];assert(next,'unexpected call');
   net.push(JSON.parse(opts.body));
   if(next.error)throw Error(next.error);
   return {ok:!next.status,status:next.status??200,headers:{get:()=>null},json:async()=>({choices:[{message:{content:next.text},finish_reason:next.finish}],usage:next.tokens===undefined?{}:{completion_tokens:next.tokens}})};
 };
 new Function('exports','fetch','Buffer',tr.outputText)(ex,fakeFetch,Buffer);
 const a=ex.api, usage={modelCalls:0,networkBytesIn:0,networkBytesOut:0};
 let i=0;
 const transport=async(c,m,s,p,o)=>{
   seen.push({timeout:c.timeoutMs,requested:o.maxTokens,json:o.json??false,callback:!!o.onCompletionMetadata,promptHash:hash(p)});
   if(adapter)return a.openAiCompleter(c,m,s,p,o);
   const next=script[i++]??{text:'{"ok":true}'};
   for(const meta of next.meta??[])o.onCompletionMetadata?.(meta);
   if(next.error)throw Error(next.error);
   return next.text;
 };
 const io=a.meteredIo(usage,{completer:transport,fetchSource:()=>{throw Error('no source')},search:()=>{throw Error('no search')}});
 const ctx={worker:{model},config:cfg,completer:io.completer,usage,why:'initial'};
 return {a,ctx,seen,net};
}
const meta=(maxTokens,finishReason,completionTokens)=>({maxTokens,finishReason,completionTokens});
const row=(phase,askAttempt,result,itemCallOrdinal,metadata)=>({phase,askAttempt,result,itemCallOrdinal,...(metadata?{metadata}:{})});
function report(name,g,answer,expected,extra={}){
 const ms=g.a.measures(g.ctx);
 assert.equal(g.ctx.usage.modelCalls,g.seen.length);
 assert.equal(Boolean(ms.standingCompletion),green&&expected.length>0);
 if(green&&expected.length){assert.deepEqual(ms.standingCompletion.calls,expected.slice(0,12));assert.equal(ms.standingCompletion.total,expected.length);}
 results.push({name,answer,why:g.ctx.why,used:g.ctx.usage,asks:g.seen.map(({callback,...rest})=>rest),transportRequests:g.net.map(r=>({max_tokens:r.max_tokens,reasoning_effort:r.reasoning_effort})),trace:ms.standingCompletion??null,...extra});
}
(async()=>{
 // Actual final zero-character reply, prior empty is controlled; no runtime metadata in receipt.
 {
 const g=setup([{text:''},{text:''}]);const ans=await g.a.askFor(g.ctx,'controlled',g.a.phase(g.ctx,phase));
 assert.equal(ans,null);assert.equal(g.seen.length,2);assert.equal(g.seen[0].promptHash,g.seen[1].promptHash);
 const detail=g.a.chargedFailureDetail(model,'RESEARCH_FRAGMENT',g.ctx.why);assert.equal(detail,actual);
 const failure=g.a.classifyItemFailure({ok:false,why:g.ctx.why,workType:'RESEARCH_FRAGMENT',touched:false,webSearchRefusing:false,searchStarved:false});
 const releases=g.a.refundedReleasesSoFar({leaseGeneration:9,attemptNumber:2});
 assert.equal(releases,7);assert.equal(failure.providerFailure,false);assert.equal(g.a.refundsFailure({...failure,releasesSoFar:releases,strikes:1}),false);
 report('real terminal empty reply replay, earlier reply controlled',g,ans,[row(phase,1,'empty',1),row(phase,2,'empty',2)],{detail,failure,releases});
 }
 // Two additional real terminal symptoms from the read-only trace. Their phase,
 // prior response and strike counters are not observed; controlled prehistory
 // demonstrates the same refund behavior without claiming exact hidden state.
 for(const [idx,gen] of [[2,1],[4,2]]){
   const actualEvent=receipt.trace[idx],routeEvent=receipt.trace[idx+1];
   assert(actualEvent.includes('RELEASED_TRANSIENT')&&actualEvent.endsWith('no JSON in a 0-character reply: empty'));
   assert(routeEvent.includes('"leaseGeneration":'+gen)&&routeEvent.includes('PREFERRED_CHECKER_UNFIT'));
   const g=setup([{text:''},{text:''}]);const ans=await g.a.askFor(g.ctx,'controlled',g.a.phase(g.ctx,phase));
   assert.equal(ans,null);assert(actualEvent.endsWith(g.ctx.why));
   const f=g.a.classifyItemFailure({ok:false,why:g.ctx.why,workType:'RESEARCH_FRAGMENT',touched:false,webSearchRefusing:false,searchStarved:false});
   assert.equal(f.providerFailure,false);
   assert.equal(g.a.refundsFailure({...f,strikes:gen,releasesSoFar:gen-1}),true);
   assert.equal(g.a.refundsFailure({...f,strikes:3,releasesSoFar:gen-1}),false);
   report('real successor generation '+gen+' final empty; controlled prior reply/strikes',g,ans,[row(phase,1,'empty',1),row(phase,2,'empty',2)],{observedOutcome:'RELEASED_TRANSIENT',controlledRefund:true});
 }
 // Exact real adapter code, synthetic HTTP body fixtures. No actual HTTP.
 {
 const g=setup([{text:'',finish:'length',tokens:1500},{text:'{"ok":true}',finish:'stop',tokens:12}],{adapter:true});
 const ans=await g.a.askFor(g.ctx,'controlled',g.a.phase(g.ctx,phase));assert.deepEqual(ans,{ok:true});
 assert.equal(g.net.length,2);const fit=g.net[0].max_tokens;assert(fit>0&&fit<8000);
 report('controlled adapter empty length then valid stop, fitted budget',g,ans,[row(phase,1,'empty',1,meta(fit,'length',1500)),row(phase,2,'nonempty',2,meta(fit,'stop',12))]);
 }
 {
 const g=setup([{text:'',meta:[meta(1500,'length',1500)]},{text:'',meta:[meta(1500,'stop',0)]}]);
 const ans=await g.a.askFor(g.ctx,'controlled',g.a.phase(g.ctx,phase));assert.equal(ans,null);
 report('two empty distinct metadata',g,ans,[row(phase,1,'empty',1,meta(1500,'length',1500)),row(phase,2,'empty',2,meta(1500,'stop',0))]);
 }
 {
 const g=setup([{text:'',meta:[meta(1500,'length',1500)]},{text:'{"ok":true}'}]);const ans=await g.a.askFor(g.ctx,'controlled',g.a.phase(g.ctx,phase));
 report('later callback absent, never inherits old budget',g,ans,[row(phase,1,'empty',1,meta(1500,'length',1500)),row(phase,2,'nonempty',2)]);
 }
 {
 const g=setup([{error:'cheap lane HTTP 429'}]);const ans=await g.a.askFor(g.ctx,'controlled',g.a.phase(g.ctx,discover));assert.equal(ans,null);assert.equal(g.seen.length,1);assert(g.ctx.why.includes('provider availability'));
 report('actual prior 429 failure class, no repeated outage call',g,ans,[row(discover,1,'thrown',1)]);
 }
 {
 const g=setup([{error:'cheap lane HTTP 413'}]);const ans=await g.a.askFor(g.ctx,'controlled',g.a.phase(g.ctx,discover));assert.equal(ans,null);assert.equal(g.seen.length,1);assert(g.ctx.why.includes('HTTP 413'));
 report('actual prior 413 failure class, no repeat of oversized call',g,ans,[row(discover,1,'thrown',1)]);
 }
 {
 const g=setup([{error:'unclassified error',meta:[meta(1500,'stop',12)]},{text:'{"ok":true}'}]);const ans=await g.a.askFor(g.ctx,'controlled',g.a.phase(g.ctx,phase));assert.deepEqual(ans,{ok:true});
 report('throw after callback stays thrown, next absent',g,ans,[row(phase,1,'thrown',1,meta(1500,'stop',12)),row(phase,2,'nonempty',2)]);
 }
 {
 const g=setup([{text:'{"ok":true}',meta:[{maxTokens:100,finishReason:'source secret',completionTokens:-1,raw:'unsafe'}]}]);const ans=await g.a.askFor(g.ctx,'controlled',g.a.phase(g.ctx,phase));
 report('invalid fields / raw content excluded',g,ans,[row(phase,1,'nonempty',1,{maxTokens:100})]);
 }
 {
 const g=setup([{text:'{"ok":true}',meta:[meta(1500,'stop',12),meta(1500,'length',1500)]}]);const ans=await g.a.askFor(g.ctx,'controlled',g.a.phase(g.ctx,phase));
 report('multiple callbacks ambiguous not conflated',g,ans,[row(phase,1,'nonempty',1)]);
 }
 {
 const g=setup([{text:'{"ok":true}',meta:[meta(1500,'stop',12)]}]);const ans=await g.a.askFor(g.ctx,'controlled');assert(!g.seen[0].callback);
 report('ordinary ask unchanged',g,ans,[]);
 }
 {
 const g=setup([{text:'{"ok":true}'},{text:'{"ok":true}'},{text:'{"ok":true}'}]);
 await g.a.ask(g.ctx.completer,cfg,model,'controlled',undefined,g.a.phase(g.ctx,discover));
 await g.a.askFor(g.ctx,'ordinary');
 const ans=await g.a.askFor(g.ctx,'controlled',g.a.phase(g.ctx,phase));
 report('exact direct discovery plus askFor extraction, item ordinals across untracked ordinary call',g,ans,[row(discover,1,'nonempty',1),row(phase,1,'nonempty',3)]);
 }
 {
 const g=setup([]),expected=[];let ans;
 for(let i=1;i<=14;i++){ans=await g.a.askFor(g.ctx,'controlled',g.a.phase(g.ctx,phase));expected.push(row(phase,1,'nonempty',i));}
 report('bounded 12-row trace with total count of 14',g,ans,expected);
 }
 // Project the actual stored measures through the exact protected trace formatter.
 const summary=lookup(st,'standingCompletionSummary');
 assert.equal(!!summary,green);
 let reportChecks=0;
 if(green){
   const src=decl(st,'standingCompletionSummary')+'\nexports.summary=standingCompletionSummary;';
   const js=ts.transpileModule(src,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022}}).outputText;
   const ex={};new Function('exports',js)(ex);
   for(const test of results.filter(r=>r.trace)){
     assert.deepEqual(ex.summary(test.trace),test.trace);reportChecks++;
   }
   const malicious={total:1,calls:[{...row(phase,1,'empty',1),raw:'secret',metadata:{maxTokens:1500,finishReason:'raw private data',completionTokens:-1,raw:'secret'}}]};
   assert.deepEqual(ex.summary(malicious),{total:1,calls:[row(phase,1,'empty',1,{maxTokens:1500})]});reportChecks++;
   for(const bad of [null,{total:1,calls:[]},{total:0,calls:[row(phase,1,'empty',1)]},{total:2,calls:[row(phase,1,'empty',1),row(phase,2,'empty',1)]},{total:1,calls:[row('raw private data',1,'empty',1)]}]){
     assert.equal(ex.summary(bad),undefined);reportChecks++;
   }
   assert(step.includes("arg(1) === 'full' && event.eventType === 'FREE_LANE_ITEM') {\n        const completion = standingCompletionSummary(event.measures['standingCompletion']);"));
 }else assert.equal(gitHash(step),'7d7865d635a29faa9b7682bbdaeb70918fe61f55');
 if(green)assert.equal((worker.match(/standing \? standingAskOptions\(ctx,/g)||[]).length,3);
 else assert.equal(gitHash(worker),receipt.workerBlob);
 console.log(JSON.stringify({mode,workerSHA256:hash(worker),laneSHA256:hash(lane),stepSHA256:hash(step),actualReceiptHash:hash(fs.readFileSync(receiptPath)),reportChecks,results},null,2));
})().catch(e=>{console.error(e);process.exit(1)});
