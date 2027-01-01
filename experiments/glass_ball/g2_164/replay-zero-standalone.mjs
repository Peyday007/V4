import { timingOfText as before, modelledTiming as modelBefore } from './server/services/cash/paymentTiming-before.ts';
import { timingOfText as after, modelledTiming as modelAfter } from './server/services/cash/paymentTiming.ts';

const optional = ['paying up front is not mandatory', 'prepayment is not necessary', 'no need to pay upfront', 'you do not have to pay in advance', 'no need to prepay', 'customer does not need to pay up-front', "you don't have to prepay", 'payment upfront is not necessary'];
const positive = ['prepayment is necessary','payment upfront is required','payment upfront is not optional','no need to pay shipping, 100% prepaid','no need to wait, prepaid','deposit is not refundable, 100% deposit'];
const priorNegations = ['no payment in advance', 'no payment upfront', 'no money up front', 'no fee upfront', 'no 100% prepayment required', 'no 50% deposit required', 'not required to prepay', 'customers are not required to pay upfront', 'prepayment not mandatory', 'prepayment is never required'];
const priorControls = [
 ['prepaid','PREPAID',1], ['paid in full at checkout','PREPAID',1],
 ['50% deposit and balance on delivery','PREPAID',0.5], ['25% up front','PREPAID',0.25],
 ['retainer required','PREPAID',null], ['net 14','ARREARS'], ['due on receipt','ARREARS'], ['on delivery','ARREARS'],
 ['no prepayment','UNKNOWN'], ['deposit optional','UNKNOWN'], ['prepayment may be waived','UNKNOWN'],
 ['may pay upfront','UNKNOWN'], ['no mandatory deposit','UNKNOWN'], ['not payable in advance','UNKNOWN'],
 ['deposit optional, balance on delivery','ARREARS'], ['','UNKNOWN'],
];
const groups = {
  prior: [...priorNegations.map(t=>[t,'UNKNOWN']), ...priorControls],
  new: [...optional.map(t=>[t,'UNKNOWN']), ['no need to prepay, net 30','ARREARS'], ...positive.map(t=>[t,'PREPAID',1])],
  alternatives: [
  ['100% prepaid or 10% deposit at order','PREPAID',.1], ['10% deposit at order or 100% prepaid','PREPAID',.1],
  ['50% upfront or 30% upfront','PREPAID',.3], ['30% upfront or 50% upfront','PREPAID',.3],
  ['a deposit of 50% or a deposit of 30%','PREPAID',.3], ['a deposit of 30% or a deposit of 50%','PREPAID',.3],
  ['100% prepaid or 0% prepayment','UNKNOWN'], ['0% prepayment or 100% prepaid','UNKNOWN'],
  ['100% prepaid or 150% deposit at order','UNKNOWN'], ['150% deposit at order or 100% prepaid','UNKNOWN'],
  ['100% prepaid or a deposit','UNKNOWN'], ['a deposit or 100% prepaid','UNKNOWN'],
  ['100% prepaid or -10% deposit','UNKNOWN'], ['-10% deposit or 100% prepaid','UNKNOWN'],
  ['100% prepaid or 10%','UNKNOWN'], ['30% of the price at order, then 70% after delivery','PREPAID',.3],
  ['100% prepaid by bank or card','PREPAID',1],
  ['paid in full at checkout or a 25% deposit','PREPAID',.25], ['a 25% deposit or paid in full at checkout','PREPAID',.25],
  ['100% prepaid or net 30','ARREARS'], ['net 30 or 100% prepaid','ARREARS'],
  ['100% prepaid or payment upfront is optional','UNKNOWN'],
  ['100% prepaid or monthly installments','UNKNOWN'], ['monthly installments or 100% prepaid','UNKNOWN'],
  ['100% prepaid or pay later','UNKNOWN'], ['pay later or 100% prepaid','UNKNOWN'],
  ['100% prepaid for implementation or support','PREPAID',1],
  ]
};
groups.standalone = [
 ...['buyers pay 0% upfront','customers pay 0% deposit.','0% prepaid','0.00% deposit','0 percent deposit','prepayment of 0%','0% upfront','0% paid before delivery','0% prepayment','pay later','payment later','buyers pay later.'].map(t=>[t,'UNKNOWN']),
 ['0.5% deposit','PREPAID',.005], ['0% interest with 10% deposit','PREPAID',.1], ['25% upfront and balance payable later','PREPAID',.25],
 ['10% prepaid or 100% prepaid','PREPAID',.1],['10.0% prepaid','PREPAID',.1], ['payment history','UNKNOWN'],
];
groups.zero = [["Buyers pay a 0% deposit at order.", "UNKNOWN"], ["Buyers pay 0% deposit at order.", "UNKNOWN"], ["Customers pay a deposit of 0% at booking.", "UNKNOWN"], ["Clients pay a 0.00% retainer at signing.", "UNKNOWN"], ["0 percent deposit at checkout", "UNKNOWN"], ["The deposit is 0% upfront.", "UNKNOWN"], ["Buyers pay 0% of the price before delivery.", "UNKNOWN"], ["A prepayment of 0% is required.", "UNKNOWN"], ["0% at order", "UNKNOWN"], ["0% at checkout", "UNKNOWN"], ["Customers pay 0% on booking.", "UNKNOWN"], ["0% at signing", "UNKNOWN"]];
const check = (result, expected, share) => ({timing:result.timing, ...(result.timing==='PREPAID'?{share:result.share}:{}), pass:result.timing===expected && (expected!=='PREPAID'||result.share===share)});
const evaluate = (t,e,s,fn)=>check(fn(t,'controlled',false),e,s);
const evaluateModel = (t,e,s,fn)=>check(fn({opportunity:{id:'controlled',title:'controlled',paymentTerms:t},competitiveAward:false}),e,s);
const result={};
for (const [group,cases] of Object.entries(groups)) {
  const stats={total:cases.length,beforeDirect:0,afterDirect:0,beforeModel:0,afterModel:0};
  for (const [t,e,s] of cases) {
    const b=evaluate(t,e,s,before), a=evaluate(t,e,s,after), mb=evaluateModel(t,e,s,modelBefore), ma=evaluateModel(t,e,s,modelAfter);
    stats.beforeDirect+=b.pass;stats.afterDirect+=a.pass;stats.beforeModel+=mb.pass;stats.afterModel+=ma.pass;
    console.log(JSON.stringify({group,input:t,expected:e,...(e==='PREPAID'?{expectedShare:s}:{}),beforeDirect:b,afterDirect:a,beforeModel:mb,afterModel:ma}));
  }
  result[group]=stats;
}
const total=Object.fromEntries(Object.keys(result.prior).map(k=>[k,Object.values(result).reduce((n,r)=>n+r[k],0)]));
console.log(JSON.stringify({classification:'controlled direct native module timing and modelledTiming imports, not whole forecast/Vitest/DB or actual commercial data',node:process.version,preimage:'fab71600bc75f78031e5e81dd9ccea2b410abbd1',postimage:'db3d27ddc614fd0969dea1739c8d2bce23ff88bc',paymentNature:'b9cf9aa9438e573d3c0181222b14839a1bef033a',groups:result,total}));
if(total.afterDirect!==total.total || total.afterModel!==total.total || total.beforeDirect!==86+result.zero.beforeDirect || total.beforeModel!==86+result.zero.beforeModel ||result.zero.beforeDirect===12 || result.zero.beforeModel===12)process.exitCode=1;
