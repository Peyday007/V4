/** G2-125 bounded payout interval controlled diagnostic (no market receipt).
 * Run: node replay.mjs <projected figures.ts>. Exact source imported by Node.
 */
import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';
const path=resolve(process.argv[2]);
const {readSettlementDays: read,readDays}=await import(pathToFileURL(path).href);
const cases=[
 ['saved six','Payouts arrive in 7–14 days.',14],
 ['saved six','Payouts arrive in 7-14 days.',14],
 ['saved six','Payouts arrive in 7 to 14 days.',14],
 ['saved six','Payouts arrive in 1–2 weeks.',14],
 ['saved six','Payouts arrive in 0–7 days.',7],
 ['saved six','Payouts arrive in 14 days.',14],
 ['explicit calendar','Payouts arrive in 7—14 calendar days.',14],
 ['between and','Payouts arrive between 7 and 14 days.',14],
 ['bare explicit','0–0 days',0],
 ['bare explicit','7–14 days',14],
 ['sale clock','Payouts arrive in 7–14 days after sale.',14],
 ['direct receipt','We receive payments in 7–14 days.',14],
 ['direct receipt','Funds become available in 7–14 days.',14],
 ['direct receipt','Buyer pays within 7–14 days.',14],
 ['explicit weeks','Payouts arrive in 7–14 calendar weeks after sale.',98],
 ['reversed','Payouts arrive in 14–7 days.',null],
 ['out-of-domain','Payouts arrive in 7–3651 days.',null],
 ['fractional','Payouts arrive in 0.5–7 days.',null],
 ['fractional','Payouts arrive in 7–14.5 days.',null],
 ['negative','Payouts arrive in -7–14 days.',null],
 ['negative','Payouts arrive in 7–-14 days.',null],
 ['open-ended','Payouts arrive in 7–14+ days.',null],
 ['open-ended','Payouts arrive in 7–14 days or later.',null],
 ['scope clock','Payouts arrive in 7–14 business days.',null],
 ['scope clock','Payouts arrive in 1–2 months.',null],
 ['mixed units','Payouts arrive in 7 business days to 14 calendar days.',null],
 ['incomplete clock','Payouts arrive in 7–14 days after delivery.',null],
 ['incomplete clock','Payouts arrive in 7–14 days after invoice.',null],
 ['incomplete clock','Payouts arrive in 7–14 days after the sale is approved.',null],
 ['conflict','Payouts arrive in 7–14 days or 21–28 days.',null],
 ['not bound','Payouts typically arrive in 7–14 days.',null],
 ['other duration','Fulfillment takes 1–2 weeks; payouts arrive in 14 days.',null],
 ['other duration','Fulfillment takes 7–14 days; payout timing undisclosed.',null],
 ['other duration','Payouts arrive after processing; delivery takes 7–14 days.',null],
 ['amount confusion','Payouts of $7–14 days after a sale.',null],
 ['amount confusion','Payout USD 7–14 days after sale.',null],
 ['wrong role','Our suppliers are paid in 7–14 days.',null],
 ['wrong role','Pay suppliers within 7–14 days.',null],
 ['qualification','Payouts arrive in 7–14 days. Additional bank settlement may apply.',null],
 ['qualification','Payouts arrive in 7–14 days, subject to approval.',null],
 ['qualification','Payouts arrive in 7–14 days or 30 during holidays.',null],
 ['qualification','Payouts arrive in 7–14 days; time to usable cash is unknown.',null],
 ['qualification','Payouts arrive in 7–14 days for verified merchants only.',null],

 ['wrong role','Refunds paid in 7–14 days.',null],
 ['wrong role','Credit card refund settlement in 7–14 days.',null],
 ['wrong role','We paid in 7–14 days.',null],
 ['wrong role','Employee payroll payments arrive in 7–14 days.',null],
 ['wrong role','We owe payments in 7–14 days.',null],
 ['wrong role','We pay contractors in 7–14 days.',null],
 ['wrong role','We send payments in 7–14 days.',null],
 ['open-ended','Payouts arrive in 7 days or later.',null],
 ['denied','No payouts arrive in 7–14 days.',null],
 ['denied','No payment in 7–14 days.',null],
 ['denied','Without payout in 7–14 days.',null],
 ['uncertain','Unconfirmed payout in 7–14 days.',null],
 ['wrong role','Our expense payments arrive in 7–14 days.',null],
 ['prior actual wording','Dispatch fees are invoiced weekly.',null],
 ['prior actual wording','Lugg pays out at the end of every workday, plus tips.',1],
 ['prior actual wording','Lead Smart pays monthly, around the 10th, for the previous month.',40],
 ['prior point','Customer invoices are paid at checkout.',0],
 ['prior point','Supplier invoices are paid at checkout.',null],
 ['prior point','Payment in 0 days.',0],
];
const rows=cases.map(([label,text,expected])=>{const actual=read(text);return {label,text,expected,actual,pass:actual===expected}});
const bytes=readFileSync(path),sourceBlob=createHash('sha1').update('blob '+bytes.length+'\0').update(bytes).digest('hex');
console.log(JSON.stringify({classification:'Controlled diagnostic; upper endpoint used for conservative planning, not an observed or exact settlement date. Prior historical wording reused only as prior controls.',runtime:process.version,sourceBlob,pass:rows.filter(x=>x.pass).length,total:rows.length,rows},null,2));
