const fs=require('node:fs'),assert=require('node:assert/strict'),crypto=require('node:crypto');
const ts=require(process.env.TYPESCRIPT_MODULE||'typescript');
const [dp,wp,mode,rp]=process.argv.slice(2),green=mode==='green';
assert(['red','green'].includes(mode));
const raw=fs.readFileSync(rp);
assert.equal(crypto.createHash('sha256').update(raw).digest('hex'),'ddb5e1ae531aa7d5a062f151f4ecbf1c75d24161b07508c7a50ab63cd3ad4c80');
const r=JSON.parse(raw);
const [a,b]=r.rows.map(x=>x.page.url),body=r.rows[0].page.text,other='https://controlled.invalid/separate';
assert.equal(body,r.rows[1].page.text);
assert(r.rows.every(x=>JSON.parse(x.content).findings.length===0));
const q=r.rows[0].needs.join(' '), T=6*3600000;let t=100000;
const clock={now:()=>t};
const opts={compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022},reportDiagnostics:true};
const ex={}, dt=ts.transpileModule(fs.readFileSync(dp,'utf8'),opts);
assert.equal(dt.diagnostics.filter(x=>x.category===ts.DiagnosticCategory.Error).length,0);
new Function('exports','require','Date',dt.outputText)(ex,n=>({availableKeyedProvider:()=>null,keyedSearch:async()=>null,resetKeyedSearchState:()=>{}}),clock);
const sf=ts.createSourceFile(wp,fs.readFileSync(wp,'utf8'),ts.ScriptTarget.Latest,true);
assert.equal(sf.parseDiagnostics.length,0);
const d=name=>{const n=sf.statements.find(x=>x.name?.text===name||x.declarationList?.declarations.some(y=>y.name?.text===name));assert(n,name);return n.getText(sf).replace(/^export\s+/,'')};
const names=['MAX_SOURCES','PAGE_READ_CHARS','SOURCE_CHARS','takeWave','SHORT_FIGURE','STOP','stem','focusTerms','sentencesOf','pageSentences','fragment','listedClaims',...(green?['drainSourceWave']:[])];
const tr=ts.transpileModule(names.map(d).join('\n')+'\nreturn {fragment};',opts);
assert.equal(tr.diagnostics.filter(x=>x.category===ts.DiagnosticCategory.Error).length,0);
const out=[];
async function run(label,order,pop='Property managers multi unit',reply='empty',repairReason){
 const reads=[],prompts=[],records=[];
 const mocks={Date:clock,SYSTEM_COMMERCIAL_PROJECT_ID:'standing',PARTIAL_EVIDENCE:'',guidanceBrief:()=>({}),rememberedUnreachableHosts:()=>[],
 ask:async()=>({urls:[]}),providerOwnCause:()=>'',searchQueries:()=>['controlled'],subjectTerms:()=>new Set(),wantsAcademicSources:()=>false,
 readWithoutAnswerFor:ex.readWithoutAnswerFor,candidateOrder:u=>[...new Set(u)],isNavigationPage:()=>false,isRememberedUnreachable:()=>false,hostOf:u=>new URL(u).host,forgiveHost:()=>{},rememberUnreachable:()=>{},pageBearsOn:()=>true,
 schemaForModel:()=>({items:{properties:{claim:{},evidence_lane:{},source_url:{},evidence_excerpt:{},evidence_locator:{}}}}),
 standingAskOptions:(_ctx,phase)=>({phase}),askFor:async(_ctx,prompt,o)=>{if(o.phase==='standing source discovery')return {urls:[]};prompts.push(prompt);return reply==='transport'?null:{claims:[]};},
 submitWithRepair:async(_ctx,_t,ans,_repair,finalize)=>!!finalize(ans),complete:async()=>assert.fail('no accepted claims expected'),
 droppedReason:()=> "the answer did not survive Brain's own checks: 0 claim(s) offered",
 rememberReadWithoutAnswer:(...args)=>{records.push([...new Set(args[1])].sort());return ex.rememberReadWithoutAnswer(...args)},webSearchRefusing:()=>false,isEncyclopediaPage:()=>false};
 const api=new Function(...Object.keys(mocks),tr.outputText)(...Object.values(mocks));
 const ctx={claimed:{projectId:'standing'},worker:{model:'controlled'},config:{},why:'',usage:{modelCallsAvoided:0},search:async(_q,o)=>{o?.onWebAvailability?.('AVAILABLE');return order;},
 fetchSource:async u=>{reads.push(u);return {readable:true,text:u===other?'Controlled separate text not a real claim. '.repeat(50):body,finalUrl:u===b?a:u}}};
 const ok=await api.fragment(ctx,{fragment:{question:q,population:pop,requiredEvidence:[{id:'lane',description:'buyer evidence'}],repairReason}});
 assert.equal(ok,false);
 const sources=prompts[0]?.split('\n').filter(x=>/^SOURCE \d+ — /.test(x)).map(x=>x.slice(x.indexOf(' — ')+3))??[];
 const item={label,reads,sources,records,discovery:ctx.discovery,searchStarved:ctx.searchStarved??null};out.push(item);return item;
}
(async()=>{
 const first=await run('equal actual archived bodies under controlled redirect',[a,b]);assert.deepEqual(first.reads,[a,b]);assert.deepEqual(first.sources,green?[a]:[a,a]);assert.deepEqual(first.records,[[a,b].sort()]);
 assert.equal(first.discovery.readFromSearch,green?1:2);
 assert.deepEqual((await run('same scope, original and redirect both suppressed',[a,b],undefined,'empty','same scope repair')).reads,[]);
 t+=T-1;
 assert.deepEqual((await run('fresh separate negative',[a,b,other])).reads,[other]);
 const changed=await run('different scope and failed extraction transport',[a,b],'other buyer','transport');assert.deepEqual(changed.reads,green?[a,b]:[]);assert.equal(changed.records.length,0);
 t+=1;
 const expired=await run('both original addresses individually expire, new negative stays held',[a,b,other],undefined,'transport');assert.deepEqual(expired.reads,green?[a,b]:[]);assert.equal(expired.records.length,0);
 console.log(JSON.stringify({mode,scope:'actual original archived page bytes; controlled redirect, timing, scope, transport; no commercial acceptance',cases:out},null,2));
})().catch(e=>{console.error(e);process.exit(1)});
