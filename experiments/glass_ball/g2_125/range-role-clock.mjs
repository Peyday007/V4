import { pathToFileURL } from 'node:url';
import { resolve } from 'node:path';
import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
const path = resolve(process.argv[2]);
const { readSettlementDays: read, readDays } = await import(pathToFileURL(path).href);
const rows=[
['Fulfillment takes 7–14 days; payout timing undisclosed.',null],
['Payouts arrive after processing; delivery takes 7–14 days.',null],
['Payouts 7–14 days after customer approval.',null],
['Payouts not guaranteed within 7–14 days.',null],
['Pay supplier in 7–14 days.',null],
['Our suppliers are paid in 7–14 days.',null],
['Pay suppliers within 7–14 days.',null],
['Payouts arrive in 7–14 days. Additional bank settlement may apply.',null],
['Payouts arrive in 7–14 days, subject to approval.',null],
['Payouts arrive in 7–14 days after the sale is approved.',null],
['Payouts arrive in 7–14 days or 30 during holidays.',null],
['Payouts arrive in 7–14 days; time to usable cash is unknown.',null],
['Payouts arrive in 7–14 days for verified merchants only.',null],
['We receive payments in 7–14 days.',14],
['Funds become available in 7–14 days.',14],
['Buyer pays within 7–14 days.',14],
['7–14 days',14],
['Payouts arrive in 7–14 days if verification passes.',null],
['Payouts arrive in 7–14 days; funds can be held.',null],
['Payouts arrive in 7–14 days, subject to risk review.',null],
['Payouts arrive in 7–14 days at best.',null],
['Payout USD 7–14 days after sale.',null],
['Payouts arrive in 7–14 days expected.',null],
['Payouts arrive around 7–14 days.',null],
['Payouts arrive after 7–14 days.',null],
['Payouts arrive in 7–14 days after 5 sales.',null],
['Payouts arrive in 7–14 days for established accounts only.',null],
['Payouts arrive in 7–14 days plus processing time.',null],
['Payouts arrive in 7–14 days when approved.',null],
['Payment is due in 7–14 days.',null],
['Payouts arrive in 7–14 days after the sale.',14],
['Payouts arrive in 7–14 days from checkout.',14],
['7–14 days after purchase.',14],
['Payouts arrive in 7 days to 14 days.',14],
['Payouts arrive in 1 week to 2 weeks.',14],
['Payouts arrive in 7 days to 2 weeks.',null],
['Payouts arrive in 7 days to unknown.',null],
['Payouts arrive in 0–0 days.',0],
['Payouts arrive in 1–3650 weeks.',25550],
['Payouts arrive in 1–3651 weeks.',null],
].map(([input,expected])=>({input,expected,actual:read(input)})).map(row=>({...row,pass:row.actual===row.expected}));
const shared=[['7–14 days',7],['1–2 weeks',7],['0–7 days',null]].map(([input,expected])=>({input,expected,actual:readDays(input)})).map(row=>({...row,pass:row.actual===row.expected}));
const content=readFileSync(path);
console.log(JSON.stringify({classification:'Controlled source-language diagnostics; no real receipt or opportunity',sourceBlob:createHash('sha1').update('blob '+content.length+'\0').update(content).digest('hex'),runtime:process.version,pass:rows.filter(r=>r.pass).length,total:rows.length,rows,sharedPass:shared.filter(r=>r.pass).length,shared},null,2));
