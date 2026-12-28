const fs=require('node:fs'),ts=require('typescript'),assert=require('node:assert/strict'),crypto=require('node:crypto');
const [workerPath,receiptPath]=process.argv.slice(2);
const src=fs.readFileSync(workerPath,'utf8'), receipt=JSON.parse(fs.readFileSync(receiptPath,'utf8'));
const sha=s=>crypto.createHash('sha256').update(s).digest('hex');
const blob=crypto.createHash('sha1').update('blob '+Buffer.byteLength(src)+'\0').update(src).digest('hex');
assert.equal(receipt.body_sha256,sha(receipt.rows[0].page.text));
assert(receipt.rows.every(r=>r.page.text===receipt.rows[0].page.text&&JSON.parse(r.content).findings.length===0));
const sf=ts.createSourceFile(workerPath,src,ts.ScriptTarget.Latest,true);assert.equal(sf.parseDiagnostics.length,0);
const lookup=name=>sf.statements.find(x=>x.name?.text===name||x.declarationList?.declarations.some(y=>y.name?.text===name));
const get=name=>{const n=lookup(name);assert(n,name);return n.getText(sf).replace(/^export\s+/,'')};
const fragment=lookup('fragment');
const block=['numbered','sources','prompt'].map(name=>{const n=fragment.body.statements.find(x=>x.declarationList?.declarations.some(y=>y.name?.text===name));assert(n,name);return n.getText(sf)}).join('\n');
const names=['SOURCE_CHARS','PAGE_READ_CHARS','SHORT_FIGURE','STOP','stem','ASK_WORDS','GENERIC_WORDS','focusTerms','subjectTerms','pageBearsOn','sentencesOf','pageSentences','REF','SFORM','referencesIn','sourceNumber','CITATION_KEYS','citationValue','resolveCitation','citedExcerpt'];
// focusTerms and other declarations hoisted; ASK_WORDS and GENERIC_WORDS are after STOP/stem.
if(lookup('renderNumberedSources'))names.push('renderNumberedSources');
const source=names.map(get).join('\n')+'\nfunction render(readable,focus,brief,lanes,claimSchema,PARTIAL_EVIDENCE){'+block+'\nreturn {numbered,sources,prompt};}\nreturn {render,citedExcerpt,subjectTerms,pageBearsOn,pageSentences,PAGE_READ_CHARS};';
const tr=ts.transpileModule(source,{compilerOptions:{target:ts.ScriptTarget.ES2022},reportDiagnostics:true});
assert.equal(tr.diagnostics.filter(x=>x.category===ts.DiagnosticCategory.Error).length,0);
const api=new Function(tr.outputText)();
const [a,b]=receipt.rows.map(r=>r.page.url), body=receipt.rows[0].page.text.slice(0,api.PAGE_READ_CHARS);
const brief={question:receipt.rows[0].needs.join(' '),scope:{}},lanes=[{id:'lane',description:'buyer evidence'}], focus=[brief.question,lanes[0].description,JSON.stringify(brief.scope)].join(' ');
const row=(url,text=body)=>({url,text,asked:url});
const result=[];
function check(name,rows,expectedAliases){
 const {numbered,sources,prompt}=api.render(rows,focus,brief,lanes,{},'');
 const headings=sources.split('\n').filter(x=>/^SOURCE \d+ — /.test(x));
 const aliases=sources.split('\n').filter(x=>x.includes('identical inspected text and sentence numbering'));
 const expected=rows.map((r,i)=>'SOURCE '+(i+1)+' — '+r.url);
 assert.deepEqual(headings,expected,name+' source identities');
 const quotes=[];
 for(let i=0;i<rows.length;i++){
   const original=api.pageSentences(rows[i].text,focus);
   assert.deepEqual(numbered[i],{url:rows[i].url,sentences:original});
   if(original.length){
     const c=api.citedExcerpt({source:i+1,sentences:[1]},numbered);
     assert.deepEqual(c,{url:rows[i].url,excerpt:original[0].slice(0,800),locator:'sentence 1'});
     assert.equal(api.citedExcerpt({source:i+1,sentences:[original.length+1]},numbered),null);
     quotes.push({id:i+1,url:c.url,sha:sha(c.excerpt)});
   }
 }
 const pass=aliases.length===expectedAliases;
 result.push({name,pass,sourceIds:headings,expectedAliases,aliases:aliases.length,bytes:Buffer.byteLength(prompt),sourceBytes:Buffer.byteLength(sources),quotes,numberedSHA:sha(JSON.stringify(numbered)),nonAliasBodyRetained:expectedAliases===0?numbered.every((r,i)=>!r.sentences.length||sources.includes('[S'+(i+1)+'.1] '+r.sentences[0])):null});
}
check('actual distinct recorded URLs / identical captured text / two empty historical outputs',[row(a),row(b)],1);
check('controlled related third page retained',[row(a),row(b),row('https://www.projectionhub.com/controlled-later','CONTROLLED buyer paid $325 for a single bathtub refinishing transaction. '.repeat(12))],1);
check('controlled different origin same body',[row(a),row('https://other.invalid/controlled')],0);
check('controlled different port same body',[row(a),row('https://www.projectionhub.com:8443/controlled')],0);
const changed=body+'\nControlled changed terms: different buyer paid $725.';
check('controlled same origin changed text',[row(a),row(b,changed)],0);
check('controlled same final changed text',[row(a),row(a,changed)],0);
check('controlled same origin identical text but no numbered sentences',[row(a,'short'),row(b,'short')],0);
check('controlled nonadjacent duplicate keeps middle identity',[row(a),row('https://other.invalid/controlled'),row(b)],1);
check('controlled three aliases use original independently numbered citation IDs',[row(a),row(b),row('https://www.projectionhub.com/controlled-c')],2);
check('controlled distinct same-origin pages with only shared topic',[row(a,'Controlled buyer evidence for bathtub refinishing, $325 per property. '.repeat(10)),row(b,'Controlled supplier terms for bathtub refinishing, $225 per property. '.repeat(10))],0);
check('controlled nonparseable origin remains separate',[row('invalid a'),row('invalid b')],0);
const actualGate=api.pageBearsOn(body,api.subjectTerms(brief.question));
const passed=result.filter(r=>r.pass).length;
console.log(JSON.stringify({blob,receipt_sha256:sha(fs.readFileSync(receiptPath)),actual_raw_body_sha256:receipt.body_sha256,actual_gate_on_native_projection:actualGate,passed,total:result.length,results:result},null,2));
if(passed!==result.length||result.some(r=>r.nonAliasBodyRetained===false))process.exitCode=1;
