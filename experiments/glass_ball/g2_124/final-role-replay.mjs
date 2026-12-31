import {readSettlementDays as before} from './figures-before.ts';
import {fixture,sellingDays,evidenceCount,arrangementOutOfScope} from './consumer.ts';
import { pathToFileURL } from 'node:url';
const {readSettlementDays: after}=await import(pathToFileURL(process.argv[2]).href);
const cases = [
  {name:'Nov25 dispatch invoice only', text:'Dispatch fees are invoiced weekly.', actualHistorical:true, expected:null, days:7},
  {name:'Nov25 Lugg payout', text:'Lugg pays out at the end of every workday, plus tips.',actualHistorical:true, expected:1, days:7},
  {name:'Nov25 Lead Smart payout',text:'Lead Smart pays monthly, around the 10th, for the previous month.',actualHistorical:true, expected:40, days:30},
  {name:'terms not published', text:'Payment terms are not published.',actualHistorical:true, expected:null, days:7},
  {name:'controlled invoice schedule',text:'Weekly invoicing',expected:null,days:7},
  {name:'controlled numbered invoice issue',text:'Dispatch fees are invoiced every 14 days.',expected:null,days:14},
  {name:'controlled invoice relative lag',text:'Payment due 30 days after invoice.',expected:null,days:30},
  {name:'controlled same day invoice issue',text:'Same-day invoices.',expected:null,days:1},
  {name:'controlled instant invoice issue',text:'Invoices issued in 0 days.',expected:null,days:1},
  {name:'controlled mixed timing',text:'Invoices issued every 7 days; payments due 30 days after invoice.',expected:null,days:7},
  {name:'controlled settlement',text:'Paid weekly',expected:7,days:7},
  {name:'controlled explicit cash lag',text:'Payouts arrive in 14 days.',expected:14,days:7},
  {name:'controlled same-day payment',text:'Paid at checkout.',expected:0,days:7},
  {name:'controlled scoped bare timing',text:'14 days',expected:14,days:7},
  {name:'controlled evidence-positive payment schedule',text:'Weekly payments.',expected:7,days:7},
  {name:'controlled direct buyer checkout',text:'Customer invoices are paid at checkout.',expected:0,days:1},
  {name:'controlled direct supplier checkout',text:'Supplier invoices are paid at checkout.',expected:null,days:1},
  {name:'controlled unspecified invoice checkout',text:'Invoices are paid at checkout.',expected:null,days:1},
  {name:'controlled invoice payment cadence without sale-to-invoice time',text:'Customer invoices are paid weekly.',expected:null,days:7},
];
const runs={};
for (const [name,read] of Object.entries({before,after})) {
  const rows=cases.map(c=>{
    // Historical text preserved; model source role is expressly controlled.
    const model=fixture({id:'fixture-card',kind:'EVIDENCE',claimId:'fixture-source',value:c.text},read);
    const knownOther={value:null,provenance:'UNKNOWN'};
    const count=evidenceCount({price:knownOther,close:knownOther,daysToCash:model,directCost:knownOther,capital:knownOther,hours:knownOther});
    const deadline=sellingDays(model,c.days);
    const days=read(c.text),arrangement={need:{from:'OPENING',ref:'fixture-1'}},terms=new Map([['fixture-1',{title:'controlled route',days,capital:null}]]);
    const exclusion=arrangementOutOfScope(null,arrangement,terms,c.days,null);
    const pass=model.value===c.expected&&count===Number(c.expected!==null)&&(c.expected===null?model.provenance==='UNKNOWN'&&model.source===null: model.provenance==='EVIDENCE'&&model.source.ref==='fixture-source')&&Boolean(exclusion)===(c.expected!==null&&c.expected>c.days);
    return {...c,model,deadline,count,exclusion,pass};
  });
  runs[name]={pass:rows.filter(r=>r.pass).length,total:rows.length,rows};
}
console.log(JSON.stringify(runs,null,2));
