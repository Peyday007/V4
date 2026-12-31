/** Exact source-slice test of native scope loop, contestedCard and final inScope filter.
 * Historical literals are controls; all card/source identities/deadlines are controlled fixtures. */
import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {stripTypeScriptTypes} from 'node:module';
import {createHash} from 'node:crypto';
const [scenarioPath,figuresPath,sourceFitPath,knowledgePath,poolPath,propertiesPath]=process.argv.slice(2);
const imp=p=>import(pathToFileURL(resolve(p)).href);
const F=await imp(figuresPath),SF=await imp(sourceFitPath);
const s=readFileSync(scenarioPath,'utf8'),ks=readFileSync(knowledgePath,'utf8');
const {ageOf,observationChronologyIssue}=await imp(poolPath);
const props=readFileSync(propertiesPath,'utf8');
const pp=props.indexOf('export const STRUCTURES = {'),pe=props.indexOf('\nexport type Structure',pp);
const STRUCTURES=Function(stripTypeScriptTypes(props.slice(pp,pe).replace(/^export /,''))+'\nreturn STRUCTURES')();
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
'async function fixture(live,factsById,target,input,now,readVolume,rangePriceRepeats,knowledge=null){\nconst scope=target.scope,scopeNow=now;\nconst cardFactList=async id=>factsById.get(id)||[];\nconst upFrontLimit=target.upFront;\n'+s.slice(start,end)+'\n'+filter+'\nreturn {scoped,inScope};\n}'].join('\n');
const native=Function(...names,'sourceContradictions','marketMismatch','offerShapeContradiction','ageOf','observationChronologyIssue','CASH_QUANTITIES','STRUCTURES',stripTypeScriptTypes(snippet)+'\nreturn {fixture,contestedCard,kindToProvenance,arrangementOutOfScope}')( ...names.map(n=>F[n]),SF.sourceContradictions,SF.marketMismatch,SF.offerShapeContradiction,ageOf,observationChronologyIssue,CASH_QUANTITIES,STRUCTURES);

