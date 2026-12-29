/** Actual takeOneWith outcome block + actual memory/health functions; controlled IO only. */
const fs=require('node:fs'),crypto=require('node:crypto'),vm=require('node:vm'),ts=require('typescript'),assert=require('node:assert/strict');
const [file,broadFile,traceFile,mode]=process.argv.slice(2);
assert(['red','green','paired'].includes(mode));
const source=fs.readFileSync(file,'utf8'),broadRaw=fs.readFileSync(broadFile),traceRaw=fs.readFileSync(traceFile);
const sha=x=>crypto.createHash('sha256').update(x).digest('hex'),blob=x=>crypto.createHash('sha1').update('blob '+Buffer.byteLength(x)+'\0'+x).digest('hex');
assert.equal(blob(source),{red:'e838c9b6c04147bd9ce927cbad54ebb94d06b7d7',green:'6b8e073e3e3e85be8a36778634035b02065266f6',paired:'6b8e073e3e3e85be8a36778634035b02065266f6'}[mode]);
assert.equal(sha(broadRaw),'50d8a63109b2b085ef67144088cb0387da52c4ab6bf6c3f96d5ca1e5cc692c75');
assert.equal(sha(traceRaw),'f53a5fd9cbee66c89699713ec21a9a3cc128a4163b1904327942d4cff55d24db');
const broad=JSON.parse(broadRaw),trace=JSON.parse(traceRaw);
const line=x=>broad.rows.find(r=>r.text.includes(x)).text;
const aggregate={availabilityReleases:Number(line('RELEASED_TRANSIENT RESEARCH_VERIFY: model call failed').match(/(\d+) × groq/)[1]),emptyFailed:Number(line('FAILED_RETRYABLE RESEARCH_VERIFY: no JSON in a N-character reply: empty').match(/(\d+) × groq/)[1]),emptyReleased:Number(line('RELEASED_TRANSIENT RESEARCH_VERIFY: no JSON in a N-character reply: empty').match(/(\d+) × groq/)[1]),routeSubmitted:Number(line('submitted 14 · not accepted 1056').match(/submitted (\d+)/)[1]),routeNotAccepted:Number(line('submitted 14 · not accepted 1056').match(/not accepted (\d+)/)[1])};
assert.deepEqual(aggregate,{availabilityReleases:795,emptyFailed:127,emptyReleased:81,routeSubmitted:14,routeNotAccepted:1056});
const sf=ts.createSourceFile('worker.ts',source,ts.ScriptTarget.Latest,true);assert.equal(sf.parseDiagnostics.length,0);
function decl(name){const rows=sf.statements.filter(n=>n.name?.text===name||n.declarationList?.declarations.some(d=>d.name?.text===name));assert.equal(rows.length,1,name);return rows[0].getText(sf);}
const root=sf.statements.find(n=>n.name?.text==='takeOneWith');assert(root?.body);
const statements=[...root.body.statements];
const from=statements.findIndex(n=>n.getText(sf).startsWith('const { answeredWithoutJson, transient'));
const until=statements.findIndex((n,i)=>i>from&&n.getText(sf).startsWith('const ms = Date.now()'));
const identity=statements.find(n=>n.getText(sf).startsWith('const failureModel =')).getText(sf);
assert(from>=0&&until>from&&identity);
const selected=['cooldown','cooldownKey','routeCooled','clearRouteCooldowns','transientStrikes','MAX_REFUNDED_RELEASES','INDEPENDENCE_LOST','LEASE_LOST','BRAIN_UNAVAILABLE','PROVIDER_BUSY','PROVIDER_OUTAGE_CAUSES','GPU_SLOT_DOWN_PREFIX','providerOwnCause','ROUTE_FAILURE_CAUSES','causeOfReason','classifyRouteFailure','redactSecrets','itemFailureClass','chargedFailureDetail','classifyItemFailure','refundedReleasesSoFar','refundsFailure','ROUTE_FAILURE_LIMIT','ROUTE_REPROBE_MS','routeHealth','ROUTE_WINDOW_MS','ROUTE_WINDOW_MAX','routeWindow','isFailing','routeWindowFailing','noteRouteCall','routeHold','recordRouteOutcome','failedBy','noteFailedBy','failedHereBefore'];
const assembled=selected.map(decl).join('\n')+'\n'+
  'this.settle=async function({worker,route,systemCommercial,one,ctx,ok,held,servedBy,reportedModels}){'+identity+'\n'+statements.slice(from,until).map(n=>n.getText(sf)).join('\n')+'\nreturn {failureModel,refund,routeOpen};};\n'+
  'this.snapshot=async function(item,models){return {cooldowns:Object.fromEntries(models.map(m=>[m,cooldown.get(cooldownKey(m,item))??null])),cooled:models.filter(m=>routeCooled.has(cooldownKey(m,item))),failed:await Promise.all(models.map(async m=>[m,await failedHereBefore(item,m)])),health:Object.fromEntries(models.map(m=>[m,routeWindow.get(m)||[]]))};};\n'+
  'this.seed=function(item,m){cooldown.set(cooldownKey(m,item),Date.now()+123000);routeCooled.add(cooldownKey(m,item));};';
