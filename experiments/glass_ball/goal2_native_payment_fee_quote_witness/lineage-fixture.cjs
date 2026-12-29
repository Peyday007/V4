// Controlled references at the repository boundary. These are not real missions,
// or proof that a commercial source meets the asked quantity.
const key=(id,field)=>'question:'+id+':'+field;
const need=(field,over={})=>({id:'need',projectId:'p',opportunityId:'o',requestKey:key('o',field),candidateId:'need-candidate',state:'OPEN',...over});
const event=(field,candidate='path-candidate',over={})=>({id:'event-'+candidate,actorRef:'BRAIN',projectId:'p',opportunityId:'o',detail:{field,candidateId:candidate,bucketId:'bucket'},...over});
const round=(candidate,orch,over={})=>({candidateId:candidate,orchestrationIds:[orch],latest:{id:'mission-'+candidate,projectId:'p',candidateId:candidate,state:'DONE',orchestrationId:orch},...over});
function reads({needs,events,rounds}){
 return async(path)=> {
  if(path.endsWith('cashPortfolio.ts'))return {listNeeds:async({projectId})=>{if(projectId!=='p')throw Error('wrong project');return needs}};
  if(path.endsWith('cashMode.ts'))return {cashEventsOfKindInProject:async(project,kind)=>{if(project!=='p'||kind!=='CASH_PATHWAY_ROUND_ASKED')throw Error('wrong event scope');return events}};
  if(path.endsWith('russellMissions.ts'))return {missionsForCandidates:async(ids)=>new Map(ids.filter(id=>rounds.has(id)).map(id=>{
    const r=rounds.get(id);
    const old=r.orchestrationIds.filter(o=>o!==r.latest.orchestrationId).map(o=>({...r.latest,id:'earlier-'+o,state:'FAILED',orchestrationId:o,...r.prior}));
    return [id,[...old,...(r.duplicates??[]),r.latest]];
  }))};
  if(path.endsWith('conditions.ts'))return {questionKey:key};
  return null;
 };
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
module.exports={key,need,event,round,reads,mutations};
