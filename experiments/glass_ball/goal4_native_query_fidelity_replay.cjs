/** Paired exact native routing/transport normalization; historical V4 search receipts are inputs,
 * not native results. No provider call, no market claim, no independent qualification. */
const fs=require('node:fs'),ts=require('typescript'),assert=require('node:assert/strict'),crypto=require('node:crypto');
const [basePath,workerPath,discoverPath,firstLedger,secondLedger]=process.argv.slice(2);
const sha=x=>crypto.createHash('sha256').update(x).digest('hex');
const blob=x=>crypto.createHash('sha1').update('blob '+Buffer.byteLength(x)+'\0').update(x).digest('hex');
function api(path){
 const src=fs.readFileSync(path,'utf8'),sf=ts.createSourceFile(path,src,ts.ScriptTarget.Latest,true);assert.equal(sf.parseDiagnostics.length,0);
 const find=name=>sf.statements.find(n=>n.name?.text===name||n.declarationList?.declarations.some(d=>d.name?.text===name));
 const names=['STOP','stem','focusTerms','ASK_WORDS','GENERIC_WORDS','subjectTerms','SEARCH_QUERY_CHARS','searchQueries'];
 if(find('MODEL_SEARCH_QUERY_CHARS')) names.push('MODEL_SEARCH_QUERY_CHARS');
 const tr=ts.transpileModule(names.map(n=>{assert(find(n),n);return find(n).getText(sf).replace(/^export /,'')}).join('\n')+'\nreturn {searchQueries};',{compilerOptions:{target:ts.ScriptTarget.ES2022},reportDiagnostics:true});
 assert.equal(tr.diagnostics.filter(d=>d.category===ts.DiagnosticCategory.Error).length,0);
 const full=ts.transpileModule(src,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.ESNext},reportDiagnostics:true});
 assert.equal(full.diagnostics.filter(d=>d.category===ts.DiagnosticCategory.Error).length,0);
 return {blob:blob(src),...new Function(tr.outputText)()};
}
const provider=fs.readFileSync(discoverPath,'utf8');assert.equal(blob(provider),'c07899b7e08d8c65000710f351ab808a9d1e3c5d');
const ds=ts.createSourceFile(discoverPath,provider,ts.ScriptTarget.Latest,true);const web=ds.statements.find(n=>n.name?.text==='webSearch');
const q=web.body.statements.find(n=>n.declarationList?.declarations.some(d=>d.name?.text==='q'));
const transport=new Function('query',q.getText(ds)+';return q;');
const old=api(basePath),next=api(workerPath);
const dataRaw=fs.readFileSync(firstLedger),heldRaw=fs.readFileSync(secondLedger);
assert.equal(sha(dataRaw),'15ff80689f0a48d0ca308267adb5d06874be0edf7ae668acf439477bb6fdacc9');
assert.equal(sha(heldRaw),'20088ba713157d585d630c5d81835df08226160ce90f686dd4a69b727d130e0d');
const data=JSON.parse(dataRaw),held=JSON.parse(heldRaw);
// Duplicate historical source state is not an independent holdout.
assert.deepEqual(held.search_receipts,data.search_receipts);assert.deepEqual(held.research_decisions,data.research_decisions);
let summary={rows:0,positiveRows:0,emptyRows:0,oldExact:0,newExact:0,oldQueries:0,newQueries:0,changed:0,positiveExactGain:0,emptyExactGain:0,positiveLeadRefsRepresented:0,lostExact:0,fallbackChanged:0,uncappedShortChanged:0,positiveGain:[],emptyGain:[]};
for(const [id,r] of Object.entries(data.search_receipts)){
 const question=data.research_decisions[r.decision_index]?.question,phrase=r.query;assert.equal(typeof question,'string');assert.equal(typeof phrase,'string');
 const b=old.searchQueries(question,[phrase]).map(transport),n=next.searchQueries(question,[phrase]).map(transport),pos=r.lead_ids.length>0,exact=transport(phrase);
 summary.rows++;summary.positiveRows+=+pos;summary.emptyRows+=+!pos;summary.oldQueries+=b.length;summary.newQueries+=n.length;
 assert(b.length<=2&&n.length<=2);assert(n.every(x=>x.length<=240));assert.equal(next.searchQueries(question,[]).join('\n'),old.searchQueries(question,[]).join('\n'));
 summary.oldExact+=+b.includes(exact);summary.newExact+=+n.includes(exact);summary.changed+=+(JSON.stringify(b)!==JSON.stringify(n));
 if(phrase.length<=120)summary.uncappedShortChanged+=+(JSON.stringify(b)!==JSON.stringify(n));
 if(JSON.stringify(b.slice(1))!==JSON.stringify(n.slice(1)))summary.fallbackChanged++;
 if(b.includes(exact)&&!n.includes(exact))summary.lostExact++;
 if(n.includes(exact)&&!b.includes(exact)){
  const item={id,questionSha256:sha(question),querySha256:sha(phrase),length:phrase.length,oldWireSha256:sha(b[0]??''),leadRefs:r.lead_ids.length,providerErrorCount:r.provider_errors.length};
  if(pos){summary.positiveExactGain++;summary.positiveLeadRefsRepresented+=r.lead_ids.length;summary.positiveGain.push(item)}else{summary.emptyExactGain++;summary.emptyGain.push(item)}
 }
}
const subject='What evidence for a "freight brokerage" describes shipper payment?';
const long='freight brokerage '+('terms ').repeat(40)+'last authority';
const samePrefix='freight brokerage '+('terms ').repeat(19);
const controls=[
 ['blank/corrupt ignored',subject,[null,{},'',42],['freight brokerage']],
 ['off-topic not admitted',subject,['weighted MaxSAT benchmark','occupational wage data'],['freight brokerage']],
 ['short phrase unchanged',subject,['Freight brokerage shipper payment'],['Freight brokerage shipper payment','freight brokerage']],
 ['normalized duplicates',subject,['  freight   brokerage ', 'FREIGHT BROKERAGE'],['freight brokerage']],
 ['long model phrase reaches provider cap',subject,[long],[transport(long),'freight brokerage']],
 ['two query maximum',subject,['freight brokerage first','freight brokerage second','freight brokerage third'],['freight brokerage first','freight brokerage']],
 ['quoted fallback stays bounded', 'Find "'+'freight '.repeat(14)+'brokerage" and "'+'shipper '.repeat(14)+'payment".',[],old.searchQueries('Find "'+'freight '.repeat(14)+'brokerage" and "'+'shipper '.repeat(14)+'payment".',[])],
 ['fallback remains short', 'Freight brokerage '+('terms ').repeat(40),[],old.searchQueries('Freight brokerage '+('terms ').repeat(40),[])],
 ['nonmatching long remains refused',subject,['weighted MaxSAT '+('benchmark ').repeat(40)],['freight brokerage']],
 ['model phrase exactly fallback then second long',subject,['freight brokerage',long],['freight brokerage',transport(long)]],
 ['two long model phrases still bounded with dedup',subject,[samePrefix+'first',samePrefix+'second'],[transport(samePrefix+'first'),'freight brokerage']],
];
const tests=controls.map(([label,q,p,expected])=>{const actual=next.searchQueries(q,p);return {label,pass:JSON.stringify(actual)===JSON.stringify(expected),count:actual.length}});
let pass=summary.rows===211&&summary.positiveRows===42&&summary.oldExact===184&&summary.newExact===195&&summary.positiveExactGain===7&&summary.emptyExactGain===4&&summary.lostExact===0&&summary.fallbackChanged===0&&summary.uncappedShortChanged===0&&summary.oldQueries===summary.newQueries&&tests.every(t=>t.pass);
console.log(JSON.stringify({baseBlob:old.blob,workerBlob:next.blob,transportBlob:blob(provider),ledgerSha256:sha(dataRaw),duplicateInheritedLedgerSha256:sha(heldRaw),historicalSourceRowsAreNotNativeOutcomes:true,pass,summary,controls:tests},null,2));
if(!pass)process.exitCode=1;
