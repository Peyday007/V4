// Controlled diagnostic only. Reads exact V5 worker source; never imports/runs its live dependencies.
const fs = require('node:fs');
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const ts = require(process.env.TYPESCRIPT_MODULE || 'typescript');
const path = process.argv[2];
const expected = process.argv[3] || 'compare';
const src = fs.readFileSync(path, 'utf8');
const blob = crypto.createHash('sha1').update('blob ' + Buffer.byteLength(src) + '\0').update(src).digest('hex');
const base = '7c98e649cb1e5ca0ecce729f908e0c1555df2d7f';
const proposed = '8959c335bf72d78b18d79334166190971366287a';
assert([base, proposed].includes(blob), 'unrecognized source: re-review the actual interfaces');
const sf = ts.createSourceFile(path, src, ts.ScriptTarget.Latest, true, ts.ScriptKind.TS);
assert.equal(sf.parseDiagnostics.length, 0);
const fn = name => {
  const found = sf.statements.find(n => ts.isFunctionDeclaration(n) && n.name?.text === name);
  assert(found, name); return found.getText(sf).replace(/^export\s+/, '');
};
const worker = fn('takeOneWith');
const initStart = worker.indexOf('const ctx: Ctx = {');
const initEnd = worker.indexOf('  };', initStart);
assert(initStart > 0 && initEnd > initStart);
const ctxInit = worker.slice(initStart, initEnd);
const hook = ctxInit.split('\n').find(l => l.includes('releaseFragmentReservation')) || '';
const reserve = 'fragmentSlot.held = true;\n        fragmentsInFlight += 1;';
assert(worker.includes(reserve));
const fragment = fn('fragment');
assert.equal(hook,'','must not broaden the existing admission policy');
const variable = name => {
  const found = sf.statements.find(n => ts.isVariableStatement(n) && n.declarationList.declarations.some(d => d.name.getText(sf) === name));
  assert(found, name); return found.getText(sf).replace(/^export\s+/, '');
};
const code = [
  variable('fragmentsInFlight'), variable('standingFragmentOpportunity'),
  ...(blob===base?[]:[fn('drainSourceWave')]),
  ...['fragmentsWorkedNow','fragmentAdmissible','releaseFragmentSlot','takeOne','fragment','takeWave','listedClaims','answerItem','discoverCandidates'].map(fn),
  // Only the acquisition statements and actual ctx-hook expression are extracted from takeOneWith;
  // its real DB/grants/lease/IO paths are intentionally replaced by dependency-controlled mocks.
  `function takeOneWith(input, fragmentSlot) {
    if (!fragmentAdmissible(fragmentsInFlight, 2)) return Promise.resolve({ok:false, refused:true});
    ${reserve}
    const one = {workType:'RESEARCH_FRAGMENT', projectId:input.project};
    const ctx = {...input.ctx, claimed:one, ${hook}};
    return answerItem(ctx);
  }
  function setWake(changed) { standingFragmentOpportunity = {changed}; }
  return {takeOne, fragmentsWorkedNow, fragmentAdmissible, setWake,discoverCandidates};`
].join('\n');
const compiled = ts.transpileModule(code, {compilerOptions:{target:ts.ScriptTarget.ES2022, module:ts.ModuleKind.None}, reportDiagnostics:true});
assert.equal(compiled.diagnostics.filter(d=>d.category===ts.DiagnosticCategory.Error).length, 0);
const deferred = () => {let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b});return {promise,resolve,reject};};
const deferTick = () => new Promise(r=>setImmediate(r));
const source1='https://example.invalid/a', source2='https://example.net/b';
const page='A controlled diagnostic page. '.repeat(20);
const claim={claim:'controlled claim',source:1,sentences:[1],evidence_lane:'lane'};
function fixture(extraMocks={}) {
  let runtime, wakeCount=0;
  const sourceHeldChecks=[], submitted=[], completed=[], prompts=[];
  const baseMocks = {
    SYSTEM_COMMERCIAL_PROJECT_ID:'standing', MAX_SOURCES:3, PAGE_READ_CHARS:7000, PARTIAL_EVIDENCE:'',
    guidanceBrief:()=>({}), rememberedUnreachableHosts:()=>[],
    ask:async()=>({urls:[]}), providerOwnCause:()=>'', searchQueries:()=>['diagnostic A','diagnostic B'],
    subjectTerms:()=>new Set(), wantsAcademicSources:()=>false, readWithoutAnswerFor:()=>new Set(),
    candidateOrder:u=>u, isNavigationPage:()=>false, isRememberedUnreachable:()=>false, hostOf:u=>new URL(u).host,
    forgiveHost:()=>{}, rememberUnreachable:()=>{}, pageBearsOn:()=>true,
    schemaForModel:()=>({items:{properties:{claim:{},evidence_lane:{},source_url:{},evidence_excerpt:{},evidence_locator:{}}}}),
    pageSentences:()=>['A controlled diagnostic page.'],
    askFor:async(ctx,prompt,options)=>{prompts.push(prompt);return ctx.onModel(options);},
    laneFitFailure:()=>null, citedExcerpt:(_c,numbered)=>({url:numbered[0].url,excerpt:numbered[0].sentences[0],locator:'sentence 1'}),
    submitWithRepair:async(ctx,tool,answer,_repair,finalize)=>{assert.equal(tool,'brain_submit_claims');const value=finalize(answer);submitted.push(value);await ctx.onSubmit?.();return true;},
    complete:async(_ctx,note)=>{completed.push(note);},
    call:async(_ctx,tool)=>{assert.equal(tool,'brain_get_assignment');return {assignment:{fragment:{question:'controlled',requiredEvidence:[{id:'lane',description:'controlled lane'}]}}}},
    startVerifierTurn:()=>undefined,
    rememberReadWithoutAnswer:()=>{}, webSearchRefusing:()=>false, ...extraMocks,
  };
  runtime = new Function(...Object.keys(baseMocks),compiled.outputText)(...Object.values(baseMocks));
  runtime.setWake(()=>wakeCount++);
  const make = (overrides={}) => ({
    project:'standing',
    ctx:{worker:{model:'diagnostic'},config:{},why:'no JSON',usage:{modelCallsAvoided:0},
      search:async()=>{sourceHeldChecks.push(runtime.fragmentsWorkedNow());return [source1,source2];},
      fetchSource:async(url)=>{sourceHeldChecks.push(runtime.fragmentsWorkedNow());return {readable:true,text:page,finalUrl:url};},
      onModel:async(opts)=>opts?.standingResearchPhase==='standing source discovery'?{urls:[]}:{claims:[{...claim}]},
      ...overrides}
  });
  return {runtime,make,sourceHeldChecks,submitted,completed,prompts,wakes:()=>wakeCount};
}
// Replay the actual captured DB checkout timeout as the first failed read.
// Concurrent sibling timing is controlled, not present in the historical trace.
const receipt=JSON.parse(fs.readFileSync(process.argv[4],'utf8'));
const observed=receipt.actual_read_only_observed ?? receipt;
const captured=observed.trace.source_fetch_failure;
const failureMessage=captured.slice(captured.indexOf('The database pool had no free connection'),captured.indexOf(' [from source fetch]'));
assert(failureMessage.includes('10000ms')&&failureMessage.includes('8/8')&&failureMessage.includes('7 caller(s) waiting'));
assert.equal(observed.total.turns_without_search_room,2304);
async function failedWave(phase,secondFails=false) {
  const f=fixture(), sibling=deferred(), first=deferred(), other=deferred();
  let begins=0,live=0,settled=false,observedError=null;
  const firstError=new Error(phase==='fetch'?failureMessage:'controlled web search failure');
  const secondError=new Error('different later failure');
  const action=async (_key)=>{
    const n=++begins;live++;
    try {
      if(n===1) {
        await first.promise;
      } else {
        await sibling.promise;
      }
      return phase==='fetch'?{readable:true,text:page,finalUrl:source2}:[source1,source2];
    } finally {live--;}
  };
  const one=f.make(phase==='fetch'?{fetchSource:action}:{search:action});
  const p=f.runtime.takeOne(one).then(v=>{settled=true;return v},e=>{settled=true;observedError=e;return null});
  const q=f.runtime.takeOne(f.make({fetchSource:async(url)=>{await other.promise;return {readable:true,text:page,finalUrl:url};}}));
  await deferTick();assert.equal(begins,2);assert.equal(live,2);assert.equal(f.runtime.fragmentsWorkedNow(),2);
  first.reject(firstError);await deferTick();
  const before={settled,live,occupancy:f.runtime.fragmentsWorkedNow(),thirdAdmissible:f.runtime.fragmentAdmissible(f.runtime.fragmentsWorkedNow(),2),wakes:f.wakes()};
  assert.equal(f.submitted.length,0);
  if(secondFails) sibling.reject(secondError);else sibling.resolve();
  await p;assert.equal(observedError,firstError,'preserve first thrown failure object');
  assert.equal(f.runtime.fragmentsWorkedNow(),1);assert.equal(live,0);assert.equal(f.wakes(),1);
  other.resolve();assert.equal(await q,true);assert.equal(f.runtime.fragmentsWorkedNow(),0);assert.equal(f.wakes(),2);
  assert.equal(f.submitted.length,1,'failed fragment submits no claims');
  return {phase,secondFails,before,firstErrorPreserved:true,noFailedSubmission:true,allSlotsReturned:true,launched:begins};
}
async function successfulWave() {
  const f=fixture(); const out=await f.runtime.takeOne(f.make());
  assert.equal(out,true);assert.equal(f.runtime.fragmentsWorkedNow(),0);assert.equal(f.wakes(),1);
  return {submission:f.submitted,completion:f.completed,promptSha256:crypto.createHash('sha256').update(JSON.stringify(f.prompts)).digest('hex')};
}
async function nestedCandidates() {
  const web=deferred(),wiki=deferred(),failure=new Error('controlled wiki failure'),later=new Error('controlled later web failure');
  let live=0,begins=0,settled=false,err;
  const wrap=async(p)=>{begins++;live++;try{return await p;}finally{live--;}};
  const f=fixture({webSearch:()=>wrap(web.promise),wikipediaCandidates:()=>wrap(wiki.promise)});
  const out=f.runtime.discoverCandidates('controlled', {keyless:true}).then(()=>{settled=true;},e=>{settled=true;err=e;});
  assert.equal(begins,2);wiki.reject(failure);await deferTick();
  const before={settled,live};
  web.reject(later);await out;assert.equal(err,failure,'first temporal rejection is preserved even when later in input order');assert.equal(live,0);
  const urls=Array.from({length:8},(_,i)=>'web-'+i);
  const g=fixture({webSearch:async()=>urls,wikipediaCandidates:async()=>['wiki-1','wiki-2']});
  const outputs=await g.runtime.discoverCandidates('controlled');
  assert.deepEqual(outputs,[...urls.slice(0,6),'wiki-1','wiki-2']);
  return {before,begins,firstErrorPreserved:true,outputs};
}
async function run() {
  const cases=[await failedWave('fetch'),await failedWave('fetch',true),await failedWave('search'),await failedWave('search',true)];
  const normal=await successfulWave();
  const nested=await nestedCandidates();
  assert.equal(nested.before.live,1);
  if(expected==='red') assert.equal(nested.before.settled,true);
  if(expected==='green') assert.equal(nested.before.settled,false);
  if(expected==='green') for(const r of cases) {
    assert.equal(r.before.live,1);
    assert.equal(r.before.settled,false,'failed wave returned while sibling source IO remained active');
    assert.equal(r.before.occupancy,2);
    assert.equal(r.before.thirdAdmissible,false);
    assert.equal(r.before.wakes,0);
  }
  if(expected==='red') for(const r of cases) {
    assert.equal(r.before.live,1);assert.equal(r.before.settled,true);
    assert.equal(r.before.occupancy,1);assert.equal(r.before.thirdAdmissible,true);assert.equal(r.before.wakes,1);
  }
  console.log(JSON.stringify({blob,mode:expected,controlledOnly:true,actualTraceJob:observed.trace_job,capturedFailure:failureMessage,cases,normal,nested},null,2));
}
run().catch(e=>{console.error(e);process.exitCode=1;});
