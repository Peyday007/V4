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
  new: [...optional.map(t=>[t,'UNKNOWN']), ['no need to prepay, net 30','ARREARS'], ...positive.map(t=>[t,'PREPAID',1])]
};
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
const total=Object.fromEntries(Object.keys(result.prior).map(k=>[k,result.prior[k]+result.new[k]]));
console.log(JSON.stringify({classification:'controlled independent direct native module timing and modelledTiming imports, not whole forecast/Vitest/DB or actual commercial data',node:process.version,preimage:'c4488e04f500e30ac70cd78df627a87f28ca3869',postimage:'94e0297b6dd375519853461c5abc6796efdca6c7',paymentNature:'b9cf9aa9438e573d3c0181222b14839a1bef033a',groups:result,total}));
if(result.prior.beforeDirect!==26||result.prior.afterDirect!==26||result.prior.beforeModel!==26||result.prior.afterModel!==26||result.new.beforeDirect!==6||result.new.afterDirect!==15||result.new.beforeModel!==6||result.new.afterModel!==15) process.exitCode=1;
