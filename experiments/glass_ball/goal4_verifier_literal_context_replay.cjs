/** Actual captured source/producer quotes projected at native independent-verifier
 * display boundary. No new verifier judgments, source fetch, acceptance or cost. */
const fs=require('node:fs'),ts=require('typescript'),assert=require('node:assert/strict'),crypto=require('node:crypto');
const sha=x=>crypto.createHash('sha256').update(x).digest('hex');
const blob=x=>crypto.createHash('sha1').update('blob '+Buffer.byteLength(x)+'\0').update(x).digest('hex');
const [basePath,workerPath,main,held,rawLog]=process.argv.slice(2);
function api(path){
 const s=fs.readFileSync(path,'utf8'),f=ts.createSourceFile(path,s,ts.ScriptTarget.Latest,true);
 assert.equal(f.parseDiagnostics.length,0);
 const find=n=>f.statements.find(x=>x.name?.text===n||x.declarationList?.declarations.some(y=>y.name?.text===n));
 const get=n=>{const a=find(n);assert(a,n);return a.getText(f).replace(/^export\s+/,'')};
 const names=['SOURCE_CHARS','PAGE_READ_CHARS','normal','quotedIn','sentencesOf','SHORT_FIGURE','STOP','stem','focusTerms','pageSentences','takeWave'];
 if(find('verificationPageText'))names.push('verificationPageText');
 if(find('verificationMarketInstruction'))names.push('verificationMarketInstruction');
 // Run the exact verifier page collection + prompt prefix, stopping immediately
 // before any ask. The independent submission/gate is not stubbed as acceptance.
 const verify=get('verify');
 const cut=verify.indexOf('const answer = await askFor');
 assert(cut>0);
 const actual=verify.slice(0,cut)+'return {pages,prompt};\n}';
 const entry=find('verificationPageText')?'verificationPageText':'(source,citing,budget)=>({text:pageSentences(source.slice(0,PAGE_READ_CHARS), citing.map(c=>String(c.claim??"")+" "+String(c.evidenceExcerpt??"")).join(" ")).join("\\n"),extraChars:0})';
 const tr=ts.transpileModule(names.map(get).join('\n')+'\n'+actual+'\nreturn {view:'+entry+',quotedIn,pageSentences,verify};',{compilerOptions:{target:ts.ScriptTarget.ES2022},reportDiagnostics:true});
 const full=ts.transpileModule(s,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.ESNext},reportDiagnostics:true});assert.equal(full.diagnostics.filter(x=>x.category===ts.DiagnosticCategory.Error).length,0);
 assert.equal(tr.diagnostics.filter(x=>x.category===ts.DiagnosticCategory.Error).length,0);
 return {blob:blob(s),...new Function('schemaForModel','ANY_NAMED_MARKET',tr.outputText)(()=>({}),'the market this question names')};
}
const a=api(basePath),b=api(workerPath);
const expected=['f0ac8b7d13d5a7933c61a84e7941d6eb56a9506f03e34c8dd3b89c3772df2275','188c844389cc9cff217e02b19169891f399313d4e9f064781e6789a43b20126d'];
const realLog=fs.readFileSync(rawLog);
assert.equal(sha(realLog),'a8cf40bbb292537bd5ce93c0118a8796fe12fbb675579c02ddd021b56754007a');
assert(realLog.toString().includes('5 × Scope does not match on geography'));
const cases=[];const cohort=[];
for(const [i,f] of [main,held].entries()){
 const raw=fs.readFileSync(f);assert.equal(sha(raw),expected[i]);
 const stats={sourceSha256:sha(raw),pageCalls:0,positivePages:0,rawQuotes:0,exact:0,baseVisible:0,visible:0,nonmatching:0,newNonmatchingVisible:0,baseBytes:0,patchedBytes:0,extraChars:0,gained:[],lost:[]};
 for(const [j,r] of raw.toString().trimEnd().split('\n').map(JSON.parse).entries()){
  const page=r.input?.page;if(!page?.text)continue;
  stats.pageCalls++;let c;try{c=JSON.parse(r.content).findings}catch{};if(!Array.isArray(c)||!c.length)continue;
  const claims=c.filter(x=>typeof x.quote==='string'&&typeof x.what==='string').map((x,k)=>({claimId:'projection-'+k,sourceUrl:page.url,claim:x.what,evidenceExcerpt:x.quote}));
  if(!claims.length)continue;
  stats.positivePages++;const source=page.text.slice(0,60000);
  const old=a.view(source,claims,1800),next=b.view(source,claims,1800);
  assert(next.text.startsWith(old.text));assert(next.extraChars<=1800);assert.equal(next.text.length-old.text.length,next.extraChars);
  stats.baseBytes+=Buffer.byteLength(old.text);stats.patchedBytes+=Buffer.byteLength(next.text);stats.extraChars+=next.extraChars;
  for(const claim of claims){
   const q=claim.evidenceExcerpt;stats.rawQuotes++;
   const exact=a.quotedIn(q,source),before=a.quotedIn(q,old.text),after=b.quotedIn(q,next.text);
   if(!exact){stats.nonmatching++;stats.newNonmatchingVisible+=Number(!before&&after);continue;}
   stats.exact++;stats.baseVisible+=Number(before);stats.visible+=Number(after);
   const item={line:j+1,urlSha256:sha(page.url),bodySha256:sha(source),quoteSha256:sha(q)};
   if(!before&&after){stats.gained.push(item);cases.push({source,claim,claims,url:page.url});}
   if(before&&!after)stats.lost.push(item);
  }
 }
 cohort.push(stats);
}
async function run(){
 const results=[];const test=async(name,fn)=>{try{await fn();results.push({name,pass:true})}catch(e){results.push({name,pass:false,error:String(e.message)})}};
 await test('real captured citations restored and no previous visible exact citation lost',()=>{
 assert.equal(cohort[0].exact,148);assert.equal(cohort[0].baseVisible,144);assert.equal(cohort[0].visible,148);assert.equal(cohort[0].gained.length,4);
 assert.equal(cohort[1].exact,4);assert.equal(cohort[1].visible,4);assert(cohort.every(x=>!x.lost.length&&!x.newNonmatchingVisible));});
 // Fixed source fixture whose long line is omitted by sentencesOf, not fake production evidence.
 const omitted='Customer signed the actual service agreement on Monday.';
 const text='x'.repeat(850)+' '+omitted+' The contract explicitly excludes rush delivery. '+'y'.repeat(850);
 const claim={claimId:'c',sourceUrl:'https://example.invalid/1',claim:'delivery terms',evidenceExcerpt:omitted};
 await test('unique literal quote regains adverse neighboring context from source',()=>{const v=b.view(text,[claim],1800);assert(v.text.includes(omitted));assert(v.text.includes('explicitly excludes rush delivery'));assert(v.extraChars>0)});
 await test('nonliteral and ambiguous locator receive no invented source text',()=>{for(const [t,q] of [[text,'Invented payment amount $999.'],[text+' '+text,omitted]])assert.equal(b.view(t,[{...claim,evidenceExcerpt:q}],1800).extraChars,0)});
 await test('zero/small budget, already visible quote, overlong or short locator unchanged',()=>{const already='A long enough visible line states '+omitted; for(const [t,q,budget] of [[text,omitted,0],[text,omitted,25],[already,omitted,1800],[text,'x'.repeat(801),1800],[text,'Monday',1800]])assert.equal(b.view(t,[{...claim,evidenceExcerpt:q}],budget).extraChars,0)});
 await test('no duplicate added span for repeated claims',()=>{assert.deepEqual(b.view(text,[claim,claim],1800),b.view(text,[claim],1800));assert(b.view(text,[claim],1800).extraChars>0)});
 await test('full native verifier rendering preserves page order, unreadable marker, prompt-wide budget, one fetch per URL',async()=>{
 const claims=[],pages=new Map();for(let i=0;i<9;i++){const url='https://example.invalid/'+i,quote=omitted+' '+i;claims.push({...claim,claimId:'c'+i,sourceUrl:url,evidenceExcerpt:quote});pages.set(url,{readable:i!==8,text:text.replace(omitted,quote),reason:'CONTROLLED_UNREADABLE'})}
 claims.push({...claims[0],claimId:'repeat'});
 const calls=[];const result=await b.verify({fetchSource:async url=>{calls.push(url);return pages.get(url)}},{claimsToVerify:claims,fragment:{question:'controlled question',geography:'Michigan'}});
 assert.deepEqual(calls,[...pages.keys()]);assert.deepEqual([...result.pages.keys()],[...pages.keys()]);assert.equal(result.pages.get(claims[8].sourceUrl),'UNREADABLE: CONTROLLED_UNREADABLE');
 const baseline=await a.verify({fetchSource:async url=>pages.get(url)},{claimsToVerify:claims,fragment:{question:'controlled question',geography:'Michigan'}});
 let added=0;for(const [url,view] of result.pages){const old=baseline.pages.get(url);assert(view.startsWith(old));added+=view.length-old.length}assert(added>0&&added<=1800);
 });
 const pass=results.every(x=>x.pass);console.log(JSON.stringify({baseBlob:a.blob,workerBlob:b.blob,actualCloseoutLogSha256:sha(realLog),cohort,results,pass,limitations:'Actual V4 producer claims projected into native V5 verifier view; five native rejected claims have no raw evidence in closeout. No new decisions or admission, paid calls, measured latency or independent qualification.'},null,2));if(!pass)process.exitCode=1;
}
run().catch(e=>{console.error(e);process.exitCode=1});
