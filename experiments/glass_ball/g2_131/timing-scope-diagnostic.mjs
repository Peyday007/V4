/** Exact source-slice test of native scope loop, contestedCard and final inScope filter.
 * Historical literals are controls; all card/source identities/deadlines are controlled fixtures. */
import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {stripTypeScriptTypes} from 'node:module';
import {createHash} from 'node:crypto';
const [scenarioPath,figuresPath,sourceFitPath,knowledgePath,poolPath]=process.argv.slice(2);
const imp=p=>import(pathToFileURL(resolve(p)).href);
const F=await imp(figuresPath),SF=await imp(sourceFitPath);
const s=readFileSync(scenarioPath,'utf8'),ks=readFileSync(knowledgePath,'utf8');
const {ageOf,observationChronologyIssue}=await imp(poolPath);
const kBegin=ks.indexOf('export const CASH_QUANTITIES = {'),kEnd=ks.indexOf('} as const;',kBegin)+'} as const;'.length;
const CASH_QUANTITIES=Function(stripTypeScriptTypes(ks.slice(kBegin,kEnd).replace(/^export /,''))+'\nreturn CASH_QUANTITIES')();
const blob=p=>{let b=readFileSync(p);return createHash('sha1').update('blob '+b.length+'\0').update(b).digest('hex')};
const fn=n=>{const m=new RegExp('^(?:export )?function '+n+'\\(','m').exec(s);if(!m)throw Error(n);const j=s.indexOf('\n}\n',m.index);if(j<0)throw Error(n);return s.slice(m.index,j+3).replace(/^export /,'')};
const con=n=>s.match(new RegExp('^(?:export )?const '+n+'[^\\n]+','m'))[0].replace(/^export /,'');
const start=s.indexOf('  const scoped = new Map<string, HeldTerms>();'),end=s.indexOf('  for (const opportunity of ordered)',start);
const filter=s.match(/^  const inScope = \(input\.arrangements \?\? \[\]\).+;$/m)?.[0];
if(start<0||end<start||!filter)throw Error('missing native boundary');
const names=['readSettlementDays','readMoneyFigures','withoutExampleBases','isOneTimeCost','perDealCostFigures'];
const fns=['contestedCard','supplierPriceContests','arrangementOutOfScope','kindToProvenance','repeatsForRunRate','recurringRevenue'];
if(s.includes('function admittedSettlementDays('))fns.push('admittedSettlementDays');
if(s.includes('function admittedArrangementCapital('))fns.push('admittedArrangementCapital');
const snippet=[...['SHAPE_FIELDS','SUPPLIER_PRICE_CUE','CARD_COLUMN_FACT','RECURRING_PRICE','REPEAT_PURCHASE'].map(con),...fns.map(fn),
'async function fixture(live,factsById,target,input,now,readVolume,rangePriceRepeats,knowledge=null){\nconst scope=target.scope,scopeNow=now;\nconst cardFactList=async id=>factsById.get(id)||[];\nconst upFrontLimit=null;\n'+s.slice(start,end)+'\n'+filter+'\nreturn {scoped,inScope};\n}'].join('\n');
const native=Function(...names,'sourceContradictions','marketMismatch','offerShapeContradiction','ageOf','observationChronologyIssue','CASH_QUANTITIES',stripTypeScriptTypes(snippet)+'\nreturn {fixture,contestedCard,kindToProvenance,arrangementOutOfScope}')( ...names.map(n=>F[n]),SF.sourceContradictions,SF.marketMismatch,SF.offerShapeContradiction,ageOf,observationChronologyIssue,CASH_QUANTITIES);
const unused=()=>{throw Error('unrelated recurrence path invoked')};
const now=new Date('2026-12-30T12:00:00Z');
const opening={id:'controlled-opening',projectId:'controlled-project',title:'Records retrieval',payer:'Law firms',industry:'legal',currency:'USD',priceCents:null,peakFundingCents:null,state:'SIGNAL'};
const arr={key:'fixture',need:{from:'OPENING',ref:opening.id},demand:{from:'OPENING',ref:opening.id,name:'law firms'}};
const fact=(kind,value,field='timeToFirstCash',i=0)=>({field,kind,value,id:'controlled-fact-'+i,claimId:kind==='EVIDENCE'?'controlled-source-'+i:null,opportunityId:opening.id,createdAt:'2026-12-30T00:00:00Z'});
const fixed='Payouts arrive in 14 days.';
const cases=[
['historical Lead Smart','EVIDENCE','Lead Smart pays monthly, around the 10th, for the previous month.',30,null,true],
['historical Lugg','EVIDENCE','Lugg pays out at the end of every workday, plus tips.',1,null,true],
['historical dispatch','EVIDENCE','Dispatch fees are invoiced weekly.',7,null,true],
['proposal false exclusion','RECOMMENDATION',fixed,10,null,true],
['person false exclusion','PERSON',fixed,10,null,true],
['whole-opening contested source','EVIDENCE',fixed,10,null,true,[fact('RECOMMENDATION','The source does not match this request.','buyingEvidence',1)]],
['closed request stale source column','EVIDENCE',fixed,10,null,true,[],{buyingSignal:'Proposals were due December 17, 2025.'}],
['wrong offer scope','EVIDENCE',fixed,10,null,true,[fact('RECOMMENDATION','The source is not the proposed one-time fixed-price pack.','offer',1)]],
['unrelated field contradiction preserves timing','EVIDENCE',fixed,10,14,false,[fact('RECOMMENDATION','Delivery unknown.','fulfillment',1)]],
['complete uncontested late point','EVIDENCE',fixed,10,14,false],
['complete point at deadline','EVIDENCE',fixed,14,14,true],
['straddling admitted range should stay conditional (not executable)','EVIDENCE','Payouts arrive in 7–14 days.',10,14,true],
['prior adverse upper bound at deadline','EVIDENCE','Payouts arrive in 7–14 days.',14,14,true],
['proposal adverse upper bound','RECOMMENDATION','Payouts arrive in 7–14 days.',10,null,true],
['prior valid immediate zero','EVIDENCE','Customer invoices are paid at checkout.',0,0,true],
['incomplete business day clock','EVIDENCE','Payouts arrive in 5 business days.',3,null,true],
['outgoing supplier role','EVIDENCE','Supplier invoices are paid at checkout.',1,null,true],
['proposal inside deadline not scope evidence','RECOMMENDATION','Payouts arrive in 3 days.',10,null,true],
['no timing',null,null,10,null,true],
['invalidated timing claim','EVIDENCE',fixed,10,null,true,[],{},{sourceDate:'2026-12-29T00:00:00Z',invalidationMetAt:'2026-12-29T02:00:00Z'}],
['future observed date','EVIDENCE',fixed,10,null,true,[],{},{sourceDate:'2026-12-31T00:00:00Z'}],
['expired explicit valid-until','EVIDENCE',fixed,10,null,true,[],{},{sourceDate:'2026-12-28T00:00:00Z',validUntil:'2026-12-29T00:00:00Z'}],
['elapsed freshness window','EVIDENCE',fixed,10,null,true,[],{},{sourceDate:'2025-01-01T00:00:00Z'}],
['impossible chronology','EVIDENCE',fixed,10,null,true,[],{},{sourceDate:'2026-12-29T00:00:00Z',validUntil:'2026-12-28T00:00:00Z'}],
['current valid timing still hard cut','EVIDENCE',fixed,10,14,false,[],{},{sourceDate:'2026-12-29T00:00:00Z',validUntil:'2026-12-31T00:00:00Z'}],
['current valid in-window timing','EVIDENCE',fixed,14,14,true,[],{},{sourceDate:'2026-12-29T00:00:00Z',validUntil:'2026-12-31T00:00:00Z'}],
['prior 21 day equipment resale late clock control','EVIDENCE','Payouts arrive in 21 days.',7,21,false]
];
const rows=[];
for(const [label,kind,value,deadline,expectedDays,expectedInScope,extras=[],opener={},metadata=null] of cases){
 const o={...opening,...opener}; const fs=[...(kind?[fact(kind,value)]:[]),...extras];
 const {scoped,inScope}=await native.fixture([o],new Map([[o.id,fs]]),{scope:null,daysLeft:deadline},{arrangements:[arr]},now,unused,unused,metadata?{sources:new Map([['controlled-source-0',metadata]])}:null);
 const days=scoped.get(o.id).days,included=inScope.length>0;
 const c=native.contestedCard(fs,o,now);
 rows.push({label,classification:label.startsWith('historical')?'historical literal, controlled holder and deadline':'controlled fixture',kind,value,deadline,expectedDays,days,expectedInScope,inScope:included,contests:c.contests,source:native.kindToProvenance(c.fact('timeToFirstCash')),reason:native.arrangementOutOfScope(null,arr,scoped,deadline,null),pass:days===expectedDays&&included===expectedInScope});
}
console.log(JSON.stringify({classification:'Controlled native scope assembly + source contests + actual preselection filter. No market observations.',node:process.version,blob:{scenario:blob(scenarioPath),figures:blob(figuresPath),sourceFit:blob(sourceFitPath),pool:blob(poolPath),knowledge:blob(knowledgePath)},pass:rows.filter(r=>r.pass).length,total:rows.length,rows},null,2));
if(rows.some(r=>!r.pass))process.exitCode=1;
