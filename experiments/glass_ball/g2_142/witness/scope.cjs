'use strict';
const fs=require('fs'),assert=require('node:assert/strict'),ts=require('typescript'),{DatabaseSync}=require('node:sqlite'),{createHash}=require('crypto');
const [repo,ledger]=process.argv.slice(2),src=fs.readFileSync(repo,'utf8'),sf=ts.createSourceFile(repo,src,ts.ScriptTarget.Latest,true);assert.equal(sf.parseDiagnostics.length,0);
const bytes=fs.readFileSync(ledger),sha=createHash('sha256').update(bytes).digest('hex');assert.equal(sha,'d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295');
let quote;function visit(x){if(!x||typeof x!=='object')return;if(x.id==='f6622532c8d'&&x.quote)quote=x;for(const y of Object.values(x))visit(y)}visit(JSON.parse(bytes));assert.equal(quote.quote,'Under 50 gallon (interceptors): $200 (pump $150 + dump $50)');assert.equal(quote.low,200);
const db=new DatabaseSync(':memory:');
db.exec(`CREATE TABLE research_claims(id TEXT,orchestration_id TEXT, accepted INT, source_url TEXT, structural_finding TEXT, structural_amount_cents INT, created_at TEXT, claim TEXT);
CREATE TABLE research_orchestrations(id TEXT,project_id TEXT);
CREATE TABLE russell_missions(orchestration_id TEXT,candidate_id TEXT,project_id TEXT);
CREATE TABLE russell_candidates(id TEXT,project_id TEXT,title TEXT,statement TEXT,created_at TEXT);
CREATE TABLE cash_needs(project_id TEXT,request_key TEXT,candidate_id TEXT);
CREATE TABLE cash_discovery_rounds(project_id TEXT,candidate_id TEXT,bucket_id TEXT);
CREATE TABLE construction_facts(source_claim_id TEXT);`);
const add=(table,values)=>db.prepare('INSERT INTO '+table+' VALUES('+values.map(()=>'?').join(',')+')').run(...values);
function row(id,op='P',mp='P',kp='P',rp='P',suffix='123456789abc'){
 const o='orch-'+id,k='cand-'+id;add('research_orchestrations',[o,op]);add('research_claims',[id,o,1,quote.url,null,null,'t',quote.quote]);add('russell_missions',[o,k,mp]);add('russell_candidates',[k,kp,'Causal unknown: what buyers described as "Commercial kitchens" pay','For causal graph price:ind_kitchen, establish from sourced evidence: buyer price','t']);add('cash_needs',['P','goal-price-'+id,k]);add('cash_discovery_rounds',[rp,k,'goal-X-mx-'+suffix]);
}
row('control');row('cross-orch','X','P','P','P');row('cross-mission','P','X','P','P');row('cross-candidate','P','P','X','P');row('foreign-round','P','P','P','X');row('another-local','P','P','P','P','222222222222');
let i=0;for(;i<201;i++)row('bulk'+i,'P','P','P','P','333333333333');
const getDb=()=>({all:async(sql,args)=>db.prepare(sql).all(...args)}),mapClaim=r=>r;
function fn(name){const n=sf.statements.find(x=>ts.isFunctionDeclaration(x)&&x.name?.text===name);assert.ok(n);const out=ts.transpileModule(n.getText(sf).replace(/^export /,''),{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});assert.equal(out.diagnostics.length,0);return new Function('getDb','mapClaim',out.outputText+'\nreturn '+name)(getDb,mapClaim)}
const producer=fn('unfiledConstructedRoundClaims'),reader=fn('constructedRoundBuckets'),asks=fn('goalPriceIdeasOfClaims'),scope=fn('claimsAnsweringScope'),undeclared=fn('undeclaredGoalPriceClaims');
const results=[];async function t(name,body){try{await body();results.push({name,pass:true})}catch(e){results.push({name,pass:false,error:e.message})}}
(async()=>{
 const candidates=['control','cross-orch','cross-mission','cross-candidate','foreign-round','another-local'];
 const a=await producer('P','',1000),b=await reader('P',candidates),c=await asks('P',candidates),d=await scope('P','price:'),e=await undeclared('P','',1000);
 for(const id of ['cross-orch','cross-mission','cross-candidate','foreign-round']){
  await t('constructed producer excludes '+id,()=>assert.equal(a.some(x=>x.claim.id===id),false));
  await t('retained-row context excludes '+id,()=>assert.equal(b.has(id),false));
 }
 for(const id of ['cross-orch','cross-mission','cross-candidate']){
  await t('asked-price lookup excludes '+id,()=>assert.equal(c.has(id),false));
  await t('scope answer excludes '+id,()=>assert.equal(d.some(x=>x.claim.id===id),false));
  await t('undeclared asked-price producer excludes '+id,()=>assert.equal(e.some(x=>x.id===id),false));
 }
 await t('local scoped source remains through producer, reader, asks and query',()=>{for(const id of ['control','another-local']){assert.equal(a.find(x=>x.claim.id===id).claim.claim,quote.quote);assert.ok(b.has(id));assert.ok(c.has(id));assert.ok(d.some(x=>x.claim.id===id));assert.ok(e.some(x=>x.id===id));}});
 await t('foreign round does not erase independently same-project ask',()=>{assert.ok(c.has('foreign-round'));assert.ok(d.some(x=>x.claim.id==='foreign-round'));assert.ok(e.some(x=>x.id==='foreign-round'))});
 await t('all 201 same-project asks retain chunk boundary',async()=>assert.equal((await asks('P',Array.from({length:201},(_,i)=>'bulk'+i))).size,201));
 await t('existing fact exclusion and cursor remain',async()=>{add('construction_facts',['control']);assert.ok(!(await producer('P','',1000)).some(x=>x.claim.id==='control'));assert.ok(!(await undeclared('P','',1000)).some(x=>x.id==='control'));assert.ok((await producer('P','control',1000)).every(x=>x.claim.id>'control'))});
 const source=Buffer.from(src),receipt={classification:'controlled cross-project row linkage replay on exact D9 retained quote; no actual native project/mission/round linkage claimed; exact source SQL in minimal in-memory SQLite, not full application or review',sourceBlob:createHash('sha1').update('blob '+source.length+'\0').update(source).digest('hex'),ledgerSha256:sha,sourceFindingId:quote.id,passed:results.filter(x=>x.pass).length,total:results.length,results};console.log(JSON.stringify(receipt,null,2));if(receipt.passed!==receipt.total)process.exitCode=1;
})().catch(e=>{console.error(e);process.exitCode=2});
