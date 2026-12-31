/** Controlled exact native model funding block + existing measuredHeldFloor and shareWithin.
 * Historical source literal (Lugg no lead fee) is a negative control, not market outcome. */
import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {stripTypeScriptTypes} from 'node:module';
import {createHash} from 'node:crypto';
const [scenarioPath,planPath,figuresPath,sourceFitPath,knowledgePath,poolPath]=process.argv.slice(2);
const imp=p=>import(pathToFileURL(resolve(p)).href);
const F=await imp(figuresPath),SF=await imp(sourceFitPath),P=await imp(poolPath);
const s=readFileSync(scenarioPath,'utf8'),ps=readFileSync(planPath,'utf8'),ks=readFileSync(knowledgePath,'utf8');
const blob=p=>{let b=readFileSync(p);return createHash('sha1').update('blob '+b.length+'\0').update(b).digest('hex')};
const fn=(n,str=s)=>{const m=new RegExp('^(?:export )?function '+n+'\\(','m').exec(str);if(!m)throw Error('missing '+n);const j=str.indexOf('\n}\n',m.index);return str.slice(m.index,j+3).replace(/^export /,'')};
const con=n=>s.match(new RegExp('^(?:export )?const '+n+'[^\\n]+','m'))[0].replace(/^export /,'');
const kBegin=ks.indexOf('export const CASH_QUANTITIES = {'),kEnd=ks.indexOf('} as const;',kBegin)+'} as const;'.length;
const CASH_QUANTITIES=Function(stripTypeScriptTypes(ks.slice(kBegin,kEnd).replace(/^export /,''))+'\nreturn CASH_QUANTITIES')();
const start=s.indexOf("  const exposure = fact('exposure');",s.indexOf('export async function modelOpportunity(')),end=s.indexOf("  const hoursFact = fact('hours');",start);
if(start<0||end<start)throw Error('model capital block missing');
const funcs=['contestedCard','supplierPriceContests','kindToProvenance','known','unknown','ownMechanismCapital','shareWithin'];
for(const n of ['modelFundingFact','selectModelFunding'])if(s.includes('function '+n+'('))funcs.push(n);
const src=[...['SHAPE_FIELDS','SUPPLIER_PRICE_CUE','CARD_COLUMN_FACT'].map(con),...funcs.map(n=>fn(n)),fn('measuredHeldFloor',ps),
'function fixture(opportunity, facts, currency, knowledge, now, top){const {fact,contests}=contestedCard(facts,opportunity,now),ref={kind:"CASH_OPPORTUNITY",ref:opportunity.id};let inferred=0;function inferOr(k,q,o,n,f){inferred++;return f;}\n'+s.slice(start,end)+'\nreturn {capital,inferred,floor:measuredHeldFloor(capital,true),budgetFit:shareWithin(capital,1000)};\n}'].join('\n');
const names=['readMoneyFigures','withoutExampleBases','isOneTimeCost','perDealCostFigures'];
const {fixture:run,measuredHeldFloor}=Function(...names,'sourceContradictions','marketMismatch','offerShapeContradiction','ageOf','observationChronologyIssue','CASH_QUANTITIES',stripTypeScriptTypes(src)+'\nreturn {fixture,measuredHeldFloor}')(...names.map(n=>F[n]),SF.sourceContradictions,SF.marketMismatch,SF.offerShapeContradiction,P.ageOf,P.observationChronologyIssue,CASH_QUANTITIES);
const now=new Date('2026-12-30T12:00:00Z');
const opening={id:'controlled-opening',projectId:'controlled-project',title:'Records retrieval',payer:'Law firms',industry:'legal',currency:'USD',priceCents:200000,peakFundingCents:150000,state:'DISCOVERED'};
const fact=(kind,value,field='exposure',i=0)=>({field,kind,value,id:'controlled-fact-'+i,claimId:kind==='EVIDENCE'?'controlled-source-'+i:null,opportunityId:opening.id,projectId:opening.projectId,createdAt:'2026-12-30T00:00:00Z'});
const fixed='Required upfront capital: $1,500.';
const proposed='At most $1,500 out before the buyer pays — the highest direct cost the sources publish.';
const point=(value,prov='EVIDENCE')=>({value,low:value,high:value,provenance:prov,floor:prov==='EVIDENCE'?value:null});
const range=(low,high,prov='ASSUMPTION')=>({value:null,low,high,provenance:prov,floor:null});
const hold=range(0,2000,'UNKNOWN');
const cases=[
['current binding own exposure',[fact('EVIDENCE',fixed)],point(1500)],
['binding minimum',[fact('EVIDENCE','Seller must pay at least $1,500 before the buyer pays.')],{...range(1500,2000),floor:1500}],
['own maximum not exact minimum',[fact('EVIDENCE','At most $1,500 out before the buyer pays.')],range(0,1500)],
['native proposal range',[fact('RECOMMENDATION',proposed)],range(0,1500)],
['historical Lugg no lead fee is not working capital',[fact('EVIDENCE','Lugg charges fleets no lead fees and no bidding')],hold],
['wrong currency exposure',[fact('EVIDENCE','Required upfront capital: CAD 1,500.')],hold],
['buyer not seller funds',[fact('EVIDENCE','Buyer pays $1,500 upfront.')],hold],
['mismatch raw amount',[fact('EVIDENCE','Required upfront capital: $500.')],hold],
['negated requirement',[fact('EVIDENCE','Seller must not pay $1,500 upfront.')],hold],
['contingent amount',[fact('EVIDENCE','If no buyers prepay, seller must pay $1,500 upfront.')],hold],
['per-hour rate',[fact('EVIDENCE','Required upfront capital: $1,500 per hour.')],hold],
['historical role mismatch on own required',[fact('EVIDENCE','Buyer pays $1,500 upfront.','requiredCapital')],hold,{peakFundingCents:null}],
['explicit own required without column',[fact('EVIDENCE','Required upfront capital: $1,500.','requiredCapital')],point(1500),{peakFundingCents:null}],
['own required zero supplants proposal',[fact('RECOMMENDATION',proposed),fact('EVIDENCE','$0 goes out before the customer pays','requiredCapital',1)],point(0)],
['conflicting evidenced facts',[fact('EVIDENCE',fixed),fact('EVIDENCE','Required upfront capital: $500.','requiredCapital',1)],hold],
['bare required EVIDENCE ambiguous',[fact('EVIDENCE','$1,500','requiredCapital')],hold,{peakFundingCents:null}],
['whole card contradiction',[fact('EVIDENCE',fixed),fact('RECOMMENDATION','The source does not match this request.','buyingEvidence',1)],hold],
['invalidated source',[fact('EVIDENCE',fixed)],hold,{}, {sourceDate:'2026-12-29T00:00:00Z',invalidationMetAt:'2026-12-29T02:00:00Z'}],
['future dated source',[fact('EVIDENCE',fixed)],hold,{}, {sourceDate:'2026-12-31T00:00:00Z'}],
['expired source',[fact('EVIDENCE',fixed)],hold,{}, {sourceDate:'2026-12-28T00:00:00Z',validUntil:'2026-12-29T00:00:00Z'}],
['past freshness',[fact('EVIDENCE',fixed)],hold,{}, {sourceDate:'2025-01-01T00:00:00Z'}],
['current source',[fact('EVIDENCE',fixed)],point(1500),{}, {sourceDate:'2026-12-29T00:00:00Z',validUntil:'2026-12-31T00:00:00Z'}],
['no facts raw assumption',[],point(1500,'ASSUMPTION')],
['person assumption',[fact('PERSON',fixed)],point(1500,'ASSUMPTION')],
['no facts no column',[],hold,{peakFundingCents:null}],
['own explicit range',[fact('EVIDENCE','Required upfront capital: $500–$1,500.')],range(500,1500)],
['own explicit zero',[fact('EVIDENCE','Required upfront capital: $0.')],point(0),{peakFundingCents:0}],
['exact cents',[fact('EVIDENCE','Required upfront capital: $100.01.')],point(100.01),{peakFundingCents:10001}],
['unmarked range no exact scope',[fact('EVIDENCE','Required upfront capital: $1500–2000.')],hold],
['unmatched model currency',[fact('EVIDENCE',fixed)],hold,{},null,'EUR']
];
const rows=[];
for(const [label,facts,expect,opener={},metadata=null,currency='USD'] of cases){
 const o={...opening,...opener},knowledge=metadata?{sources:new Map([['controlled-source-0',metadata]])}:null;
 const got=run(o,facts,currency,knowledge,now,2000), gotShape={value:got.capital.value,low:got.capital.low,high:got.capital.high,provenance:got.capital.provenance,floor:got.floor};
 const pass=Object.keys(expect).every(k=>Object.is(expect[k],gotShape[k])) && (!(facts.length&&expect.provenance==='UNKNOWN')||got.inferred===0);
 rows.push({label,expected:expect,actual:got,pass});
}
const actualMin=run(opening,[fact('EVIDENCE','Seller must pay at least $1,500 before the buyer pays.')],'USD',null,now,2000).capital;
const min={...actualMin,value:null,low:1500,high:2000,provenance:'ASSUMPTION',fundingMinimum:actualMin.fundingMinimum??{amount:1500,field:'exposure',sourceKind:'CLAIM',sourceRef:'controlled-source-0'}};
{
 for(const [label,reading,cap,expect] of [
 ['minimum used only for funding',min,false,null],
 ['minimum detached source ref',{...min,source:{...min.source,ref:'foreign'}},true,null],
 ['minimum missing source',{...min,source:null},true,null],
 ['minimum detached low',{...min,low:1499},true,null],
 ['minimum wrong field',{...min,fundingMinimum:{...min.fundingMinimum,field:'price'}},true,null],
 ['minimum not fresh hypothetical producer',{...min,contested:{card:1500,stated:1600}},true,null],
 ]) {const actual=measuredHeldFloor(reading,cap);rows.push({label,expected:expect,actual,pass:actual===expect})}
}
console.log(JSON.stringify({classification:'CONTROLLED_NATIVE_MODEL_CAPITAL_SLICE_NOT_REAL_COMMERCIAL_EVIDENCE',sourceBlobs:Object.fromEntries([scenarioPath,planPath,figuresPath,sourceFitPath,knowledgePath,poolPath].map((v,i)=>[['scenario','plan','figures','sourceFit','knowledge','pool'][i],blob(v)])),passed:rows.filter(r=>r.pass).length,total:rows.length,rows},null,2));
if(rows.some(r=>!r.pass))process.exitCode=1;
