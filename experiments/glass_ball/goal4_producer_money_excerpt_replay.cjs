/** Exact source producer excerpt replay against two immutable historical single-page extraction captures.
 * No model, retrieval, evidence admission or qualification. Needs -> native focus is a controlled projection.
 */
const fs=require('node:fs'),ts=require('typescript'),assert=require('node:assert/strict'),crypto=require('crypto');
const [basePath,workerPath,...inputs]=process.argv.slice(2);
const sha=x=>crypto.createHash('sha256').update(x).digest('hex');
const blob=x=>crypto.createHash('sha1').update('blob '+Buffer.byteLength(x)+'\0').update(x).digest('hex');
function api(path){
 const src=fs.readFileSync(path,'utf8'),sf=ts.createSourceFile(path,src,ts.ScriptTarget.Latest,true);
 assert.equal(sf.parseDiagnostics.length,0);
 const find=name=>sf.statements.find(x=>x.name?.text===name||x.declarationList?.declarations.some(y=>y.name?.text===name));
 const get=name=>{const n=find(name);assert(n,name);return n.getText(sf).replace(/^export\s+/,'')};
 const fragment=find('fragment');
 const block=['numbered','sources'].map(name=>{const n=fragment.body.statements.find(x=>x.declarationList?.declarations.some(y=>y.name?.text===name));assert(n,name);return n.getText(sf)}).join('\n');
 const names=['SOURCE_CHARS','PAGE_READ_CHARS','normal','quotedIn','sentencesOf','SHORT_FIGURE','STOP','stem','focusTerms','ASK_WORDS','GENERIC_WORDS','subjectTerms','pageBearsOn','pageSentences','isNavigationPage','ACADEMIC_HOSTS','isAcademicPage','candidateOrder','REF','SFORM','referencesIn','sourceNumber','CITATION_KEYS','citationValue','resolveCitation','citedExcerpt'];
 if(find('renderNumberedSources'))names.push('renderNumberedSources');
 const tr=ts.transpileModule(names.map(get).join('\n')+'\nfunction producer(readable,focus){'+block+'\nreturn {numbered,sources}}\nreturn {producer,pageSentences,sentencesOf,quotedIn,subjectTerms,pageBearsOn,candidateOrder,citedExcerpt};',{compilerOptions:{target:ts.ScriptTarget.ES2022},reportDiagnostics:true});
 assert.equal(tr.diagnostics.filter(x=>x.category===ts.DiagnosticCategory.Error).length,0);
 const full=ts.transpileModule(src,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.ESNext},reportDiagnostics:true});assert.equal(full.diagnostics.filter(x=>x.category===ts.DiagnosticCategory.Error).length,0);
 return {sha:blob(src),...new Function(tr.outputText)()};
}
const base=api(basePath),a=api(workerPath);
const control=(url,text)=>({url,text,asked:url});
function inspect(x,text,focus,url){
 const out=x.producer([control(url,text)],focus),ns=out.numbered[0];
 assert.equal(ns.url,url);
 assert(ns.sentences.length<=90);
 assert(ns.sentences.reduce((n,s)=>n+s.length+1,0)<=7000);
 // Every selected sentence occurs in the original normalized sentence sequence, in order.
 let i=0;const original=x.sentencesOf(text,100000);
 for(const [j,s] of ns.sentences.entries()){
  while(i<original.length&&original[i]!==s)i++;
  assert(i<original.length,'nonliteral or reordered excerpt');i++;
  const quote=x.citedExcerpt({source:1,sentences:[j+1]},out.numbered);
  assert.deepEqual(quote,{url,excerpt:s.slice(0,800),locator:'sentence '+(j+1)});
 }
 assert.equal(x.citedExcerpt({source:1,sentences:[ns.sentences.length+1]},out.numbered),null);
 return {list:ns.sentences,text:ns.sentences.join('\n'),promptBytes:Buffer.byteLength(out.sources)};
}
const expected=['f0ac8b7d13d5a7933c61a84e7941d6eb56a9506f03e34c8dd3b89c3772df2275','188c844389cc9cff217e02b19169891f399313d4e9f064781e6789a43b20126d'];
const summary=[];
for(const [index,path] of inputs.entries()){
 const raw=fs.readFileSync(path);assert.equal(sha(raw),expected[index]);
 const rows=raw.toString().trimEnd().split('\n').map(JSON.parse);
 const p={sourceSha256:sha(raw),pageCalls:0,parsed:0,malformed:0,positive:0,empty:0,rawQuotes:0,exactQuotes:0,baseVisible:0,visible:0,changed:0,baseBytes:0,bytes:0,nonmatchingVisible:0,baseNonmatchingVisible:0,offTopic:0,offTopicWithRawExactQuote:0,emptyLexicalOnTopic:0,emptyLexicalOnTopicAggregateSeconds:0,gained:[],lost:[]};
 for(const [i,r] of rows.entries()){
  const page=r.input?.page;if(!page?.text)continue;
  p.pageCalls++;
  const text=page.text.slice(0,60000),focus=(r.input.needs??[]).join(' '),url=page.url;
  const first=inspect(base,text,focus,url),next=inspect(a,text,focus,url);
  const oldDefault=base.pageSentences(text,focus),newDefault=a.pageSentences(text,focus);
  assert.deepEqual(newDefault,oldDefault,'independent/default selection changed');
  const on=base.pageBearsOn(text,base.subjectTerms(focus));
  assert.equal(a.pageBearsOn(text,a.subjectTerms(focus)),on);
  assert.deepEqual(a.candidateOrder([url]),base.candidateOrder([url]));
  if(!on)p.offTopic++;
  if(!/\b(?:price|prices|priced|pricing|cost|costs|fee|fees|pay|pays|paid|rate|rates|percent|percentage|charge|charges|budget|postage)\b/i.test(focus))assert.deepEqual(next.list,first.list);
  p.changed+=Number(JSON.stringify(first.list)!==JSON.stringify(next.list));p.baseBytes+=first.promptBytes;p.bytes+=next.promptBytes;
  let claims;try{claims=JSON.parse(r.content).findings}catch{}
  if(!Array.isArray(claims)){p.malformed++;continue}
  p.parsed++;if(claims.length)p.positive++;else{p.empty++;if(on){p.emptyLexicalOnTopic++;p.emptyLexicalOnTopicAggregateSeconds+=r.seconds}}
  let exactPage=false;
  for(const c of claims.filter(x=>typeof x.quote==='string'&&typeof x.what==='string')){
   p.rawQuotes++;
   const exact=base.quotedIn(c.quote,text),old=base.quotedIn(c.quote,first.text),now=a.quotedIn(c.quote,next.text);
   if(!exact){p.baseNonmatchingVisible+=Number(old);p.nonmatchingVisible+=Number(now);continue}
   exactPage=true;p.exactQuotes++;p.baseVisible+=Number(old);p.visible+=Number(now);
   const item={line:i+1,urlSha256:sha(url),quoteSha256:sha(c.quote),bodySha256:sha(text),historicalModelSeconds:r.seconds};
   if(!old&&now)p.gained.push(item);if(old&&!now)p.lost.push(item);
  }
  if(exactPage&&!on)p.offTopicWithRawExactQuote++;
 }
 p.emptyLexicalOnTopicAggregateSeconds=Math.round(p.emptyLexicalOnTopicAggregateSeconds*100)/100;
 summary.push(p);
}
assert.equal(summary.length,2);
const pass=summary[0].baseVisible===129&&summary[0].visible===132&&summary[0].exactQuotes===148&&summary[0].gained.length===3&&summary[0].lost.length===0&&summary[1].baseVisible===4&&summary[1].visible===4&&summary[1].lost.length===0&&summary.every(x=>x.nonmatchingVisible===x.baseNonmatchingVisible);
console.log(JSON.stringify({baseBlob:base.sha,workerBlob:a.sha,pass,sourceGateAndDefaultSelectionUnchanged:true,allSelectedSourceSentencesLiteralAndCitationsResolved:true,cohorts:summary},null,2));
if(!pass)process.exitCode=1;
