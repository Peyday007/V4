const fs = require('node:fs'), assert = require('node:assert/strict'), crypto = require('node:crypto');
const ts = require(process.env.TYPESCRIPT_MODULE || 'typescript');
const [discoverPath, workerPath, mode, receiptPath] = process.argv.slice(2);
assert(['red','green'].includes(mode));
const green = mode === 'green', r = JSON.parse(fs.readFileSync(receiptPath,'utf8'));
const hash = s => crypto.createHash('sha256').update(s).digest('hex');
const blob = s => crypto.createHash('sha1').update('blob '+Buffer.byteLength(s)+'\0').update(s).digest('hex');
const discover = fs.readFileSync(discoverPath,'utf8'), worker = fs.readFileSync(workerPath,'utf8');
const tr = ts.transpileModule(discover,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022},reportDiagnostics:true});
assert.equal(tr.diagnostics.filter(x=>x.category===ts.DiagnosticCategory.Error).length,0);
const ex = {}, keyed={availableKeyedProvider:()=>null,keyedSearch:async()=>null,resetKeyedSearchState:()=>{}};
new Function('exports','require',tr.outputText)(ex,s=>{assert.equal(s,'./keyedSearch.ts');return keyed;});
const sf = ts.createSourceFile(workerPath,worker,ts.ScriptTarget.Latest,true);
assert.equal(sf.parseDiagnostics.length,0);
const frag = sf.statements.find(x=>x.name?.text==='fragment'); assert(frag);
let scopeInit, readCall, writeCall;
const walk = n => { if(ts.isVariableDeclaration(n)&&n.name.getText(sf)==='readMemoryScope') scopeInit=n.initializer.getText(sf);
 if(ts.isCallExpression(n)&&n.expression.getText(sf)==='readWithoutAnswerFor') readCall=n;
 if(ts.isCallExpression(n)&&n.expression.getText(sf)==='rememberReadWithoutAnswer') writeCall=n;
 ts.forEachChild(n,walk); };
walk(frag);
assert(readCall&&writeCall);
assert.equal(!!scopeInit,green);
if(green) {
 assert.equal(readCall.arguments[2].getText(sf),'readMemoryScope');
 assert.equal(writeCall.arguments[3].getText(sf),'readMemoryScope');
} else { assert.equal(readCall.arguments.length,1);assert.equal(writeCall.arguments.length,2); }
const scopeFor = brief => green?new Function('brief','return '+scopeInit)(brief):'';
const record = (q,urls,t,s) => ex.rememberReadWithoutAnswer(q,urls,t,s);
const before = (q,t,s) => ex.readWithoutAnswerFor(q,t,s);
const T = 6*60*60_000, t=1000000, results=[];
for (const c of r.cohorts) {
 const q=c.needs.join(' '), brief={scope:{population:c.business.customer},evidenceLanes:c.needs.map((description,id)=>({id,description})),acceptableSourceTypes:[],excludedSourceTypes:[],prohibitedEvidence:[],packet:null};
 const s=scopeFor(brief), empty=c.rows.filter(x=>!x.findings.length), pos=c.rows.filter(x=>x.findings.length);
 // Actual mixed-output same-body pair: use its empty address as the aged URL,
 // and the other actual empty URL as the newer negative. Relative times controlled.
 const mixed=empty.find(x=>pos.some(p=>p.url===x.url&&p.body_sha256===x.body_sha256));
 const old=mixed||empty[0], recent=empty.find(x=>x.url!==old.url);
 assert(old&&recent&&pos.length);
 ex.resetSearchState(); record(q,[old.url],t,s); record(q,[recent.url],t+T-1,s);
 const fresh=[...before(q,t+T-1,s)]; assert.deepEqual(fresh,[old.url,recent.url]);
 // Existing fresh duplicate prevention must be identical.
 const aged=[...before(q,t+T,s)];assert.deepEqual(aged,green?[recent.url]:[old.url,recent.url]);
 const candidates=[...new Set(c.rows.map(x=>x.url))];
 const available=candidates.filter(u=>!before(q,t+T,s).has(u));
 const positiveAvailable=pos.filter(p=>available.includes(p.url)).map(p=>p.line);
 assert(available.includes(old.url)===green);
 assert(!available.includes(recent.url));
 for(const p of pos.filter(x=>x.url!==old.url&&x.url!==recent.url)) assert(available.includes(p.url));
 const repairScope=scopeFor({...brief,repair:{reason:'controlled same-scope repair'}});
 assert.equal(repairScope,s);
 // New lane/scope is controlled; use actual alternative candidate buyer and needs for the changed context.
 const other=r.cohorts.find(x=>x!==c);
 const changedScope=scopeFor({...brief,scope:{population:other.business.customer},evidenceLanes:other.needs.map((description,id)=>({id,description}))});
 assert.equal(before(q,t+T-1,changedScope).has(old.url),!green);
 const sameRepair=before(q,t+T-1,repairScope).has(old.url);assert(sameRepair);
 results.push({lines:c.rows.map(x=>x.line),agedUrl:old.url,newerUrl:recent.url,mixedOutputSameBody:!!mixed,freshSuppressed:fresh.length,agedSuppressed:aged.length,available,positiveAvailable,changedScopeSuppressed:before(q,t+T-1,changedScope).has(old.url),sameScopeRepairSuppressed:sameRepair});
 assert.deepEqual([...before(q,t+2*T,s)],[]);
}
const prefix=r.cohorts.map(c=>c.needs.join(' ')).join(' ');assert(prefix.length>600);
ex.resetSearchState();record(prefix+' buyer', ['https://example.invalid/controlled'],t,'');
assert.equal(before(prefix+' supplier',t+1,'').size,green?0:1);
console.log(JSON.stringify({mode,discoverBlob:blob(discover),workerBlob:blob(worker),receiptSha256:hash(fs.readFileSync(receiptPath)),cohorts:results.length,controlledFreshSuppressed:results.reduce((n,x)=>n+x.freshSuppressed,0),controlledAgedSuppressed:results.reduce((n,x)=>n+x.agedSuppressed,0),recordedPositiveLineReachable:results.reduce((n,x)=>n+x.positiveAvailable.length,0),changedScopeSuppressed:results.filter(x=>x.changedScopeSuppressed).length,results},null,2));
