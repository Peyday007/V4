import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
import { createHash } from 'node:crypto';
import { stripTypeScriptTypes } from 'node:module';
const [figuresPath,scenarioPath]=process.argv.slice(2);
const hash = p => { const b=readFileSync(p);return createHash('sha1').update('blob '+b.length+'\0').update(b).digest('hex'); };
const {readSettlementDays: read,readDays}=await import(pathToFileURL(figuresPath).href);
const scenario=readFileSync(scenarioPath,'utf8');
const fn=n=>{const re=new RegExp('^(?:export )?function '+n+'\\(','m');const m=re.exec(scenario);if(!m)throw Error(n);return scenario.slice(m.index,scenario.indexOf('\n}\n',m.index)+3).replace(/^export /,'')};
const start=scenario.indexOf("  const ttc = fact('timeToFirstCash');"),end=scenario.indexOf("  const costFact",start);
const src=['known','unknown','kindToProvenance','inferOr','sellingDays','evidenceCount','arrangementOutOfScope'].map(fn).concat('function fixture(row: any, readSettlementDays: (t: string) => number | null){const fact=()=>row;const knowledge=null,opportunity={},now=new Date(0);'+scenario.slice(start,end)+'return daysToCash;}').join('\n');
const {fixture,sellingDays,evidenceCount,arrangementOutOfScope}=new Function(stripTypeScriptTypes(src)+'\nreturn {fixture,sellingDays,evidenceCount,arrangementOutOfScope}')();
const cases=[
 ['historical decisive-10 Lead Smart','Lead Smart pays monthly, around the 10th, for the previous month.',null,30],
 ['historical decisive-10 Lead Smart, near alleged bound','Lead Smart pays monthly, around the 10th, for the previous month.',null,40],
 ['historical decisive-10 Lugg','Lugg pays out at the end of every workday, plus tips.',null,1],
 ['historical decisive-10 Dispatch','Dispatch fees are invoiced weekly.',null,7],
 ['historical decisive-10 unavailable','Payment terms are not published.',null,7],
 ['prior G2-124 positive now refuted clock','Paid weekly.',null,7],
 ['prior G2-124 positive now refuted clock','Weekly payouts.',null,7],
 ['controlled cadence','Weekly payments.',null,7],
 ['controlled cadence','Daily payouts.',null,1],
 ['controlled cadence','Pays out every business day.',null,1],
 ['controlled cadence','Payments are monthly.',null,30],
 ['controlled cadence','Monthly payouts by the 10th.',null,40],
 ['controlled cadence','Monthly payouts on the 31st.',null,61],
 ['controlled cadence','Pays out once a month.',null,30],
 ['controlled cadence','Paid monthly for the previous month.',null,30],
 ['controlled cadence','Payouts are paid every calendar month.',null,30],
 ['calendar sale bound','Funds become available in 14 days after sale.',14,10],
 ['calendar sale bound','Monthly payouts arrive in 7–14 days after sale.',14,10],
 ['calendar sale bound','Monthly payouts arrive in 14 days after sale.',14,10],
 ['retained explicit point','Payouts arrive in 14 days.',14,20],
 ['retained direct range','Payouts arrive in 7–14 days.',14,10],
 ['retained direct range','Payouts arrive in 1–2 weeks.',14,14],
 ['retained explicit zero','Payment in 0 days.',0,1],
 ['retained buyer checkout','Customer invoices are paid at checkout.',0,1],
 ['retained supplier rejection','Supplier invoices are paid at checkout.',null,1],
 ['retained business interval hold','Payouts arrive in 7–14 business days.',null,14],
 ['controlled personal estimate','Lead Smart pays monthly, around the 10th, for the previous month.',null,40,'PERSON'],
 ['controlled proposal','Paid weekly.',null,7,'RECOMMENDATION'],
];
const rows=cases.map(([classification,text,expected,days,kind='EVIDENCE'])=>{
 const model=fixture({id:'fixture-card',kind,claimId:'fixture-scope',value:text},read);
 const unknownOther={value:null,provenance:'UNKNOWN'};
 const count=evidenceCount({price:unknownOther,close:unknownOther,daysToCash:model,directCost:unknownOther,capital:unknownOther,hours:unknownOther});
 const destination=sellingDays(model,days);
 const value=read(text),terms=new Map([['fixture-opening',{title:'controlled route',days:value,capital:null}]]);
 const exclusion=arrangementOutOfScope(null,{need:{from:'OPENING',ref:'fixture-opening'}},terms,days,null);
 const timingOkay=expected===null?model.value===null&&model.source===null&&model.provenance==='UNKNOWN'&&model.low===3&&model.high===60:model.value===expected&&model.provenance==='EVIDENCE'&&model.source.ref==='fixture-scope';
 const pass=value===expected&&timingOkay&&count===Number(expected!==null)&&Boolean(exclusion)===(expected!==null&&days<expected);
 return {classification,text,kind,expected,days,value,model,count,deadline:destination,exclusion,pass};
});
const priorGeneric=['4 days','4 business days','1–2 weeks','1 month']; const generic=priorGeneric.map(text=>({text,value:readDays(text)}));
console.log(JSON.stringify({classification:'Native exact source-slice, historical original researcher strings with controlled card/claim/source/goal and additional diagnostic fixtures, not actual transaction/review/market receipts. UNKNOWN sweep is illustrative planning sensitivity, not empirical probability.',runtime:process.version,figuresBlob:hash(figuresPath),scenarioBlob:hash(scenarioPath),pass:rows.filter(r=>r.pass).length,total:rows.length,rows,generic},null,2));
