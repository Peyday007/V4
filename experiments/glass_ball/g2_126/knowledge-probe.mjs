import {readFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {stripTypeScriptTypes} from 'node:module';
import {createHash} from 'node:crypto';
import {resolve} from 'node:path';
const [knowledgePath,figuresPath,mode='before']=process.argv.slice(2);
const source=readFileSync(knowledgePath,'utf8');
const {readSettlementDays}=await import(pathToFileURL(resolve(figuresPath)).href);
const fn=n=>{let m=new RegExp('^(?:export )?function '+n+'\\(','m').exec(source);if(!m)throw Error(n);const j=source.indexOf('\n}\n',m.index);if(j<0)throw Error(n);return source.slice(m.index,j+3).replace(/^export /,'')};
const begin=source.indexOf('export const CASH_QUANTITIES = {'),end=source.indexOf('} as const;',begin);
if(begin<0||end<begin) throw Error('quantities');
const constants=source.slice(begin,end+'} as const;'.length).replace(/^export /,'');
const cache=source.match(/^const factObservationCache = .*$/m)?.[0];
let factsFn=fn('factObservations');
if(mode==='gate') {
  const original='const days = readDayRange(fact.value);';
  if(!factsFn.includes(original))throw Error('observation boundary');
  factsFn=factsFn.replace(original,'const settlementUpper = readSettlementDays(fact.value);\n      const stated = settlementUpper !== null ? readDayRange(fact.value) : null;\n      const days = stated?.high === settlementUpper ? stated : null;');
}
const snippet=[constants,cache,fn('readDayRange'),fn('lineageOf'),factsFn].join('\n');
const {factObservations}=Function('readSettlementDays',stripTypeScriptTypes(snippet)+'\nreturn {factObservations}') (readSettlementDays);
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
['explicit contact source','Prepayment settles into the seller’s account within 10 days of first contact.',{kind:'POINT',value:10}],
['historical Lugg wording','Lugg pays out at the end of every workday, plus tips.',null],
['historical Lead Smart wording','Lead Smart pays monthly, around the 10th, for the previous month.',null],
['historical billing wording','Dispatch fees are invoiced weekly.',null],
];
const rows=cases.map(([label,text,expected],i)=>{
  const id='controlled-opening',claim='controlled-source';
  const k={facts:[{id:'fact-'+i,opportunityId:id,field:'timeToFirstCash',value:text,kind:'EVIDENCE',claimId:claim,createdAt:'2026-12-30T00:00:00.000Z'}],opportunities:new Map([[id,{id,title:'Controlled timing card',duplicateOfId:null}]]),sources:new Map([[claim,{sourceUrl:'https://example.test/terms',sourcePublisher:'controlled'}]])};
  const emitted=factObservations(k,'daysToCash');
  const actual=emitted[0]?.obs.value??null;
  return {label,text,expected,directReader:readSettlementDays(text),actual,observation:emitted[0]?.obs??null,pass:JSON.stringify(actual)===JSON.stringify(expected)};
});
const blob=(p)=>{let b=readFileSync(p);return createHash('sha1').update('blob '+b.length+'\0').update(b).digest('hex')};
console.log(JSON.stringify({classification:'Controlled exact native source slice: accepted card and scope context fixture, not actual transaction or market observation. Candidate gate is hypothetical; no knowledge branch or producer change.',runtime:process.version,mode,knowledgeBlob:blob(knowledgePath),figuresBlob:blob(figuresPath),pass:rows.filter(r=>r.pass).length,total:rows.length,rows},null,2));
if(rows.some(r=>!r.pass)) process.exitCode=1;
