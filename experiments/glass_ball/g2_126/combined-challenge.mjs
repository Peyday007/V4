import {readFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {stripTypeScriptTypes} from 'node:module';
import {createHash} from 'node:crypto';
import {resolve} from 'node:path';
const [figures,scenario]=process.argv.slice(2);
const {readSettlementDays:read,readDays}=await import(pathToFileURL(resolve(figures)).href);
const blob = b => createHash('sha1').update('blob '+Buffer.byteLength(b)+'\0').update(b).digest('hex');
const source=readFileSync(scenario,'utf8');
const fn=n=>{let m=new RegExp('^(?:export )?function '+n+'\\(','m').exec(source); if(!m)throw Error(n);const j=source.indexOf('\n}\n',m.index);if(j<0)throw Error(n);return source.slice(m.index,j+3).replace(/^export /,'')};
const a=source.indexOf("  const ttc = fact('timeToFirstCash');"),b=source.indexOf("  const costFact = fact('directCosts');",a);
if(a<0||b<a)throw Error('ttc');
const body=source.slice(a,b);
const snippet=['known','unknown','kindToProvenance','inferOr','sellingDays','evidenceCount','arrangementOutOfScope'].map(fn).join('\n')+
  '\nfunction fixture(row,readSettlementDays){const fact=()=>row;const knowledge=null,opportunity={},now=new Date();\n'+body+'return daysToCash;\n}';
const {fixture,sellingDays,evidenceCount,arrangementOutOfScope}=Function(stripTypeScriptTypes(snippet)+'\nreturn {fixture,sellingDays,evidenceCount,arrangementOutOfScope};')();
const cases = [
  ['historical source-bound summary numerical clock diagnostic (not verbatim or observed receipt)','Organizer payouts arrive 3 business days after event end; bank posting adds time.',null,4],
  ['business clock','Payouts arrive in 7 business days.',null,8],
  ['business clock','Payouts arrive within 1 business day after sale.',null,1],
  ['working clock','Payouts arrive in 7 working days after sale.',null,8],
  ['work clock','Payouts arrive in 7 work days.',null,8],
  ['zero business clock','Payouts arrive in 0 business days.',null,1],
  ['month length','Payouts arrive in 1 month.',null,30],
  ['after delivery','Payouts arrive in 7 days after delivery.',null,8],
  ['after approval','Payouts arrive in 7 days after approval.',null,8],
  ['after invoice','Paid 7 days after invoice.',null,8],
  ['after processing','Payouts arrive in 7 days after processing.',null,8],
  ['conditional','Payouts arrive in 7 days if approved.',null,8],
  ['estimated','Payouts typically arrive in 7 days.',null,8],
  ['denial','No payouts arrive in 7 days.',null,8],
  ['wrong quantity','Fulfillment takes 7 days; payout timing undisclosed.',null,8],
  ['ambiguous','Payouts arrive in 7 days, plus processing time.',null,8],
  ['ambiguous','Payouts arrive in 7 days and bank posts 2 days later.',null,8],
  ['due only','Payment is due in 7 days.',null,8],
  ['outgoing','Our suppliers are paid in 7 days.',null,8],
  ['outgoing','We pay contractors within 7 days.',null,8],
  ['outgoing','Refunds are paid in 7 days.',null,8],
  ['outgoing','We send payments in 7 days.',null,8],
  ['outgoing','Employee payroll paid in 7 days.',null,8],
  ['unconfirmed','Unconfirmed payout in 7 days.',null,8],
  ['negative','Payouts arrive in -7 days.',null,8],
  ['fractional','Payouts arrive in 0.5 days.',null,8],
  ['open','Payouts arrive in 7+ days.',null,8],
  ['malformed','Payouts arrive in 7,000 days.',null,8],
  ['immediate outgoing','Supplier paid at checkout.',null,1],
  ['immediate denial','No payouts same day.',null,1],
  ['immediate conditional','Payouts same day if approved.',null,1],
  ['immediate incomplete','Payouts same day after delivery.',null,1],
  ['immediate outgoing','We send payments same day.',null,1],
  ['immediate outgoing','Refunds paid at checkout.',null,1],
  ['immediate scope','Application at checkout.',null,1],
  ['immediate mixed','Paid at checkout; funds settle after 7 days.',null,1],
  ['immediate denial','No payment on the day of sale.',null,1],
  ['immediate scope','Fees payable at checkout.',null,1],
  ['immediate conditional','Payouts are same-day for approved merchants only.',null,1],
  ['immediate false claim','Same-day payout is unavailable.',null,1],
  ['point positive','Payouts arrive in 14 days.',14,10],
  ['point positive','Payouts arrive in 7 calendar days.',7,8],
  ['point positive','Payouts arrive within 1 week.',7,8],
  ['point positive','Payouts arrive in 1 calendar week.',7,8],
  ['point positive','Buyer pays in 7 days after sale.',7,8],
  ['point positive','Funds become available in 7 days of sale.',7,8],
  ['point positive','7 days',7,8],
  ['point positive','Cash paid in 30 days.',30,30],
  ['point positive','Payment in 0 days.',0,1],
  ['point positive','Payouts arrive within 0 calendar days.',0,1],
  ['existing full-clock native fixture','Prepayment settles into the seller’s account within 10 days of first contact.',10,14],
  ['first-contact negative','Prepayment settles into the seller’s account within 10 days of delivery.',null,14],
  ['point positive PERSON','Payouts arrive in 7 days.',7,8,'PERSON'],
  ['point positive RECOMMENDATION','Payouts arrive in 7 days.',7,8,'RECOMMENDATION'],
  ['uncertain PERSON','Payouts arrive in 7 business days.',null,8,'PERSON'],
  ['zero positive','Same day.',0,1],
  ['zero positive','Same-day payouts.',0,1],
  ['zero positive','Payouts are same day.',0,1],
  ['zero positive','Paid at checkout.',0,1],
  ['zero positive','Customer invoices are paid at checkout.',0,1],
  ['zero positive','Buyer invoices paid at the checkout.',0,1],
  ['zero positive','Buyer pays at checkout.',0,1],
  ['zero positive','Payouts arrive on the day of the sale.',0,1],
  ['prior actual historical','Dispatch fees are invoiced weekly.',null,7],
  ['prior actual historical','Lugg pays out at the end of every workday, plus tips.',null,7],
  ['prior actual historical','Lead Smart pays monthly, around the 10th, for the previous month.',null,30],
  ['prior range','Payouts arrive in 7–14 days.',14,10],
  ['prior range','Payouts arrive in 7–14 business days.',null,10],
  ['prior range','Payouts arrive in 0–7 days.',7,3],
  ['prior range','Payouts arrive in 7–14 days after delivery.',null,10],
  ['definite outgoing','Outgoing payments arrive in 7 days.',null,8],
  ['definite outgoing','Outgoing payments arrive in 7–14 days.',null,8],
  ['definite outgoing','Outgoing payments same-day.',null,1],
  ['explicit collected cash positive','Buyer payments are collected at checkout.',0,1],
  ['explicit collected cash positive','Cash is collected at checkout.',0,1],
  ['explicit collected cash positive','Customer prepayment is collected at checkout.',0,1],
  ['explicit buyer pays in full positive','Customer pays in full at checkout.',0,1],
  ['explicit buyer pays seller positive','Buyer pays the seller at checkout.',0,1],
  ['explicit incomplete cadence','Paid weekly.',null,7],
  ['explicit incomplete cadence','Weekly payouts.',null,7],
];
const rows=cases.map(([label,text,expected,objectiveDays,kind='EVIDENCE'])=>{
  const m=fixture({id:'controlled-card',kind,claimId:'controlled-source',value:text},read);
  const d=sellingDays(m,objectiveDays);
  const unknown={value:null,provenance:'UNKNOWN'};
  const count=evidenceCount({price:unknown,close:unknown,daysToCash:m,directCost:unknown,capital:unknown,hours:unknown});
  const actual=read(text);
  const excl=arrangementOutOfScope(null,{need:{from:'OPENING',ref:'controlled-opening'}},new Map([['controlled-opening',{title:'controlled route',days:actual,capital:null}]]),objectiveDays,null);
  const sourceOkay=expected===null?m.provenance==='UNKNOWN'&&m.source===null&&m.low===3&&m.high===60:m.provenance===(kind==='EVIDENCE'?'EVIDENCE':'ASSUMPTION')&&m.source?.ref===(kind==='EVIDENCE'?'controlled-source':'controlled-card')&&m.low===expected&&m.high===expected;
  const expectedInTime=expected===null?(objectiveDays<=3?0:objectiveDays>=60?1:(objectiveDays-3)/57):Number(objectiveDays>=expected);
  const expectedSelling=expected===null?(objectiveDays<=3?0:objectiveDays>=60?objectiveDays-31.5:(objectiveDays-3)**2/114):Math.max(0,objectiveDays-expected);
  const checks={reader:actual===expected,model:m.value===expected,source:sourceOkay,evidenceCount:count===Number(expected!==null&&kind==='EVIDENCE'),objectiveDeadline:Math.abs(d.inTime-expectedInTime)<1e-9&&Math.abs(d.selling-expectedSelling)<1e-9,scope:Boolean(excl)===(expected!==null&&expected>objectiveDays)};
  return {label,text,expected,objectiveDays,kind,actual,model:m,deadline:d,count,exclusion:excl,checks,pass:Object.values(checks).every(Boolean)};
});
const genericCases=[['7 business days',7],['1 month',30],['2 weeks',14],['0 days',null],['7–14 days',7]].map(([text,expected])=>{const actual=readDays(text); return {text,expected,actual,pass:actual===expected}});
console.log(JSON.stringify({classification:'Exact native source slice controlled diagnostics, not actual commercial outcomes or operator/source qualification; historical source summary normalized as marked, not verbatim. Unknown sweep model-only.',node:process.version,figuresBlob:blob(readFileSync(figures)),scenarioBlob:blob(source),pass:rows.filter(r=>r.pass).length,total:rows.length,genericPass:genericCases.filter(r=>r.pass).length,genericTotal:genericCases.length,genericCases,rows},null,2));
if(rows.some(r=>!r.pass)||genericCases.some(r=>!r.pass))process.exitCode=1;
