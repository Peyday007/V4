'use strict';
const kinds={executionSuccess:'DELIVERED_ACCEPTED_SETTLED_NO_REFUND',executionDelivery:'DELIVERED_ACCEPTED_ON_TIME',executionPayment:'SETTLED_ON_TIME',executionRefund:'NO_REFUND'};
exports.quote=(field,value)=>{
 try {
  const r=JSON.parse(value), head=r.successes+' of '+r.trials+' orders ';
  if(field==='executionSuccess')return head+'were delivered and accepted and had funds settled, all within '+r.withinDays+' days, and had no refunds through '+r.refundDays+' days.';
  if(field==='executionDelivery')return head+'were delivered and accepted within '+r.withinDays+' days.';
  if(field==='executionPayment')return head+'had funds settled within '+r.withinDays+' days.';
  if(field==='executionRefund')return head+'had no refunds through '+r.refundDays+' days.';
 }catch{}
 return 'CONTROLLED original source passage';
};
exports.cases=ledger=>{
 const out=[],base=field=>({successes:98,trials:100,unit:'ORDER',definition:kinds[field],...(field!=='executionRefund'?{withinDays:10}:{}),...(['executionSuccess','executionRefund'].includes(field)?{refundDays:30}:{})});
 const add=(field,name,quote,ok,over={})=>out.push({field,name,quote,record:{...base(field),...over},ok});
 const src=id=>{let q=ledger.claims[id]?.quote;if(!q)throw Error('missing '+id);return q};
 for(const field of Object.keys(kinds)){
  const text=exports.quote(field,JSON.stringify(base(field)));
  add(field,'explicit measured count',text,true);
  add(field,'equivalent count order',text.replace('98 of 100 orders','Of 100 orders, 98'),true);
  add(field,'out of equivalent',text.replace('98 of 100','98 out of 100'),true);
  add(field,'altered numerator',text,false,{successes:99});
  add(field,'altered denominator',text,false,{trials:101});
  add(field,'nonorder denominator',text.replace('orders','visitors'),false);
  add(field,'future forecast','We expect '+text,false);
  add(field,'hypothetical example','For example, '+text,false);
  add(field,'conditional','If '+text,false);
  add(field,'wrong cohort with multiple counts',text+' '+text.replace('98 of','89 of'),false);
  add(field,'rate not measured count',text.replace('98 of 100 orders','98% of orders'),false);
  add(field,'no evidence of measurement','The business has excellent outcomes.',false);
  add(field,'zero count',exports.quote(field,JSON.stringify({...base(field),successes:0})),true,{successes:0});
  if(field!=='executionRefund') {
   add(field,'altered completion horizon',text,false,{withinDays:9});
   add(field,'equivalent weeks',exports.quote(field,JSON.stringify({...base(field),withinDays:14})).replace('14 days','2 weeks'),true,{withinDays:14});
  }
  if(field==='executionSuccess'||field==='executionRefund'){
   add(field,'altered refund horizon',text,false,{refundDays:29});
   add(field,'policy not observed','Refund policy: returns accepted within 30 days.',false);
  }
 }
 add('executionSuccess','joint conflated components','98 of 100 orders were delivered and accepted within 10 days. 98 of 100 orders were settled within 10 days. 98 of 100 orders had no refunds through 30 days.',false);
 add('executionSuccess','joint lacks acceptance','98 of 100 orders were delivered and settled within 10 days and had no refunds through 30 days.',false);
 add('executionDelivery','delivery not acceptance','98 of 100 orders were delivered within 10 days.',false);
 add('executionPayment','generic order status is not money settlement','98 of 100 orders were settled within 10 days.',false);
 add('executionSuccess','generic order status is not joint money settlement','98 of 100 orders were delivered, accepted and settled within 10 days and had no refunds through 30 days.',false);
 add('executionPayment','invoice is not settlement','98 of 100 orders were invoiced within 10 days.',false);
 add('executionRefund','no refund request not no refund','98 of 100 orders had no refund requests through 30 days.',false);
 for(const [field,id] of [
  ['executionDelivery','source-2a5396ac3371863f'],['executionDelivery','source-fdf412fe7f37263f'],
  ['executionPayment','source-24874b59a110e4a1'],['executionPayment','source-dee0eabdf0250891'],
  ['executionRefund','source-c66278f601f91e12'],['executionRefund','source-89cde24938eb9df4'],
  ['executionRefund','source-ce077b8dbbd82bbd'],['executionSuccess','source-fdf412fe7f37263f'],
  ['executionSuccess','source-92ece8fd98f30639'],
 ])add(field,'actual D9 '+id,src(id),false);
 return out;
};
