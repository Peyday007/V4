import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { stripTypeScriptTypes } from 'node:module';
import * as nature from '../g2-70-owned/after/server/domain/paymentNature.ts';
import * as figures from '../g2-127-owned/projection/server/services/cash/figures.ts';
import * as toward from '../g2-129-scope-readonly/towardTarget.ts';
const s=readFileSync(process.argv[2], 'utf8');
function decl(name) {
  const at=s.search(new RegExp('^(?:export )?function '+name+'[(]', 'm'));
  assert.ok(at>=0,name);
  const end=s.indexOf('\n}\n',at);
  return s.slice(at,end+3).replace(/^export /,'');
}
function constant(name) {
 const one=s.match(new RegExp('^(?:export )?const '+name+' = .*$', 'm'));
 assert.ok(one,name); return one[0].replace(/^export /,'');
}
const start=s.indexOf('  // Price: the column, else the low end');
const end=s.indexOf('  const top = price.high ?? price.value ?? 0;',start);
assert.ok(start>=0 && end>start);
const src = ['PRICE_CONTRADICTION_RATIO','PRICE_HEDGE','RECURRING_PRICE','PER_HELD_PER_PERIOD'].map(constant)
 .concat(['kindToProvenance','known','restates','priceContradiction','priceMeasure','recurringRevenue','selectedRangePrice','priceSupported','volumeEstablished','buyersLeft','measuredReachTimingBounds','bestCaseReach'].map(decl))
 .concat(['function projectPrice(opportunity, fact, contests, twinPrices, currency){const ref={kind:"CASH_OPPORTUNITY",ref:opportunity.id};'+s.slice(start,end)+'return price;}'])
 .join('\n');
