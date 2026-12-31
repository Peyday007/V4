'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),ts=require('typescript');
const [root]=process.argv.slice(2); if(!root)throw Error('usage: node replay.cjs <source-root>');
const poolPath='server/services/quant/pool.ts', constructPath='server/services/cash/construct.ts';
const opts={target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS};
function compile(source){const r=ts.transpileModule(source,{compilerOptions:opts,reportDiagnostics:true});assert.equal(r.diagnostics.length,0);return r.outputText}
const read=p=>fs.readFileSync(root+'/'+p,'utf8');
function mod(src,req=()=>{throw Error('unexpected import')}){const m={exports:{}};new Function('exports','require',compile(src))(m.exports,req);return m.exports}
const figures=mod(read('server/services/cash/figures.ts'));
const buyerSf=ts.createSourceFile('industry.ts',read('server/domain/industry.ts'),ts.ScriptTarget.Latest,true);
const buyerSrc=buyerSf.statements.find(x=>ts.isFunctionDeclaration(x)&&x.name?.text==='buyerNameKey').getText(buyerSf).replace(/^export /,'');
const buyerNameKey=new Function(compile(buyerSrc+'\nreturn buyerNameKey;'))();
const helper=fs.existsSync(root+'/server/services/industry/claimFactEvidence.ts')?mod(read('server/services/industry/claimFactEvidence.ts'),p=>p.endsWith('industry.ts')?{buyerNameKey}:p.endsWith('figures.ts')?figures:(()=>{throw Error('unexpected import '+p)})()):{};
const url='https://controlled.invalid/original';
const claimRow=(id,sourceDate)=>({id,claim:'One ad placement costs $195 to $345.',sourceUrl:url,sourced:true,accepted:true,derived:false,claimType:'SOURCED_FACT',retrievalState:'RETRIEVED',validationState:'SOURCED',contradictionState:'UNCHALLENGED',invalidationMetAt:null,sourceDate,retrievedAt:sourceDate,createdAt:sourceDate,structuralFinding:null,structuralSubject:null,structuralQualifier:null,structuralAmountCents:null,evidenceExcerpt:null});

