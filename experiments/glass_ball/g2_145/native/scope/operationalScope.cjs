'use strict';
// Same controlled native G2 forecast fixture; alter only the provenance-bound
// horizon of a retained justified execution outcome estimate.
const assert=require('node:assert/strict');
const {evaluateRevision,fixture,revisionDigest}=require('./commercial_slice.cjs');
const cases=[
  ['matches current delivery/payment/refund scope', {deliveryWithinDays:10,paymentWithinDays:5,refundObservationDays:30}, 'ACCEPTED'],
  ['missing receipt horizon', undefined, 'CANDIDATE_ONLY'],
  ['explicitly unknown receipt horizon', null, 'CANDIDATE_ONLY'],
  ['obsolete delivery horizon',{deliveryWithinDays:11,paymentWithinDays:5,refundObservationDays:30},'CANDIDATE_ONLY'],
  ['obsolete bank horizon',{deliveryWithinDays:10,paymentWithinDays:6,refundObservationDays:30},'CANDIDATE_ONLY'],
  ['obsolete refund horizon',{deliveryWithinDays:10,paymentWithinDays:5,refundObservationDays:29},'CANDIDATE_ONLY'],
  ['malformed fractional horizon',{deliveryWithinDays:10.5,paymentWithinDays:5,refundObservationDays:30},'CANDIDATE_ONLY'],
];
let pass=0;
for(const [name,scope,expect] of cases){
  const {r,contract,model}=fixture(); model.legs[0].operationalScope=scope;
  const result=evaluateRevision({revision:r,digest:revisionDigest(r),contract,model,required:null,worlds:500});
  const status=result.financial.status, scoped=result.gaps.some(g=>/executionSuccess evidence scope does not match/i.test(g));
  try{assert.equal(status,expect);assert.equal(scoped,expect!=='ACCEPTED');pass++;console.log('PASS',name,status)}
  catch(e){console.log('FAIL',name,status,JSON.stringify(result.gaps))}
}
console.log('RESULT',pass+'/'+cases.length); if(pass!==cases.length)process.exitCode=1;
