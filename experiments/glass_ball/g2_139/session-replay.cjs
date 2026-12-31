'use strict';
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const ts=require('typescript');
const root=process.argv[2];
function decl(file,name){
 const src=ts.createSourceFile(file,fs.readFileSync(path.join(root,file),'utf8'),ts.ScriptTarget.Latest,true);
 const st=src.statements.find(x=>x.name?.text===name);
 if(!st)return '';
 return st.getText(src).replace(/^export\s+/,'').replaceAll('import(', 'mockImport(');
}
const svc='server/services/planning/sessionPlanning.ts', domain='server/domain/planReady.ts';
const names=['activeIndependentReviews','reviewCheckProblem','checkedIndependentReviews','checkedEvent','recordedReview','refusedPassesFrom','finalizePlan','planningState','recordReview','sessionReviewFor'];
const contents=[decl(domain,'sameExecutor'),...names.map(n=>decl(svc,n))].filter(Boolean).join('\n');
const out=ts.transpileModule(contents,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});
assert.equal(out.diagnostics.length,0);
const AUTHOR={kind:'APP_SESSION',id:'author/session',model:'a'}, REVIEWER={kind:'APP_SESSION',id:'reviewer/session',model:'b'};
const rev={revisionId:'rev_1',digest:'rev_digest',contractDigest:'contract_digest',author:AUTHOR,goalId:'goal_1',strategy:{opportunityIds:['opp_1'],title:'controlled',why:'controlled'},steps:[],stance:'EXECUTABLE'};
const contract={digest:'contract_digest',terms:{targetCents:1000,windowDays:30}};
const basis={intent:'goal',terms:'terms',openings:{opp_1:'snapshot'}};
const check={revisionId:rev.revisionId,digest:rev.digest,contractDigest:contract.digest,checkId:'wse_check_current',checkedAt:'2026-12-20T12:00:00Z',problems:[],basis,brain:{completed:true,financial:{status:'ACCEPTED',revisionForecast:{inputsKey:'controlled'}}}};
const review={revisionId:rev.revisionId,revisionDigest:rev.digest,checkId:check.checkId,author:AUTHOR,reviewer:REVIEWER,verdict:'PASS',reasons:'controlled review',findings:[],at:'2026-12-20T12:01:00Z',resolution:null};
let resumed=0,st, refused, written, eventRows, financialQualifies, currentContractValue, recordError, nextState, reads, lateBasis, stateBasisReads, stateDrift, stateDriftAt, lateRecorded, lateRevisions, lateContract, lateEventReads;
const principle=id=>id.split('/')[0];
const PLANNING_EVENTS={review:'review',check:'check',revision:'revision',final:'final',held:'held'};
const actorOf=e=>e.kind.toLowerCase()+':'+e.id;
const bindings={
 sha256:v=>require('node:crypto').createHash('sha256').update(v).digest('hex'),canonicalJson:JSON.stringify,cashTrace:()=>null,completeRevisionCheck:async()=>{resumed++},PLANNING_EVENTS, actorOf, principalOf:principle, planningState:async()=>++reads===1?st:nextState??st,
 // Extracted planningState is called separately, using st's ledger-shaped event rows.
 currentContract:async()=>lateContract??currentContractValue,
 revisions:async()=>lateRevisions??[st.current], events:async(goal,kind)=>{if(lateEventReads===kind)throw Error("controlled event read failure");return eventRows[kind]??[]},
 refusedPasses:async()=>{if(stateDriftAt==='refused')stateDrift='changed';if(lateRecorded){const f=lateRecorded;lateRecorded=null;f()}return refused},basisChanges:async(_id,_basis,_revision,_forecast,observed)=>{stateBasisReads++;if(observed)observed.digest=stateDrift||'initial-basis';if(stateDrift==='unreadable')throw Error('controlled read failure');if(stateDrift==='changed')return ['the quantitative evidence or source validity changed since the exact-plan forecast'];if(reads>1&&lateBasis==='unreadable')throw Error('controlled read failure');return lateBasis&&reads>1?['the quantitative evidence or source validity changed since the exact-plan forecast']:[]},withExecutors:async steps=>steps,fulfilmentOf:async()=>null,fingerprint:v=>JSON.stringify(v),
 financialQualification:()=>({qualifies:financialQualifies,reasons:financialQualifies?[]:['controlled nonqualifying forecast'],required:null,probability:null}),
 liveGoal:async()=>({target:{projectId:'p'}}),
 fidelity:async()=>({intentGate:async()=>({verdict:'PASS',violations:[],intent:{},structural:{}}),reportIntentBlock:async()=>({bound:[]}),referee:async()=>({verdict:'ACCEPTED',firstDivergence:null}),refereeRef:{plan:()=>''},refereePlanningEvaluator:async()=>({verdict:'ACCEPTED'}),auditAndRoute:async()=>{},bindArtifact:async()=>{},intentHeaders:async()=>({governing:{}})}),
 revisionIntentStamp:async()=>({}),intentDrift:()=>null, continuePlanning:async()=>null,
 recordWorkstreamEvent:async v=>{written.push(v);return {id:'new_event'}},
 PlanningRefusal:class extends Error{},
 latestBrainSummary:async()=>({openings:[]}),cardFactsOf:async()=>({}),conditionProblems:()=>[],refereeHold:async()=>null,
 mockImport:async p=>{
  if(p.includes('failureMemory/cycles'))return {planningCompletion:async()=>{}};
  if(p.includes('domain/planReady'))return {reviewProblem:()=>null};
  if(p.includes('goals/planReady.ts'))return {notifyPublishedPlanReady:async()=>{}};
  if(p.includes('goals/plan.ts'))return {requiredProbabilityFor:async()=>{if(stateDriftAt==='probability')stateDrift='changed';if(stateDriftAt==='read_failure')stateDrift='unreadable';return null}};
  if(p.includes('intent/planning'))return {finalizationClaim:()=>({}),producerOf:()=> 'BRAIN',readingOfRevision:()=>({}),constraintsOf:()=>({})};
  if(p.includes('domain/instructionFidelity'))return {milestoneOf:()=>null};
  throw Error('unexpected import '+p);
 }
};
// Avoid shadowing actual extracted planningState: finalizer uses harness state without actual DB, state replay tested via separate closure.
const selected=names.filter(n=>n!=='planningState').map(n=>decl(svc,n)).filter(Boolean).join('\n');
function load(code, names, deps){
 const js=ts.transpileModule(code,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});
 assert.equal(js.diagnostics.length,0);
 return new Function(...Object.keys(deps),js.outputText+'\nreturn {'+names.map(n=>n+':typeof '+n+'==="function"?'+n+':null').join(',')+'};')(...Object.values(deps));
}
const impl=load(decl(domain,'sameExecutor')+'\n'+selected,names.filter(n=>n!=='planningState'),bindings);
const replayState=load(decl(domain,'sameExecutor')+'\n'+names.filter(n=>!['finalizePlan','recordReview','sessionReviewFor'].includes(n)).map(n=>decl(svc,n)).filter(Boolean).join('\n'),['planningState'],Object.fromEntries(Object.entries(bindings).filter(([k])=>k!=='planningState'))).planningState;
function reset(reviews=[review],c=check,qualifies=true){
 resumed=0;nextState=null;reads=0;lateBasis=false;stateBasisReads=0;stateDrift=false;stateDriftAt=null;lateRecorded=null;lateRevisions=null;lateContract=null;lateEventReads=null;st={contract,current:rev,currentCheck:c,reviews,staleCheckBecause:[],staleFinal:null};refused=new Set();written=[];financialQualifies=qualifies;currentContractValue=contract;recordError=null;
 const {checkId,checkedAt,...detail}=c;
 eventRows={check:[{id:checkId,createdAt:checkedAt,detail}],review:reviews.map(r=>({actorRef:actorOf(r.reviewer),detail:{review:r},id:'r',createdAt:r.at})),final:[],revision:[{id:'event_revision',detail:{revision:rev}}],contract:[{id:'event_contract',detail:{contract}}]};
}
let pass=0,fail=0;async function test(name,fn){try{await fn();console.log('PASS',name);pass++}catch(e){console.log('FAIL',name, e.message);fail++}}
async function finalizeExpected(expected){const x=await impl.finalizePlan({goalId:rev.goalId,revisionId:rev.revisionId,actor:AUTHOR});assert.equal(x.published,expected);assert.equal(written.some(x=>x.kind==='final'),expected);if(expected)assert.equal(x.qualifies,financialQualifies)}
async function run(){
 await test('current distinct reviewer bound to exact complete check',async()=>{reset();await finalizeExpected(true)});
 await test('missing authenticated check binding cannot publish qualifying plan',async()=>{reset([{...review,checkId:undefined}]);await finalizeExpected(false)});
 await test('stale check ID with identical author revision cannot publish',async()=>{reset([{...review,checkId:'wse_old'}]);await finalizeExpected(false)});
 await test('review timestamp before current check cannot qualify',async()=>{reset([{...review,at:'2026-12-20T11:00:00Z'}]);await finalizeExpected(false)});
 await test('pending evaluation cannot qualify',async()=>{reset([review],{...check,brain:{completed:true,financial:{status:'EVALUATION_PENDING'}}});await finalizeExpected(false)});
 await test('incomplete brain check cannot qualify',async()=>{reset([review],{...check,brain:{completed:false,financial:{status:'ACCEPTED'}}});await finalizeExpected(false)});
 await test('author alias is still self-review',async()=>{reset([{...review,reviewer:{...AUTHOR,id:'author/alias'}}]);await finalizeExpected(false)});
 await test('wrong recorded author cannot qualify',async()=>{reset([{...review,author:{...AUTHOR,id:'other/session'}}]);await finalizeExpected(false)});
 await test('instruction-refused PASS cannot qualify',async()=>{reset();refused.add(review.revisionId+'|'+review.at);await finalizeExpected(false)});
 await test('stale PASS cannot erase previous dissent from same reviewer',async()=>{reset([{...review,verdict:'REVISE',at:'2026-12-20T12:00:30Z'},{...review,checkId:'old'}, {...review,reviewer:{...REVIEWER,id:'second/session'}}]);await finalizeExpected(false)});
 await test('unavailable cannot erase previous dissent from same reviewer',async()=>{reset([{...review,verdict:'REVISE',at:'2026-12-20T12:00:30Z'},{...review,verdict:'UNAVAILABLE'}, {...review,reviewer:{...REVIEWER,id:'second/session'}}]);await finalizeExpected(false)});
 await test('valid current distinct PASS resolves that same reviewer objection',async()=>{reset([{...review,verdict:'REVISE',at:'2026-12-20T12:00:30Z'},review]);await finalizeExpected(true)});
 await test('legacy conditional experiment is not forced into qualification',async()=>{reset([{...review,checkId:undefined}],check,false);await finalizeExpected(true)});
 await test('review submitted against stale saved check is refused rather than restamped',async()=>{reset();await assert.rejects(impl.recordReview({goalId:rev.goalId,revisionId:rev.revisionId,reviewer:REVIEWER,verdict:'PASS',reasons:'review',findings:[],checkId:'wse_old'}),/current completed check/);assert.equal(written.length,0)});
 await test('current review submission stores exact caller-read check binding',async()=>{reset();await impl.recordReview({goalId:rev.goalId,revisionId:rev.revisionId,reviewer:REVIEWER,verdict:'PASS',reasons:'review',findings:[],checkId:check.checkId});assert.equal(written[0].detail.review.checkId,check.checkId)});
 await test('check changes while completion policies are awaiting: no qualifying final',async()=>{reset();nextState={...st,currentCheck:{...check,checkId:'wse_changed'}};await finalizeExpected(false)});
 await test('prior final with unchanged current check remains current',async()=>{reset();eventRows.final=[{detail:{revisionId:rev.revisionId,digest:rev.digest,contractDigest:contract.digest,plan:rev,review,basis,qualification:{qualifies:true}}}];const state=await replayState(rev.goalId);assert.equal(state.satisfiesGoal,true)});
 await test('new check invalidates previously qualifying final even at same revision digest',async()=>{reset([review],{...check,checkId:'wse_later'});eventRows.final=[{detail:{revisionId:rev.revisionId,digest:rev.digest,contractDigest:contract.digest,plan:rev,review,basis,qualification:{qualifies:true}}}];const state=await replayState(rev.goalId);assert.equal(state.satisfiesGoal,false);assert.equal(state.final,null);assert(state.staleFinal)});
 await test('inconsistent event actor cannot certify a final',async()=>{reset();eventRows.review[0].actorRef='person:another';eventRows.final=[{detail:{revisionId:rev.revisionId,digest:rev.digest,contractDigest:contract.digest,plan:rev,review,basis,qualification:{qualifies:true}}}];const state=await replayState(rev.goalId);assert.equal(state.satisfiesGoal,false)});
 await test('same saved check and reviewer, but live basis changes during awaited completion: no qualifying final',async()=>{reset();lateBasis=true;await finalizeExpected(false)});
 await test('same saved check and reviewer, late source read fails: no qualifying final',async()=>{reset();lateBasis='unreadable';await finalizeExpected(false)});
 function published(){eventRows.final=[{detail:{revisionId:rev.revisionId,digest:rev.digest,contractDigest:contract.digest,plan:rev,review,basis,qualification:{qualifies:true}}}]}
 for(const [during,detail] of [['probability','quantitative evidence'],['refused','quantitative evidence'],['read_failure','could not be rechecked']]) await test('read-side qualifying final changes after initial basis check: '+during,async()=>{reset();published();stateDriftAt=during;const state=await replayState(rev.goalId);assert.equal(state.satisfiesGoal,false);assert.equal(state.final,null);assert(state.staleFinal);assert(state.staleBecause.some(x=>x.includes(detail)),JSON.stringify(state.staleBecause))});
 await test('read-side current qualifying final still returned',async()=>{reset();published();const state=await replayState(rev.goalId);assert.equal(state.satisfiesGoal,true);assert.equal(state.final.revisionId,rev.revisionId)});
 await test('initial basis drift still marks stale',async()=>{reset();published();stateDrift='changed';const state=await replayState(rev.goalId);assert.equal(state.satisfiesGoal,false);assert.equal(state.final,null)});
 await test('nonqualifying experiment keeps prior behavior and no extra basis call',async()=>{reset([review],check,false);published();stateDriftAt='probability';const state=await replayState(rev.goalId);assert.equal(state.satisfiesGoal,false);assert.equal(state.goalStatus,'EXPERIMENT_NOT_QUALIFYING');assert.equal(stateBasisReads,1)});
 const lateReview=(r,id='new_review')=>eventRows.review.push({id,actorRef:actorOf(r.reviewer),createdAt:r.at,detail:{review:r}});
 for(const [name,change] of [
  ['new current check, originally exact same revision digest',()=>eventRows.check.push({...eventRows.check[0],id:'new_check',createdAt:'2026-12-20T12:02:00Z'})],
  ['new independent REVISE after initial review read',()=>lateReview({...review,reviewer:{...REVIEWER,id:'other/session'},verdict:'REVISE',at:'2026-12-20T12:02:00Z'})],
  ['new dissent from previously passing reviewer',()=>lateReview({...review,verdict:'REVISE',at:'2026-12-20T12:02:00Z'})],
  ['later review read fails',()=>{lateEventReads='review'}],
  ['new revision with same objective/evidence basis',()=>{lateRevisions=[rev,{...rev,revisionId:'rev_2',digest:'digest2'}]}],
  ['new contract with same source-basis adapter',()=>{lateContract={...contract,digest:'contract2'}}],
 ]) await test('read-side late planning event state: '+name,async()=>{reset();published();lateRecorded=change;const state=await replayState(rev.goalId);assert.equal(state.satisfiesGoal,false);assert.equal(state.final,null);assert(state.staleFinal);assert(state.staleBecause.length);assert.equal(state.currentCheck,null)});
 await test('new unrelated revision reviewer dissent does not invalidate current plan',async()=>{reset();published();lateRecorded=()=>lateReview({...review,revisionId:'other_rev',verdict:'REVISE',at:'2026-12-20T12:02:00Z'});const state=await replayState(rev.goalId);assert.equal(state.satisfiesGoal,true)});
 await test('late current exact PASS by additional independent reviewer preserves plan',async()=>{reset();published();lateRecorded=()=>lateReview({...review,reviewer:{...REVIEWER,id:'other/session'},at:'2026-12-20T12:02:00Z'});const state=await replayState(rev.goalId);assert.equal(state.satisfiesGoal,true)});
 await test('late stale PASS cannot erase new independent dissent',async()=>{reset();published();lateRecorded=()=>{const a={...review,reviewer:{...REVIEWER,id:'other/session'},verdict:'REVISE',at:'2026-12-20T12:02:00Z'};lateReview(a,'dissent');lateReview({...a,verdict:'PASS',checkId:'old',at:'2026-12-20T12:03:00Z'},'stale_pass')};const state=await replayState(rev.goalId);assert.equal(state.satisfiesGoal,false);assert.equal(state.currentCheck,null)});
 await test('late policy-refused PASS cannot erase new independent dissent',async()=>{reset();published();lateRecorded=()=>{const a={...review,reviewer:{...REVIEWER,id:'other/session'},verdict:'REVISE',at:'2026-12-20T12:02:00Z'};lateReview(a,'dissent');lateReview({...a,verdict:'PASS',at:'2026-12-20T12:03:00Z'},'refused_pass');eventRows.review.at(-1).detail.intent={verdict:'REFUSE'}};const state=await replayState(rev.goalId);assert.equal(state.satisfiesGoal,false);assert.equal(state.currentCheck,null)});

 await test('late repeat exact PASS by original reviewer preserves original publication',async()=>{reset();published();lateRecorded=()=>lateReview({...review,at:'2026-12-20T12:02:00Z'});const state=await replayState(rev.goalId);assert.equal(state.satisfiesGoal,true);assert(state.final);assert(state.currentCheck)});
 await test('repeat exact PASS already present at initial read preserves original publication',async()=>{reset([review,{...review,at:'2026-12-20T12:02:00Z'}]);published();const state=await replayState(rev.goalId);assert.equal(state.satisfiesGoal,true);assert(state.final)});
 await test('late authentic repeat exact PASS from same principal different session preserves original publication',async()=>{reset();published();lateRecorded=()=>lateReview({...review,reviewer:{...REVIEWER,id:'reviewer/next_session'},at:'2026-12-20T12:02:00Z'});const state=await replayState(rev.goalId);assert.equal(state.satisfiesGoal,true);assert(state.final)});
 await test('late replacement PASS cannot replace missing original publication receipt',async()=>{reset();published();lateRecorded=()=>{eventRows.review=[];lateReview({...review,at:'2026-12-20T12:02:00Z'})};const state=await replayState(rev.goalId);assert.equal(state.satisfiesGoal,false);assert.equal(state.final,null);assert.equal(state.currentCheck,null)});
 await test('late repeat PASS cannot rehabilitate original event with inconsistent actor',async()=>{reset();published();lateRecorded=()=>{eventRows.review[0].actorRef='person:other';lateReview({...review,at:'2026-12-20T12:02:00Z'})};const state=await replayState(rev.goalId);assert.equal(state.satisfiesGoal,false);assert.equal(state.final,null)});
 await test('late repeat PASS cannot restore independent original publication if original was policy refused',async()=>{reset();published();lateRecorded=()=>{eventRows.review[0].detail.intent={verdict:'REFUSE'};lateReview({...review,at:'2026-12-20T12:02:00Z'})};const state=await replayState(rev.goalId);assert.equal(state.satisfiesGoal,false);assert.equal(state.final,null)});
 await test('late repeat PASS does not clear another independent reviewer dissent',async()=>{reset();published();lateRecorded=()=>{lateReview({...review,at:'2026-12-20T12:02:00Z'});lateReview({...review,reviewer:{...REVIEWER,id:'other/session'},verdict:'REVISE',at:'2026-12-20T12:03:00Z'})};const state=await replayState(rev.goalId);assert.equal(state.satisfiesGoal,false);assert.equal(state.final,null)});
 await test('G3 stale checked revision holds pending completion before publication',async()=>{reset([review],{...check,brain:{completed:true,financial:{status:'EVALUATION_PENDING'}}});stateDrift='changed';const state=await replayState(rev.goalId);assert(state.staleCheckBecause.length);assert(state.staleCheckBasisDigest);assert.equal(resumed,0)});
 await test('G3 fresh pending check honors pure read option and resumes at most once on normal read',async()=>{reset([review],{...check,brain:{completed:true,financial:{status:'EVALUATION_PENDING'}}});await replayState(rev.goalId,{resumePending:false});assert.equal(resumed,0);await replayState(rev.goalId);assert.equal(resumed,1)});
 await test('G3 late changed basis contributes observed digest to stale final retry key',async()=>{reset();published();stateDriftAt='probability';const late=await replayState(rev.goalId);assert(late.staleFinalBasisDigest);reset();published();stateDrift='changed';const early=await replayState(rev.goalId);assert.equal(late.staleFinalBasisDigest,early.staleFinalBasisDigest)});
 console.log(JSON.stringify({pass,fail}));if(fail)process.exitCode=1;
}
run().catch(e=>{console.error(e);process.exitCode=2});
