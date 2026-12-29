'use strict';
const base={deliveryCapacity:{orders:10,withinDays:5,ownerHoursPerOrder:0,recurringCostAfterWindowCents:0,recurringPayer:'NONE'},executionFixedCosts:{costCents:100,maxContacts:100,windowDays:14}};
exports.quote=(field,value)=>{
 try{const r=JSON.parse(value);
 if(field==='deliveryCapacity')return 'Delivery capacity: '+r.orders+' orders within '+r.withinDays+' days; owner work '+r.ownerHoursPerOrder+' hours per order; '+(r.recurringPayer==='NONE'?'no recurring cost after window':'recurring cost after window $'+(r.recurringCostAfterWindowCents/100).toFixed(2)+' paid by '+r.recurringPayer.toLowerCase())+'.';
 if(field==='executionFixedCosts')return 'Total fixed execution cost: $'+(r.costCents/100).toFixed(2)+' for up to '+r.maxContacts+' contacts within '+r.windowDays+' days.';
 }catch{}
 return 'CONTROLLED original source passage';
};
exports.cases=ledger=>{
 const out=[],add=(field,name,quote,ok,over={},currency='USD')=>out.push({field,name,quote,record:{...base[field],...over},ok,currency});
 const src=id=>{const q=ledger.claims[id]?.quote;if(!q)throw Error('missing '+id);return q};
 const c='deliveryCapacity',f='executionFixedCosts',cq=exports.quote(c,JSON.stringify(base[c])),fq=exports.quote(f,JSON.stringify(base[f]));
 add(c,'exact capacity and explicit no ongoing cost',cq,true);
 add(c,'zero same-day duration',cq.replace('5 days','0 days'),true,{withinDays:0});
 add(c,'explicit client recurring cost',cq.replace('no recurring cost after window','recurring cost after window $10.00 paid by client'),true,{recurringPayer:'CLIENT',recurringCostAfterWindowCents:1000});
 add(c,'explicit owner recurring cost',cq.replace('no recurring cost after window','recurring cost after window $10.00 paid by owner'),true,{recurringPayer:'OWNER',recurringCostAfterWindowCents:1000});
 add(c,'minutes exact conversion',cq.replace('0 hours','30 minutes'),true,{ownerHoursPerOrder:.5});
 add(c,'weeks exact conversion',cq.replace('5 days','1 week'),true,{withinDays:7});
 add(c,'different order count',cq,false,{orders:11});
 add(c,'different days',cq,false,{withinDays:4});
 add(c,'different owner hours',cq,false,{ownerHoursPerOrder:1});
 add(c,'different recurrence',cq,false,{recurringCostAfterWindowCents:100,recurringPayer:'OWNER'});
 add(c,'wrong obligation payer',cq.replace('no recurring cost after window','recurring cost after window $10.00 paid by owner'),false,{recurringPayer:'CLIENT',recurringCostAfterWindowCents:1000});
 add(c,'unknown future obligation',cq.replace('; no recurring cost after window',''),false);
 add(c,'different units',cq.replace('orders','households'),false);
 add(c,'wrong hour basis',cq.replace('hours per order','hours per day'),false);
 add(c,'not exact minute conversion',cq.replace('0 hours','20 minutes'),false,{ownerHoursPerOrder:1/3});
 add(c,'no payer with positive ongoing cost',cq.replace('no recurring cost after window','recurring cost after window $10.00 paid by none'),false,{recurringPayer:'NONE',recurringCostAfterWindowCents:1000});
 add(c,'wrong recurring currency',cq.replace('no recurring cost after window','recurring cost after window £10.00 paid by owner'),false,{recurringPayer:'OWNER',recurringCostAfterWindowCents:1000});
 add(c,'additional recurring charge',cq.replace('no recurring cost after window','recurring cost after window $10.00 paid by owner plus $2'),false,{recurringPayer:'OWNER',recurringCostAfterWindowCents:1000});
 add(c,'example capacity','Example: '+cq,false);
 add(c,'capacity conflicting source',cq+' '+cq.replace('10 orders','5 orders'),false);
 add(c,'guaranteed order not capacity',cq.replace('Delivery capacity','Orders guaranteed'),false);
 add(f,'exact fixed cost',fq,true);
 add(f,'currency EUR',fq.replace('$1.00','€1.00'),true,{},'EUR');
 add(f,'weeks equivalent',fq.replace('14 days','2 weeks'),true);
 add(f,'explicit zero',fq.replace('$1.00','$0.00'),true,{costCents:0});
 add(f,'cent decimal equivalents',fq.replace('$1.00','USD 1.000'),true);
 add(f,'changed cost',fq,false,{costCents:99});
 add(f,'changed max contacts',fq,false,{maxContacts:101});
 add(f,'changed horizon',fq,false,{windowDays:13});
 add(f,'wrong currency',fq.replace('$1.00','€1.00'),false);
 add(f,'foreign ambiguous dollars',fq,false,{},'CAD');
 add(f,'subcent rounding',fq.replace('$1.00','$1.001'),false);
 add(f,'minimum rather than total',fq.replace('Total','Minimum'),false);
 add(f,'per-contact not total',fq.replace('Total fixed execution cost: $1.00','Per-contact cost: $1.00'),false);
 add(f,'volume not contacts',fq.replace('contacts','website visits'),false);
 add(f,'no bounded duration',fq.replace(' within 14 days',''),false);
 add(f,'unknown setup costs',fq+' Setup fee extra.',false);
 add(f,'competing packages',fq+' '+fq.replace('$1.00','$5.00'),false);
 add(f,'illustrative package','Example: '+fq,false);
 for(const [field,id] of [
 [c,'source-88d03788005cd0db'],[c,'source-921d2f201c4e6ee5'],[c,'source-2a5396ac3371863f'],[c,'source-6d7208b9a3f304d4'],[c,'source-30c498932179ef58'],
 [f,'source-18fddfe943c0ae01'],[f,'source-88d03788005cd0db'],[f,'source-f11aa6ad3f5823a0'],[f,'source-6d7208b9a3f304d4'],[f,'source-f85ccb9a92dedde4']
 ])add(field,'actual D9 '+id,src(id),false);
 return out;
};
