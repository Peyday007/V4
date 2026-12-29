'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),ts=require('typescript');
const [root]=process.argv.slice(2); if(!root)throw Error('usage: node replay.cjs <source-root>');
const opts={target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS};
const read=p=>fs.readFileSync(root+'/'+p,'utf8');
function compile(source){const r=ts.transpileModule(source,{compilerOptions:opts,reportDiagnostics:true});assert.equal(r.diagnostics.length,0);return r.outputText}
function extracted(path,names,constantPattern=null){
 const src=read(path),sf=ts.createSourceFile(path,src,ts.ScriptTarget.Latest,true);
 assert.equal(sf.parseDiagnostics.length,0);compile(src);
 const selected=sf.statements.filter(x=>ts.isFunctionDeclaration(x)&&names.includes(x.name?.text)).map(x=>x.getText(sf).replace(/^export /,''));
 assert.equal(selected.length,names.length);
 const constants=constantPattern?sf.statements.filter(x=>ts.isVariableStatement(x)&&x.declarationList.declarations.some(d=>constantPattern.test(d.name.getText(sf)))).map(x=>x.getText(sf)):[];
 return [...constants,...selected];
}
function mod(src,req=()=>{throw Error('unexpected import')}){const m={exports:{}};new Function('exports','require',compile(src))(m.exports,req);return m.exports}
const figures=mod(read('server/services/cash/figures.ts'));
const nature=mod(read('server/domain/paymentNature.ts'));
const buyerNameKey=new Function(compile(extracted('server/domain/industry.ts',['buyerNameKey']).join('\n')+'\nreturn buyerNameKey;'))();
const helperPath='server/services/industry/claimFactEvidence.ts';
const helper=fs.existsSync(root+'/'+helperPath)?mod(read(helperPath),p=>{
 if(p.endsWith('industry.ts'))return {buyerNameKey};
 if(p.endsWith('figures.ts'))return figures;
 throw Error('unexpected import '+p);
}):{};
const pool=mod(read('server/services/quant/pool.ts'));
const selected=extracted('server/services/cash/construct.ts',['constructionObservations','brainComparablePrices','statesMeasuredRate','statesParticipantShare'],/^FACT_.*_(KEYS|STATUSES)$/);
const js=compile([...selected,'return {constructionObservations,brainComparablePrices};'].join('\n'));
const date='2026-11-18T00:00:00.000Z',now=new Date('2026-12-29T07:00:00Z');
const node={id:'buyer',kind:'BUYER_TYPE',name:'Local advertisers',retiredAt:null,parentId:'root'};
const industry={id:'root',kind:'INDUSTRY',name:'Printing',retiredAt:null,parentId:null};
const typ={projectId:'local',currency:'USD',daysLeft:30,now};
const url='https://controlled.invalid/original';
const claim=(patch={})=>({id:'c',claim:'One ad placement costs $195 to $345.',sourceUrl:url,sourced:true,accepted:true,derived:false,claimType:'SOURCED_FACT',retrievalState:'RETRIEVED',validationState:'SOURCED',contradictionState:'UNCHALLENGED',invalidationMetAt:null,sourceDate:date,retrievedAt:date,createdAt:date,structuralFinding:null,structuralSubject:null,structuralQualifier:null,structuralAmountCents:null,evidenceExcerpt:null,...patch});
const fact=(patch={})=>({id:'f',key:'price_per_unit',segment:'map_buyer',status:'OBSERVED',recordedBy:'BRAIN',low:195,high:345,sourceClaimId:'c',source:{url,claimId:'c',kind:'PRIMARY',title:'controlled'},supersedesFactId:null,projectId:'other',measures:'one ad placement',observedAt:date,validUntil:'2026-11-30',...patch});
let contexts=new Map();
function construct(facts,claims){
 const deps={listProjectConstructionFacts:async()=>facts,listOtherProjectsClaimFacts:async()=>facts.filter(f=>f.key==='price_per_unit'),listNodes:async()=>[node,industry],claimsByIds:async ids=>claims.filter(c=>ids.includes(c.id)),eligibleClaimIds:async()=>new Set(['c']),safeBuyer:()=>true,rootOf:()=>industry,norm:x=>x.toLowerCase(),readMoneyFigures:figures.readMoneyFigures,isNonPurchasePayment:nature.isNonPurchasePayment,wrongWayPrice:nature.wrongWayPrice,observationChronologyIssue:pool.observationChronologyIssue,constructionClaimFactIssue:helper.constructionClaimFactIssue,constructionClaimFactContextIssue:helper.constructionClaimFactContextIssue,claimFactContexts:async()=>contexts};
 return new Function(...Object.keys(deps),js)(...Object.values(deps));
}
const readBoth=async(f,c)=>{const x=construct([f],c?[c]:[]);return {local:await x.constructionObservations(typ),shared:await x.brainComparablePrices(typ)}};
let pass=0,fail=0;
async function test(name,fn){try{await fn();pass++;console.log('PASS',name)}catch(e){fail++;console.log('FAIL',name,e.message)}}
const denied=[
 ['withdrawn claim',fact(),claim({accepted:false})],
 ['unsourced claim',fact(),claim({sourced:false})],
 ['derived claim',fact(),claim({derived:true})],
 ['forecast claim',fact(),claim({claimType:'FORECAST'})],
 ['paywall',fact(),claim({retrievalState:'PAYWALLED'})],
 ['source validation failed',fact(),claim({validationState:'NO_EVIDENCE'})],
 ['contested claim',fact(),claim({contradictionState:'CONTESTED'})],
 ['refuted claim',fact(),claim({contradictionState:'REFUTED'})],
 ['invalidation met',fact(),claim({invalidationMetAt:date})],
 ['missing claim',fact(),undefined],
 ['wrong fact source URL',fact({source:{url:'https://controlled.invalid/another',claimId:'c',kind:'PRIMARY'}}),claim()],
 ['wrong nested claim id',fact({source:{url,claimId:'wrong',kind:'PRIMARY'}}),claim()],
 ['re-dated claim',fact(),claim({sourceDate:'2026-11-19T00:00:00.000Z'})],
 ['invented endpoint',fact({low:195,high:990}),claim()],
 ['both amounts unstated',fact({low:999,high:999}),claim()],
 ['invalid amount',fact({low:NaN,high:345}),claim()],
 ['invalid negative bound',fact({low:-195,high:345}),claim()],
];
const declared=claim({claim:'Local advertisers pay $395 per slot.',structuralFinding:'UNIT_ECONOMIC',structuralSubject:'price_per_unit',structuralQualifier:'Local advertisers',structuralAmountCents:39500});
const declFact=fact({low:395,high:395,measures:declared.claim});
denied.push(['declared amount differs',fact({...declFact,low:390,high:390}),declared],['declared key differs',declFact,{...declared,structuralSubject:'contractor_rate_per_unit'}],['declared buyer differs',declFact,{...declared,structuralQualifier:'Commercial printers'}],['declared price absent from claim/source excerpt',declFact,{...declared,claim:'The price is stated elsewhere.',evidenceExcerpt:null}]);
denied.push(['historical GitHub bounty not buyer price',fact({low:10000,high:10000}),claim({claim:'GitHub pays security researchers up to $10,000 in bug bounty rewards.'})]);
const oppizi='Oppizi charges $0.47 per postcard piece for a 10,000-home EDDM run, total $4,675.';
const legacy=fact({low:.47,high:.47,measures:"what these buyers are published paying per unit, from a constructed arrangement's research: "+oppizi});
denied.push(['historical Oppizi rate-as-deal before bounded repair',legacy,claim({claim:oppizi})]);
(async()=>{
 for(const [name,f,c] of denied){
  await test('local refuses '+name,async()=>{const {local}=await readBoth(f,c);assert.equal(local.priced.length,0);assert.equal(local.paysFor.length,0)});
  await test('shared refuses '+name,async()=>{const {shared}=await readBoth(f,c);assert.equal(shared.length,0)});
 }
 await test('claimless BRAIN row fails closed',async()=>{const {local}=await readBoth(fact({sourceClaimId:null}),undefined);assert.equal(local.priced.length,0);assert.equal(local.paysFor.length,0)});
 await test('all nonprice economic levers refuse a withdrawn claim',async()=>{
  const x=construct(['contractor_rate_per_unit','fixed_cost_per_run','account_units_per_month','account_win_rate','accounts_reachable','broker_take_rate'].map((key,i)=>fact({id:'f'+i,key,low:.1,high:.1})),[claim({accepted:false})]);
  const r=await x.constructionObservations(typ);for(const k of ['unitCost','runCost','volume','conversion','buyers','commission'])assert.equal(r[k].length,0);
 });
 await test('legitimate expired fact remains historical local/shared bound, lineage unchanged',async()=>{const {local,shared}=await readBoth(fact(),claim());assert.equal(local.priced.length,1);assert.equal(shared.length,1);assert.deepEqual(local.priced[0].lineage,['claim:c']);assert.deepEqual(local.priced[0].value,{kind:'RANGE',low:195,high:345});assert.equal(local.priced[0].id,'fact:f')});
 await test('valid structural per-slot price preserved',async()=>{const {local,shared}=await readBoth(declFact,declared);assert.equal(local.priced.length,1);assert.equal(local.priced[0].unit,'PARTICIPANT_SHARE');assert.equal(shared.length,1)});
 await test('plural normalised structural buyer remains valid',async()=>{const {local}=await readBoth(declFact,{...declared,structuralQualifier:'Local advertiser'});assert.equal(local.priced.length,1)});
 await test('declared price can be stated in admitted excerpt',async()=>{const c={...declared,claim:'The quoted price is for an ad slot.',evidenceExcerpt:'Local advertisers pay $395 per slot.'};const {local}=await readBoth({...declFact,measures:c.claim},c);assert.equal(local.priced.length,1)});
 await test('historical Oppizi corrected supplier run total retains cost',async()=>{const {local}=await readBoth(fact({key:'fixed_cost_per_run',low:4675,high:4675,supersedesFactId:'old',measures:'corrected supply cost'}),claim({claim:oppizi}));assert.equal(local.runCost.length,1);assert.equal(local.priced.length,0);assert.equal(local.runCost[0].value.value,4675)});
 await test('historical source named service-unit range retained',async()=>{const text='The price is $300 to $450 per grease trap cleaning.';const {local,shared}=await readBoth(fact({low:300,high:450,measures:text}),claim({claim:text}));assert.equal(local.priced.length,1);assert.equal(shared.length,1)});
 await test('historical sub-cent supplier rate retained as cost',async()=>{const text='The supplier charges $0.259 per piece.';const {local}=await readBoth(fact({key:'contractor_rate_per_unit',low:.259,high:.259,measures:text}),claim({claim:text}));assert.equal(local.unitCost.length,1);assert.equal(local.priced.length,0)});
 await test('declared nonprice amount retained',async()=>{const c=claim({claim:'Local advertisers close at 10%.',structuralFinding:'UNIT_ECONOMIC',structuralSubject:'account_win_rate',structuralQualifier:'Local advertisers',structuralAmountCents:10});const {local}=await readBoth(fact({key:'account_win_rate',low:.1,high:.1,measures:c.claim}),c);assert.equal(local.conversion.length,1)});
 await test('ordinary verified operator fact not retroactively treated as BRAIN research',async()=>{const {local}=await readBoth(fact({sourceClaimId:null,recordedBy:'operator',status:'VERIFIED',source:{url:null,claimId:null,kind:'OPERATOR'}}),undefined);assert.equal(local.priced.length,1)});
 const sides={demand:'Local advertisers',supply:'Commercial printers and mail houses that print and enter EDDM mailings on order'};
 const legacyMeasures="what these buyers are published paying per deal (the stated total), from a constructed arrangement's research: "+oppizi;
 const cases=[
  ['historical Oppizi $4,675 supplier total misfiled as slot revenue',fact({low:4675,high:4675,supersedesFactId:'old',measures:legacyMeasures}),claim({claim:oppizi}),{roundKnown:true,sides,cardPriceWithdrawn:false},false,'priced'],
  ['historical Oppizi $4,675 supplier total retains fixed run cost',fact({key:'fixed_cost_per_run',low:4675,high:4675,measures:'fixed run cost',supersedesFactId:'old'}),claim({claim:oppizi}),{roundKnown:true,sides,cardPriceWithdrawn:false},true,'runCost'],
  ['historical Oppizi $4,675 wrong contractor unit cost',fact({key:'contractor_rate_per_unit',low:4675,high:4675,supersedesFactId:'old'}),claim({claim:oppizi}),{roundKnown:true,sides,cardPriceWithdrawn:false},false,'unitCost'],
  ['historical Oppizi supplier total not range with piece rate',fact({key:'fixed_cost_per_run',low:.47,high:4675,supersedesFactId:'old'}),claim({claim:oppizi}),{roundKnown:true,sides,cardPriceWithdrawn:false},false,'runCost'],
  ['historical postage source $0.259 filed as authentic supplier unit cost',fact({key:'contractor_rate_per_unit',low:.259,high:.259}),claim({claim:'EDDM mail postage is $0.259 per piece.'}),{roundKnown:true,sides,cardPriceWithdrawn:false},true,'unitCost'],
  ['historical card rate withdrawn by original card owner',fact({low:.01,high:.01,measures:'what this buyer pays per unit of work, as published: Agencies charge $0.01 to $0.05 per email'}),claim({claim:'Agencies charge $0.01 to $0.05 per email.'}),{roundKnown:false,cardPriceWithdrawn:true},false,'priced'],
  ['historical legitimate grease trap purchase not withdrawn',fact({low:300,high:450,measures:'what this buyer pays per unit of work, as published: $300 to $450 per grease trap cleaning'}),claim({claim:'The price is $300 to $450 per grease trap cleaning.'}),{roundKnown:false,cardPriceWithdrawn:false},true,'priced'],
  ['valid buyer slot price in same constructed round',declFact,declared,{roundKnown:true,sides,cardPriceWithdrawn:false},true,'priced'],
  ['constructed round origin unavailable',fact({low:4675,high:4675,measures:legacyMeasures,supersedesFactId:'old'}),claim({claim:oppizi}),{roundKnown:true,cardPriceWithdrawn:false},false,'priced'],
  ['constructed stored design has no sides',fact({low:4675,high:4675,measures:legacyMeasures,supersedesFactId:'old'}),claim({claim:oppizi}),{roundKnown:true,sides:{demand:null,supply:null},cardPriceWithdrawn:false},false,'priced'],
  ['constructed fact origin missing entirely',fact({low:4675,high:4675,measures:legacyMeasures,supersedesFactId:'old'}),claim({claim:oppizi}),undefined,false,'priced'],
  ['explicit buyer price for ordinary source remains',declFact,declared,undefined,true,'priced'],
 ];
 for(const [name,f,c,context,accept,kind] of cases){
   contexts=context?new Map([['c',context]]):new Map();
   await test('direction local '+name,async()=>{const x=construct([f],[c]);const result=await x.constructionObservations(typ);assert.equal(result[kind].length,Number(accept));if(!accept&&kind==='priced')assert.equal(result.paysFor.length,0)});
   if(kind==='priced')await test('direction shared '+name,async()=>{const x=construct([f],[c]);assert.equal((await x.brainComparablePrices(typ)).length,Number(accept))});
 }
 contexts=new Map();
 const contextPath='server/services/industry/claimFactContext.ts';
 const keyFn=new Function(compile(extracted('server/services/cash/arrangementLibrary.ts',['arrangementKeyOfBucket'],/^ARRANGEMENT_BUCKET_MARK$/).map(x=>x.replace(/^export /,'')).join('\n')+'\nreturn arrangementKeyOfBucket;'))();
 const calls=[];
 let loader=null;
 if(fs.existsSync(root+'/'+contextPath)) loader=mod(read(contextPath),p=>{
  if(p.endsWith('research.ts'))return {constructedRoundBuckets:async(project,ids)=>{calls.push(['buckets',project,ids.length]);return new Map(ids.filter(id=>id!=='unbound').map(id=>[id,id==='missing'?'goal-a-mx-222222222222':id==='pathway'?'goal-a-mx-pw999':'goal-a-mx-111111111111']))}};
  if(p.endsWith('monetization.ts'))return {arrangementForLegacyKey:async(project,key)=>{calls.push(['arrangement',project,key]);return key==='222222222222'?null:{design:{arrangement:{demand:{name:'Buyer '+project},supply:{name:'Supplier '+project}}}}}};
  if(p.endsWith('cashMode.ts'))return {cashEventsOfKindInProject:async(project,kind)=>{calls.push(['events',project,kind]);return [{detail:{field:'price',claimId:project==='p1'?'c':'different'}},{detail:{field:'cost',claimId:'unbound'}}]}};
  if(p.endsWith('arrangementLibrary.ts'))return {arrangementKeyOfBucket:keyFn};
  if(p.endsWith('claimFactEvidence.ts'))return helper;
  throw Error('unexpected import '+p);
 }).claimFactContexts;
 await test('actual context loader scopes original arrangement/withdrawal to each project',async()=>{
  assert.equal(typeof loader,'function');const a=await loader('p1',['c','missing','pathway','unbound']),b=await loader('p2',['c']);
  assert.deepEqual(a.get('c'),{roundKnown:true,sides:{demand:'Buyer p1',supply:'Supplier p1'},cardPriceWithdrawn:true});
  assert.deepEqual(b.get('c'),{roundKnown:true,sides:{demand:'Buyer p2',supply:'Supplier p2'},cardPriceWithdrawn:false});
  assert.deepEqual(a.get('missing'),{roundKnown:true,sides:undefined,cardPriceWithdrawn:false});
  assert.deepEqual(a.get('pathway'),{roundKnown:false,sides:undefined,cardPriceWithdrawn:false});
  assert.deepEqual(a.get('unbound'),{roundKnown:false,sides:undefined,cardPriceWithdrawn:false});
 });
 await test('actual context loader batches 201 unique claims and retrieves same design once',async()=>{
  assert.equal(typeof loader,'function');calls.length=0;const ids=Array.from({length:201},(_,i)=>'c'+i);const got=await loader('p1',[...ids,...ids]);assert.equal(got.size,201);
  assert.deepEqual(calls.filter(x=>x[0]==='buckets').map(x=>x[2]),[200,1]);assert.equal(calls.filter(x=>x[0]==='arrangement').length,1);assert.equal(calls.filter(x=>x[0]==='events').length,1);
  calls.length=0;assert.equal((await loader('p1',[])).size,0);assert.equal(calls.length,0);
 });
 console.log(JSON.stringify({pass,fail}));if(fail)process.exitCode=1;
})().catch(e=>{console.error(e);process.exitCode=1});