const unused=()=>{throw Error('unrelated recurrence path invoked')};
const now=new Date('2026-12-30T12:00:00Z');
const opening={id:'controlled-opening',projectId:'controlled-project',title:'Records retrieval',payer:'Law firms',industry:'legal',currency:'USD',priceCents:null,peakFundingCents:150000,state:'DISCOVERED'};
const arr={key:'fixture',need:{from:'OPENING',ref:opening.id},demand:{from:'OPENING',ref:opening.id,name:'law firms'},design:{base:'PRODUCE',funding:'ON_DELIVERY',repeat:'ONE_OFF'}};
const fact=(kind,value,field='exposure',i=0)=>({field,kind,value,id:'controlled-fact-'+i,claimId:kind==='EVIDENCE'?'controlled-source-'+i:null,opportunityId:opening.id,createdAt:'2026-12-30T00:00:00Z'});
const fixed='Required upfront capital: $1,500.';
const LUGG='Lugg charges fleets no lead fees and no bidding';
const proposed='At most $1,500 out before the buyer pays — the highest direct cost the sources publish.';
const cases=[
['historical Lugg no fee, controlled proposed funding','RECOMMENDATION',proposed,1000,null,true,[fact('EVIDENCE',LUGG,'directCosts',1)]],
['native proposal producer literal','RECOMMENDATION',proposed,1000,null,true],
['person estimate','PERSON',fixed,1000,null,true],
['raw peak without exposure fact',null,null,1000,null,true],
['explicit true source-bound required amount','EVIDENCE',fixed,1000,1500,false],
['true source-bound at limit','EVIDENCE',fixed,1500,1500,true],
['true source-bound below limit','EVIDENCE',fixed,1600,1500,true],
['source-bound minimum','EVIDENCE','Seller must pay at least $1,500 before the buyer pays.',1000,1500,false],
['bare maximum not floor','EVIDENCE','At most $1,500 out before the buyer pays.',1000,null,true],
['amount range with both currencies','EVIDENCE','Required upfront capital: $500-$1,500.',1000,null,true],
['amount range with unmarked lower end','EVIDENCE','Required upfront capital: 500-$1,500.',1000,null,true],
['unmarked upper end','EVIDENCE','Required upfront capital: $1,500–2000.',1000,null,true],
['wrong currency','EVIDENCE','Required upfront capital: CAD 1,500.',1000,null,true],
['currency-bound amount mismatch','EVIDENCE','Required upfront capital: $500.',1000,null,true],
['buyer payment not own funding','EVIDENCE','Buyer pays $1,500 upfront.',1000,null,true],
['contingent amount','EVIDENCE','If no buyers prepay, seller must pay $1,500 upfront.',1000,null,true],
['negated point','EVIDENCE','Seller must not pay $1,500 upfront.',1000,null,true],
['approximate point','EVIDENCE','Required upfront capital: about $1,500.',1000,null,true],
['unit price not total funding','EVIDENCE','Required upfront capital: $1,500 per hour.',1000,null,true],
['own-opening contradiction','EVIDENCE',fixed,1000,null,true,[fact('RECOMMENDATION','The source does not match this request.','buyingEvidence',1)]],
['required capital evidence differs','EVIDENCE',fixed,1000,null,true,[fact('EVIDENCE','$500 goes out before the buyer pays.','requiredCapital',1)]],
['source invalidated','EVIDENCE',fixed,1000,null,true,[],{},{sourceDate:'2026-12-29T00:00:00Z',invalidationMetAt:'2026-12-29T02:00:00Z'}],
['source future dated','EVIDENCE',fixed,1000,null,true,[],{},{sourceDate:'2026-12-31T00:00:00Z'}],
['source elapsed freshness','EVIDENCE',fixed,1000,null,true,[],{},{sourceDate:'2025-01-01T00:00:00Z'}],
['source explicitly expired','EVIDENCE',fixed,1000,null,true,[],{},{sourceDate:'2026-12-28T00:00:00Z',validUntil:'2026-12-29T00:00:00Z'}],
['source currently valid','EVIDENCE',fixed,1000,1500,false,[],{},{sourceDate:'2026-12-29T00:00:00Z',validUntil:'2026-12-31T00:00:00Z'}],
['source-bound own funding zero','EVIDENCE','Required upfront capital: $0.',0,0,true,[],{peakFundingCents:0}],
['source-bound exact cents','EVIDENCE','Required upfront capital: $100.01.',100,100.01,false,[],{peakFundingCents:10001}],
['supply design retained despite floor','EVIDENCE',fixed,1000,1500,true,[],{},null,{base:'SUBCONTRACT'}],
['apparent old proposal displaced by own measured required amount','RECOMMENDATION',proposed,1000,null,true,[fact('EVIDENCE','$0 goes out before the customer pays','requiredCapital',1)]]
];
const rows=[];
for(const [label,kind,value,upFront,expectedCapital,expectedInScope,extras=[],opener={},metadata=null,design={}] of cases){
 const o={...opening,...opener};const a={...arr,design:{...arr.design,...design}};
 const fs=[...(kind?[fact(kind,value)]:[]),...extras];
 const {scoped,inScope}=await native.fixture([o],new Map([[o.id,fs]]),{scope:null,daysLeft:30,upFront},{arrangements:[a]},now,unused,unused,metadata?{sources:new Map([['controlled-source-0',metadata]])}:null);
 const capital=scoped.get(o.id).capital,included=inScope.length>0;
 const c=native.contestedCard(fs,o,now);
 rows.push({label,classification:label.startsWith('historical')?'historical literal, controlled funding, holder and limits':'controlled fixture',kind,value,upFront,rawPeak:o.peakFundingCents,expectedCapital,capital,expectedInScope,inScope:included,contests:c.contests,source:native.kindToProvenance(c.fact('exposure')),reason:native.arrangementOutOfScope(null,a,scoped,30,upFront),pass:capital===expectedCapital&&included===expectedInScope});
}
console.log(JSON.stringify({classification:'Controlled actual native compose scope assembly and arrangement preselection; source literals are history/control, not new market observations.',node:process.version,blob:{scenario:blob(scenarioPath),figures:blob(figuresPath),sourceFit:blob(sourceFitPath),pool:blob(poolPath),knowledge:blob(knowledgePath),properties:blob(propertiesPath)},pass:rows.filter(r=>r.pass).length,total:rows.length,rows},null,2));
if(rows.some(r=>!r.pass))process.exitCode=1;
