// Actual-source deterministic counterfactual. No live dependencies or network.
const fs=require('node:fs'), assert=require('node:assert/strict'), crypto=require('node:crypto');
const ts=require(process.env.TYPESCRIPT_MODULE||'typescript');
const [workerPath,discoverPath,mode,receiptPath]=process.argv.slice(2);
const observedJson=JSON.parse(fs.readFileSync(receiptPath,'utf8'));
const observed=observedJson.actual_read_only_observed??observedJson;
assert(observed.reason.includes('0 claim(s) offered')&& observed.recorded_failure_line.includes('FAILED_RETRYABLE'));
function read(path,allowed){
 const source=fs.readFileSync(path,'utf8');
 const hash=crypto.createHash('sha1').update('blob '+Buffer.byteLength(source)+'\0').update(source).digest('hex');
 assert(allowed.includes(hash),'require exact reviewed blob: '+hash);
 const ast=ts.createSourceFile(path,source,ts.ScriptTarget.Latest,true,ts.ScriptKind.TS);
 assert.equal(ast.parseDiagnostics.length,0);
 return {source,ast,hash};
}
const W=read(workerPath,['7c98e649cb1e5ca0ecce729f908e0c1555df2d7f','dee3859c21f33d184a28168d74bf77a17356a2ff','07428819e765941f20b29673b487259bd2fcaa14']);
const D=read(discoverPath,['c07899b7e08d8c65000710f351ab808a9d1e3c5d','6630bfe8eaa5877f064cf04930e41531c0d141a4']);
function fn(name){const n=W.ast.statements.find(n=>ts.isFunctionDeclaration(n)&&n.name?.text===name);assert(n,name);return n.getText(W.ast).replace(/^export\s+/,'');}
function decl(name){const n=W.ast.statements.find(n=>ts.isVariableStatement(n)&&n.declarationList.declarations.some(d=>d.name.getText(W.ast)===name));assert(n,name);return n.getText(W.ast).replace(/^export\s+/,'');}
const cls=fn('takeOneWith').match(/classifyItemFailure\(\{[\s\S]*?\n  \}\)/)?.[0];assert(cls);
const compiled=ts.transpileModule([
 ...(W.hash==='07428819e765941f20b29673b487259bd2fcaa14'?[fn('drainSourceWave')]:[]),
 ...['fragment','takeWave','listedClaims','classifyItemFailure','refundsFailure','meteredIo','discoverCandidates'].map(fn),decl('MAX_REFUNDED_RELEASES'),decl('BRAIN_UNAVAILABLE'),decl('PROVIDER_BUSY'),decl('PROVIDER_OUTAGE_CAUSES'),
 `function settle(ctx, ok) {
 const one=ctx.claimed, systemCommercial=one.projectId==='standing',held={touched:false};
 const classification=${cls};
 const refund=refundsFailure({...classification,strikes:1,releasesSoFar:0});
 return {searchOutage:classification.searchOutage,refund};
 } return {fragment,settle,meteredIo,discoverCandidates};`
].join('\n'),{compilerOptions:{target:ts.ScriptTarget.ES2022},reportDiagnostics:true});
assert(!compiled.diagnostics.some(d=>d.category===ts.DiagnosticCategory.Error));
const wiki='https://en.wikipedia.org/wiki/Controlled', web='https://example.invalid/page', final='https://example.invalid/redirected', remembered='https://remembered.invalid/page';
const bytes='A controlled diagnostic page, not real evidence. '.repeat(20);
const claim={claim:'controlled claim',source:1,sentences:[1],evidence_lane:'lane'};
const noEvidence={claims:[]};
async function workerCase(spec){
 let outside=spec.initial, queries=0, modelCalls=0, reads=0, observedCallbacks=0;
 const submitted=[],promptTexts=[];
 const m={
  SYSTEM_COMMERCIAL_PROJECT_ID:'standing', MAX_SOURCES:6,PAGE_READ_CHARS:7000,PARTIAL_EVIDENCE:'',
  guidanceBrief:()=>({}),rememberedUnreachableHosts:()=>[],ask:async()=>({urls:spec.remembered?[remembered]:[]}),providerOwnCause:()=>null,
  searchQueries:()=>['query a','query b'],subjectTerms:()=>new Set(),wantsAcademicSources:()=>false,readWithoutAnswerFor:()=>new Set(),
  candidateOrder:x=>x,isNavigationPage:()=>false,isRememberedUnreachable:()=>false,hostOf:u=>new URL(u).host,
  forgiveHost:()=>{},rememberUnreachable:()=>{},pageBearsOn:()=>true,
  schemaForModel:()=>({items:{properties:{claim:{},evidence_lane:{},source_url:{},evidence_excerpt:{},evidence_locator:{}}}}),
  pageSentences:()=>['A controlled diagnostic page.'],askFor:async(_ctx,prompt,opts)=>{
    modelCalls++; if(opts?.standingResearchPhase==='standing source discovery') return {urls:[]};
    promptTexts.push(prompt);outside=spec.later;return spec.good?{claims:[{...claim}]}:noEvidence;
  },laneFitFailure:()=>null,citedExcerpt:(_c,num)=>({url:num[0].url,excerpt:num[0].sentences[0],locator:'sentence 1'}),
  submitWithRepair:async(ctx,tool,value,_repair,finalize)=>{
    assert.equal(tool,'brain_submit_claims');const val=finalize(value);if(!val)return false;submitted.push(val);return true;
  },complete:async()=>{},droppedReason:()=>observed.reason,emptyListRepair:p=>p,rememberReadWithoutAnswer:()=>{},
  webSearchRefusing:()=>outside,isEncyclopediaPage:u=>u.includes('wikipedia.org'),
  utf8Bytes:x=>Buffer.byteLength(typeof x==='string'?x:JSON.stringify(x??'')),markErrorOrigin:e=>e,
  webSearch:async(q,opts)=>{queries++;assert.deepEqual(opts.env,{});const i=q==='query a'?0:1;const signal=spec.signals[i];if(signal&&opts.onAvailability){opts.onAvailability(signal);observedCallbacks++;}return spec.web?[web]:[];},
  wikipediaCandidates:async()=>spec.wiki?[wiki]:[],
 };
 const rt=new Function(...Object.keys(m),compiled.outputText)(...Object.values(m));
 const usage={networkBytesOut:0,networkBytesIn:0,modelCalls:0,modelCallsAvoided:0};
 const io=rt.meteredIo(usage,{
   completer:async()=>'',search:(q,opts)=>rt.discoverCandidates(q,{...opts,keyless:true}),
   fetchSource:async(url)=>{reads++;if(spec.noReadable){outside=spec.later;return {readable:false,reason:'HTTP_ERROR',detail:'controlled read unavailable'};}
   return {readable:true,text:bytes,finalUrl:url===web&&spec.redirect?final:url};}
 });
 const ctx={claimed:{projectId:'standing',workType:'RESEARCH_FRAGMENT'},worker:{model:'controlled'},config:{},why:'no JSON',usage,...io};
 const ok=await rt.fragment(ctx,{fragment:{question:'controlled source availability',requiredEvidence:[{id:'lane',description:'controlled lane'}]}});
 assert.equal(ok,!!spec.good);assert.equal(submitted.length,spec.good?1:0);
 return {case:spec.name,ok,why:ok?null:ctx.why,...rt.settle(ctx,ok),discovery:ctx.discovery,queries,reads,modelCalls,observedCallbacks,submission:submitted,promptHash:crypto.createHash('sha256').update(JSON.stringify(promptTexts)).digest('hex')};
}
const discover=ts.transpileModule(D.source,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});
assert(!discover.diagnostics.some(d=>d.category===ts.DiagnosticCategory.Error));
async function transportCases(){
 const exported={};const stub={availableKeyedProvider:()=>null,keyedSearch:async()=>null,resetKeyedSearchState:()=>{}};
 new Function('require','exports',discover.outputText)(n=>{assert.equal(n,'./keyedSearch.ts');return stub;},exported);
 let clock=100000,calls=0,events=[],av=[];
 exported.setSearchEventRecorder(e=>events.push({status:e.status,outcome:e.outcome,results:e.results}));
 const responses=[new Response('',{status:200}),new Response('',{status:503}),new Response('uddg=https%3A%2F%2Fexample.invalid%2Fpage',{status:200}),new Error('controlled transport interruption')];
 const deps={env:{},nowMs:()=>clock+=100000,fetchImpl:async()=>{calls++;const result=responses.shift();if(result instanceof Error)throw result;assert(result,'unexpected fetch');return result;},onAvailability:v=>av.push(v)};
 const items=[];
 for(const q of ['empty','empty','retry','retry','error']) items.push(await exported.webSearch(q,deps));
 // Actual previous DDG 202 anomaly class documented in source; controlled cooldown chronology only.
 exported.resetSearchState();const refusalAv=[];let refCalls=0;
 const refDeps={env:{},nowMs:()=>clock,sleepMs:async ms=>{clock+=ms;},fetchImpl:async()=>{refCalls++;return new Response('anomaly-modal',{status:202});},onAvailability:v=>refusalAv.push(v)};
 const none=await exported.webSearch('blocked',refDeps);
 assert.deepEqual(none,[]);assert(refCalls>=2); 
 return {items,calls,events,av,refCalls,refusalAv};
}
(async()=>{
 const a=['AVAILABLE','AVAILABLE'], b=['UNAVAILABLE','UNAVAILABLE'];
 const cases=[
  {name:'real empty-reason; own searches unavailable then another recovers',initial:true,later:false,signals:b,wiki:true},
  {name:'real empty-reason; own searches available then another refuses',initial:false,later:true,signals:a,wiki:true},
  {name:'no readable; own searches unavailable then recovery before page read',initial:true,later:false,signals:b,wiki:true,noReadable:true},
  {name:'no readable; own searches available then unrelated refusal',initial:false,later:true,signals:a,wiki:true,noReadable:true},
  {name:'usable non-encyclopedia search candidate prevents refund',initial:true,later:true,signals:b,web:true,redirect:true},
  {name:'partial query unavailable and other empty, no direct source',initial:false,later:false,signals:['UNAVAILABLE','AVAILABLE'],wiki:true},
  {name:'legacy injected search has no status: latch completion',initial:true,later:false,signals:[null,null],wiki:true},
  {name:'positive controlled claim stays unchanged',initial:true,later:false,signals:b,web:true,redirect:true,good:true},
 ];
 const results=[];for(const c of cases)results.push(await workerCase(c));
 const transport=await transportCases();
 const refund=results.map(x=>x.refund);
 if(mode==='green'){
  assert.deepEqual(refund,[true,false,true,false,false,true,true,false]);
  assert.equal(results[4].discovery.readFromSearch,1);
  assert.deepEqual(transport.av,['AVAILABLE','AVAILABLE','UNAVAILABLE','AVAILABLE','UNAVAILABLE']);
  assert.equal(transport.calls,4);assert.deepEqual(transport.items[3],[web]);
  assert.deepEqual(transport.refusalAv,['UNAVAILABLE']);
 }else if(mode==='red'){
  assert.deepEqual(refund,[false,true,false,true,false,false,false,false]);
  assert.equal(results[4].discovery.readFromSearch,0);
  assert.deepEqual(transport.av,[]);assert.deepEqual(transport.items[3],[]);
 }
 console.log(JSON.stringify({scope:observed.scope,sourceHashes:[W.hash,D.hash],results,transport},null,2));
})().catch(e=>{console.error(e);process.exitCode=1;});
