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
const names=['activeIndependentReviews','reviewCheckProblem','checkedIndependentReviews','checkedEvent','recordedReview','finalizePlan','planningState','recordReview','sessionReviewFor'];
const contents=[decl(domain,'sameExecutor'),...names.map(n=>decl(svc,n))].filter(Boolean).join('\n');
const out=ts.transpileModule(contents,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});
assert.equal(out.diagnostics.length,0);
const AUTHOR={kind:'APP_SESSION',id:'author/session',model:'a'}, REVIEWER={kind:'APP_SESSION',id:'reviewer/session',model:'b'};
const rev={revisionId:'rev_1',digest:'rev_digest',contractDigest:'contract_digest',author:AUTHOR,goalId:'goal_1',strategy:{opportunityIds:['opp_1'],title:'controlled',why:'controlled'},steps:[],stance:'EXECUTABLE'};
const contract={digest:'contract_digest',terms:{targetCents:1000,windowDays:30}};
const basis={intent:'goal',terms:'terms',openings:{opp_1:'snapshot'}};
const check={revisionId:rev.revisionId,digest:rev.digest,contractDigest:contract.digest,checkId:'wse_check_current',checkedAt:'2026-12-20T12:00:00Z',problems:[],basis,brain:{completed:true,financial:{status:'ACCEPTED',revisionForecast:{inputsKey:'controlled'}}}};
const review={revisionId:rev.revisionId,revisionDigest:rev.digest,checkId:check.checkId,author:AUTHOR,reviewer:REVIEWER,verdict:'PASS',reasons:'controlled review',findings:[],at:'2026-12-20T12:01:00Z',resolution:null};
let st, refused, written, eventRows, financialQualifies, currentContractValue, recordError, nextState, reads, lateBasis, stateBasisReads, stateDrift, stateDriftAt;
const principle=id=>id.split('/')[0];
const PLANNING_EVENTS={review:'review',check:'check',revision:'revision',final:'final',held:'held'};
const actorOf=e=>e.kind.toLowerCase()+':'+e.id;
const bindings={
 PLANNING_EVENTS, actorOf, principalOf:principle, planningState:async()=>++reads===1?st:nextState??st,
 // Extracted planningState is called separately, using st's ledger-shaped event rows.
 currentContract:async()=>currentContractValue,
 revisions:async()=>[st.current], events:async(goal,kind)=>eventRows[kind]??[],
 refusedPasses:async()=>{if(stateDriftAt==='refused')stateDrift='changed';return refused},basisChanges:async()=>{stateBasisReads++;if(stateDrift==='unreadable')throw Error('controlled read failure');if(stateDrift==='changed')return ['the quantitative evidence or source validity changed since the exact-plan forecast'];if(reads>1&&lateBasis==='unreadable')throw Error('controlled read failure');return lateBasis&&reads>1?['the quantitative evidence or source validity changed since the exact-plan forecast']:[]},withExecutors:async steps=>steps,fulfilmentOf:async()=>null,fingerprint:v=>JSON.stringify(v),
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
 nextState=null;reads=0;lateBasis=false;stateBasisReads=0;stateDrift=false;stateDriftAt=null;st={contract,current:rev,currentCheck:c,reviews};refused=new Set();written=[];financialQualifies=qualifies;currentContractValue=contract;recordError=null;
 const {checkId,checkedAt,...detail}=c;
 eventRows={check:[{id:checkId,createdAt:checkedAt,detail}],review:reviews.map(r=>({actorRef:actorOf(r.reviewer),detail:{review:r},id:'r',createdAt:r.at})),final:[]};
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
 console.log(JSON.stringify({pass,fail}));if(fail)process.exitCode=1;
}
run().catch(e=>{console.error(e);process.exitCode=2});
