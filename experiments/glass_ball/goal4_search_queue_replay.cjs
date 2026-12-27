const fs=require('node:fs'),assert=require('node:assert/strict'),crypto=require('node:crypto');
const ts=require(process.env.TYPESCRIPT_MODULE||'typescript');
const [path,mode,receiptPath]=process.argv.slice(2),source=fs.readFileSync(path,'utf8'),receipt=JSON.parse(fs.readFileSync(receiptPath,'utf8'));
assert(['red','green'].includes(mode));const green=mode==='green';
const transpiled=ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022},reportDiagnostics:true});assert.equal(transpiled.diagnostics.filter(x=>x.category===ts.DiagnosticCategory.Error).length,0);
const hash=s=>crypto.createHash('sha256').update(s).digest('hex');const results=[];
function setup(replies){let t=1_000_000,network=[],i=0;const ex={};const stub={availableKeyedProvider:()=>null,keyedSearch:async()=>null,resetKeyedSearchState:()=>{}};
new Function('exports','require','setTimeout',transpiled.outputText)(ex,(s)=>{assert.equal(s,'./keyedSearch.ts');return stub},(f,ms)=>{t+=Number(ms);f()});
const dep={env:{},nowMs:()=>t,sleepMs:async(ms)=>{t+=ms},fetchImpl:async(url)=>{const query=new URL(url).searchParams.get('q');network.push({query,at:t});const r=replies[i++];assert(r,'unexpected request '+query);if(r.error)throw Error(r.error);return {status:r.status??200,ok:(r.status??200)>=200&&(r.status??200)<300,text:async()=>r.urls.map(u=>`<a href="/?uddg=${encodeURIComponent(u)}">x</a>`).join('')}}};
return {ex,network,call:q=>ex.webSearch(q,dep),advance:ms=>t+=ms};}
(async()=>{
for(const pair of receipt.actual_duplicate_pairs){const [a,b]=pair.rows;
 // Chronology is not recorded: use a controlled separation beyond existing cache TTL;
 // both actually captured candidate lists, even differing/zero, must remain available.
 let h=setup([a,b]);assert.deepEqual(await h.call(pair.query),a.urls);h.advance(6*3600000+1);assert.deepEqual(await h.call(pair.query),b.urls);assert.equal(h.network.length,2);results.push({query:pair.query,case:'actual distinct lists, controlled expired TTL',calls:2,returned:[a.urls,b.urls]});
 // Empty preceding response cannot be substituted for a subsequent real nonempty response.
 if(!a.urls.length){h=setup([a,b]);const ans=await Promise.all([h.call(pair.query),h.call(pair.query)]);assert.deepEqual(ans,[a.urls,b.urls]);assert.equal(h.network.length,2);results.push({query:pair.query,case:'actual zero followed by actual list, controlled concurrent queue',calls:2,returned:ans});}
 // Identical candidate list: choose actual nonempty list (if one exists); overlapping return of
 // the same exact public candidate URLs is a controlled duplicate, not historical concurrency.
 const nonempty=b.urls.length?b:a.urls.length?a:null;if(nonempty){h=setup([nonempty,nonempty]);const ans=await Promise.all([h.call(pair.query),h.call(pair.query)]);assert.deepEqual(ans,[nonempty.urls,nonempty.urls]);assert.equal(h.network.length,green?1:2);assert.equal(h.ex.searchStats.cached,green?1:0);results.push({query:pair.query,case:'actual positive URLs, controlled identical overlapping request',calls:h.network.length,returned:ans});}
}
const a=receipt.actual_duplicate_pairs.find(x=>x.rows.some(r=>r.urls.length)),b=receipt.actual_duplicate_pairs.find(x=>x.query!==a.query&&x.rows.some(r=>r.urls.length)),ra=a.rows.find(r=>r.urls.length),rb=b.rows.find(r=>r.urls.length);
let h=setup([ra,rb]);assert.deepEqual(await Promise.all([h.call(a.query),h.call(b.query)]),[ra.urls,rb.urls]);assert.equal(h.network.length,2);results.push({case:'different exact query never shares',calls:2});
h=setup([{error:'controlled transport failure'},ra]);assert.deepEqual(await Promise.all([h.call(a.query),h.call(a.query)]),[[],ra.urls]);assert.equal(h.network.length,2);results.push({case:'transport error cannot suppress second attempt',calls:2});
h=setup([{...ra,status:503},rb]);assert.deepEqual(await Promise.all([h.call(a.query),h.call(a.query)]),[ra.urls,rb.urls]);assert.equal(h.network.length,2);results.push({case:'HTTP error with candidate links cannot suppress second attempt',calls:2});
h=setup([ra,rb]);assert.deepEqual(await h.call(a.query),ra.urls);assert.deepEqual(await h.call(a.query),ra.urls);assert.equal(h.network.length,1);h.advance(6*3600000+1);assert.deepEqual(await h.call(a.query),rb.urls);assert.equal(h.network.length,2);results.push({case:'existing sequential cache / expiry unchanged',calls:2});
console.log(JSON.stringify({mode,sourceSha256:hash(source),cases:results.length,identicalPositiveCases:results.filter(x=>x.case.includes('identical overlapping')).length,transportCalls:results.reduce((n,x)=>n+x.calls,0),results},null,2));
})().catch(e=>{console.error(e);process.exitCode=1});
