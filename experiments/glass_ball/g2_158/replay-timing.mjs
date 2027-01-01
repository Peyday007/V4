import { timingOfText as before, openingTiming as beforeOpening } from './server/services/cash/paymentTiming-before.ts';
import { timingOfText as after, openingTiming as afterOpening } from './server/services/cash/paymentTiming.ts';
const newNegations = ['no payment in advance', 'no payment upfront', 'no money up front',
    'no fee upfront', 'no 100% prepayment required', 'no 50% deposit required',
    'not required to prepay', 'customers are not required to pay upfront',
    'prepayment not mandatory', 'prepayment is never required'];
const controls = [
 ['prepaid','PREPAID',1], ['paid in full at checkout','PREPAID',1],
 ['50% deposit and balance on delivery','PREPAID',0.5], ['25% up front','PREPAID',0.25],
 ['retainer required','PREPAID',null], ['net 14','ARREARS'], ['due on receipt','ARREARS'], ['on delivery','ARREARS'],
 ['no prepayment','UNKNOWN'], ['deposit optional','UNKNOWN'], ['prepayment may be waived','UNKNOWN'],
 ['may pay upfront','UNKNOWN'], ['no mandatory deposit','UNKNOWN'], ['not payable in advance','UNKNOWN'],
 ['deposit optional, balance on delivery','ARREARS'], ['','UNKNOWN'],
];
const inputs = [...newNegations.map(t=>[t,'UNKNOWN']),...controls];
let red=0,green=0;
const evaluate = (t, expected, share, fn) => {
  const result=fn(t,'controlled',false);
  const pass = result.timing===expected && (expected!=='PREPAID' || result.share===share);
  return {timing:result.timing,...(result.timing==='PREPAID'?{share:result.share}:{}), pass};
};
for (const [t,expected,share] of inputs) {
  const old=evaluate(t,expected,share,before),fixed=evaluate(t,expected,share,after);
  red+=old.pass;green+=fixed.pass;
  console.log(JSON.stringify({input:t,expected,...(expected==='PREPAID'?{expectedShare:share}:{}),before:old,after:fixed}));
}
console.log(JSON.stringify({classification:'controlled native direct imports, no forecast/Vitest or commercial claim',node:process.version,red,green,total:inputs.length}));
if(red!==16||green!==26) process.exitCode=1;
