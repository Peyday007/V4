/** Controlled source-slice replay: exact previously verified G2-124 projected consumer.
 * This demonstrates propagation to a deadline model/constructed route, not a native
 * app/PG run, independently validated candidate or actual settlement observation.
 */
import { fixture, sellingDays, evidenceCount, arrangementOutOfScope } from './consumer.ts';
import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
import { createHash } from 'node:crypto';
const hash = (p) => { const b=readFileSync(p); return createHash('sha1').update('blob '+b.length+'\0').update(b).digest('hex'); };
const path = process.argv[2];
if (!path) throw new Error('usage: node replay.mjs <projected-figures.ts>');
const {readSettlementDays: read} = await import(pathToFileURL(path).href);
const cases = [
  ['exact saved range probe en dash', 'Payouts arrive in 7–14 days.', 14, 10],
  ['exact saved range probe hyphen', 'Payouts arrive in 7-14 days.', 14, 7],
  ['exact saved range probe words', 'Payouts arrive in 7 to 14 days.', 14, 10],
  ['exact saved range probe weeks', 'Payouts arrive in 1–2 weeks.', 14, 10],
  ['exact saved range probe zero lower', 'Payouts arrive in 0–7 days.', 7, 3],
  ['exact saved point probe', 'Payouts arrive in 14 days.', 14, 7],
  ['deadline exactly upper bound', 'Payouts arrive in 7–14 days.', 14, 14],
  ['deadline later than bound', 'Payouts arrive in 7–14 days.', 14, 20],
  ['em dash calendar range', 'Payouts arrive in 7—14 calendar days.', 14, 10],
  ['reversed range held', 'Payouts arrive in 14–7 days.', null, 10],
  ['negative lower held', 'Payouts arrive in -1–7 days.', null, 10],
  ['conflicting ranges held', 'Payouts arrive in 7–14 days or 21–28 days.', null, 10],
  ['business day range held', 'Payouts arrive in 7–14 business days.', null, 10],
  ['mixed units held', 'Payouts arrive in 7 days to 2 weeks.', null, 10],
  ['open-end range held', 'Payouts arrive in 7–14 days or longer.', null, 10],
  ['typical not bound', 'Payouts typically arrive in 7–14 days.', null, 10],
  ['invoice historical negative', 'Dispatch fees are invoiced weekly.', null, 7],
  ['supplier obligation not settlement', 'Supplier invoices are paid at checkout.', null, 1],
  ['invoice range not cash', 'Invoices issued in 7–14 days.', null, 10],
  ['prior historical Lugg', 'Lugg pays out at the end of every workday, plus tips.', 1, 7],
  ['prior historical Lead Smart', 'Lead Smart pays monthly, around the 10th, for the previous month.', 40, 30],
  ['prior checkout', 'Customer invoices are paid at checkout.', 0, 1],
  ['point day', 'Payouts arrive in 14 days.', 14, 20],
  ['prior explicit zero', 'Payouts arrive in 0 days.', 0, 1],
  ['person estimate remains assumption', 'Payouts arrive in 7–14 days.', 14, 10, 'PERSON'],
  ['Brain proposal remains assumption', 'Payouts arrive in 7–14 days.', 14, 10, 'RECOMMENDATION'],
  ['ambiguous person claim not upgraded', 'Payouts typically arrive in 7–14 days.', null, 10, 'PERSON'],
  ['ambiguous Brain proposal not upgraded', 'Payouts arrive in 7–14 days or longer.', null, 10, 'RECOMMENDATION'],
  ['conditional approval clock held', 'Payouts arrive in 7–14 days if approved.', null, 10],
  ['review condition held', 'Payouts arrive in 7–14 days subject to review.', null, 10],
  ['unbounded sales count clock held', 'Payouts arrive in 7–14 days after 5 sales.', null, 10],
  ['account scope restriction held', 'Payouts arrive in 7–14 days for established accounts only.', null, 10],
  ['additional processing clock held', 'Payouts arrive in 7–14 days plus processing time.', null, 10],
  ['starting approval event unknown', 'Payouts arrive in 7–14 days when approved.', null, 10],
  ['payment due is not receipt', 'Payment is due in 7–14 days.', null, 10],
  ['explicit sale clock positive', 'Payouts arrive in 7–14 days after the sale.', 14, 10],
  ['explicit checkout clock positive', 'Payouts within 7–14 calendar days from checkout.', 14, 10],
  ['explicit no payout', 'No payouts arrive in 7–14 days.', null, 10],
  ['explicit no payment', 'No payment in 7–14 days.', null, 10],
  ['explicit absence', 'Without payout in 7–14 days.', null, 10],
  ['refunds not incoming payout', 'Refund payments arrive in 7–14 days.', null, 10],
  ['unconfirmed claim held', 'Unconfirmed payout in 7–14 days.', null, 10],
  ['outgoing expenses held', 'Our expense payments arrive in 7–14 days.', null, 10],
  ['incoming buyer payment retained', 'Customer payments arrive in 7–14 days.', 14, 10],
];
const rows = cases.map(([name,text,expected,objectiveDays,kind='EVIDENCE']) => {
  const model = fixture({id:'controlled-card',kind,claimId:'controlled-source',value:text}, read);
  const deadline = sellingDays(model, objectiveDays);
  const unknownOther={value:null,provenance:'UNKNOWN'};
  const count=evidenceCount({price:unknownOther,close:unknownOther,daysToCash:model,directCost:unknownOther,capital:unknownOther,hours:unknownOther});
  const days=read(text);
  const arrangement={need:{from:'OPENING',ref:'controlled-opening'}};
  const terms=new Map([['controlled-opening',{title:'controlled route',days,capital:null}]]);
  const exclusion=arrangementOutOfScope(null,arrangement,terms,objectiveDays,null);
  const sourceOkay=expected===null ? model.provenance==='UNKNOWN'&&model.source===null&&model.low===3&&model.high===60 : model.provenance===(kind==='EVIDENCE'?'EVIDENCE':'ASSUMPTION')&&model.source?.ref===(kind==='EVIDENCE'?'controlled-source':'controlled-card')&&model.low===expected&&model.high===expected;
  const expectedInTime=expected===null
    ? (objectiveDays<=3?0:objectiveDays>=60?1:(objectiveDays-3)/57)
    : Number(objectiveDays>=expected);
  const expectedSelling=expected===null
    ? (objectiveDays<=3?0:objectiveDays>=60?objectiveDays-31.5:(objectiveDays-3)**2/114)
    : Math.max(0,objectiveDays-expected);
  const scopeOkay=Boolean(exclusion)===(expected!==null&&expected>objectiveDays);
  const checks={reader:days===expected,model:model.value===expected,source:sourceOkay,evidenceCount:count===Number(expected!==null&&kind==='EVIDENCE'),objectiveDeadline:Math.abs(deadline.inTime-expectedInTime)<1e-9&&Math.abs(deadline.selling-expectedSelling)<1e-9,scope:scopeOkay};
  return {name,text,expected,objectiveDays,kind,days,model,deadline,count,exclusion,checks,pass:Object.values(checks).every(Boolean)};
});
console.log(JSON.stringify({classification:'controlled source-slice replay. Upper endpoint is conservative stated bound, not observed cash, point estimate or qualification. UNKNOWN sweep is model-only, not observed likelihood.',node:process.version,figuresBlob:hash(path),consumerBlob:hash(new URL('./consumer.ts',import.meta.url)),pass:rows.filter(r=>r.pass).length,total:rows.length,rows},null,2));
