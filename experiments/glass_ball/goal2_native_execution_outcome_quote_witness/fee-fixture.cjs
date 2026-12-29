'use strict';
// Real immutable source excerpts, with deliberately controlled claim/identity metadata.
// A literal match does not certify source freshness, applicability, or independent review.
exports.cases=ledger=>{
 const out=[],add=(name,quote,basisPoints,fixedCents,ok,currency='USD')=>out.push({name,quote,record:{basisPoints,fixedCents},ok,currency});
 const q=id=>{const v=ledger.claims[id]?.quote;if(!v)throw Error('missing '+id);return v};
 add('actual Square literal conditional terms',q('source-e2bcd49f7c29eecc'),330,30,true);
 add('actual Square changed rate',q('source-e2bcd49f7c29eecc'),290,30,false);
 add('actual Square changed fixed',q('source-e2bcd49f7c29eecc'),330,0,false);
 for(const id of ['source-cb0c6f202b1af125','source-0f3723a7ace2fc6f']){
  add('actual multiple rate '+id,q(id),330,30,false);
  add('actual multiple rate alternative '+id,q(id),600,30,false);
 }
 add('actual Eventbrite service fee',q('source-31ad52812b35de8f'),370,179,false);
 add('actual Eventbrite mixed units',q('source-fa140009e5749144'),290,179,false);
 add('actual Eventbrite unstated fixed',q('source-fa140009e5749144'),290,0,false);
 add('actual Gumroad platform fee',q('source-f2a32b8133807053'),1000,50,false);
 for(const [name,quote,bps,cents,ok,currency] of [
  ['USD decimal','Payment processing fee: 2.9% + $0.30 per transaction.',290,30,true],
  ['bps cents','Processing rate: 290 basis points + 30 cents per payment.',290,30,true],
  ['explicit zero','Payment processing fee: 2.9% + no fixed fee.',290,0,true],
  ['explicit zero cents','Payment processing fee: 2.9% + $0.00.',290,0,true],
  ['GBP','Processing fee: 2.9% + £0.30 per transaction.',290,30,true,'GBP'],
  ['CAD','Processing fee: 2.9% + C$0.30 per transaction.',290,30,true,'CAD'],
  ['wrong currency','Processing fee: 2.9% + £0.30 per transaction.',290,30,false],
  ['ambiguous dollars','Processing fee: 2.9% + $0.30 per transaction.',290,30,false,'CAD'],
  ['currency suffix','Processing fee: 2.9% + $0.30 CAD per transaction.',290,30,false],
  ['no currency','Processing fee: 2.9% + 0.30 per transaction.',290,30,false],
  ['unsupported fractional unit','Processing fee: 2.9% + ¥30 per transaction.',290,30,false,'JPY'],
  ['unknown fixed','Processing fee: 2.9% per transaction.',290,0,false],
  ['unrelated excerpt','The vendor has excellent service.',290,30,false],
  ['rounded rate','Processing fee: 2.901% + $0.30 per transaction.',290,30,false],
  ['rounded money','Processing fee: 2.9% + $0.301 per transaction.',290,30,false],
  ['negative','Processing fee: -2.9% + $0.30 per transaction.',290,30,false],
  ['decimal comma','Processing fee: 2,9% + $0.30 per transaction.',900,30,false],
  ['range','Processing fee: 2–2.9% + $0.30 per transaction.',290,30,false],
  ['minimum','Processing fee: up to 2.9% + $0.30 per transaction.',290,30,false],
  ['additional fee','Processing fee: 2.9% + $0.30 + $1 per transaction.',290,30,false],
  ['monthly fixed','Processing fee: 2.9% + $0.30 per month.',290,30,false],
  ['per ticket','Processing fee: 2.9% + $0.30 per ticket.',290,30,false],
  ['service charge','2.9% + $0.30 service fee per ticket.',290,30,false],
  ['wrong fixed role','Processing fee: 2.9% + $0.30 service fee.',290,30,false],
  ['negated','Processing fee is not 2.9% + $0.30 per transaction.',290,30,false],
  ['thousands suffix','Processing fee: 2.9% + $0.30k per transaction.',290,30,false],
 ])add(name,quote,bps,cents,ok,currency??'USD');
 return out;
};
exports.fixtureQuote=(value)=>{try{const x=JSON.parse(value);if(Number.isInteger(x.basisPoints)&&Number.isInteger(x.fixedCents))return 'Payment processing fee: '+(x.basisPoints/100)+'% + $'+(x.fixedCents/100).toFixed(2)+' per transaction.'}catch{}return 'CONTROLLED original source passage'};
