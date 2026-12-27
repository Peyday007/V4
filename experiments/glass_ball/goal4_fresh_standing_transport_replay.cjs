// Exact-source controlled virtual-deadline replay; no network, model or real delay.
const fs=require('node:fs'),assert=require('node:assert/strict'),crypto=require('node:crypto');
const ts=require(process.env.TYPESCRIPT_MODULE||'typescript');
const [file,mode,traceFile,generation]=process.argv.slice(2),s=fs.readFileSync(file,'utf8');
const blob=crypto.createHash('sha1').update('blob '+Buffer.byteLength(s)+'\0').update(s).digest('hex');
const base='7c98e649cb1e5ca0ecce729f908e0c1555df2d7f',proposed='d212e38a66d4c50b500a316f5e75be474daeb349';
assert([base,proposed].includes(blob));
const trace0=JSON.parse(fs.readFileSync(traceFile,'utf8')), trace=trace0.observed??trace0;
const seen=generation ? trace.rows.find(x=>x.generation===Number(generation)) : trace.rows.find(x=>x.category==='TIMEOUT'&&x.line.includes('request chars 43255'));assert(seen);
const actual=seen.line.match(/request chars (\d+); requested output tokens (\d+); transport deadline (\d+)ms; elapsed (\d+)ms/).slice(1).map(Number);
if(generation){assert.equal(trace.run,52072521279);assert.equal(trace.job,161010385565);assert.equal(trace.producer,'wki_061d073349934ca38b33');assert.deepEqual(actual,seen.dimensions);assert.equal(actual[1],8000);assert.equal(actual[2],30000);assert(seen.routeLine.includes(trace.producer));assert(seen.line.includes('model '+seen.route.selected+':'));assert(seen.line.endsWith('('+seen.phase+')'));}else{assert.deepEqual(actual,[43255,8000,30000,30002]);assert.deepEqual(trace.counts,{HTTP_429:6,TIMEOUT:13});}
const ast=ts.createSourceFile(file,s,ts.ScriptTarget.Latest,true);assert.equal(ast.parseDiagnostics.length,0);
const fn=n=>{const a=ast.statements.find(x=>ts.isFunctionDeclaration(x)&&x.name?.text===n);assert(a,n);return a.getText(ast).replace(/^export\s+/,'');};
const v=n=>{const a=ast.statements.find(x=>ts.isVariableStatement(x)&&x.declarationList.declarations.some(d=>d.name.getText(ast)===n));assert(a,n);return a.getText(ast).replace(/^export\s+/,'');};
const worker=fn('takeOneWith'),start=worker.indexOf('const providerIo = systemCommercial ?'),end=worker.indexOf('  // Who actually answered',start);assert(start>0&&end>start);
const body=worker.slice(start,end);
const code=[
 ...['SYSTEM','GPU_SLOT_DOWN_PREFIX','BRAIN_UNAVAILABLE','PROVIDER_BUSY','ROUTE_FAILURE_CAUSES'].map(v),
 ...['ask','firstJson','systemCommercialFreeLaneRoute','modelCallFailure','providerOwnCause','classifyRouteFailure','redactSecrets','causeOfReason'].map(fn),
 `function call(config, input, one, checkSystemGrant) {
  const systemCommercial=true, sourceIo={fetchSource(){throw Error('no IO')},search(){throw Error('no IO')}};
  ${body}
  return providerIo.completer;
 }
 return {ask,call,SYSTEM};`
].join('\n');
const transpile=ts.transpileModule(code,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.None},reportDiagnostics:true});
assert(!transpile.diagnostics.some(x=>x.category===ts.DiagnosticCategory.Error));
const runtime=new Function('isRunpodSlot','gpuDown','performance',transpile.outputText)(x=>x==='gpu',()=>false,{now:()=>0});
const actualRoute=seen.route?.selected??'free', actualPhase=seen.phase??'standing claims extraction';
const config={url:'https://free.invalid/v1',key:'controlled',models:[actualRoute],timeoutMs:actual[2],runpod:{url:'https://gpu.invalid/v1'},fallbackModel:'gpu'};
const prompt='X'.repeat(actual[0]-runtime.SYSTEM.length);
async function go(virtualMs,{error=null,type='RESEARCH_FRAGMENT',grant=true,route=actualRoute,phase=actualPhase}={}) {
 const calls=[], failures=[];let grants=0;
 const completer=runtime.call(config,{completer:async(c,m,sys,p,o)=>{
   calls.push({timeoutMs:c.timeoutMs,model:m,runpod:c.runpod,fallbackModel:c.fallbackModel,requestChars:sys.length+p.length,maxTokens:o.maxTokens});
   assert.equal(c.key,config.key);assert.equal(c.url,config.url);assert.equal(c.runpod,null);assert.equal(c.fallbackModel,null);
   if(error)throw Error(error);
   if(virtualMs>c.timeoutMs)throw Error('The operation was aborted due to timeout');
   return JSON.stringify({claims:[{claim:'controlled reply, not actual market evidence'}]});
 }},{workType:type},async()=>{grants++;if(!grant)throw Error('controlled grant lost');});
 const result=await runtime.ask(completer,config,route,prompt,x=>failures.push(x),{standingResearchPhase:phase});
 return {virtualMs,route,grants,calls,failures,result};
}
(async()=>{
 const delayed=await go(45000), immediate=await go(10000), timeout=await go(200000), rate=await go(0,{error:'cheap lane HTTP 429'}), size=await go(0,{error:'cheap lane HTTP 413'}), nonfragment=await go(45000,{type:'RESEARCH_VERIFY'}), denied=await go(0,{grant:false}), wrong=await go(0,{route:'gpu'});
 for(const x of [delayed,immediate,timeout,rate,size,nonfragment]) {assert.equal(x.calls.length,1);assert.equal(x.calls[0].requestChars,actual[0]);assert.equal(x.calls[0].maxTokens,actual[1]);}
 assert(immediate.result);assert(!timeout.result);assert(!rate.result);assert(!size.result);assert(!nonfragment.result);assert.equal(nonfragment.calls[0].timeoutMs,actual[2]);assert.equal(denied.calls.length,0);assert.equal(wrong.calls.length,0);
 assert.deepEqual(immediate.result,{claims:[{claim:'controlled reply, not actual market evidence'}]});
 if(mode==='red'){assert.equal(delayed.result,null);assert.equal(delayed.calls[0].timeoutMs,30000);assert(delayed.failures[0].includes('transport deadline 30000ms'));}
 if(mode==='green'){assert.deepEqual(delayed.result,immediate.result,'existing intended caller deadline lost in transport adapter');assert.equal(delayed.calls[0].timeoutMs,180000);assert.equal(timeout.calls[0].timeoutMs,180000);assert(timeout.failures[0].includes('transport deadline 180000ms'));}
 console.log(JSON.stringify({blob,mode,actualObserved:seen,actualDimensions:actual,controlledOnly:true,delayed,immediate,timeout,rate,size,nonfragment,denied,wrong},null,2));
})().catch(e=>{console.error(e);process.exitCode=1});
