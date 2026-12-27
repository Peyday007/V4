'use strict';
// Replay the exact ask -> meteredIo -> adapter implementation. Only fetch,
// non-executed unrelated IO, and a monotonic test clock are controlled.
// Historical extraction replies/metadata are real; actual prompts were not logged.
const fs = require('node:fs');
const crypto = require('node:crypto');
const vm = require('node:vm');
const ts = require('typescript');
const assert = require('node:assert/strict');
const [workerPath, lanePath, tracePath, expected] = process.argv.slice(2);
if (!workerPath || !lanePath || !tracePath || !['legacy','canonical','attributed'].includes(expected)) throw Error('args: worker.ts lane.ts trace.json legacy|canonical|attributed');
const worker = fs.readFileSync(workerPath,'utf8'), lane = fs.readFileSync(lanePath,'utf8');
const realSource=fs.readFileSync(tracePath,'utf8');
assert.equal(crypto.createHash('sha256').update(realSource).digest('hex'),'0efb49e2e46818ca4478ca0bdd163656ee4320b09335139860d626d95299c0e8');
const real=JSON.parse(realSource);
const hash=src=>crypto.createHash('sha1').update('blob '+Buffer.byteLength(src)+'\0').update(src).digest('hex');
const pins={legacy:['6ae2e8a5735f0bc57ae4323aec362ab2b17bc6e6','423d0dce20bdd1e8cfbd3e353a0d4841e630e95c'],canonical:['96288d830f85a6ccaa22052864544372b2ace0b7','be0060a03e74c700eb7900bd287b580321b968ca'],attributed:['b54b5cc349ef5f076950dcb3b4d8e6e1a93dbdb3','ab7522d7a99ffcadbacfbe49e0b5ecc6b019ab1f']};
if (pins[expected]) assert.deepEqual([hash(worker),hash(lane)],pins[expected]);
function pick(src,names) {
  const ast=ts.createSourceFile('source.ts',src,ts.ScriptTarget.Latest,true);
  return names.map(name=>{
    const found=ast.statements.filter(n=>n.name?.text===name || n.declarationList?.declarations.some(d=>d.name?.text===name));
    assert.equal(found.length,1,name);return found[0].getText(ast);
  }).join('\n');
}
const laneSrc=pick(lane,['FREE_WINDOW_TOKENS','MIN_ANSWER_TOKENS','fitMaxTokens','windowTokens','openAiCompleter','httpCompleter']);
const workerSrc=pick(worker,['SYSTEM','BRAIN_UNAVAILABLE','PROVIDER_BUSY','ROUTE_FAILURE_CAUSES','GPU_SLOT_DOWN_PREFIX','GPU_DOWN_WINDOW_MS','MAX_STANDING_COMPLETION_TRACE','closingBracket','asAnswer','lastJsonValue','firstJson','replyShape','noJsonRepair','boundedCompletionMetadata','classifyRouteFailure','redactSecrets','gpuDown','causeOfReason','modelCallFailure','providerOwnCause','ask','meteredIo','standingAskOptions','askFor']);
const transpile=ts.transpileModule(laneSrc+'\n'+workerSrc,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});
assert.equal(transpile.diagnostics?.length,0);
const model='groq/openai/gpt-oss-120b', phase='standing claims extraction';
const original='CONTROLLED test prompt; complete brief and claim schema. '+('SOURCE 1 [S1.1] Example only, retain scoped citation. SOURCE 2 [S2.1] Separate example. '.repeat(245));
const healthy={status:200,text:'{"claims":[{"source":1,"sentences":[1]}]}',finishReason:'stop',completionTokens:21};
const empty={status:200,text:'',finishReason:'length',completionTokens:4096};
const plainEmpty={...empty,finishReason:'stop'};
const clone=v=>JSON.parse(JSON.stringify(v));
function projectedTrace(trace) { return trace.calls.map(({phase,askAttempt,result,metadata,itemCallOrdinal})=>({phase,askAttempt,result,...(metadata?{metadata}:{}),itemCallOrdinal})); }
async function run(label,responses,{route=model,requestPhase=phase,json=false,custom=null,throwObserver=false,prompt=original}={}) {
  let now=0,requests=[],why=[],unusedIo=()=>{throw Error('unexpected IO')};
  const sandbox={exports:{},process:{env:{BRAIN_CHEAP_LLM_WINDOW_TOKENS:'8000'}},performance:{now:()=>now},Date,Response,AbortSignal,Buffer,
    // These dependencies only service the explicit non-GPU test branch.
    isRunpodSlot:(one)=>one.startsWith('runpod/'),routeRunpod:unusedIo,runpodPaused:unusedIo,runpodCallWindow:unusedIo,
    concreteReportedModel:v=>typeof v==='string'&&/^[A-Za-z0-9][A-Za-z0-9._:/-]{0,159}$/.test(v)&&!/^auto(?:\/|$)/i.test(v)?v:undefined,
    utf8Bytes:v=>Buffer.byteLength(typeof v==='string'?v:JSON.stringify(v)),markErrorOrigin:unusedIo,
    fetch:async (_url,request)=>{
      const reply=responses[requests.length];assert.ok(reply,label+': too many requests');
      const parsed=JSON.parse(request.body);requests.push({format:parsed.response_format?.type??'plain',maxTokens:parsed.max_tokens,prompt:parsed.messages[1].content});
      now+=11;
      if(reply.throw) throw Error(reply.throw);
      return reply.status===200 ? Response.json({choices:[{message:{content:reply.text},finish_reason:reply.finishReason}],usage:{completion_tokens:reply.completionTokens}}) : new Response(null,{status:reply.status});
    }
  };
  vm.createContext(sandbox);vm.runInContext(transpile.outputText+'\nthis.api={ask,httpCompleter,meteredIo,standingAskOptions,askFor};',sandbox);
  const api=sandbox.api;
  const ctx={config:{url:'http://unused.invalid',key:null,models:[route],dailyBudget:1,timeoutMs:1000},route,usage:{modelCalls:0,networkBytesOut:0,networkBytesIn:0},why:''};
  const io=api.meteredIo(ctx.usage,{completer:custom??api.httpCompleter,fetchSource:unusedIo,search:unusedIo});
  ctx.completer=io.completer;
  const options={...api.standingAskOptions(ctx,requestPhase),json};
  if (throwObserver) options.onStandingAttempt=()=>{throw Error('controlled observer');};
  const answer=await api.askFor(ctx,prompt,options);
  return clone({label,answer,why:ctx.why,modelCalls:ctx.usage.modelCalls,trace:ctx.standingCompletion??null,requests:requests.map(r=>({...r,promptPreserved:r.prompt.startsWith(prompt),prompt:undefined})),wireCount:requests.length});
}
function checkTrace(result,modeRows) {
  assert.equal(result.trace.calls.length,modeRows.length);
  for (let i=0;i<modeRows.length;i++){
    const entry=result.trace.calls[i],want=modeRows[i];assert.equal(entry.requestedFormat,want.mode);
    assert.equal(entry.elapsedMs,11*want.requests.length);
    assert.deepEqual(entry.openAiRequests,want.requests.map(r=>({responseFormat:r.format,maxTokens:r.maxTokens??8000,status:r.status,elapsedMs:11})));
  }
}
const req=(format,status)=>({format,status}), mode=(mode,...requests)=>({mode,requests});
(async()=>{
  let legacyFacts=0;const cases=[], failures=[];
  const add=async(label,responses,opts,verify,attribution)=>{
    const r=await run(label,responses,opts);verify(r);
    try { attribution(r); r.attributionPass=true; }catch(e){r.attributionPass=false;failures.push({label,error:e.message});}
    cases.push(r);
  };
  for(const row of real){
    const m=JSON.parse(row.measures),c=m.standingCompletion.calls.filter(v=>v.phase===phase);
    assert.equal(c.length,2);assert.ok(c.every(v=>v.result==='empty'&&v.metadata.finishReason==='length'));
    assert.ok(c.every(v=>v.requestedFormat===undefined&&v.openAiRequests===undefined));legacyFacts++;
    const replies=c.map(v=>({status:200,text:'',finishReason:v.metadata.finishReason,completionTokens:v.metadata.completionTokens}));
    await add('actual extraction metadata gen '+m.standingProducerRoute.leaseGeneration,replies,{},r=>{
      assert.equal(r.answer,null);assert.equal(r.wireCount,2);assert.equal(r.modelCalls,2);assert.ok(r.requests.every(v=>v.promptPreserved));
      assert.deepEqual(projectedTrace(r.trace).map(({itemCallOrdinal,...v})=>v),c.map(({itemCallOrdinal,...v})=>v));
      assert.deepEqual(r.requests.map(v=>v.format),expected==='legacy'?['plain','plain']:['plain','json_object']);
    },r=>checkTrace(r,[mode('plain',req('plain',200)),mode('json_strict',req('json_object',200))]));
  }
  for(const status of [400,422]){
    await add('strict format refusal '+status,[empty,{status}],{},r=>{assert.equal(r.answer,null);assert.equal(r.wireCount,2);assert.equal(r.modelCalls,2);},r=>checkTrace(r,[mode('plain',req('plain',200)),mode('json_strict',req('json_object',status))]));
    await add('ordinary format fallback '+status,[{status},healthy],{json:true},r=>{assert.ok(r.answer);assert.equal(r.wireCount,2);assert.equal(r.modelCalls,1);},r=>checkTrace(r,[mode('json_preferred',req('json_object',status),req('plain',200))]));
  }
  await add('strict successful controlled result',[empty,healthy],{},r=>{assert.ok(r.answer);assert.equal(r.wireCount,2);assert.ok(r.requests.every(v=>v.promptPreserved));},r=>checkTrace(r,[mode('plain',req('plain',200)),mode('json_strict',req('json_object',200))]));
  await add('strict rejected transport',[empty,{throw:'fetch failed'}],{},r=>{assert.equal(r.answer,null);assert.equal(r.wireCount,2);},r=>checkTrace(r,[mode('plain',req('plain',200)),mode('json_strict',req('json_object',null))]));
  await add('different route',[empty,healthy],{route:'another/model'},r=>{assert.ok(r.answer);assert.deepEqual(r.requests.map(v=>v.format),['plain','plain']);},r=>checkTrace(r,[mode('plain',req('plain',200)),mode('plain',req('plain',200))]));
  await add('discovery unaffected',[empty,healthy],{requestPhase:'standing source discovery'},r=>{assert.ok(r.answer);assert.deepEqual(r.requests.map(v=>v.format),['plain','plain']);},r=>checkTrace(r,[mode('plain',req('plain',200)),mode('plain',req('plain',200))]));
  await add('ordinary empty stop unaffected',[plainEmpty,healthy],{},r=>{assert.ok(r.answer);assert.deepEqual(r.requests.map(v=>v.format),['plain','plain']);},r=>checkTrace(r,[mode('plain',req('plain',200)),mode('plain',req('plain',200))]));
  await add('missing adapter callback',[],{custom:async()=>healthy.text},r=>{assert.ok(r.answer);assert.equal(r.modelCalls,1);},r=>{assert.equal(r.trace.calls[0].requestedFormat,'plain');assert.equal(r.trace.calls[0].openAiRequests,undefined);assert.equal(r.trace.calls[0].openAiTraceIncomplete,undefined);});
  const good={responseFormat:'plain',status:200,maxTokens:8000,elapsedMs:11};
  for(const [label,vals] of [['malformed callback',[{...good,status:0}]],['overflow callbacks',[good,good,good]],['negative time',[{...good,elapsedMs:-1}]],['nonfinite budget',[{...good,maxTokens:Infinity}]]]){
    await add(label,[],{custom:async(_c,_m,_s,_p,opts)=>{for(const v of vals)opts.onOpenAiRequest?.(v);return healthy.text;}},r=>assert.ok(r.answer),r=>{assert.equal(r.trace.calls[0].openAiRequests,undefined);assert.equal(r.trace.calls[0].openAiTraceIncomplete,true);});
  }
  await add('observer throws without changing result',[healthy],{throwObserver:true},r=>{assert.ok(r.answer);assert.equal(r.wireCount,1);},r=>assert.equal(r.trace,null));
  const output={sourcePins:[hash(worker),hash(lane)],actualRows:legacyFacts,recordedActualExtractionReplies:legacyFacts*2,historicalRequestFormatAndElapsed:'NOT_RECORDED',checks:cases.length,attributionPass:cases.filter(x=>x.attributionPass).length,failures,cases};
  console.log(JSON.stringify(output,null,2));
  if(expected==='attributed' && failures.length) process.exitCode=1;
  if(expected==='canonical' && failures.length) process.exitCode=1; // expected red
})().catch(e=>{console.error(e.stack);process.exitCode=2;});
