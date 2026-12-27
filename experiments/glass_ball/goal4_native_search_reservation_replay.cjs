// Controlled diagnostic only. Reads exact V5 worker source; never imports/runs its live dependencies.
const fs = require('node:fs');
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const ts = require(process.env.TYPESCRIPT_MODULE || 'typescript');
const path = process.argv[2];
const expected = process.argv[3] || 'compare';
const src = fs.readFileSync(path, 'utf8');
const blob = crypto.createHash('sha1').update('blob ' + Buffer.byteLength(src) + '\0').update(src).digest('hex');
const base = '4910df93d2fed6329e8cd1cc3c59c9c7fa15c0e9';
const proposed = '2641b4a6edc3c82168c9843dde6fa4e47fec8598';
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
const releasePosition = fragment.indexOf('ctx.releaseFragmentReservation?.()');
if (releasePosition !== -1) {
  assert(releasePosition > fragment.lastIndexOf('await open('));
  assert(releasePosition > fragment.lastIndexOf('ctx.fetchSource('));
  assert(releasePosition > fragment.lastIndexOf('ctx.search('));
}
const variable = name => {
  const found = sf.statements.find(n => ts.isVariableStatement(n) && n.declarationList.declarations.some(d => d.name.getText(sf) === name));
  assert(found, name); return found.getText(sf).replace(/^export\s+/, '');
};
const code = [
  variable('fragmentsInFlight'), variable('standingFragmentOpportunity'),
  ...['fragmentsWorkedNow','fragmentAdmissible','releaseFragmentSlot','takeOne','fragment','takeWave','listedClaims','answerItem'].map(fn),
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
  return {takeOne, fragmentsWorkedNow, fragmentAdmissible, setWake};`
].join('\n');
const compiled = ts.transpileModule(code, {compilerOptions:{target:ts.ScriptTarget.ES2022, module:ts.ModuleKind.None}, reportDiagnostics:true});
assert.equal(compiled.diagnostics.filter(d=>d.category===ts.DiagnosticCategory.Error).length, 0);
const deferred = () => {let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b});return {promise,resolve,reject};};
const deferTick = () => new Promise(r=>setImmediate(r));
const source1='https://example.invalid/a', source2='https://example.net/b';
const page='A controlled diagnostic page. '.repeat(20);
const claim={claim:'controlled claim',source:1,sentences:[1],evidence_lane:'lane'};
function fixture() {
  let runtime, wakeCount=0;
  const sourceHeldChecks=[], submitted=[], completed=[], prompts=[];
  const baseMocks = {
    SYSTEM_COMMERCIAL_PROJECT_ID:'standing', MAX_SOURCES:3, PAGE_READ_CHARS:7000, PARTIAL_EVIDENCE:'',
    guidanceBrief:()=>({}), rememberedUnreachableHosts:()=>[],
    ask:async()=>({urls:[]}), providerOwnCause:()=>'', searchQueries:()=>['diagnostic'],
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
    rememberReadWithoutAnswer:()=>{}, webSearchRefusing:()=>false,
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
async function run() {
  const results={};
  // Reproduce the actual 2/2 admission boundary from the recorded worker turn, using two
  // controlled source reads/extraction latches. No timings or actual market conclusions inferred.
  {
    const f=fixture(), fetching=deferred(), extracting=deferred(), submitting=deferred();
    const first=f.runtime.takeOne(f.make({fetchSource:async(url)=>{await fetching.promise;return {readable:true,text:page,finalUrl:url};},onModel:()=>extracting.promise,onSubmit:()=>submitting.promise}));
    const secondFetch=deferred();
    const second=f.runtime.takeOne(f.make({fetchSource:async(url)=>{await secondFetch.promise;return {readable:true,text:page,finalUrl:url};}}));
    await deferTick();
    assert.equal(f.runtime.fragmentsWorkedNow(),2);
    assert.equal(f.runtime.fragmentAdmissible(f.runtime.fragmentsWorkedNow(),2),false);
    assert.deepEqual(await f.runtime.takeOne(f.make()), {ok:false,refused:true});
    fetching.resolve(); await deferTick();
    results.occupancyAtExtraction=f.runtime.fragmentsWorkedNow();
    results.thirdAdmissibleAtExtraction=f.runtime.fragmentAdmissible(f.runtime.fragmentsWorkedNow(),2);
    results.wakeAtExtraction=f.wakes();
    if(results.thirdAdmissibleAtExtraction) {
      assert.equal(await f.runtime.takeOne(f.make()), true);
      results.thirdCompletedBeforeFirstExtraction=true;
    } else results.thirdCompletedBeforeFirstExtraction=false;
    extracting.resolve({claims:[{...claim}]}); await deferTick();
    results.occupancyAtSubmission=f.runtime.fragmentsWorkedNow();
    submitting.resolve(); assert.equal(await first,true);
    assert.equal(f.runtime.fragmentsWorkedNow(),1);
    secondFetch.resolve(); assert.equal(await second,true);
    assert.equal(f.runtime.fragmentsWorkedNow(),0);
    results.allSlotsReleased=true;
    results.firstTwoOutput=f.submitted.filter(Boolean).slice(-2);
    assert.equal(f.wakes(),results.thirdAdmissibleAtExtraction?3:2);
  }
  // The retry round may still need search capacity: never release during first/fallback IO.
  {
    const f=fixture(), retry=deferred(), reread=deferred();
    const p=f.runtime.takeOne(f.make({
      search:async()=>[source1],
      fetchSource:async(url)=>{f.sourceHeldChecks.push(f.runtime.fragmentsWorkedNow());if(url===source2)await reread.promise;return {readable:true,text:page,finalUrl:url};},
      onModel:opts=>opts?.standingResearchPhase==='standing source discovery'?retry.promise:Promise.resolve({claims:[{...claim}]})
    }));
    await deferTick(); assert.equal(f.runtime.fragmentsWorkedNow(),1);
    retry.resolve({urls:[source2]}); await deferTick(); assert.equal(f.runtime.fragmentsWorkedNow(),1);
    reread.resolve(); assert.equal(await p,true); assert.equal(f.runtime.fragmentsWorkedNow(),0);
    assert(f.sourceHeldChecks.every(n=>n===1)); assert.equal(f.wakes(),1); results.retryHeldUntilFinalFetch=true;
  }
  // Source exceptions before boundary must release exactly once; no submission.
  {
    const f=fixture();
    await assert.rejects(f.runtime.takeOne(f.make({fetchSource:async()=>{throw new Error('controlled source exception');}})),/controlled source exception/);
    assert.equal(f.runtime.fragmentsWorkedNow(),0); assert.equal(f.wakes(),1); assert.equal(f.submitted.length,0); results.sourceFailureCleaned=true;
  }
  // Nothing readable: no claim or approval invented.
  {
    const f=fixture();
    const p=await f.runtime.takeOne(f.make({fetchSource:async()=>({readable:false,reason:'EMPTY',detail:'controlled'})}));
    assert.equal(p,false);assert.equal(f.submitted.length,0);assert.equal(f.runtime.fragmentsWorkedNow(),0);
    assert.equal(f.wakes(),1);results.emptySourcesNoSubmission=true;
  }
  // Fail after release, and ordinary work (not just standing) use the same idempotent finally.
  {
    const f=fixture();const ordinary=f.make({onModel:async()=>{throw new Error('controlled extract exception');}});
    ordinary.project='ordinary';
    await assert.rejects(f.runtime.takeOne(ordinary),/controlled extract exception/);
    assert.equal(f.runtime.fragmentsWorkedNow(),0);assert.equal(f.wakes(),1);assert.equal(f.submitted.length,0);
    results.ordinaryExtractionFailureCleaned=true;
  }
  assert.equal(results.firstTwoOutput.length,2);
  assert.deepEqual(results.firstTwoOutput[0],results.firstTwoOutput[1]);
  if(expected==='green') assert.equal(results.thirdAdmissibleAtExtraction,true,'2/2 cap still held during extraction');
  if(expected==='red') assert.equal(results.thirdAdmissibleAtExtraction,false);
  console.log(JSON.stringify({blob,mode:expected,controlledOnly:true,...results},null,2));
}
run().catch(e=>{console.error(e);process.exitCode=1;});
