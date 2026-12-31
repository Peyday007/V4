'use strict';
const fs=require('node:fs'),assert=require('node:assert/strict'),ts=require('typescript'),{DatabaseSync}=require('node:sqlite'),{createHash}=require('node:crypto');
const [root,researchPath]=process.argv.slice(2), read=p=>fs.readFileSync(p,'utf8');
function f(p,n){const src=ts.createSourceFile(p,read(p),ts.ScriptTarget.Latest,true);assert.equal(src.parseDiagnostics.length,0);const node=src.statements.find(x=>ts.isFunctionDeclaration(x)&&x.name?.text===n);assert.ok(node,n);return node.getText(src).replace(/^export /,'')}
function make(deps,p,n){const out=ts.transpileModule(f(p,n),{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});assert.equal(out.diagnostics.length,0);return new Function(...Object.keys(deps),out.outputText+'\nreturn '+n)(...Object.values(deps))}
const db=new DatabaseSync(':memory:');db.exec(`
CREATE TABLE research_claims(id TEXT, orchestration_id TEXT);
CREATE TABLE research_orchestrations(id TEXT,project_id TEXT);
CREATE TABLE russell_missions(orchestration_id TEXT,candidate_id TEXT,project_id TEXT);
CREATE TABLE russell_candidates(id TEXT,project_id TEXT,title TEXT,statement TEXT,created_at TEXT);
CREATE TABLE cash_needs(project_id TEXT,request_key TEXT,candidate_id TEXT);
CREATE TABLE cash_opportunities(id TEXT,project_id TEXT,payer TEXT,industry TEXT);
`);
const insert=(t,v)=>db.prepare('INSERT INTO '+t+' VALUES ('+v.map(()=>'?').join(',')+')').run(...v);
const title=buyer=>'Causal unknown: what buyers described as "'+buyer+'" pay', statement=ref=>'For causal graph price:'+ref+', establish from sourced evidence: buyer price';
const add=(claim,candidate,project,ref,buyer,at='2026-12-01',opts={})=>{
  const o='orch:'+claim; if(!db.prepare('SELECT 1 FROM research_claims WHERE id=?').get(claim)){insert('research_claims',[claim,o]);insert('research_orchestrations',[o,project]);}
  insert('russell_missions',[o,candidate,project]);
  insert('russell_candidates',[candidate,project,opts.title??title(buyer),opts.statement??statement(ref),at]);
};
add('d9-controlled','old-valid-ask','P','ind_buyer','Local advertisers','2026-12-01');
add('d9-controlled','new-own-ask','P','ind_other','Commercial kitchens','2026-12-02');
add('d9-controlled','foreign-old','X','ind_buyer','Commercial kitchens','2026-11-01');
add('malformed','malformed-ask','P','ind_buyer','Local advertisers','2026-12-01',{statement:'not a parsable source question'});insert('cash_needs',['P','goal-price-legacy','malformed-ask']);
add('foreign-only','foreign-only-ask','X','ind_buyer','Local advertisers');
add('unrelated','unrelated-candidate','P','ind_buyer','Local advertisers','2026-12-01',{statement:'unrelated idea'});
add('wrong-opening','wrong-opening-ask','P','cop_wrong','Local advertisers');
add('same-opening-1','opening-ask-1','P','cop_good','Local advertisers');
add('same-opening-2','opening-ask-2','P','cop_good','Local advertisers');
insert('cash_opportunities',['cop_wrong','X','Local advertisers','Printing']);
insert('cash_opportunities',['cop_good','P','Local advertiser','Printing']);
for(let i=0;i<201;i++)add('bulk-'+i,'bulk-ask-'+i,'P','ind_buyer','Local advertisers');
let calls=[]; const getDb=()=>({all:async(sql,params)=>{calls.push({query:sql.includes('FROM research_claims')?'claim':'opening',n:params.length});return db.prepare(sql).all(...params)}});
const goalPriceIdeasOfClaims=make({getDb},researchPath,'goalPriceIdeasOfClaims');
const getOpportunity=make({getDb,mapOpportunity:r=>({id:r.id,projectId:r.project_id,payer:r.payer,industry:r.industry})},root+'/server/repos/cashPortfolio.ts','getOpportunity');
const buyerNameKey=make({},root+'/server/domain/industry.ts','buyerNameKey');
const goalPriceQuestionOf=make({},root+'/server/services/goals/goalWork.ts','goalPriceQuestionOf');
const goalPriceContexts=make({goalPriceIdeasOfClaims,getOpportunity,buyerNameKey,goalPriceQuestionOf},root+'/server/services/industry/claimFactContext.ts','goalPriceContexts');
let results=[];const ck=(name,fn)=>{try{fn();results.push({name,pass:true})}catch(e){results.push({name,pass:false,error:e.message})}};
(async()=>{
 const nodes=[{id:'ind_buyer',kind:'BUYER_TYPE',name:'Local advertiser',retiredAt:null},{id:'ind_other',kind:'BUYER_TYPE',name:'Commercial kitchens',retiredAt:null}];
 const claims=['d9-controlled','malformed','foreign-only','unrelated','wrong-opening','same-opening-1','same-opening-2'];
 const got=await goalPriceContexts('P',claims,nodes);
 ck('SQL binds original oldest same-project question, not foreign older or later own scope',()=>{assert.equal(got.get('d9-controlled').candidateId,'old-valid-ask');assert.equal(got.get('d9-controlled').priceAsk.valid,true);assert.equal(got.get('d9-controlled').priceAsk.mappedBuyer,'Local advertiser')});
 ck('SQL finds explicit legacy need but malformed question is held as known unresolved',()=>{assert.ok(got.has('malformed'));assert.equal(got.get('malformed').priceAsk,undefined)});
 ck('foreign-only claim does not create a local ask',()=>assert.equal(got.has('foreign-only'),false));
 ck('unrelated claim does not create price ask',()=>assert.equal(got.has('unrelated'),false));
 ck('foreign opening held',()=>assert.equal(got.get('wrong-opening').priceAsk.valid,false));
 ck('same exact local payer accepts both scoped asks',()=>{assert.equal(got.get('same-opening-1').opportunityId,'cop_good');assert.equal(got.get('same-opening-2').opportunityId,'cop_good')});
 ck('native opening query cached across claims',()=>assert.equal(calls.filter(x=>x.query==='opening').length,2));
 const closed=await goalPriceContexts('P',['d9-controlled'],[{...nodes[0],retiredAt:'2026-12-30'}]);
 ck('retired map invalidates earlier scope',()=>assert.equal(closed.get('d9-controlled').priceAsk.valid,false));
 calls=[];const big=await goalPriceContexts('P',Array.from({length:201},(_,i)=>'bulk-'+i),nodes);
 ck('201 native SQL claim lookups use only 200+1 chunks',()=>{assert.equal(big.size,201);assert.deepEqual(calls.filter(x=>x.query==='claim').map(x=>x.n),[204,5])});
 const paths=[researchPath,...['server/services/industry/claimFactContext.ts','server/repos/cashPortfolio.ts','server/domain/industry.ts','server/services/goals/goalWork.ts'].map(p=>root+'/'+p)];
 const sources=paths.map(path=>{const bytes=fs.readFileSync(path);return{path,blob:createHash('sha1').update('blob '+bytes.length+'\0').update(bytes).digest('hex')}});
 const receipt={classification:'controlled exact extracted native goalPriceIdeasOfClaims/getOpportunity/goalPriceContexts SQL and parser with in-memory SQLite; minimal row model and mapping; not market evidence or PG',sources,passed:results.filter(x=>x.pass).length,total:results.length,results};console.log(JSON.stringify(receipt,null,2));if(receipt.passed!==receipt.total)process.exitCode=1;
})().catch(e=>{console.error(e);process.exitCode=1});
