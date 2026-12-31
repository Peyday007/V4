import { pathToFileURL } from 'node:url';
const { readSettlementDays } = await import(pathToFileURL(process.argv[2]).href);
const cases=[
 ['Payouts arrive in 7–14 days.',14],
 ['Payouts arrive in 7-14 days.',14],
 ['Payouts arrive in 7 to 14 days.',14],
 ['Payouts arrive in 1–2 weeks.',14],
 ['Payouts arrive in 0–7 days.',7],
 ['Payouts arrive in 14 days.',14],
];
const rows=cases.map(([text,expectedUpperBound])=>({text,expectedUpperBound,actual:readSettlementDays(text)})).map(row=>({...row,pass:row.actual===row.expectedUpperBound}));
console.log(JSON.stringify({classification:'controlled diagnostic, expected worst stated calendar bound; not a real receipt or proof of settlement',rows,pass:rows.filter(x=>x.pass).length,total:rows.length},null,2));
