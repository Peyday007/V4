import {readFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {stripTypeScriptTypes} from 'node:module';
import {createHash} from 'node:crypto';
import {resolve} from 'node:path';
const [knowledgePath,figuresPath,mode='before']=process.argv.slice(2);
const source=readFileSync(knowledgePath,'utf8');
const {readSettlementDays,readSettlementBounds}=await import(pathToFileURL(resolve(figuresPath)).href);
const fn=n=>{let m=new RegExp('^(?:export )?function '+n+'\\(','m').exec(source);if(!m)throw Error(n);const j=source.indexOf('\n}\n',m.index);if(j<0)throw Error(n);return source.slice(m.index,j+3).replace(/^export /,'')};
const begin=source.indexOf('export const CASH_QUANTITIES = {'),end=source.indexOf('} as const;',begin);
if(begin<0||end<begin) throw Error('quantities');
const constants=source.slice(begin,end+'} as const;'.length).replace(/^export /,'');
const cache=source.match(/^const factObservationCache = .*$/m)?.[0];
let factsFn=fn('factObservations');
const snippet=[constants,cache,fn('readDayRange'),fn('lineageOf'),factsFn].join('\n');
const {factObservations}=Function('readSettlementBounds',stripTypeScriptTypes(snippet)+'\nreturn {factObservations}') (readSettlementBounds);
const cases=[
['business point','Payouts arrive in 7 business days.',null],
['after delivery point','Payouts arrive in 7 days after delivery.',null],
['outgoing point','Outgoing payments arrive in 7 days.',null],
['business range','Payouts arrive in 7–14 business days.',null],
['invoice timing','Payment due in 30 days after invoice.',null],
['conditional','Payouts arrive in 7 days if approved.',null],
['settlement estimate','Payouts typically arrive in 7 days.',null],
['negative','No payouts arrive in 7 days.',null],
['post processing','Payouts arrive in 7–14 days plus processing time.',null],
['bounded point','Payouts arrive in 14 days.',{kind:'POINT',value:14}],
['bounded range','Payouts arrive in 7–14 days.',{kind:'RANGE',low:7,high:14}],
['explicit contact source','Prepayment settles into the seller’s account within 10 days of first contact.',{kind:'RANGE',low:0,high:10}],
['historical Lugg wording','Lugg pays out at the end of every workday, plus tips.',null],
['historical Lead Smart wording','Lead Smart pays monthly, around the 10th, for the previous month.',null],
['historical billing wording','Dispatch fees are invoiced weekly.',null],
['explicit zero numeric','Payouts arrive in 0 days.',{kind:'POINT',value:0}],
['explicit zero range','Payouts arrive in 0–7 days.',{kind:'RANGE',low:0,high:7}],
['explicit upper only','Funds become available within 14 days.',{kind:'RANGE',low:0,high:14}],
['same day payout','Same-day payouts.',{kind:'POINT',value:0}],
['customer paid at checkout','Buyer pays the seller at checkout.',{kind:'POINT',value:0}],
['one to two weeks','Payouts arrive in 1–2 weeks.',{kind:'RANGE',low:7,high:14}],
['full calendar range','Payouts arrive in 7—14 calendar days.',{kind:'RANGE',low:7,high:14}],
['between and range','Payouts arrive between 7 and 14 days.',{kind:'RANGE',low:7,high:14}],
['numeric cadence every','Payouts every 7 days.',null],
['numeric cadence each','Payouts each 7 days.',null],
['numeric cadence arrive','Payouts arrive every 7 days.',null],
['every buyer binding','Every buyer pays in 7 days.',{kind:'POINT',value:7}],
['calendar cap valid','Payouts arrive in 521 weeks.',{kind:'POINT',value:3647}],
['calendar cap exceeded','Payouts arrive in 522 weeks.',null],
];
const rows=cases.map(([label,text,expected],i)=>{
  const id='controlled-opening',claim='controlled-source';
  const k={facts:[{id:'fact-'+i,opportunityId:id,field:'timeToFirstCash',value:text,kind:'EVIDENCE',claimId:claim,createdAt:'2026-12-30T00:00:00.000Z'}],opportunities:new Map([[id,{id,title:'Controlled timing card',duplicateOfId:null}]]),sources:new Map([[claim,{sourceUrl:'https://example.test/terms',sourcePublisher:'controlled',sourceDate:'2026-12-27',validUntil:'2027-01-02',measurementMethod:'controlled-stated-terms',invalidatedBy:'term changes',invalidationMetAt:null}]])};
  const emitted=factObservations(k,'daysToCash');
  const actual=emitted[0]?.obs.value??null;
  const obs=emitted[0]?.obs??null;
  const expectedHigh=expected?.kind==='POINT'?expected.value:expected?.high??null;
  const expectedBounds=expected?.kind==='POINT'?{low:expected.value,high:expected.value}:expected?{low:expected.low,high:expected.high}:null;
  const provenance = !expected ? obs===null : obs?.source?.ref===claim && obs?.source?.kind==='CLAIM' && obs.lineage?.includes('url:example.test/terms') && obs.observedAt==='2026-12-27T00:00:00.000Z' && obs.validUntil==='2027-01-02' && obs.method==='controlled-stated-terms' && obs.invalidation?.condition==='term changes';
  const scalar=readSettlementDays(text),bounds=readSettlementBounds?.(text)??null;
  return {label,text,expected,directReader:scalar,bounds,actual,observation:obs,provenance,pass:JSON.stringify(actual)===JSON.stringify(expected)&&scalar===expectedHigh&&provenance&&(!readSettlementBounds||JSON.stringify(bounds)===JSON.stringify(expectedBounds))};
});
const blob=(p)=>{let b=readFileSync(p);return createHash('sha1').update('blob '+b.length+'\0').update(b).digest('hex')};
console.log(JSON.stringify({classification:'Controlled exact native source slice: accepted card and scope context fixture, not actual transaction or market observation. Role/clock and lower-upper source admission with unchanged provenance. No protected branch or provider effect.',runtime:process.version,mode,knowledgeBlob:blob(knowledgePath),figuresBlob:blob(figuresPath),pass:rows.filter(r=>r.pass).length,total:rows.length,rows},null,2));
if(rows.some(r=>!r.pass)) process.exitCode=1;
