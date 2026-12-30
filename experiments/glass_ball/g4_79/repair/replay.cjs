'use strict';
// Replay captured completion metadata through exact ask and submitWithRepair.
// Responses/IO and route-failure classification inputs are controlled, not a market rerun.
const fs=require('node:fs'),assert=require('node:assert/strict'),ts=require(process.env.TYPESCRIPT_MODULE||'typescript');
const [workerPath,summaryPath]=process.argv.slice(2),obs=JSON.parse(fs.readFileSync(__dirname+'/observations.json','utf8'));
const source=fs.readFileSync(workerPath,'utf8'),ast=ts.createSourceFile('worker.ts',source,ts.ScriptTarget.Latest,true);
const names=['submitWithRepair','askFor','ask','standingAskOptions','boundedCompletionMetadata','firstJson','replyShape','noJsonRepair','lastJsonValue','asAnswer','closingBracket','modelCallFailure','providerOwnCause','causeOfReason'];
const constants=['SYSTEM','MAX_STANDING_COMPLETION_TRACE','BRAIN_UNAVAILABLE','GPU_SLOT_DOWN_PREFIX'];
const selected=ast.statements.filter(x=>(ts.isFunctionDeclaration(x)&&names.includes(x.name?.text))||(ts.isVariableStatement(x)&&x.declarationList.declarations.some(d=>constants.includes(d.name.getText(ast))))).map(x=>x.getText(ast).replace(/^export /,''));
const code=selected.join('\n')+'\nreturn {ask,submitWithRepair,standingAskOptions};';
const tr=ts.transpileModule(code,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});assert.equal(tr.diagnostics.length,0);
const summaryText=fs.readFileSync(summaryPath,'utf8'),summaryAst=ts.createSourceFile('summary.ts',summaryText,ts.ScriptTarget.Latest,true);
const summaryFn=summaryAst.statements.filter(x=>(ts.isFunctionDeclaration(x)&&x.name?.text==='standingCompletionSummary')||(ts.isVariableStatement(x)&&x.declarationList.declarations.some(d=>d.name.getText(summaryAst)==='throwCategories'))).map(x=>x.getText(summaryAst).replace(/^export /,'')).join('\n');
const summary=new Function(ts.transpileModule(summaryFn+'\nreturn standingCompletionSummary;', {compilerOptions:{target:ts.ScriptTarget.ES2022}}).outputText)();
const pref='groq/openai/gpt-oss-120b';let checks=0,failed=[];
function check(label,actual,expected){checks++;try{assert.deepEqual(actual,expected)}catch(e){failed.push({label,actual,expected})}}
function fixture(responses,kind='DROPPED',standing=true){
 const calls=[],submits=[],ctx={route:pref,why:'',config:{},worker:{model:pref},usage:{modelCalls:0}};
 ctx.completer=async(_cfg,_model,_sys,prompt,options)=>{ctx.usage.modelCalls++;calls.push({prompt,strictJson:options.strictJson??false,json:options.json??false});const r=responses[calls.length-1];if(!r)throw Error('unexpected extra request');if(r.metadata)options.onCompletionMetadata?.(r.metadata);if(r.error)throw Error(r.error);return r.text};
 const possible=['provider availability','task routing','broken GPU','configuration','other'];
 const api=new Function('submitDroppingRefusedClaims','gpuDown','classifyRouteFailure','redactSecrets','ROUTE_FAILURE_CAUSES',tr.outputText)(
  async(_ctx,_tool,args)=>{submits.push(args);if(kind==='REFUSED'&&submits.length===1)throw Error('controlled tool refusal')},()=>false,
  msg=>/timeout|HTTP 429/i.test(msg)?'provider availability':'other',s=>s,possible);
 const opts=standing?{...api.standingAskOptions(ctx,'standing claims extraction'),standingSourceCount:2}:undefined;
 const initial=kind==='DROPPED'?{claims:[]}:{claims:[{claim:'original source-bound',source:1,sentences:[2]}]};
 return {ctx,calls,submits,initial:()=>api.ask(ctx.completer,ctx.config,pref,'ORIGINAL SOURCES / ORIGINAL GATE / initial',()=>{},opts),run:()=>api.submitWithRepair(ctx,'brain_submit_claims',initial,()=> 'ORIGINAL SOURCES / ORIGINAL GATE / refused repair',a=>a.claims.length?a:null,()=>'ORIGINAL SOURCES / ORIGINAL GATE / dropped repair',opts)};
}
(async()=>{
 for(const repair of ['DROPPED','REFUSED']){
  for(const msg of ['cheap lane HTTP 413 oversized request','cheap lane timeout after 180000ms','cheap lane HTTP 429']){
   const f=fixture([{error:msg},{error:msg}],repair);check(repair+' '+msg+' false',await f.run(),false);
   check(repair+' '+msg+' one request',f.calls.length,1);
   check(repair+' '+msg+' phase + repair',f.ctx.standingCompletion?.calls?.map(x=>[x.phase,x.repairKind,x.sourceCount,x.result]),[['standing claims extraction',repair,2,'thrown']]);
  }
  const ok=fixture([{text:'{"claims":[{"claim":"corrected","source":1,"sentences":[2]}]}'}],repair);
  check(repair+' success',await ok.run(),true);check(repair+' succeeds one ask',ok.calls.length,1);
  check(repair+' submitted unchanged source refs',ok.submits.at(-1),{claims:[{claim:'corrected',source:1,sentences:[2]}]});
  check(repair+' trace summary',summary(ok.ctx.standingCompletion)?.calls?.map(x=>[x.repairKind,x.sourceCount,x.result]),[[repair,2,'nonempty']]);
 }
 const empty=obs.events.flatMap(e=>e.completion.calls).filter(c=>c.phase==='standing claims extraction'&&c.result==='empty'&&c.metadata?.finishReason==='length'&&c.metadata.maxTokens===8000&&c.metadata.completionTokens===4096);
 check('exact captured empty cohort',empty.length,29);
 for(const [i,c] of empty.entries()){
   // Preserve captured numerical fields; simulate the same empty observation on an
   // extraction repair. The original repair prompts/repair call histories are absent.
   const meta={...c.metadata,wireResponseFormat:'plain'};const f=fixture([{text:'',metadata:meta},{text:'',metadata:{...meta,wireResponseFormat:'json_object'}}],i%2?'DROPPED':'REFUSED');
   check('captured metadata '+i+' fail-closed',await f.run(),false);
   check('captured metadata '+i+' two bounded asks',f.calls.length,2);
   check('captured metadata '+i+' strict JSON on second ask',f.calls[1]?.strictJson,true);
   check('captured metadata '+i+' original sources kept',f.calls[1]?.prompt.includes('ORIGINAL SOURCES / ORIGINAL GATE'),true);
   check('captured metadata '+i+' trace count',f.ctx.standingCompletion?.total,2);
 }
 const fresh=JSON.parse(fs.readFileSync(__dirname+'/../fresh-observations.json','utf8'));
 const pairs=fresh.events.filter(e=>e.completion.calls.length===3);
 check('fresh actual matched empty length pairs',pairs.length,5);
 for(const e of pairs){
   const [first,second]=e.completion.calls.slice(1);
   for(const repair of ['INITIAL','DROPPED','REFUSED']){
     const f=fixture([{text:'',metadata:first.metadata},{text:'',metadata:second.metadata}],repair==='INITIAL'?'DROPPED':repair);
     check(e.id+' '+repair+' remains fail closed',repair==='INITIAL'?await f.initial():await f.run(),repair==='INITIAL'?null:false);
     check(e.id+' '+repair+' two logical calls',f.calls.length,2);
     check(e.id+' '+repair+' configured strict retry',f.calls[1]?.strictJson,true);
     check(e.id+' '+repair+' source/gate preserved',f.calls[1]?.prompt.includes('ORIGINAL SOURCES / ORIGINAL GATE'),true);
     check(e.id+' '+repair+' latest one-cited-claim partial limit preserved',f.calls[1]?.prompt.includes('at most ONE claim')&&f.calls[1]?.prompt.includes('not proof that omitted claims'),true);
   }
 }
 for(const e of fresh.events)check('fresh actual summary '+e.id,summary(e.completion),e.completion);
 for(const e of obs.events)check('actual legacy summary '+e.id,summary(e.completion),e.completion);
 const ordinary=fixture([{error:'cheap lane timeout'},{error:'cheap lane timeout'}],'DROPPED',false);check('ordinary bounded failure unchanged',await ordinary.run(),false);check('ordinary two original attempts',ordinary.calls.length,2);check('ordinary no standing trace',ordinary.ctx.standingCompletion,undefined);
 const raw={total:1,calls:[{phase:'standing claims extraction',askAttempt:1,result:'empty',itemCallOrdinal:1,repairKind:'private raw text'}]};
 check('invalid repair kind refuses whole trace',summary(raw),undefined);raw.calls[0].repairKind='DROPPED';raw.calls[0].phase='standing source discovery';check('repair flag only extraction',summary(raw),undefined);
 const wiring=ast.statements.find(x=>ts.isFunctionDeclaration(x)&&x.name?.text==='fragment').getText(ast);check('actual fragment passes same extraction options to repair',/const extractionOptions = standing[\s\S]*?askFor\(ctx, prompt, extractionOptions\)[\s\S]*?extractionOptions,\s*\);/.test(wiring),true);
 console.log(JSON.stringify({checks,passed:checks-failed.length,failed,capturedLengthEmpties:empty.length,actualLegacyRows:obs.events.length},null,2));process.exitCode=failed.length?1:0;
})().catch(e=>{console.error(e);process.exitCode=1});