const modulePool={exports:{}};
const psrc=fs.readFileSync(root+'/'+poolPath,'utf8');
new Function('exports',compile(psrc))(modulePool.exports);
const pool=modulePool.exports;
const csrc=fs.readFileSync(root+'/'+constructPath,'utf8');
const sf=ts.createSourceFile(constructPath,csrc,ts.ScriptTarget.Latest,true);
assert.equal(sf.parseDiagnostics.length,0);
compile(csrc);
const names=new Set(['constructionObservations','brainComparablePrices']);
const selected=sf.statements.filter(x=>ts.isFunctionDeclaration(x)&&names.has(x.name?.text)).map(x=>x.getText(sf).replace(/^export /,''));
const constants=sf.statements.filter(x=>ts.isVariableStatement(x)&&x.declarationList.declarations.some(d=>/^FACT_.*_(KEYS|STATUSES)$/.test(d.name.getText(sf)))).map(x=>x.getText(sf));
assert.equal(selected.length,2); assert.equal(constants.length,9);
const clock=new Date('2026-12-29T06:00:00.000Z');
const old='2026-11-30T00:00:00.000Z',valid='2027-01-05T00:00:00.000Z';
const make=(patch={})=>({id:'cfa_controlled',key:'price_per_unit',segment:'map_buyer',status:'OBSERVED',recordedBy:'BRAIN',low:195,high:345,sourceClaimId:'claim_controlled',projectId:'other',measures:'one ad placement',observedAt:old,validUntil:valid,...patch,source:{url,claimId:patch.sourceClaimId??'claim_controlled',kind:'PRIMARY',title:'controlled'}});
const observation=(patch={})=>({id:'observation',value:{kind:'POINT',value:195},context:{payer:'local advertisers'},lineage:['claim:controlled'],source:{kind:'CLAIM',ref:'controlled'},observedAt:old,validUntil:valid,...patch});
const classify=(obs,now=clock)=>pool.classify({key:'price',label:'Price',unit:'USD',kind:'POSITIVE',context:{payer:'local advertisers'},material:['payer'],observations:[obs],freshDays:30},now);
const node={id:'buyer',kind:'BUYER_TYPE',name:'Local advertisers',retiredAt:null,parentId:'root'};
const industry={id:'root',kind:'INDUSTRY',name:'Printing',retiredAt:null,parentId:null};
function construct(facts){
 const deps={listProjectConstructionFacts:async()=>facts,listOtherProjectsClaimFacts:async()=>facts,listNodes:async()=>[node,industry],claimsByIds:async()=>[claimRow('claim_controlled',old),claimRow('claim_old','2026-01-01')],eligibleClaimIds:async()=>new Set(['claim_controlled','claim_old']),safeBuyer:()=>true,rootOf:()=>industry,norm:x=>x.toLowerCase(),statesMeasuredRate:()=>false,isNonPurchasePayment:()=>false,wrongWayPrice:()=>false,statesParticipantShare:()=>false,observationChronologyIssue:pool.observationChronologyIssue,constructionClaimFactIssue:helper.constructionClaimFactIssue,constructionClaimFactContextIssue:helper.constructionClaimFactContextIssue,claimFactContexts:async()=>new Map()};
 const js=compile([...constants,...selected,'return {constructionObservations,brainComparablePrices};'].join('\n'));
 return new Function(...Object.keys(deps),js)(...Object.values(deps));
}
const input={projectId:'p',currency:'USD',daysLeft:30,now:clock};
let pass=0,fail=0;
async function test(name,fn){try{await fn();pass++;console.log('PASS',name)}catch(e){fail++;console.log('FAIL',name,e.message)}}
const invalid=[
 ['future observation',{observedAt:'2026-12-29T06:00:00.001Z'}],
 ['unparseable observation',{observedAt:'not-a-date'}],
 ['invalid calendar date',{observedAt:'2026-11-31T00:00:00Z'}],
 ['ambiguous local timestamp',{observedAt:'2026-11-01T03:00:00'}],
 ['blank explicit observation',{observedAt:''}],
 ['malformed validity',{validUntil:'unknown'}],
 ['rolled validity calendar',{validUntil:'2026-02-30'}],
 ['validity predates observation',{validUntil:'2026-11-01'}],
];
(async()=>{
 for(const [name,patch] of invalid){
   await test('quant direct refuses '+name,()=>{const r=classify(observation(patch));assert.equal(r.direct.length,0);assert.equal(r.excluded.length,1);assert.match(r.excluded[0].reason,/date|valid|chronolog|observ/i)});
   await test('construct local price and paid-for refuse '+name,async()=>{const r=await construct([make(patch)]).constructionObservations(input);assert.equal(r.priced.length,0);assert.equal(r.paysFor.length,0)});
   await test('shared incomparable price refuses '+name,async()=>{const r=await construct([make(patch)]).brainComparablePrices(input);assert.equal(r.length,0)});
 }
 await test('broad route also rejects future',()=>{const r=classify(observation({broad:true,observedAt:'2026-12-30'}));assert.equal(r.broad.length,0);assert.equal(r.excluded.length,1)});
 await test('other economic levers also reject future',async()=>{const keys=['contractor_rate_per_unit','fixed_cost_per_run','account_units_per_month','account_win_rate','accounts_reachable','broker_take_rate'];const r=await construct(keys.map((key,i)=>make({id:'f'+i,key,low:.1,high:.2,observedAt:'2026-12-30'}))).constructionObservations(input);for(const k of ['unitCost','runCost','volume','conversion','buyers','commission'])assert.equal(r[k].length,0)});
 await test('current dates accepted exactly at observation instant',()=>{assert.equal(classify(observation({observedAt:clock.toISOString()})).direct.length,1)});
 await test('date-only observation and inclusive date-only validity',()=>{const o=observation({observedAt:'2026-12-29',validUntil:'2026-12-29'}),end=new Date('2026-12-29T23:59:59.999Z');assert.equal(classify(o,end).direct.length,1);assert.equal(pool.ageOf(o,30,end).weight,1);assert(pool.ageOf(o,30,new Date(end.getTime()+1)).weight<1)});
 await test('equivalent timestamp with timezone offset',()=>{assert.equal(classify(observation({observedAt:'2026-12-29T01:00:00-05:00'})).direct.length,1)});
 await test('undated legacy observation retains prior semantics',()=>{assert.equal(classify(observation({observedAt:null,validUntil:null})).direct.length,1)});
 await test('historical aged observation kept with reduced weight',()=>{const o=observation({observedAt:'2026-01-01',validUntil:'2026-02-01'});const r=classify(o);assert.equal(r.direct.length,1);assert(r.direct[0].adjusted.some(x=>x.startsWith('aged:')));assert(pool.ageOf(o,30,clock).weight<1)});
 await test('same valid old/current price inputs and claim lineage kept locally',async()=>{const r=await construct([make(),make({id:'old',sourceClaimId:'claim_old',observedAt:'2026-01-01',validUntil:'2026-02-01'})]).constructionObservations(input);assert.equal(r.priced.length,2);assert.equal(r.paysFor.length,2);assert.deepEqual(r.priced[0].lineage,['claim:claim_controlled']);assert.deepEqual(r.priced[0].value,{kind:'RANGE',low:195,high:345})});
 await test('same valid old/current comparable prices kept as research-only comparables',async()=>{const r=await construct([make(),make({id:'old',sourceClaimId:'claim_old',observedAt:'2026-01-01',validUntil:'2026-02-01'})]).brainComparablePrices(input);assert.equal(r.length,2);assert(r.every(x=>x.brain===true&&x.value===Math.sqrt(195*345)))});
 await test('invalidation reason retained',()=>{const r=classify(observation({invalidation:{condition:'supplier terms changed',metAt:'2026-12-01'}}));assert.match(r.excluded[0].reason,/invalidated/)});
 console.log(JSON.stringify({pass,fail}));if(fail)process.exitCode=1;
})().catch(e=>{console.error(e);process.exitCode=1});
