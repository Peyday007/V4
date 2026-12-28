const fs=require('node:fs'), ts=require('typescript'), vm=require('node:vm'), assert=require('node:assert/strict'), crypto=require('node:crypto');
const [workerPath,obsPath] = process.argv.slice(2);
const worker=fs.readFileSync(workerPath,'utf8'), obs=JSON.parse(fs.readFileSync(obsPath));
const hash=s=>crypto.createHash('sha256').update(s).digest('hex');
const file=ts.createSourceFile('worker.ts',worker,ts.ScriptTarget.Latest,true);
const names=['verificationMarketInstruction','verificationCoverageRefusal','verdictsOf','verdictMissReason','submitWithRepair','verify'];
const code=names.map(n=>file.statements.find(s=>ts.isFunctionDeclaration(s)&&s.name?.text===n)).filter(Boolean).map(n=>n.getText(file).replace(/^export /,'')).join('\n')+'\nverify;';
const js=ts.transpileModule(code,{reportDiagnostics:true,compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.None}});
assert.equal(js.diagnostics.filter(d=>d.category===ts.DiagnosticCategory.Error).length,0);
const ids=['controlled-A','controlled-B','controlled-C'];
const v=(claim_id,supports_claim=true)=>({claim_id,supports_claim,geography:'MATCH',geography_basis:'controlled basis'});
const all=ids.map(id=>v(id));
const answer=verdicts=>({verdicts,sufficiency:'INSUFFICIENT',missing_lanes:['economics'],unresolved_gaps:['buyer proof']});
const refusal='2 of this fragment\'s 3 claims have no verdict. Every claim must be answered. Missing: '+ids.slice(1).join(', ');
const result=[];
async function scenario(name, answers, expect, options={}) {
  const prompts=[],tool=[],completion=[], ctx={why:'',fetchSource:async()=>({readable:true,text:'controlled source text'})};
  const verify=vm.runInNewContext(js.outputText,{
    ANY_NAMED_MARKET:'the market this question names',PAGE_READ_CHARS:1000,
    takeWave:q=>q.splice(0),pageSentences:t=>[t],schemaForModel:()=>({}),BRAIN_UNAVAILABLE:/never-match-this-control/,workFenceRefused:()=>false,
    askFor:async (_ctx,prompt)=>{prompts.push(prompt);return answers[prompts.length-1]??null;},
    submitDroppingRefusedClaims:async (_ctx,name,args)=>{
      tool.push(JSON.parse(JSON.stringify({name,args})));
      const covered=new Set(args.verdicts.map(v=>v.claim_id)),missing=ids.filter(id=>!covered.has(id));
      if(missing.length)throw Error(refusal);
      if(options.refuseComplete)throw Error(options.refuseComplete);
    },
    complete:async (_ctx,s)=>completion.push(s),
  });
  let pass=true,error;
  const ok=await verify(ctx,{fragment:{question:'controlled question',geography:'Michigan'},claimsToVerify:ids.map(claimId=>({claimId,sourceUrl:'https://example.invalid/source'}))});
  try {
    assert.equal(ok,expect.ok);
    assert.equal(prompts.length,expect.asks);
    assert.equal(tool.length,expect.submits);
    assert.equal(completion.length,expect.ok?1:0);
    if(expect.repairIds){assert.ok(prompts[1].includes('Missing claim IDs:'));for(const id of expect.repairIds)assert.ok(prompts[1].includes(id));}
    if(expect.duplicates)assert.match(prompts[1],/repeated claim IDs: \["controlled-A"\]/);
    if(expect.firstContract)assert.match(prompts[0],/Return exactly one verdict for each listed claim/);
    if(expect.exact){assert.deepEqual(tool.at(-1).args,answer(expect.exact));}
  } catch(e){pass=false;error=e.message;}
  result.push({name,pass,error,ok,asks:prompts.length,submits:tool.length,completions:completion.length,finalWhy:ctx.why});
}
(async()=>{
 const linked=obs.observed_lines.some(s=>s.includes('runpod/openai/gpt-oss-20b')&&s.includes('Every claim must be answered'));
 result.push({name:'actual reported reason bound',pass:linked});
 await scenario('partial verdict projection recovers without doomed submission',[answer([all[0]]),answer(all)],{ok:true,asks:2,submits:1,repairIds:ids.slice(1),exact:all,firstContract:true});
 await scenario('repeated partial remains fail closed',[answer([all[0]]),answer([all[1]])],{ok:false,asks:2,submits:0,repairIds:ids.slice(1)});
 await scenario('partial then full but server refuses genuine different defect: same budget',[answer([all[0]]),answer(all)],{ok:false,asks:2,submits:1},{refuseComplete:'genuine source refusal'});
 await scenario('duplicate contradictory verdict recovered, not silently selected',[answer([all[0],v(ids[0],false),...all.slice(1)]),answer(all)],{ok:true,asks:2,submits:1,duplicates:true,exact:all});
 await scenario('duplicate even identical remains fail closed when repeated',[answer([all[0],all[0],...all.slice(1)]),answer([all[0],all[0],...all.slice(1)])],{ok:false,asks:2,submits:0,duplicates:true});
 await scenario('complete answer no repair or mutation',[answer(all)],{ok:true,asks:1,submits:1,exact:all});
 await scenario('no matching IDs uses existing drop repair',[answer([v('unknown')]),answer(all)],{ok:true,asks:2,submits:1,exact:all});
 await scenario('extraneous unknown still filtered as before',[answer([...all,v('unknown')])],{ok:true,asks:1,submits:1,exact:all});
 await scenario('claimId aliases still normalized',[answer(all.map(({claim_id,...r})=>({...r,claimId:claim_id})))],{ok:true,asks:1,submits:1,exact:all.map(({claim_id,...r})=>({...r,claim_id}))});
 await scenario('full exact assignment, server disagreement stays authoritative',[answer(all),answer(all)],{ok:false,asks:2,submits:2},{refuseComplete:'1 of this fragment\'s 4 claims have no verdict. Every claim must be answered. Missing: different-server-id'});
 await scenario('first no answer remains fail closed',[null],{ok:false,asks:1,submits:0});
 await scenario('actual missing projection second answer absent',[answer([all[0]]),null],{ok:false,asks:2,submits:0});
 const out={worker_sha256:hash(worker),obs_sha256:hash(fs.readFileSync(obsPath)),results:result,passed:result.filter(r=>r.pass).length,total:result.length,controlled_asks:result.reduce((a,r)=>a+(r.asks||0),0),controlled_submits:result.reduce((a,r)=>a+(r.submits||0),0),limits:'Actual aggregate refusal with controlled payload projections. Server mock enforces known coverage; allows duplicate payloads to expose local ambiguity, not evidence production accepted duplicates. No live outcomes or avoided real calls established.'};
 console.log(JSON.stringify(out,null,2));process.exitCode=out.passed===out.total?0:1;
})();
