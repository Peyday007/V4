'use strict';
// Actual protected D9 source receipts mapped into a controlled diagnostic quantity.
// Source findings lack observation/validity dates. Do not add them, claim fitness,
// qualification, collected cash or transfer between the reported units/scopes.
const fs=require('node:fs'),assert=require('node:assert/strict'),crypto=require('node:crypto'),ts=require('typescript');
const root=process.argv[2], bytes=fs.readFileSync('receipts/public-research-state.json');
assert.equal(crypto.createHash('sha256').update(bytes).digest('hex'),'d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295');
const ids=['ff97ea14f73','faa51b7cbc7'], found=new Map();
function visit(x){if(!x||typeof x!=='object')return;if(ids.includes(x.id)&&x.quote)found.set(x.id,x);for(const v of Object.values(x))visit(v)}
visit(JSON.parse(bytes));assert.equal(found.size,2);
const p=ts.transpileModule(fs.readFileSync(root+'/server/services/quant/pool.ts','utf8'),{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});assert.equal(p.diagnostics.length,0);
const exportsObj={};new Function('exports',p.outputText)(exportsObj);const now=new Date('2026-12-29T06:00:00Z');let n=0;
for(const id of ids){const e=found.get(id);assert.equal(e.low,30);assert.equal(e.high,30);assert.match(e.quote,/Minimum charge: \$30\.00/);assert.equal(new URL(e.url).hostname.replace(/^www\./,''),'commercialfilterservice.com');assert(!Object.keys(e).some(k=>/observedAt|validUntil|sourceDate|retrievedAt/.test(k)));
  const obs={id,value:{kind:'POINT',value:e.low},context:{scope:e.scope,unit:e.unit},lineage:['actual-url:'+e.url],source:{kind:'OTHER',ref:e.url}};
  const q={key:'advertised-minimum',label:'Advertised one visit minimum',unit:e.unit,kind:'POSITIVE',context:{scope:e.scope,unit:e.unit},material:['scope','unit'],observations:[obs],freshDays:30};
  const r=exportsObj.classify(q,now);assert.equal(r.direct.length,1);assert.equal(r.direct[0].obs.id,id);assert.equal(r.direct[0].obs.observedAt,undefined);assert.equal(r.direct[0].obs.validUntil,undefined);assert.deepEqual(r.direct[0].obs.lineage,obs.lineage);n++; console.log('PASS',id,'same-scope undated advertised minimum kept without inventing dates or lineage, diagnostic only');
  const refused=exportsObj.classify({...q,context:{...q.context,unit:'USD per completed month'}},now);assert.equal(refused.direct.length,0);assert.equal(refused.excluded.length,1);assert.match(refused.excluded[0].reason,/different unit/);n++;console.log('PASS',id,'incompatible material unit refused');
}console.log('RESULT',n+'/4 (no independent qualification; no native persisted outcome; actual source receipts, controlled projection)');
