import {readSettlementDays as before} from './figures-before.ts';
import {readSettlementDays as after} from '../g2-124-owned/after/server/services/cash/figures.ts';
import {arrangementOutOfScope} from './consumer.ts';
const claims=[
{source:'Nov25 historical',text:'Dispatch fees are invoiced weekly.',daysLeft:3,expected:null},
{source:'Nov25 historical',text:'Lugg pays out at the end of every workday, plus tips.',daysLeft:3,expected:null},
{source:'Nov25 historical',text:'Lead Smart pays monthly, around the 10th, for the previous month.',daysLeft:30,expectLate:true},
{source:'controlled',text:'Payouts arrive in 14 days.',daysLeft:7,expectLate:true}
];
const result={};
for (const [name,read] of Object.entries({before,after})) {
 const rows=claims.map(c=>{
 const days=read(c.text), arrangement={need:{from:'OPENING',ref:'fixture-1'}}, terms=new Map([['fixture-1',{title:'controlled route',days,capital:null}]]);
 const exclusion=arrangementOutOfScope(null,arrangement,terms,c.daysLeft,null);
 return {...c,days,exclusion,pass:c.expectLate?!!exclusion:exclusion===null};
 });
 result[name]={pass:rows.filter(r=>r.pass).length,total:rows.length,rows}
}
console.log(JSON.stringify(result,null,2));
