const fs = require('node:fs');
const ts = require('typescript');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const crypto = require('node:crypto');
const [workerPath, gatePath, obsPath] = process.argv.slice(2);
const worker = fs.readFileSync(workerPath, 'utf8');
const gate = fs.readFileSync(gatePath, 'utf8');
const obs = JSON.parse(fs.readFileSync(obsPath));
const ANY_NAMED_MARKET = 'the market this question names';
const hash = s => crypto.createHash('sha256').update(s).digest('hex');
function functions(source, names) {
  const file = ts.createSourceFile('exact.ts',source,ts.ScriptTarget.Latest,true);
  const result = names.map(name => file.statements.find(n => ts.isFunctionDeclaration(n)&&n.name?.text===name)).filter(Boolean);
  return result.map(n => n.getText(file).replace(/^export /,'')).join('\n');
}
const results = [];
async function test(name, fn) {
  try { await fn(); results.push({name, pass:true}); }
  catch(e) { results.push({name,pass:false,error:String(e.message)}); }
}
function loadCode(code, vars) {
  const js = ts.transpileModule(code,{reportDiagnostics:true,compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.None}});
  assert.equal(js.diagnostics.filter(d=>d.category===ts.DiagnosticCategory.Error).length,0);
  return vm.runInNewContext(js.outputText, vars);
}
const scope = loadCode(functions(gate,['scopeFailures'])+'\nscopeFailures;',{
  ANY_NAMED_MARKET,SCOPE_PASSES:new Set(['MATCH','NOT_APPLICABLE'])
});
const defaults={geography:'MATCH',timeframe:'MATCH',population:'MATCH',definitions:'MATCH'};
const fragment = {geography:ANY_NAMED_MARKET,timeframe:'2026',population:'wholesale trade',definitions:'buyer opening'};
const basePrompt = 'Geography scope clarification:';
const source = 'CONTROLLED EXAMPLE: an actual named market; not an observation from the receipt.';
const identifiers = Array.from({length:5},(_,i)=>'controlled_claim_'+(i+1));
const verdicts = identifiers.map(claim_id=>({claim_id, geography:'MISMATCH', geography_basis:'Controlled mismatch; do not change',supports_claim:true}));
async function capture(geography, question, readable=true) {
  const prompts=[], submitted=[];
  const f = loadCode(functions(worker,['verificationMarketInstruction','verdictsOf','verdictMissReason','verify'])+'\nverify;',{
    ANY_NAMED_MARKET, PAGE_READ_CHARS:10000,
    takeWave: queue=>queue.splice(0), pageSentences: text=>[text], schemaForModel:()=>({}),
    askFor: async (_ctx,prompt,options)=>{prompts.push({prompt,options}); return {verdicts,sufficiency:'INSUFFICIENT',missing_lanes:['economics']};},
    submitWithRepair: async (_ctx,tool,raw,_repair,finalize)=>{submitted.push({tool,args:finalize(raw)});return true;},
    complete:async()=>{}
  });
  const assignment={fragment:{...fragment,geography,question},claimsToVerify:identifiers.map(claimId=>({claimId,claim:'Controlled claim',sourceUrl:'https://example.invalid/test'}))};
  const ok = await f({fetchSource: async()=>readable?{readable:true,text:source}:{readable:false,reason:'CONTROLLED_READ_FAILURE'}},assignment);
  assert.equal(ok,true);
  assert.equal(prompts.length,1);
  assert.equal(submitted.length,1);
  assert.equal(submitted[0].tool,'brain_submit_verification');
  assert.equal(JSON.stringify(submitted[0].args.verdicts),JSON.stringify(verdicts));
  assert.equal(submitted[0].args.sufficiency,'INSUFFICIENT');
  return prompts[0].prompt;
}
(async()=>{
  await test('real receipt binds 5 rejected / 0 accepted and placeholder geography',()=>{
    const s=obs.observed_lines.join('\n');
    assert.match(s,/5 × Scope does not match on geography \(mismatch vs "the market this questio/);
    assert.match(s,/claims\s+5 stored, 0 accepted/);
    assert.match(s,/RESEARCH_VERIFY SUCCEEDED/);
  });
  await test('actual-failure projection: exact placeholder prompt distinguishes non-place and actual scope',async()=>{
    const p=await capture(ANY_NAMED_MARKET,'Which new rule forces businesses to buy something soon — in Wholesale Trade (round 2)');
    assert.ok(p.includes(basePrompt));
    assert.match(p,/placeholder, not a named place/);
    assert.match(p,/MISMATCH when the source conflicts with an actual restriction/);
    assert.match(p,/do not use MISMATCH merely because its place name differs/);
    assert.match(p,/geography_basis/);
    assert.match(p,/Never infer an unstated market/);
    assert.ok(p.includes(source));
    assert.ok(identifiers.every(id=>p.includes(id)));
  });
  await test('placeholder with Michigan explicitly named preserves real question restriction',async()=>{
    const p=await capture(ANY_NAMED_MARKET,'Research amendments in Michigan only');
    assert.match(p,/Michigan only/);
    assert.match(p,/Evaluate any actual jurisdiction or geographic restriction stated in the fragment question/);
  });
  for(const g of ['Michigan','United States',99,null,'the market this question names ']) {
    await test('non-exact placeholder never changes prompt: '+JSON.stringify(g),async()=>assert.ok(!(await capture(g,'Research this market')).includes(basePrompt)));
  }
  await test('unreadable page remains unreadable',async()=>{
    const p=await capture(ANY_NAMED_MARKET,'Which new rule?',false);
    assert.match(p,/UNREADABLE: CONTROLLED_READ_FAILURE/);
    assert.match(p,/An unreadable page supports nothing/);
  });
  await test('observed mismatch projection remains rejected by exact gate for all five',()=>{
    const verdict={...defaults,geography:'MISMATCH'};
    for(const _ of identifiers) assert.match(scope(verdict,fragment).join(' '),/geography \(mismatch/);
  });
  await test('named market rejects unknown/mismatch/un-stated; match unchanged',()=>{
    for(const g of ['UNKNOWN','MISMATCH','UNSTATED']) assert.match(scope({...defaults,geography:g},{...fragment,geography:'Michigan'}).join(' '),/geography/);
    assert.equal(scope(defaults,{...fragment,geography:'Michigan'}).length,0);
  });
  await test('existing any-market UNKNOWN semantics unchanged; other mismatch remains rejected',()=>{
    assert.equal(scope({...defaults,geography:'UNKNOWN'},fragment).length,0);
    assert.match(scope({...defaults,geography:'UNKNOWN',timeframe:'MISMATCH'},fragment).join(' '),/timeframe/);
    assert.match(scope({...defaults,geography:'UNKNOWN',population:'MISMATCH'},fragment).join(' '),/population/);
  });
  const out={worker_sha256:hash(worker),gate_sha256:hash(gate),observation_sha256:hash(fs.readFileSync(obsPath)),results,passed:results.filter(x=>x.pass).length,total:results.length,limits:'Controlled prompt and exact gate projection of actual aggregate refusal; no stored claim evidence or model replay, no live effect, no inferred acceptance or latency savings.'};
  console.log(JSON.stringify(out,null,2));
  process.exitCode=out.passed===out.total?0:1;
})();
