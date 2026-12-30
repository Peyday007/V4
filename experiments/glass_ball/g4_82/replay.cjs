'use strict';
// Native worker AST replay. Only external model, source, tool and GPU-window IO are controlled.
// Aggregate observations establish failure class/frequency, not unavailable raw prompts or timings.
const fs=require('node:fs'),assert=require('node:assert/strict'),crypto=require('node:crypto'),ts=require(process.env.TYPESCRIPT_MODULE||'typescript');
const [path]=process.argv.slice(2),source=fs.readFileSync(path,'utf8'),ast=ts.createSourceFile('worker.ts',source,ts.ScriptTarget.Latest,true);
const names=['ask','askFor','verify','submitWithRepair','boundedCompletionMetadata','firstJson','replyShape','noJsonRepair','lastJsonValue','asAnswer','closingBracket','modelCallFailure','providerOwnCause','causeOfReason','classifyRouteFailure','redactSecrets','classifyItemFailure','refundsFailure','refundedReleasesSoFar','notTheAnswer','verdictsOf','verdictMissReason','takeWave','schemaForModel'];
const constants=['SYSTEM','MAX_STANDING_COMPLETION_TRACE','BRAIN_UNAVAILABLE','LEASE_LOST','GPU_SLOT_DOWN_PREFIX','ROUTE_FAILURE_CAUSES','PROVIDER_BUSY','PROVIDER_OUTAGE_CAUSES','MAX_REFUNDED_RELEASES','PAGE_READ_CHARS'];
const selected=ast.statements.filter(x=>(ts.isFunctionDeclaration(x)&&names.includes(x.name?.text))||(ts.isVariableStatement(x)&&x.declarationList.declarations.some(d=>constants.includes(d.name.getText(ast))))).map(x=>x.getText(ast).replace(/^export /,''));
assert.equal(selected.length,names.length+constants.length);
const options={target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS};
const full=ts.transpileModule(source,{compilerOptions:options,reportDiagnostics:true});assert.equal(full.diagnostics.length,0);assert.equal(ast.parseDiagnostics.length,0);
const tr=ts.transpileModule(selected.join('\n')+'\nreturn {ask,askFor,verify,classifyItemFailure,refundsFailure,refundedReleasesSoFar,notTheAnswer,providerOwnCause};',{compilerOptions:options,reportDiagnostics:true});assert.equal(tr.diagnostics.length,0);
const fn=new Function('submitDroppingRefusedClaims','gpuDown','findTool','pageSentences','complete','redactCredentials',tr.outputText);
const idA='fixture-A',idB='fixture-B';const claims=[{claimId:idA,claim:'Control A',evidenceExcerpt:'fixture source A',sourceUrl:'https://example.test/a'},{claimId:idB,claim:'Control B',evidenceExcerpt:'fixture source B',sourceUrl:'https://example.test/b'}];
const assignment={claimsToVerify:claims,fragment:{question:'CONTROLLED verification',geography:'fixture market',requiredEvidence:['fixture demand']}};
const valid={verdicts:[{claim_id:idA,verdict:'SUPPORTED',scope_basis:'fixture A'},{claim_id:idB,verdict:'UNSUPPORTED',scope_basis:'fixture B'}],sufficiency:'INSUFFICIENT',missing_lanes:['fixture demand']};
const good={text:JSON.stringify(valid)},blank={text:''},drop={text:'{"verdicts":[]}'},pref='groq/openai/gpt-oss-120b';
function fixture(responses,kind='INITIAL',workType='RESEARCH_VERIFY',down=false){
 const calls=[],submits=[],completions=[],fetches=[];
 const ctx={route:pref,why:'',claimed:{workType,leaseGeneration:11,attemptNumber:2},config:{},worker:{model:pref}};
 ctx.completer=async(_cfg,model,_sys,prompt,options)=>{calls.push({model,prompt,json:options.json??false,strictJson:options.strictJson??false});const r=responses[calls.length-1];assert.ok(r,'unexpected extra request');if(r.error)throw Error(r.error);return r.text;};
 ctx.fetchSource=async url=>{fetches.push(url);return {readable:true,text:'fixture source '+url.split('/').at(-1)}};
 const api=fn(async(_ctx,tool,args)=>{submits.push({tool,args});if(kind==='REFUSED'&&submits.length===1)throw Error('controlled tool refusal');},()=>down,()=>({inputSchema:{properties:{verdicts:{type:'array'},sufficiency:{type:'string'},missing_lanes:{type:'array'}},required:['verdicts','sufficiency','missing_lanes']}}),(text)=>[text],async(_ctx,msg)=>{completions.push(msg)},s=>s);
 return {ctx,calls,submits,completions,fetches,api,run:()=>api.verify(ctx,assignment),ask:(opts={})=>api.askFor(ctx,'ORIGINAL VERIFY PROMPT',opts),failure:()=>api.classifyItemFailure({ok:false,why:ctx.why,workType,touched:false,webSearchRefusing:false,searchStarved:false})};
}
let checks=0,failed=[],pairs=[];
function check(label,actual,expected){checks++;try{assert.deepEqual(actual,expected)}catch(e){failed.push({label,actual,expected})}}
function preserves(label,f,i=1){const p=f.calls[i]?.prompt??'';check(label+' prompt retains original sources & IDs & scope',[idA,idB,'fixture source a','fixture source b','fixture market','missing_lanes'].every(s=>p.includes(s)),true);}
function safeRelease(label,f){const fail=f.failure();check(label+' provider',fail.providerFailure,true);check(label+' transient',fail.transient,true);check(label+' refund beyond ordinary limit',f.api.refundsFailure({...fail,strikes:6,releasesSoFar:f.api.refundedReleasesSoFar(f.ctx.claimed)}),true);check(label+' not answer',f.api.notTheAnswer('fixture: '+f.ctx.why),true);}
(async()=>{
 const observations=JSON.parse(fs.readFileSync(__dirname+'/observations.json','utf8'));
 check('actual run cancelled',observations.runtime.conclusion,'cancelled');check('actual no artefacts',observations.artifacts.total_count,0);
 check('actual provider count captured',observations.rows.find(r=>r.line===797).text.includes('350 ×'),true);check('actual empty counts captured',observations.rows.find(r=>r.line===798).text.includes('121 ×')&&observations.rows.find(r=>r.line===799).text.includes('80 ×'),true);
 for(const c of [{e:'cheap lane HTTP 429'},{e:'cheap lane HTTP 503'},{e:'cheap lane timeout after 180000ms'},{e:'cheap lane ECONNRESET'},{e:'cheap lane HTTP 503',down:true}]){
   for(const phase of ['INITIAL','DROPPED','REFUSED']){
     const initial=phase==='DROPPED'?[drop]:phase==='REFUSED'?[good]:[];
     const f=fixture([...initial,{error:c.e},{error:c.e}],phase,'RESEARCH_VERIFY',c.down),label=phase+' '+c.e+' gpu='+!!c.down;
     check(label+' not accepted',await f.run(),false);check(label+' one outage request',f.calls.length,initial.length+1);check(label+' no false completion',f.completions.length,0);check(label+' no accepted submit',f.submits.length,phase==='REFUSED'?1:0);safeRelease(label,f);
     check(label+' same source reads',f.fetches,claims.map(c=>c.sourceUrl));preserves(label,f,initial.length);
     pairs.push({label,modelRequests:f.calls.length,accepted:false,providerRefund:f.failure().providerFailure});
   }
 }
 for(const c of [{e:'cheap lane HTTP 401'},{e:'cheap lane HTTP 404'},{e:'cheap lane HTTP 413'},{e:'cheap lane HTTP 401',down:true}]){
   const f=fixture([{error:c.e},good],'INITIAL','RESEARCH_VERIFY',c.down),label='negative '+c.e+' gpu='+!!c.down;
   check(label+' retains second attempt',await f.run(),true);check(label+' asks twice',f.calls.length,2);check(label+' complete valid controlled verdicts',f.submits[0].args,valid);check(label+' completed once',f.completions.length,1);check(label+' not outage',f.api.providerOwnCause(f.ctx.why)==='provider availability',false);
 }
 for(const phase of ['INITIAL','DROPPED','REFUSED']){
   const init=phase==='DROPPED'?[drop]:phase==='REFUSED'?[good]:[];
   const f=fixture([...init,blank,good],phase);
   check(phase+' empty corrected',await f.run(),true);check(phase+' bounded two asks',f.calls.length,init.length+2);
   check(phase+' targeted revision',f.calls.at(-1).prompt!==f.calls.at(-2).prompt,true);check(phase+' original unchanged prefix',f.calls.at(-1).prompt.startsWith(f.calls.at(-2).prompt),true);
   check(phase+' whole-packet instruction',f.calls.at(-1).prompt.includes('Include every requested claim_id')&&f.calls.at(-1).prompt.includes('do not omit a claim'),true);
   preserves(phase,f,init.length+1);check(phase+' submits unchanged controlled verdicts',f.submits.at(-1).args,valid);check(phase+' one completion',f.completions.length,1);
   const miss=fixture([...init,blank,blank],phase);check(phase+' both blank fail-closed',await miss.run(),false);check(phase+' blank not provider',miss.failure().providerFailure,false);check(phase+' blank transient',miss.failure().transient,true);check(phase+' blank no completion',miss.completions.length,0);
   pairs.push({label:phase+' blank',modelRequests:f.calls.length,acceptedControlled:true,secondIdentical:f.calls.at(-1).prompt===f.calls.at(-2).prompt});
 }
 const first=fixture([good]);check('first valid unchanged',await first.run(),true);check('first valid one call',first.calls.length,1);check('first valid unchanged payload',first.submits[0].args,valid);preserves('first',first,0);
 const cutoff=fixture([{text:'{"verdicts":['},good]);check('cutoff retained repair',await cutoff.run(),true);check('cutoff original message',cutoff.calls[1].prompt.includes('cut off inside its JSON'),true);check('cutoff payload',cutoff.submits[0].args,valid);
 for(const type of ['RESEARCH_FRAGMENT','RESEARCH_AUDIT','RESEARCH_SYNTHESIZE']){
   const f=fixture([{error:'cheap lane HTTP 503'},{error:'cheap lane HTTP 503'}],'INITIAL',type);
   check(type+' no change result',await f.ask(),null);check(type+' unchanged retry',f.calls.length,2);
   const e=fixture([blank,blank],'INITIAL',type);check(type+' blank no change',await e.ask(),null);check(type+' blank prompt unchanged',e.calls[0].prompt,e.calls[1].prompt);
 }
 const standing=fixture([{error:'cheap lane HTTP 503'}],'INITIAL','RESEARCH_FRAGMENT');check('standing producer early unchanged',await standing.ask({standingResearchPhase:'standing source discovery'}),null);check('standing producer one call',standing.calls.length,1);
 // Adverse immediate-recovery control: new route releases rather than claiming an answer.
 const recovering=fixture([{error:'cheap lane HTTP 503'},good]);const immediate=await recovering.run();check('immediate recovery explicitly deferred',immediate,false);check('one request then release',recovering.calls.length,1);safeRelease('recovery',recovering);
 const later=fixture([good]);check('later controlled opportunity not lost',await later.run(),true);check('later identity and prompt retained',later.calls[0].prompt,recovering.calls[0].prompt);check('later payload unchanged',later.submits[0].args,valid);
 console.log(JSON.stringify({sourceSha256:crypto.createHash('sha256').update(source).digest('hex'),checks,passed:checks-failed.length,failed,pairs,limitations:'Actual aggregate reason cohorts; controlled provider statuses, prompts, responses, source and tool IO. No physical provider calls, genuine verifier outcome, price, queue latency, or native full integration typecheck.'},null,2));process.exitCode=failed.length?1:0;
})().catch(e=>{console.error(e);process.exitCode=1});
