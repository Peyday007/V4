const fs=require('node:fs'),assert=require('node:assert/strict'),crypto=require('node:crypto');
const ts=require(process.env.TYPESCRIPT_MODULE||'typescript');
const [path,mode,receiptPath]=process.argv.slice(2), src=fs.readFileSync(path,'utf8'), r=JSON.parse(fs.readFileSync(receiptPath,'utf8'));
const sha=s=>crypto.createHash('sha256').update(s).digest('hex');
const blob=crypto.createHash('sha1').update('blob '+Buffer.byteLength(src)+'\0').update(src).digest('hex');
assert(['red','green'].includes(mode));assert.equal(r.rows[0].page.text,r.rows[1].page.text);
assert.equal(sha(r.rows[0].page.text),r.body_sha256);assert(r.rows.every(x=>JSON.parse(x.content).findings.length===0));
const sf=ts.createSourceFile(path,src,ts.ScriptTarget.Latest,true);assert.equal(sf.parseDiagnostics.length,0);
const d=name=>{const n=sf.statements.find(x=>x.name?.text===name||x.declarationList?.declarations.some(y=>y.name?.text===name));assert(n,name);return n.getText(sf).replace(/^export\s+/,'')};
const names=['MAX_SOURCES','PAGE_READ_CHARS','SOURCE_CHARS','takeWave','SHORT_FIGURE','STOP','stem','focusTerms','sentencesOf','pageSentences','fragment','listedClaims'];
const tr=ts.transpileModule(names.map(d).join('\n')+'\nreturn {fragment,pageSentences};',{compilerOptions:{target:ts.ScriptTarget.ES2022},reportDiagnostics:true});assert.equal(tr.diagnostics.filter(x=>x.category===ts.DiagnosticCategory.Error).length,0);
const [a,b]=r.rows.map(x=>x.page.url), body=r.rows[0].page.text;
const other='https://different.invalid/positive', sameHost='https://www.projectionhub.com/controlled-later';
const decisive='CONTROLLED positive price evidence: A buyer paid $325 for a single bathtub refinishing transaction. '.repeat(12);
const changed=body+'\nA controlled divergent source observation records a different buyer and changed price.';
const positive={claim:'controlled price observation',evidence_lane:'lane',source:1,sentences:[1]};
async function replay(label,pages,order,opts={}){
 const reads=[],prompts=[],remembered=[],submissions=[],completed=[];let discoveries=0;
 const mocks={SYSTEM_COMMERCIAL_PROJECT_ID:'standing',PARTIAL_EVIDENCE:'',guidanceBrief:()=>({}),rememberedUnreachableHosts:()=>[],
  ask:async()=>({urls:opts.modelUrls??[]}),providerOwnCause:()=>'',searchQueries:()=>['controlled'],subjectTerms:()=>new Set(),wantsAcademicSources:()=>false,
  readWithoutAnswerFor:()=>new Set(),candidateOrder:u=>u,isNavigationPage:()=>false,isRememberedUnreachable:()=>false,hostOf:u=>new URL(u).host,forgiveHost:()=>{},rememberUnreachable:()=>{},pageBearsOn:()=>true,
  schemaForModel:()=>({items:{properties:{claim:{},evidence_lane:{},source_url:{},evidence_excerpt:{},evidence_locator:{}}}}),
  standingAskOptions:(_ctx,phase)=>({phase}),askFor:async(_ctx,prompt,o)=>{if(o.phase==='standing source discovery'){discoveries++;return {urls:opts.second??[]}}prompts.push(prompt);return opts.emptyReply?null:opts.noClaims?{claims:[]}:{claims:[positive]};},
  laneFitFailure:()=>null,citedExcerpt:(cl,no)=>({url:no[cl.source-1].url,excerpt:no[cl.source-1].sentences[cl.sentences[0]-1],locator:'sentence 1'}),
  submitWithRepair:async(_ctx,_tool,ans,_repair,finalize)=>{const x=finalize(ans);if(x)submissions.push(x);return !!x;},
  complete:async(_ctx,n)=>completed.push(n),droppedReason:()=> 'the answer did not survive Brain\'s own checks: 0 claim(s) offered',
  rememberReadWithoutAnswer:(_q,urls)=>remembered.push(...urls),webSearchRefusing:()=>true,isEncyclopediaPage:()=>false};
 const api=new Function(...Object.keys(mocks),tr.outputText)(...Object.values(mocks));
 const ctx={claimed:{projectId:'standing'},worker:{model:'controlled'},config:{},why:'',usage:{modelCallsAvoided:0},search:async()=>order,
  fetchSource:async u=>{reads.push(u);let p=pages[u];assert(p,u);return {readable:true,text:p.text,finalUrl:p.final};}};
 const ok=await api.fragment(ctx,{fragment:{question:r.rows[0].needs.join(' '),requiredEvidence:[{id:'lane',description:'buyer evidence'}]}});
 assert.equal(prompts.length,1,label);
 const sources=prompts[0].split('\n').filter(x=>/^SOURCE \d+ — /.test(x)).map(x=>x.slice(x.indexOf(' — ')+3));
 return {label,reads,sources,bytes:Buffer.byteLength(prompts[0]),discovery:ctx.discovery,secondDiscoveries:discoveries,remembered:[...new Set(remembered)].sort(),ok,searchStarved:ctx.searchStarved??null,submitted:submissions.length,completed:completed.length,decisive:prompts[0].includes('CONTROLLED positive price evidence'),changed:prompts[0].includes('controlled divergent source observation')};
}
(async()=>{
 const cases=[];
 cases.push(await replay('actual distinct recorded URLs (no redirect proof)',{[a]:{final:a,text:body},[b]:{final:b,text:body}},[a,b],{noClaims:true}));
 cases.push(await replay('actual equal bodies with controlled common redirect',{[a]:{final:a,text:body},[b]:{final:a,text:body},[other]:{final:other,text:decisive}},[a,b,other],{noClaims:true}));
 cases.push(await replay('same final, changed inspected text',{[a]:{final:a,text:body},[b]:{final:a,text:changed}},[a,b],{noClaims:true}));
 cases.push(await replay('six physical slots include one duplicate; preserve extra candidate',{[a]:{final:a,text:body},[b]:{final:a,text:body},...Object.fromEntries([1,2,3,4].map(n=>['https://host'+n+'.invalid/page',{final:'https://host'+n+'.invalid/page',text:'A controlled page for the buyer evidence. '.repeat(120)}])),[sameHost]:{final:sameHost,text:decisive}},[a,b,...[1,2,3,4].map(n=>'https://host'+n+'.invalid/page'),sameHost],{noClaims:true}));
 cases.push(await replay('alias only warrants one more source discovery',{[a]:{final:a,text:body},[b]:{final:a,text:body},[other]:{final:other,text:decisive}},[a,b],{second:[other],noClaims:true}));
 cases.push(await replay('empty transport cannot mark aliases negative',{[a]:{final:a,text:body},[b]:{final:a,text:body}},[a,b],{emptyReply:true}));
 cases.push(await replay('controlled valid claim preserves exact final citation',{[a]:{final:a,text:body},[b]:{final:a,text:body},[other]:{final:other,text:decisive}},[a,b,other]));
 const [distinct,alias,changedCase,slot,second,empty,valid]=cases,green=mode==='green';
 assert.deepEqual(distinct.sources,[a,b]);assert.deepEqual(changedCase.sources,[a,a]);assert.equal(changedCase.reads.length,2);
 assert.deepEqual(alias.sources,green?[a,other]:[a,other,a]); // different host wave comes before same-host alias
 assert(alias.remembered.includes(a)&&alias.remembered.includes(b)&&alias.remembered.includes(other));
 assert.equal(slot.sources.length,6);assert.equal(slot.decisive,green);
 assert.equal(second.secondDiscoveries,green?1:0);assert.equal(second.decisive,green);
 assert.equal(empty.remembered.length,0);assert.equal(valid.submitted,1);assert.equal(valid.completed,1);
 assert.equal(alias.discovery.readFromSearch,green?2:3);
 console.log(JSON.stringify({blob,mode,cases},null,2));
})().catch(e=>{console.error(e);process.exit(1)});
