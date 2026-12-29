// Controlled references at the repository boundary. These are not real missions,
// or proof that a commercial source meets the asked quantity.
const key=(id,field)=>'question:'+id+':'+field;
const dimensions={geography:'CONTROLLED US-MI',timeframe:'CONTROLLED last month',population:'CONTROLLED exact buyer cohort',definitions:'CONTROLLED exact transaction scope'};
const declare=(step,d=dimensions)=>step+'\nExecution research dimensions v1: '+JSON.stringify(d)+'\nEnd execution research dimensions v1.';
const need=(field,over={})=>({id:'need',projectId:'p',opportunityId:'o',requestKey:key('o',field),candidateId:'need-candidate',state:'OPEN',nextStep:declare('CONTROLLED exact quantitative question'),...over});
const event=(field,candidate='path-candidate',over={})=>({id:'event-'+candidate,actorRef:'BRAIN',projectId:'p',opportunityId:'o',detail:{field,candidateId:candidate,bucketId:'bucket'},...over});
const round=(candidate,orch,over={})=>({candidateId:candidate,orchestrationIds:[orch],latest:{id:'mission-'+candidate,projectId:'p',candidateId:candidate,state:'DONE',orchestrationId:orch},...over});
// Independent fixture for the immutable producer statement, using fixed contract field order.
const scopeKeys=['id','projectId','title','mechanism','industry','industryNodeId','source','sourceClaimId','fragmentId','opportunitySignal','payer','reachableChannel','buyingSignal','signalObservedAt','offerScope','acceptanceCondition','priceCents','currency','paymentTerms','fulfillmentOwner','deliveryMethod','requiredInputs','deadline','peakFundingCents','humanHours','expiresAt','dependsOnId','duplicateOfId','requiredCapabilities','executionAsset','assetRevision'];
function capture(x,id,opening,field,need,d=dimensions){
 x.captured??=new Map();
 x.captured.set(id,{id,projectId:'p',statement:(need?need.nextStep:declare('CONTROLLED exact original question',d))+'\nExecution ask scope v1: '+JSON.stringify({opening:Object.fromEntries(scopeKeys.map(k=>[k,opening[k]??null])),field,need:need?{id:need.id,nextStep:need.nextStep}:null})+'\nEnd execution ask scope v1.'});
}
function prepare(x,opening,readOpening=()=>opening){
 x.opening=readOpening; x.captured=new Map();
 for(const n of x.needs)capture(x,n.candidateId,opening,n.requestKey.split(':').at(-1),n);
 for(const e of x.events)capture(x,e.detail.candidateId,opening,e.detail.field,null);
}
function reads(x){
 const {needs,events,rounds}=x;
 return async(path)=> {
  if(path.endsWith('cashPortfolio.ts'))return {listNeeds:async({projectId})=>{if(projectId!=='p')throw Error('wrong project');return needs},getOpportunity:async id=>id==='o'?x.opening():null};
  if(path.endsWith('russellCandidates.ts'))return {getCandidates:async ids=>new Map(ids.filter(id=>x.captured.has(id)).map(id=>[id,x.captured.get(id)]))};
  if(path.endsWith('cashMode.ts'))return {cashEventsOfKindInProject:async(project,kind)=>{if(project!=='p')throw Error('wrong event scope');if(kind==='CASH_PATHWAY_ROUND_ASKED')return events;if(kind==='CASH_EXECUTION_ASK_RESCOPED')return x.rescopes??[];throw Error('unknown event kind')}};
  if(path.endsWith('russellMissions.ts'))return {missionsForCandidates:async(ids)=>new Map(ids.filter(id=>rounds.has(id)).map(id=>{
    const r=rounds.get(id);
    const old=r.orchestrationIds.filter(o=>o!==r.latest.orchestrationId).map(o=>({...r.latest,id:'earlier-'+o,state:'FAILED',orchestrationId:o,...r.prior}));
    return [id,[...old,...(r.duplicates??[]),r.latest]];
  }))};
  if(path.endsWith('conditions.ts'))return {questionKey:key};
  return null;
 };
}
// Controlled committed rescope receipt, with one exact previous opening.
// An old captured statement can never admit the current card by itself.
function rescope(x,field,id='need'){
 const current=x.needs.find(n=>n.id===id);if(!current)throw Error('missing need');
 const old='old-'+current.candidateId,oldRound='old-round-'+field;
 x.rounds.set(old,round(old,oldRound));
 capture(x,old,{...x.opening(),payer:'CONTROLLED earlier buyer'},field,current);
 x.rescopes=[{id:'scope-event',projectId:'p',opportunityId:'o',actorRef:'BRAIN',kind:'CASH_EXECUTION_ASK_RESCOPED',createdAt:new Date(Date.now()-60_000).toISOString(),
  detail:{needId:id,requestKey:current.requestKey,previousCandidateId:old,candidateId:current.candidateId}}];return {old,oldRound};
}
const mutations=[
 ['absent original need',x=>x.needs.length=0],
 ['need different opening',x=>x.needs[0].opportunityId='another-opening'],
 ['need different field',x=>x.needs[0].requestKey=key('o','wrongField')],
 ['need wrong project',x=>x.needs[0].projectId='another-project'],
 ['need withdrawn',x=>x.needs[0].state='WITHDRAWN'],
 ['need unallocated',x=>x.needs[0].candidateId=null],
 ['missing candidate round',x=>x.rounds.delete(x.needs[0].candidateId)],
 ['round names different candidate',x=>x.rounds.get(x.needs[0].candidateId).latest.candidateId='other'],
 ['round wrong orchestration',x=>{const r=x.rounds.get(x.needs[0].candidateId);r.orchestrationIds=['other-round'];r.latest.orchestrationId='other-round'}],
 ['matching older mission another project',x=>{const r=x.rounds.get(x.needs[0].candidateId);r.prior={projectId:'other-project'};r.latest.orchestrationId='newer'}],
 ['matching older mission another candidate',x=>{const r=x.rounds.get(x.needs[0].candidateId);r.prior={candidateId:'other'};r.latest.orchestrationId='newer'}],
 ['two attempts claim same orchestration',x=>{const r=x.rounds.get(x.needs[0].candidateId);r.duplicates=[{...r.latest,id:'other-mission'}]}],
 ['latest mission running',x=>x.rounds.get(x.needs[0].candidateId).latest.state='RUNNING'],
 ['latest mission failed',x=>x.rounds.get(x.needs[0].candidateId).latest.state='FAILED'],
 ['latest mission other project',x=>x.rounds.get(x.needs[0].candidateId).latest.projectId='other-project'],
 ['latest mission other candidate',x=>x.rounds.get(x.needs[0].candidateId).latest.candidateId='other'],
 ['latest mission lacks orchestration',x=>x.rounds.get(x.needs[0].candidateId).latest.orchestrationId=null],
 ['candidate also used for another opening',x=>x.needs.push({...x.needs[0],id:'other-need',opportunityId:'other',requestKey:key('other','paymentFees')})],
 ['candidate also used for a pathway of another field',x=>x.events.push(event('otherField',x.needs[0].candidateId))],
];
const scopeMutations=[
 ['legacy question without recorded scope',x=>{x.captured.get(x.needs[0].candidateId).statement='legacy text'}],
 ['candidate names other project',x=>{x.captured.get(x.needs[0].candidateId).projectId='other'}],
 ['candidate missing',x=>x.captured.delete(x.needs[0].candidateId)],
 ['need requested quantity changed',x=>{x.needs[0].nextStep='different exact quantity'}],
 ['ambiguous duplicate scope marker',x=>{const c=x.captured.get(x.needs[0].candidateId);c.statement+=c.statement}],
 ...['payer','offerScope','industry','priceCents','currency','paymentTerms','fulfillmentOwner','deliveryMethod','acceptanceCondition','sourceClaimId','requiredInputs','deadline','reachableChannel','assetRevision'].map(key=>['opening '+key+' changed',x=>{const original=x.opening();x.opening=()=>({...original,[key]:key==='priceCents'?9000:'changed'})}]),
];
module.exports={declare,dimensions,key,need,event,round,reads,mutations,scopeMutations,capture,prepare,rescope};