const native=Function('readPriceEvidence','paymentNatureOf','readMoneyFigures','perDealToward','agreedToward','offerCeiling',stripTypeScriptTypes(src)+';return {projectPrice,priceSupported,bestCaseReach};')(nature.readPriceEvidence,nature.paymentNatureOf,figures.readMoneyFigures,toward.perDealToward,toward.agreedToward,()=>1);
const opp=(title,payer,priceCents,offerScope=title)=>({id:'controlled',priceCents,title,payer,offerScope,industry:title});
function run(name,o,value,kind='EVIDENCE',twins=[],contests=[],field='price') {
 const rows=value===null?{}:{[field]:{id:'controlled-source',kind,value}};
 const price=native.projectPrice(o,k=>rows[k]??null,contests,twins,'USD');
 const timing={low:1,high:1,value:1,provenance:'EVIDENCE'};
 const one={price,daysToCash:timing,directCost:{value:0},repeatable:false,agreedValue:0,agreedDeals:0};
 const reach=native.bestCaseReach(one,1e7,7), supported=native.priceSupported(one);
 console.log(JSON.stringify({name,direction:value===null?null:nature.readPriceEvidence(value,o).direction,price:{low:price.low,high:price.high,value:price.value,provenance:price.provenance,contested:!!price.contested},reach,supported}));
 return {price,reach,supported};
}
const cases=[
 ['bid document fee (documented live audit category)',opp('Public procurement landscaping','municipal parks department',25000),'The bidder must pay a $250 bid document fee.'],
 ['broker fee (documented live audit category)',opp('Domain data research','domain buyers',25000),'Broker charges a $250 minimum upfront fee.'],
 ['intermediary cut (controlled)',opp('Bookkeeping service','small businesses',2000),'Platform keeps 20% of every order; the fee is $20.'],
 ['seller ask (historical negative category; controlled generic text)',opp('Product photography','retailers',25000),'Product photography sellers list product photography at $250.'],
 ['same-scope unobserved evidence',opp('Bookkeeping service','small businesses',20000),'Possible bookkeeping amount $200.'],
 ['aggregate rejected basis with raw twin (controlled)',opp('Landscaping contracts','cities',5000000),'The total contract value is $50,000.', 'EVIDENCE',[100000]],
];
const failures=[];
for(const [name,o,source,kind,twins] of cases){
 const r=run(name,o,source,kind,twins);
 try{assert.equal(nature.readPriceEvidence(source,o).counts,false); assert.equal(r.price.low,null);assert.equal(r.price.high,null);assert.equal(r.price.provenance,'UNKNOWN');assert.equal(r.reach,0);assert.equal(r.supported,false);}
 catch(e){failures.push(name+': '+e.message);}
}
const paid=run('valid buyer purchase',opp('Bookkeeping service','small businesses',20000),'Small businesses paid $200 for bookkeeping service.');
assert.equal(paid.price.value,200);assert.equal(paid.reach,200);assert.equal(paid.supported,true);
const raw=run('raw unsourced hypothesis',opp('Bookkeeping service','small businesses',20000),null);
assert.equal(raw.price.value,200);assert.equal(raw.reach,200);assert.equal(raw.supported,false);
const proposed=run('same-scope explicit unobserved proposal',opp('Bookkeeping service','small businesses',20000),'Possible bookkeeping amount $200.', 'RECOMMENDATION');
assert.equal(proposed.price.high,200);assert.equal(proposed.reach,200);assert.equal(proposed.supported,false);
assert.equal(proposed.price.value,null);
const range=run('prior G2-113 no-column rejection',opp('Bookkeeping service','small businesses',null),'The bidder must pay a $250 bid document fee.', 'EVIDENCE',[],[],'revenueRange');
assert.equal(range.price.high,null);assert.equal(range.reach,0);assert.equal(range.supported,false);
const rangePositive=run('no-column actual purchase',opp('Bookkeeping service','small businesses',null),'Small businesses paid $200 for bookkeeping service.', 'EVIDENCE',[],[],'revenueRange');
assert.equal(rangePositive.price.high,200);assert.equal(rangePositive.reach,200);assert.equal(rangePositive.supported,true);
const role=run('seller is actual buyer of this deliverable',opp('Product photography','Etsy sellers',20000),'Etsy sellers paid $200 for product photography.');
assert.equal(role.price.high,200);assert.equal(role.reach,200);assert.equal(role.supported,true);
const disagreement=run('valid price twin contradiction remains contested',opp('Bookkeeping service','small businesses',20000),'Small businesses paid $200 for bookkeeping service.','EVIDENCE',[500]);
assert.equal(disagreement.price.low,200);assert.equal(disagreement.price.high,500);assert.ok(disagreement.price.contested);assert.equal(disagreement.supported,false);
if(failures.length){console.error(failures.join('\n'));process.exitCode=1;}
else console.log('PASS 13 focused source/native reach cases');
// Read the exact composeGoalScenario own-price selection block; exercise its
// native price adjudication for historical role categories and labelled controls.
const blockStart=s.indexOf('    const ownPrices = ');
const blockEnd=s.indexOf('    const selected = selectEstimatedArrangements',blockStart);
assert.ok(blockStart>=0 && blockEnd>blockStart);
const collect=Function('priceSupported','excludedBy',stripTypeScriptTypes('function extract(live,candidates,target,exclusions){'+s.slice(blockStart,blockEnd)+'return ownPrices;}')+';return extract;')(native.priceSupported,()=>false);
const comparator=Function('payerKey','buyerPopulationName','STRUCTURES',stripTypeScriptTypes([constant('normSector'),constant('SECTOR_PRICES_MIN'),constant('COMPARABLE_SPREAD_MAX'),constant('BUYER_KEYS_MAX'), 'const buyerKeys = new Map();',decl('logQuantile'),decl('buyerKeysOf'),decl('comparablePricesFor')].join('\n'))+';return comparablePricesFor;')((x)=>x??'',x=>x,{});
const realBasis=(o,source,currency='USD',kind='EVIDENCE',twins=[])=>({
  opportunity:{...o,currency,mechanism:'SERVICE',industry:'research'},
  price:native.projectPrice(o,k=>source&&k==='price'?{id:'controlled-source',kind,value:source}:null,[],twins,currency),
});
const negative=[
 realBasis(opp('Public procurement landscaping','municipal parks department',25000),'The bidder must pay a $250 bid document fee.'),
 realBasis(opp('Domain data research','domain buyers',25000),'Broker charges a $250 minimum upfront fee.'),
 realBasis(opp('Bookkeeping service','small businesses',2000),'Platform keeps 20% of every order; the fee is $20.'),
 realBasis(opp('Bookkeeping service','small businesses',20000),null),
 realBasis(opp('Bookkeeping service','small businesses',20000),'Possible bookkeeping amount $200.','USD','RECOMMENDATION'),
 realBasis(opp('Bookkeeping service','small businesses',20000),'Small businesses paid $200 for bookkeeping service.','USD','EVIDENCE',[500]),
];
const positive=realBasis(opp('Bookkeeping service','small businesses',20000),'Small businesses paid $200 for bookkeeping service.');
const foreign={...positive,opportunity:{...positive.opportunity,currency:'EUR'}};
const mixed=negative.concat(positive,foreign);
const negatives=collect(negative.map(r=>r.opportunity),negative,{currency:'USD'},[]);
const all=collect(mixed.map(r=>r.opportunity),mixed,{currency:'USD'},[]);
const noBound=comparator({sector:'research'},negatives);
const validBound=comparator({sector:'research'},all);
console.log(JSON.stringify({label:'controlled historical role-category replay; no live transaction',candidateCount:mixed.length,negativeCount:negative.length,negatives,all,noBound,validBound}));
assert.deepEqual(negatives,[]);
assert.deepEqual(noBound.prices,[]);
assert.equal(all.length,1);
assert.deepEqual(validBound.prices,[200]);
console.log('PASS native GB1 own-price → comparable arrangement fallback: invalid, unobserved, contested and foreign amounts never become comparables; supported buyer price retained');
