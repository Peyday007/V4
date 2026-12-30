'use strict';
const fs=require('fs'),crypto=require('crypto'),assert=require('assert/strict'),ts=require('typescript');
const [before,after,receiptPath,ledgerPath,reportPath]=process.argv.slice(2);
const sha=x=>crypto.createHash('sha256').update(x).digest('hex');
const blob=x=>crypto.createHash('sha1').update('blob '+Buffer.byteLength(x)+'\0').update(x).digest('hex');
const receipt=JSON.parse(fs.readFileSync(receiptPath));
assert.equal(sha(fs.readFileSync(receiptPath)), 'ddb5e1ae531aa7d5a062f151f4ecbf1c75d24161b07508c7a50ab63cd3ad4c80');
assert.equal(sha(receipt.rows[0].page.text),receipt.body_sha256);
assert(receipt.rows.every(r=>r.page.text===receipt.rows[0].page.text&&JSON.parse(r.content).findings.length===0));
const ledgerRaw=fs.readFileSync(ledgerPath);
assert.equal(sha(ledgerRaw),'d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295');
const report=fs.readFileSync(reportPath);
assert.equal(sha(report),'139289de98495540f3365185fcce1352c8a4827c56088e596cdf91aed28b7600');
const actualRows=report.toString().split('\n').filter(x=>x.includes(' producer metadata ')&&x.includes(' event=')).map(x=>JSON.parse(x.slice(x.indexOf('{'))));
assert.equal(actualRows.length,14);
const actualEmpty=actualRows.flatMap(e=>e.completion.calls.filter(c=>e.route.selected==='groq/openai/gpt-oss-120b'&&c.phase==='standing claims extraction'&&c.result==='empty'&&c.metadata?.finishReason==='length'&&c.metadata?.maxTokens===8000&&c.metadata?.completionTokens===4096));
assert.equal(actualEmpty.length,18);
const calls={
  apparentUnfitRoutes:actualRows.filter(e=>e.route.reason==='PREFERRED_CHECKER_UNFIT').length,
  emptyLength:actualEmpty.length,reportedCompletionTokens:actualEmpty.reduce((n,e)=>n+e.metadata.completionTokens,0)
};
function api(path){
 const src=fs.readFileSync(path,'utf8'), sf=ts.createSourceFile(path,src,ts.ScriptTarget.Latest,true);
 assert.equal(sf.parseDiagnostics.length,0);
 const find=name=>sf.statements.find(x=>x.name?.text===name||x.declarationList?.declarations.some(y=>y.name?.text===name));
 const get=name=>{const n=find(name);assert(n,name);return n.getText(sf).replace(/^export\s+/,'')};
 const fragment=find('fragment');
 const pick=name=>{const n=fragment.body.statements.find(x=>x.declarationList?.declarations.some(y=>y.name?.text===name));assert(n,name);return n.getText(sf)};
 const block=['numbered','sources','prompt'].map(pick).join('\n');
 const names=['SOURCE_CHARS','PAGE_READ_CHARS','SHORT_FIGURE','STOP','stem','ASK_WORDS','GENERIC_WORDS','focusTerms','subjectTerms','pageBearsOn','sentencesOf','pageSentences','REF','SFORM','referencesIn','sourceNumber','CITATION_KEYS','citationValue','resolveCitation','citedExcerpt'];
 if(find('renderNumberedSources'))names.push('renderNumberedSources');
 const tr=ts.transpileModule(names.map(get).join('\n')+'\nfunction render(readable,focus,brief,lanes,claimSchema,PARTIAL_EVIDENCE,standing){const lanePriority=""; const extractionSchema=claimSchema;'+block+'\nreturn {numbered,sources,prompt};}\nreturn {render,citedExcerpt,subjectTerms,pageBearsOn,pageSentences,PAGE_READ_CHARS};',{compilerOptions:{target:ts.ScriptTarget.ES2022},reportDiagnostics:true});
 assert.equal(tr.diagnostics.filter(x=>x.category===ts.DiagnosticCategory.Error).length,0);
 const full=ts.transpileModule(src,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.ESNext},reportDiagnostics:true});
 assert.equal(full.diagnostics.filter(x=>x.category===ts.DiagnosticCategory.Error).length,0);
 return {blob:blob(src),...new Function(tr.outputText)()};
}
const a=api(before),b=api(after);
const [u1,u2]=receipt.rows.map(r=>r.page.url), body=receipt.rows[0].page.text.slice(0,a.PAGE_READ_CHARS);
const row=(url,text=body)=>({url,text,asked:url});
const brief={question:receipt.rows[0].needs.join(' '),scope:{}},lanes=[{id:'lane',description:'buyer evidence'}],focus=[brief.question,lanes[0].description,JSON.stringify(brief.scope)].join(' ');
const cases=[
 ['actual same-origin identical inspected pages, two historical empty outputs',[row(u1),row(u2)],1],
 ['related later source retained',[row(u1),row(u2),row('https://www.projectionhub.com/controlled-later','CONTROLLED buyer paid $325 for a single bathtub refinishing transaction. '.repeat(12))],1],
 ['different origin copied text',[row(u1),row('https://other.invalid/controlled')],0],
 ['different port copied text',[row(u1),row('https://www.projectionhub.com:8443/controlled')],0],
 ['same origin changed text',[row(u1),row(u2,body+'\nControlled changed terms: different buyer paid $725.')],0],
 ['same final URL changed text',[row(u1),row(u1,body+'\nControlled changed terms: different buyer paid $725.')],0],
 ['no numbered sentences',[row(u1,'short'),row(u2,'short')],0],
 ['nonadjacent copies retain middle source',[row(u1),row('https://other.invalid/controlled'),row(u2)],1],
 ['three aliases refer to original by number',[row(u1),row(u2),row('https://www.projectionhub.com/controlled-c')],2],
 ['same origin related different evidence',[row(u1,'Controlled buyer evidence for bathtub refinishing, $325 per property. '.repeat(10)),row(u2,'Controlled supplier terms for bathtub refinishing, $225 per property. '.repeat(10))],0],
 ['malformed origin remains separate',[row('invalid a'),row('invalid b')],0],
 ['short duplicate would grow prompt',[row(u1,'A valid short sentence about this buyer.'),row(u2,'A valid short sentence about this buyer.')],0]
];
const groups=new Map();
for(const c of Object.values(JSON.parse(ledgerRaw).claims)){if(typeof c.url==='string'&&typeof c.quote==='string'){if(!groups.has(c.url))groups.set(c.url,[]);groups.get(c.url).push(c)}}
for(const claims of groups.values())for(let i=1;i<claims.length;i++){
 const l=claims[i-1],r=claims[i];if(l.quote===r.quote)continue;
 // Actual separate source receipts, not historical full native pages.
 cases.push(['D9 different receipts at same real URL '+l.id+' / '+r.id,[row(l.url,l.quote),row(r.url,r.quote)],0]);
}
let checks=0,failed=[];
function check(name,fn){checks++;try{fn()}catch(e){failed.push({name,reason:e.message})}}
const results=[];
for(const [name,rows,expected] of cases){
 const render=(api,standing)=>api.render(rows,focus,brief,lanes,{},'',standing);
 const old=render(a,true),next=render(b,true),ordinary=render(b,false),ordinaryOld=render(a,false);
 const aliases=next.sources.split('\n').filter(x=>x.includes('identical inspected text and sentence numbering')).length;
 check(name+' expected alias count',()=>assert.equal(aliases,expected));
 check(name+' source ids',()=>assert.deepEqual(next.sources.split('\n').filter(x=>/^SOURCE \d+ — /.test(x)),rows.map((r,i)=>'SOURCE '+(i+1)+' — '+r.url)));
 check(name+' no increased prompt bytes',()=>assert(Buffer.byteLength(next.prompt)<=Buffer.byteLength(old.prompt)));
 check(name+' ordinary unchanged',()=>assert.deepEqual(ordinary,ordinaryOld));
 check(name+' full citation arrays unchanged',()=>assert.deepEqual(next.numbered,old.numbered));
 if(expected===0)check(name+' negative control source text exact',()=>assert.equal(next.sources,old.sources));
 for(let i=0;i<next.numbered.length;i++){
   const n=next.numbered[i];
   for(let j=0;j<n.sentences.length;j++){
     const ref={source:i+1,sentences:[j+1]}, prior=a.citedExcerpt(ref,old.numbered);
     check(name+' valid reference '+i+'/'+j,()=>assert.deepEqual(b.citedExcerpt(ref,next.numbered),prior));
   }
   check(name+' bad sentence '+i,()=>assert.equal(b.citedExcerpt({source:i+1,sentences:[n.sentences.length+1]},next.numbered),null));
 }
 check(name+' bad source',()=>assert.equal(b.citedExcerpt({source:rows.length+1,sentences:[1]},next.numbered),null));
 results.push({name,expected,aliases,oldBytes:Buffer.byteLength(old.prompt),newBytes:Buffer.byteLength(next.prompt),oldSourceBytes:Buffer.byteLength(old.sources),newSourceBytes:Buffer.byteLength(next.sources),numberedDigest:sha(JSON.stringify(next.numbered))});
}
const result={baseBlob:a.blob,workerBlob:b.blob,actualSourceReceipt:sha(fs.readFileSync(receiptPath)),actualBodyDigest:receipt.body_sha256,actualNativeReport:sha(report),native:calls,actualPair:results[0],d9Pairs:cases.length-12,checks,passed:checks-failed.length,failed,results,limitations:'Historical actual source pages combined into a controlled prompt, not a captured joint native request; current native failures lack exact inputs. D9 same-URL archive excerpts are changed-body negative controls, not V5 page snapshots. No model response/test, admission, time or actual cost improvement.'};
console.log(JSON.stringify(result,null,2));
if(failed.length)process.exitCode=1;
