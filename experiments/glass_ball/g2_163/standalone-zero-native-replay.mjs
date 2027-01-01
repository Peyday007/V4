import {timingOfText as before,modelledTiming as modelBefore} from './server/services/cash/paymentTiming-before.ts';
import {timingOfText as after,modelledTiming as modelAfter} from './server/services/cash/paymentTiming.ts';
const adverse=['buyers pay 0% upfront','customers pay 0% deposit.','0% prepaid','0.00% deposit','0 percent deposit','prepayment of 0%','0% upfront','0% paid before delivery','0% prepayment','pay later','payment later','buyers pay later.'];
const controls=[['payment history','UNKNOWN',null],['pay later not offered','UNKNOWN',null],['0.5% deposit','PREPAID',0.005],['0% interest with 10% deposit','PREPAID',0.1],['25% upfront and balance payable later','PREPAID',0.25],['10.0% prepaid','PREPAID',0.1]];
const cases=[...adverse.map(terms=>({terms,expected:'UNKNOWN',share:null,mandatory:true})),...controls.map(([terms,expected,share])=>({terms,expected,share,mandatory:false}))];
let rb=0,ra=0,mb=0,ma=0;
for(const c of cases){
 const {terms,expected,share,mandatory}=c;
 const one={opportunity:{title:'controlled service',id:'o',paymentTerms:terms},competitiveAward:false};
 const check=(x,model=false)=>x.timing===expected&&(x.share??null)===share&&(model||!mandatory||x.basis.includes('does not establish a mandatory advance'));
 const b=before(terms,'accepted buyer terms',false),a=after(terms,'accepted buyer terms',false),bm=modelBefore(one),am=modelAfter(one);
 const pass={before:check(b),after:check(a),modelBefore:check(bm,true),modelAfter:check(am,true)};
 rb+=pass.before;ra+=pass.after;mb+=pass.modelBefore;ma+=pass.modelAfter;
 console.log(JSON.stringify({terms,expected,share,before:b,after:a,modelBefore:bm,modelAfter:am,pass}));
}
console.log(JSON.stringify({directBefore:rb,directAfter:ra,modelBefore:mb,modelAfter:ma,total:cases.length}));
process.exitCode=ra===cases.length&&ma===cases.length&&rb<ra&&mb<ma?0:1;
