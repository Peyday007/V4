const fs=require('node:fs'),assert=require('node:assert/strict'),crypto=require('node:crypto');
const ts=require(process.env.TYPESCRIPT_MODULE||'typescript');
const [dp,wp,mode,cp]=process.argv.slice(2),green=mode==='green';
assert(['red','green'].includes(mode));
const raw=fs.readFileSync(cp);
assert.equal(crypto.createHash('sha256').update(raw).digest('hex'),'f0ac8b7d13d5a7933c61a84e7941d6eb56a9506f03e34c8dd3b89c3772df2275');
const calls=raw.toString().trimEnd().split('\n').map(JSON.parse);
const [old,fresh,positive]=[349,345,351].map(i=>calls[i-1]);
const prior=calls[346]; assert.equal(old.input.page.text,prior.input.page.text);
assert.equal(JSON.parse(old.content).findings.length,0);assert.equal(JSON.parse(fresh.content).findings.length,0);
assert(JSON.parse(prior.content).findings.length>0);assert(JSON.parse(positive.content).findings.length>0);
assert.deepEqual(old.input.needs,fresh.input.needs);assert.deepEqual(old.input.needs,positive.input.needs);
const [a,b,c]=[old,fresh,positive].map(x=>x.input.page.url);
const pages=Object.fromEntries([old,fresh,positive].map(x=>[x.input.page.url,x.input.page]));
const q=old.input.needs.join(' '), population=old.input.business.customer;
const T=6*3600000;let t=100000;
const clock={now:()=>t};
const opts={compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022},reportDiagnostics:true};
const ex={}, ds=fs.readFileSync(dp,'utf8'), dt=ts.transpileModule(ds,opts);
assert.equal(dt.diagnostics.filter(x=>x.category===ts.DiagnosticCategory.Error).length,0);
new Function('exports','require','Date',dt.outputText)(ex,n=>({availableKeyedProvider:()=>null,keyedSearch:async()=>null,resetKeyedSearchState:()=>{}}),clock);
const src=fs.readFileSync(wp,'utf8'),sf=ts.createSourceFile(wp,src,ts.ScriptTarget.Latest,true);
assert.equal(sf.parseDiagnostics.length,0);
const d=name=>{const n=sf.statements.find(x=>x.name?.text===name||x.declarationList?.declarations.some(y=>y.name?.text===name));assert(n,name);return n.getText(sf).replace(/^export\s+/,'')};
const names=['MAX_SOURCES','PAGE_READ_CHARS','SOURCE_CHARS','takeWave','SHORT_FIGURE','STOP','stem','focusTerms','sentencesOf','pageSentences','fragment','listedClaims'];
const tr=ts.transpileModule(names.map(d).join('\n')+'\nreturn {fragment};',opts);
assert.equal(tr.diagnostics.filter(x=>x.category===ts.DiagnosticCategory.Error).length,0);
const out=[];
async function run(label,order,pop=population,reply='empty',repairReason){
 const reads=[],prompts=[],records=[];
 const mocks={Date:clock,SYSTEM_COMMERCIAL_PROJECT_ID:'standing',PARTIAL_EVIDENCE:'',guidanceBrief:()=>({}),rememberedUnreachableHosts:()=>[],
 ask:async()=>({urls:[]}),providerOwnCause:()=>'',searchQueries:()=>['controlled'],subjectTerms:()=>new Set(),wantsAcademicSources:()=>false,
 readWithoutAnswerFor:ex.readWithoutAnswerFor,candidateOrder:u=>[...new Set(u)],isNavigationPage:()=>false,isRememberedUnreachable:()=>false,hostOf:u=>new URL(u).host,forgiveHost:()=>{},rememberUnreachable:()=>{},pageBearsOn:()=>true,
 schemaForModel:()=>({items:{properties:{claim:{},evidence_lane:{},source_url:{},evidence_excerpt:{},evidence_locator:{}}}}),
 standingAskOptions:(_ctx,phase)=>({phase}),askFor:async(_ctx,prompt,o)=>{if(o.phase==='standing source discovery')return {urls:[]};prompts.push(prompt);return reply==='transport'?null:{claims:[]};},
 submitWithRepair:async(_ctx,_t,ans,_repair,finalize)=>!!finalize(ans),complete:async()=>assert.fail('no accepted claims expected'),
 droppedReason:()=> "the answer did not survive Brain's own checks: 0 claim(s) offered",
 rememberReadWithoutAnswer:(...args)=>{records.push(args[1]);return ex.rememberReadWithoutAnswer(...args)},webSearchRefusing:()=>false,isEncyclopediaPage:()=>false};
 const api=new Function(...Object.keys(mocks),tr.outputText)(...Object.values(mocks));
 const ctx={claimed:{projectId:'standing'},worker:{model:'controlled'},config:{},why:'',usage:{modelCallsAvoided:0},search:async()=>order,fetchSource:async u=>{reads.push(u);return {readable:true,text:pages[u].text,finalUrl:u}}};
 const ok=await api.fragment(ctx,{fragment:{question:q,population:pop,requiredEvidence:[{id:'equipment',description:'equipment cost'}],repairReason}});
 assert.equal(ok,false);
 out.push({label,reads,prompts:prompts.length,records,why:ctx.why});return reads;
}
(async()=>{
 assert.deepEqual(await run('actual no-claim page first',[a]),[a]);
 assert.deepEqual(await run('same-scope repair suppresses fresh negative',[a],population,'empty','retry same scope'),[]);
 t+=T-1;
 assert.deepEqual(await run('unrelated actual no-claim page added',[a,b]),[b]);
 // Changed buyer means fresh old address can be reopened; transport failure records no negative.
 assert.deepEqual(await run('controlled changed scope; transport failure',[a],population+' other buyer','transport'),green?[a]:[]);
 assert.equal(out.at(-1).records.length,0);
 t+=1;
 assert.deepEqual(await run('aged earlier page and untouched positive candidate',[a,b,c],population,'transport'),green?[a,c]:[c]);
 assert.equal(out.at(-1).records.length,0);assert.equal(out.at(-1).prompts,1);
 console.log(JSON.stringify({mode,source:'actual archived pages and no-claim outputs, controlled timing/changed scope/transport, no live or claim admission',cases:out},null,2));
})().catch(e=>{console.error(e);process.exit(1)});