const tr=ts.transpileModule(assembled,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});assert.equal(tr.diagnostics.length,0);
const producer='runpod/openai/gpt-oss-20b',checker='groq/openai/gpt-oss-120b',peer='auto/best-coding',models=[producer,checker,peer];
const actual429=trace.filter(x=>x.reason.includes('[provider availability]'));assert.equal(actual429.length,3);
const actualEmpty=trace.find(x=>x.reason.includes('no JSON in a 0-character'));
const why=x=>x.reason.replace(/^model groq\/openai\/gpt-oss-120b: /,'');
function fixture(){
 let now=Date.parse('2026-12-28T01:02:31.759Z');class Clock extends Date{static now(){return now;}}
 const calls=[],s={exports:{},Date:Clock,Map,Set,webSearchRefusing:()=>false,lineage:new Map(),rememberProduced:()=>{},
  proof:()=>({controlled:true}),call:async(_ctx,name,args)=>{calls.push({name,detail:args.detail??null});}};
 vm.createContext(s);vm.runInContext(tr.outputText,s);
 return {s,calls,advance:n=>now+=n,run:async(spec={})=>{
  const item=spec.item||'controlled-i',route=spec.route||checker,slot=spec.slot||producer;
  const a=await s.settle({worker:{model:slot},route,systemCommercial:!!spec.standing,one:{workItemId:item,workType:spec.type||'RESEARCH_VERIFY',leaseGeneration:spec.generation||1,attemptNumber:spec.attempt||1},ctx:{why:spec.why||'',searchStarved:false},ok:!!spec.ok,held:{touched:true},servedBy:new Set(),reportedModels:new Set()});
  return JSON.parse(JSON.stringify({...a,...await s.snapshot(item,models),calls:[...calls]}));
 }};
}
const last=r=>r.calls.at(-1);
function isFailed(r,m){return Object.fromEntries(r.failed)[m];}
async function main(){
 const results=[];
 async function test(name,run,check){let r=await run();let pass=!!check(r);results.push({name,pass,result:r});}
 await test('redirected provider availability: refund and cooldown actual selected route',()=>fixture().run({why:why(actual429[0])}),r=>r.failureModel===checker&&r.refund&&r.cooled.includes(checker)&&r.cooldowns[checker]!==null&&r.cooldowns[producer]===null&&r.health[checker].length===1&&r.health[producer].length===0&&last(r).name==='brain_release_work');
 await test('redirected empty answer: transient actual-route cooldown, no outage memory',()=>fixture().run({why:why(actualEmpty)}),r=>r.failureModel===checker&&r.refund&&r.cooldowns[checker]!==null&&r.cooldowns[producer]===null&&!r.cooled.length&&last(r).name==='brain_release_work');
 await test('redirected nonempty malformed answer: charge actual checker and remember exact route',()=>fixture().run({why:'no JSON in a 42-character reply: cut off inside its JSON'}),r=>r.failureModel===checker&&!r.refund&&r.cooldowns[checker]!==null&&r.cooldowns[producer]===null&&isFailed(r,checker)&&!isFailed(r,producer)&&!r.cooled.length&&last(r).name==='brain_fail_work'&&last(r).detail.includes('('+checker+')'));
 await test('redirected refused answer: do not poison nominal producer or healthy peer',()=>fixture().run({why:'the answer did not survive Brain\'s own checks'}),r=>!r.refund&&isFailed(r,checker)&&!isFailed(r,producer)&&!isFailed(r,peer)&&last(r).detail.includes('('+checker+')'));
 await test('successful actual-route response clears only that route outage key',async()=>{let f=fixture();f.s.seed('other',producer);await f.run({why:why(actual429[1])});f.advance(1);return f.run({ok:true,item:'other'}).then(async r=>({other:r,failed:JSON.parse(JSON.stringify(await f.s.snapshot('controlled-i',models)))}));},r=>r.failed.cooldowns[checker]===null&&r.failed.cooldowns[producer]===null&&r.other.cooled.includes(producer)&&r.other.cooldowns[producer]!==null&&r.other.routeOpen);
 await test('ordinary same route unchanged',()=>fixture().run({route:checker,slot:checker,why:why(actual429[0])}),r=>r.failureModel===checker&&r.refund&&r.cooled.includes(checker));
 await test('standing exact selected logical route unchanged',()=>fixture().run({standing:true,route:checker,slot:peer,why:why(actual429[2]),type:'RESEARCH_FRAGMENT'}),r=>r.failureModel===checker&&r.refund&&r.cooled.includes(checker)&&r.cooldowns[peer]===null);
 await test('nonchecking ordinary same route unchanged',()=>fixture().run({route:producer,slot:producer,type:'RESEARCH_FRAGMENT',why:'no readable source among 2 candidate page(s)'}),r=>r.failureModel===producer&&!r.refund&&isFailed(r,producer)&&last(r).detail.includes('('+producer+')'));
 await test('charged transient ceiling remains unchanged',()=>fixture().run({why:why(actualEmpty),generation:8,attempt:2}),r=>!r.refund&&last(r).name==='brain_fail_work'&&last(r).detail.includes('('+checker+')')&&!isFailed(r,checker));
 await test('independence void does not become provider route health',()=>fixture().run({why:'model call failed [unclassified]: independence lost: answered by producer'}),r=>r.failureModel===checker&&!r.health[checker].length&&!r.health[producer].length&&!r.cooled.length&&r.refund);
 const actual=[];
 for(const row of actual429){const m=JSON.parse(row.measures).standingProducerRoute;const r=await fixture().run({standing:true,slot:m.preferred,route:m.selected,item:row.work_item_id,type:'RESEARCH_FRAGMENT',why:why(row),generation:m.leaseGeneration});
 const pass=r.failureModel===m.selected&&r.refund&&last(r).name==='brain_release_work'&&r.cooled.includes(m.selected);
 actual.push({at:row.at,generation:m.leaseGeneration,route:m.selected,actualOutcome:row.outcome,projectedRefund:r.refund,pass});}
 const out={sourceBlob:blob(source),aggregate,observationSha256:sha(broadRaw),traceSha256:sha(traceRaw),controlledCases:results,actualStandingAvailabilityProjection:actual,passed:results.filter(x=>x.pass).length,total:results.length,actualPassed:actual.filter(x=>x.pass).length};
 console.log(JSON.stringify(out,null,2));if(out.passed!==out.total||out.actualPassed!==actual.length)process.exitCode=1;
}
main().catch(e=>{console.error(e);process.exitCode=2;});
