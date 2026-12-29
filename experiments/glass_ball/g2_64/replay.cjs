'use strict';
const assert=require('node:assert/strict'), fs=require('node:fs'), ts=require('typescript'), crypto=require('node:crypto');
const [root]=process.argv.slice(2); if(!root)throw Error('usage: node replay.cjs <source-root>');
const modelPath='server/services/planning/revisionModel.ts', poolPath='server/services/quant/pool.ts';
const sf=(p)=>ts.createSourceFile(p,fs.readFileSync(root+'/'+p,'utf8'),ts.ScriptTarget.Latest,true);
const model=sf(modelPath),pool=sf(poolPath);
for(const f of [model,pool]) assert.equal(f.parseDiagnostics.length,0);
const names=new Set(['revisionEvidenceFingerprint','claimStates','sourceValidity']);
const picked=model.statements.filter(x=>ts.isFunctionDeclaration(x)&&names.has(x.name?.text)).map(x=>x.getText(model).replace(/^export /,''));
assert.equal(picked.length,3);
const aging=pool.statements.filter(x=>(ts.isFunctionDeclaration(x)&&x.name?.text==='ageOf')||(ts.isVariableStatement(x)&&x.declarationList.declarations.some(d=>['MAX_AGE_HALVINGS','DEFAULT_HALF_LIFE_DAYS'].includes(d.name.getText(pool))))).map(x=>x.getText(pool).replace(/^export /,''));
assert.equal(aging.length,3);
const source=[...aging,...picked,'return {revisionEvidenceFingerprint,ageOf};'].join('\n').replace(/\bimport\(/g,'readModule(').replace(/\bDate\.now\(\)/g,'clock()');
const compiled=ts.transpileModule(source,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true}); assert.equal(compiled.diagnostics.length,0);
const day=86400000, base=Date.parse('2026-12-29T06:00:00Z');
const rootNode={id:'ind_root',kind:'INDUSTRY',name:'Commercial printing',parentId:null,description:null,sourceClaimId:null,retiredAt:null,origin:'SEED',createdAt:'2026-04-01',updatedAt:'2026-04-01'};
const buyer={id:'ind_buyer',kind:'BUYER_TYPE',name:'Local business advertisers',parentId:'ind_root',description:'Net 30 after delivery',sourceClaimId:'node-claim',retiredAt:null,origin:'RESEARCH',createdAt:'2026-04-01',updatedAt:'2026-04-01'};
const graph={id:'cfa_price',sourceClaimId:'graph-claim',key:'price_per_unit',segment:'map_ind_buyer',status:'OBSERVED',low:195,high:345,measures:'price of one ad placement',observedAt:'2026-10-01T00:00:00Z',validUntil:new Date(base+1000).toISOString(),source:{kind:'PRIMARY',title:'Controlled rate sheet',url:'https://example.invalid/a',claimId:'graph-claim'}};
const opening={id:'cop_1',sourceClaimId:'opening-claim',payer:'Local business advertisers',priceCents:34500,peakFundingCents:1000,currency:'USD',industry:'Commercial printing',title:'One ad placement',offerScope:'advertisement per placement',buyingSignal:'published rate sheet',source:'controlled',state:'OPEN',duplicateOfId:null};
const sourceRow={sourceUrl:'https://example.invalid/a',sourceDate:'2026-10-01T00:00:00Z',validUntil:null,invalidationMetAt:null};
function fixture(){let now=base;
 const data={nodes:structuredClone([rootNode,buyer]),graph:structuredClone([graph]),openings:structuredClone([opening]),cards:[{id:'card',kind:'EVIDENCE',claimId:'card-claim',field:'price',value:'345'}],sources:new Map(['node-claim','graph-claim','opening-claim','card-claim'].map(k=>[k,{...sourceRow}])),states:new Map(['node-claim','graph-claim','opening-claim','card-claim'].map(id=>[id,{id,accepted:1,sourced:1}]))};
 let requested=[];
 const digestOf=(x)=>crypto.createHash('sha256').update(JSON.stringify(x)).digest('hex');
 const readModule=async p=>{
   switch(p){
    case '../../repos/cashCardFacts.ts':return {cardFactsForProject:async id=>(assert.equal(id,'p'),structuredClone(data.cards))};
    case '../../repos/construction.ts':return {listProjectConstructionFacts:async id=>(assert.equal(id,'p'),structuredClone(data.graph))};
    case '../../repos/cashPortfolio.ts':return {listOpportunities:async x=>(assert.equal(x.projectId,'p'),structuredClone(data.openings))};
    case '../../repos/industry.ts':return {listNodes:async id=>(assert.equal(id,'p'),structuredClone(data.nodes))};
    case '../../repos/research.ts':return {claimSources:async ids=>{requested=ids;return new Map([...new Set(ids)].filter(id=>data.sources.has(id)).map(id=>[id,structuredClone(data.sources.get(id))]))}};
    case '../../db/database.ts':return {getDb:()=>({all:async(_q,ids)=>ids.filter(id=>data.states.has(id)).map(id=>structuredClone(data.states.get(id)))})};
    default: throw Error('unexpected import '+p);
   }
 };
 const api=new Function('readModule','digestOf','clock',compiled.outputText)(readModule,digestOf,()=>now);
 return {data,now:n=>now=n,api,requested:()=>requested,fp:()=>api.revisionEvidenceFingerprint('p')};
}
let pass=0,fail=0;
async function test(name,fn){try{await fn();pass++;console.log('PASS',name)}catch(e){fail++;console.log('FAIL',name,e.message)}}
async function changed(change,expectChange=true){const h=fixture(),a=await h.fp();await change(h);const b=await h.fp();(expectChange?assert.notEqual:assert.equal)(a,b)}
(async()=>{
 await test('stable while all rows and temporal state unchanged',()=>changed(h=>h.now(base+200),false));
 await test('reordered rows preserve fingerprint',()=>changed(h=>{h.data.nodes.reverse();h.data.cards.reverse();h.data.graph.reverse();h.data.openings.reverse()},false));
 await test('buyer renamed without changing fact or claim IDs',()=>changed(h=>h.data.nodes[1].name='Print distributors'));
 await test('buyer node retired without retiring its observed fact',()=>changed(h=>h.data.nodes[1].retiredAt='2026-12-29T06:00:00Z'));
 await test('buyer moves to a different root',()=>changed(h=>h.data.nodes[1].parentId=null));
 await test('root name changes the matched industry',()=>changed(h=>h.data.nodes[0].name='Subscription software'));
 await test('linked node source withdrawal without graph fact mutation',()=>changed(h=>h.data.states.get('node-claim').accepted=0));
 await test('changed map payment-term description binds',()=>changed(h=>h.data.nodes[1].description='Prepay only'));
 await test('discard irrelevant retired node and nonsemantic timestamp churn',()=>changed(h=>{h.data.nodes[1].updatedAt='2026-12-29T06:00:00Z';h.data.nodes.push({...buyer,id:'ind_inactive',retiredAt:'2026-11-12T00:00:00Z'})},false));
 await test('retired ancestor still used by graph observation path binds',async()=>{const h=fixture();h.data.nodes[0].retiredAt='2026-11-01';const a=await h.fp();h.data.nodes[0].name='Altered ancestor';assert.notEqual(a,await h.fp())});
 await test('strict validity transition at first instant after fact expiry',async()=>{const h=fixture();h.now(base+1000);const a=await h.fp();h.now(base+1001);assert.notEqual(a,await h.fp());const age=h.api.ageOf(h.data.graph[0],undefined,new Date(base+1001));assert(age.weight<1)});
 await test('date-only expiry is inclusive through UTC day end',async()=>{const h=fixture();h.data.graph[0].validUntil='2026-12-29';h.now(Date.parse('2026-12-29T23:59:59.998Z'));const a=await h.fp();h.now(Date.parse('2026-12-29T23:59:59.999Z'));assert.equal(a,await h.fp());h.now(Date.parse('2026-12-30T00:00:00Z'));assert.notEqual(a,await h.fp())});
 await test('aged comparable remains in dated evidence; daily material freshness changes stamp',async()=>{const h=fixture();h.data.graph[0].validUntil=new Date(base-2*day).toISOString();const a=await h.fp(), age0=h.api.ageOf(h.data.graph[0],undefined,new Date(base));h.now(base+1000);assert.equal(a,await h.fp());h.now(base+day);const age1=h.api.ageOf(h.data.graph[0],undefined,new Date(base+day));assert(age1.weight>0&&age1.weight<age0.weight);assert.notEqual(a,await h.fp());assert(h.requested().includes('graph-claim'))});
 await test('future-dated fact becoming contemporaneous changes stamp',async()=>{const h=fixture();h.data.graph[0].observedAt=new Date(base+500).toISOString();const a=await h.fp();h.now(base+500);assert.notEqual(a,await h.fp())});
 await test('price source claim withdrawn still changes fingerprint',()=>changed(h=>h.data.states.get('graph-claim').accepted=0));
 await test('price amount revision still changes fingerprint',()=>changed(h=>h.data.openings[0].priceCents=42500));
 await test('priced comparable archived without changing its numeric amount',()=>changed(h=>h.data.openings[0].state='ARCHIVED'));
 await test('priced comparable marked duplicate without changing its amount',()=>changed(h=>h.data.openings[0].duplicateOfId='cop_other'));
 await test('same price but changed transaction unit/market text',()=>changed(h=>{h.data.openings[0].offerScope='annual sponsorship';h.data.openings[0].industry='Event marketing'}));
 await test('changed tied-up working capital affects held evidence',()=>changed(h=>h.data.openings[0].peakFundingCents=2000));
 await test('unlinked priced comparable snapshot still binds, without upgrading provenance',()=>changed(h=>h.data.openings.push({...opening,id:'cop_unlinked',sourceClaimId:null})));
 await test('ordinary nonprice nonfunding row stays outside held numeric snapshot',()=>changed(h=>h.data.openings.push({...opening,id:'cop_empty',sourceClaimId:null,priceCents:null,peakFundingCents:null}),false));
 console.log(JSON.stringify({pass,fail}));if(fail)process.exitCode=1;
})().catch(e=>{console.error(e);process.exitCode=1});
