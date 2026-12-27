const fs=require('fs'),ts=require('typescript'),assert=require('node:assert/strict'),crypto=require('node:crypto');
const [workerPath,callsPath,mode]=process.argv.slice(2);assert(['red','green'].includes(mode));
const green=mode==='green', raw=fs.readFileSync(callsPath);
const cohort=process.argv[5]??'original';
assert(['original','heldout'].includes(cohort));
const sha=x=>crypto.createHash('sha256').update(x).digest('hex');
assert.equal(sha(raw),cohort==='original'?'f0ac8b7d13d5a7933c61a84e7941d6eb56a9506f03e34c8dd3b89c3772df2275':'188c844389cc9cff217e02b19169891f399313d4e9f064781e6789a43b20126d');
const source=fs.readFileSync(workerPath,'utf8'),sf=ts.createSourceFile('worker.ts',source,ts.ScriptTarget.Latest,true);
assert.equal(sf.parseDiagnostics.length,0);
const d=name=>{const n=sf.statements.find(x=>x.name?.text===name||x.declarationList?.declarations.some(y=>y.name?.text===name));assert(n,name);return n.getText(sf).replace(/^export\s+/,'')};
const names=['SOURCE_CHARS','PAGE_READ_CHARS','normal','quotedIn','sentencesOf','SHORT_FIGURE','STOP','stem','focusTerms','pageSentences','hostOf','takeWave','verify',...(sf.statements.some(x=>x.name?.text==='verificationPageText')?['verificationPageText']:[])];
const tr=ts.transpileModule(names.map(d).join('\n')+'\nreturn {quotedIn,pageSentences,PAGE_READ_CHARS,verify};',{compilerOptions:{target:ts.ScriptTarget.ES2022},reportDiagnostics:true});
assert.equal(tr.diagnostics.filter(x=>x.category===ts.DiagnosticCategory.Error).length,0);
let prompt,reads;
const api=new Function('schemaForModel','askFor',tr.outputText)(()=>({controlled:true}),async(_c,p)=>{assert(!prompt);prompt=p;return null;});
const sep='\n\n--- additional non-adjacent context from this same fetched URL ---\n';
async function inspect(urlToPage,claims){
 prompt=null;reads=[];
 const ctx={fetchSource:async u=>{reads.push(u);return urlToPage[u]??{readable:false,reason:'controlled missing'};}};
 assert.equal(await api.verify(ctx,{claimsToVerify:claims,fragment:{question:'Control: independently assess the same source text and quote'}}),false);
 assert(prompt);
 const region=prompt.split('Source pages as Brain fetched them now:\n')[1].split('\n\nFor each claim decide')[0];
 return {region,reads:[...reads]};
}
(async()=>{
 const totals={groups:0,raw:0,exact:0,shown:0,missing:0,nonExact:0,nonExactShown:0,baseChars:0,pairedChars:0,addedChars:0,changedGroups:0,unchangedGroups:0};
 const rows=[], recovered=[];
 const captured=raw.toString('utf8').trimEnd().split('\n').map(JSON.parse);
 for(let i=0;i<captured.length;i++){
  const row=captured[i],page=row.input?.page;if(!page?.text)continue;
  let f;try{f=JSON.parse(row.content).findings}catch{continue}if(!Array.isArray(f)||!f.length)continue;
  const claims=f.filter(x=>typeof x.quote==='string'&&typeof x.what==='string').map((x,j)=>({claimId:'controlled-'+(i+1)+'-'+j,sourceUrl:page.url,claim:x.what,evidenceExcerpt:x.quote}));
  if(!claims.length)continue;
  const text=page.text.slice(0,api.PAGE_READ_CHARS),focus=claims.map(x=>x.claim+' '+x.evidenceExcerpt).join(' ');
  const base=api.pageSentences(text,focus).join('\n');
  const {region,reads}=await inspect({[page.url]:{readable:true,text:page.text,finalUrl:page.url}},claims);
  assert.deepEqual(reads,[page.url]);assert(region.startsWith('URL '+page.url+'\n'));
  const body=region.slice(('URL '+page.url+'\n').length);assert(body.startsWith(base));
  const added=body.length-base.length;assert(added>=0&&added<=2000);
  const parts=body.split(sep);assert.equal(parts[0],base);for(const s of parts.slice(1))assert(text.includes(s),'not a raw source span');
  totals.groups++;totals.baseChars+=base.length;totals.pairedChars+=body.length;totals.addedChars+=added;totals[added?'changedGroups':'unchangedGroups']++;
  const result=[];
  for(const c of claims){
   const q=c.evidenceExcerpt, exact=api.quotedIn(q,text), baseShown=api.quotedIn(q,base), shown=api.quotedIn(q,body);
   totals.raw++;if(exact){totals.exact++;if(shown)totals.shown++;else totals.missing++;}else{totals.nonExact++;if(shown)totals.nonExactShown++;}
   if(baseShown)assert(shown,'lost existing context');
   if(!exact)assert.equal(shown,baseShown,'introduced support for absent quote');
   if(exact&&!baseShown){result.push({quote:q,shown,claim:c.claim});if(shown)recovered.push(i+1);}
  }
  if(result.length||added)rows.push({line:i+1,url:page.url,sourceSha:sha(text),baseChars:base.length,pairedChars:body.length,addedChars:added,quotes:result});
 }
 if(cohort==='heldout'){assert.equal(totals.raw,4);console.log(JSON.stringify({cohort,mode,classification:'held-out archived raw extraction cases mapped to native verifier; no live model or source request',totals,rows,controls:{allRawAddedSpans:true,originalSelectionRetained:true,noNewSupportForAbsentQuote:true}},null,2));return;}
 assert.equal(totals.raw,194);assert.equal(totals.exact,148);assert.equal(totals.nonExact,46);
 assert.equal(totals.missing,green?0:4);assert.deepEqual(recovered,green?[204,425,466,468]:[]);
 assert.equal(totals.nonExactShown,0);
 // Use the same actual page and exact omitted quote as a cross-source and
 // stale-byte negative control. Original raw source may not corroborate scope.
 const sourceRow=captured[203], url=sourceRow.input.page.url, other='https://controlled.invalid/unrelated';
 const one=JSON.parse(sourceRow.content).findings.find(x=>x.quote.startsWith('Never pay for repairs upfront'));
 assert(one);const original=sourceRow.input.page.text;
 const wrong={claimId:'wrong-source',sourceUrl:other,claim:one.what,evidenceExcerpt:one.quote};
 const correct={...wrong,claimId:'original-source',sourceUrl:url};
 const absent='Controlled unrelated source text; no payment policy or commercial evidence.';
 const multi=await inspect({[url]:{readable:true,text:original},[other]:{readable:true,text:absent}},[wrong,correct]);
 const sourceBlocks=multi.region.split('\n\n---\n\n');assert(sourceBlocks[0].startsWith('URL '+other));assert(!api.quotedIn(one.quote,sourceBlocks[0]));
 // Unreadable source remains explicitly unreadable, not producer-quoted.
 const missing=await inspect({},[correct]);assert(missing.region.includes('UNREADABLE: controlled missing'));assert(!api.quotedIn(one.quote,missing.region));
 const truncated=await inspect({[url]:{readable:true,text:original.replace(one.quote,'Removed in controlled stale revision.')}},[correct]);
 assert(!api.quotedIn(one.quote,truncated.region));
 console.log(JSON.stringify({mode,classification:'actual captured source/extraction outputs; controlled mapping to native verifier, no model call or accepted verdict',source:workerPath,sourceSha256:sha(source),totals,rows,controls:{differentSource:true,unreadable:true,staleRevision:true,allRawAddedSpans:true,originalSelectionRetained:true}},null,2));
})().catch(e=>{console.error(e);process.exit(1)});
