/** Exact worker AST call/ask/repair/heartbeat and post-claim execution; virtual tools, clock and transport.
 * Actual report reason strings only; no live provider or database. */
const fs=require('node:fs'),crypto=require('node:crypto'),vm=require('node:vm'),ts=require('typescript'),assert=require('node:assert/strict');
const [file,obsFile]=process.argv.slice(2),source=fs.readFileSync(file,'utf8'),raw=fs.readFileSync(obsFile);
const sha=x=>crypto.createHash('sha256').update(x).digest('hex'),blob=x=>crypto.createHash('sha1').update('blob '+Buffer.byteLength(x)+'\0'+x).digest('hex');
assert.equal(sha(raw),'36384c6140b3dbee21a67e2c8e6b2c02f9d3a0f01d3183794449e612f28ada96');
const obs=JSON.parse(raw),actual=obs.historical.rows.filter(x=>x.includes('brain_submit_audit refused:'));
assert.equal(actual.length,2);
const sf=ts.createSourceFile('worker.ts',source,ts.ScriptTarget.Latest,true);assert.equal(sf.parseDiagnostics.length,0);
function decl(name,optional=false){const nodes=sf.statements.filter(n=>n.name?.text===name||n.declarationList?.declarations.some(d=>d.name?.text===name));if(!nodes.length&&optional)return '';assert.equal(nodes.length,1,name);return nodes[0].getText(sf);}
const selected=['LEASE_LOST','BRAIN_NOT_REACHED','NOT_REACHED_BACKOFF_MS','BRAIN_UNAVAILABLE','LEASE_READS','DEFINITE_REFUSALS','HANDED_BACK','ERROR_ORIGIN','markErrorOrigin','errorOrigin','thrownReason','call','retryNotReached','proof','submitDroppingRefusedClaims','submitWithRepair','askFor','ask','firstJson','replyShape','noJsonRepair','boundedCompletionMetadata','keepLeaseAlive','leaseRefused','releasableAtShutdown','meteredIo','INDEPENDENCE_LOST','MAX_REFUNDED_RELEASES','cooldown','cooldownKey','routeCooled','transientStrikes','providerOwnCause','PROVIDER_BUSY','GPU_SLOT_DOWN_PREFIX','PROVIDER_OUTAGE_CAUSES','classifyRouteFailure','ROUTE_FAILURE_CAUSES','causeOfReason','modelCallFailure','itemFailureClass','chargedFailureDetail','classifyItemFailure','refundedReleasesSoFar','refundsFailure','redactSecrets','failedBy','noteFailedBy','failedHereBefore'];
const optional=['LeaseWorkStopped','assertLeaseWork','workFenceRefused','leaseWorkIo'];
const fn=sf.statements.find(n=>n.name?.text==='takeOneWith');
const statements=[...fn.body.statements],from=statements.findIndex(n=>n.getText(sf)==='const started = Date.now();');
assert(from>0);
const code=selected.map(x=>decl(x)).concat(optional.map(x=>decl(x,true))).join('\n')+'\nthis.run=async function({worker,one,config,input,routes,producersOf,systemCommercialGrants,projectIds,session,standingProducerRoutes,owners}){'+statements.slice(from).map(x=>x.getText(sf)).join('\n')+'};';
const compiled=ts.transpileModule(code,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});assert.equal(compiled.diagnostics.length,0);
const route='groq/openai/gpt-oss-120b',reason=actual[0].split('brain_submit_audit refused: ')[1];
function fixture(spec){
 let now=Date.parse(obs.current.lease.claimed),timer=null,usb=null,submits=0,grantCalls=0;
 const io=[],tools=[],events=[],memory=[];
 class Clock extends Date{static now(){return now}}
 const err=(message,category)=>Object.assign(new Error(message),category?{category}:{});
 const fireBeat=async()=>{now+=5*60000;assert(timer);timer();for(let i=0;i<30;i++)await Promise.resolve();};
 const work=spec.standing?'RESEARCH_FRAGMENT':'RESEARCH_AUDIT', tool=spec.standing?'brain_submit_claims':'brain_submit_audit';
 const s={exports:{},Date:Clock,Map,Set,WeakMap,performance:{now:()=>now},console:{warn(){},log(){}},
  setInterval:f=>(timer=f,{unref(){}}),clearInterval:()=>{timer=null;},setTimeout:f=>{f();return 0;},SYSTEM:'system',
  gpuDown:()=>false,concreteReportedModel:x=>x,utf8Bytes:x=>Buffer.byteLength(typeof x==='string'?x:JSON.stringify(x)),
  getDb:()=>({all:async()=>[]}),findTool:name=>({run:async(args)=>{
    tools.push(name);
    if(name==='brain_heartbeat_work'){
      if(spec.beat==='lost')throw err(reason,'FENCE_LOST');
      if(spec.beat==='notfound')throw err('missing item','NOT_FOUND');
      if(spec.beat==='transient')throw err('connection timeout');
      return {value:{}};
    }
    if(name===tool){submits++;
      if(spec.submit==='legacy')throw err(reason);
      if(spec.submit==='category')throw err('fence rejected','FENCE_LOST');
      if(spec.submit==='indexedFence')throw err('claims[0]: fence rejected','FENCE_LOST');
      if(spec.submit==='dropOne'&&submits===1)throw err('claims[0]: invalid evidence field','INVALID_INPUT');
      if(spec.submit==='validation'&&submits===1)throw err('invalid evidence field','INVALID_INPUT');
      if(spec.submit==='notfound'&&submits===1)throw err('missing claim source','NOT_FOUND');
      if(spec.submit==='completedRace')await fireBeat();
      return {value:{}};}
    if(name==='brain_fail_work'||name==='brain_release_work')return {value:{}};
    return {value:{}};
  }}),
  itemMeters:{open:()=>usb={modelCalls:0,modelCallsAvoided:0,networkBytesOut:0,networkBytesIn:0,dbCalls:0,dbMs:0},close:()=>usb},
  SYSTEM_COMMERCIAL_PROJECT_ID:'standing', SYSTEM_COMMERCIAL_WORK_STOPPED:'grant ended',isSystemCommercialDiscoveryGrant:async()=>{
    grantCalls++;if(spec.duringGrant&&grantCalls===1)await fireBeat();return true;},
  systemCommercialFreeLaneRoute:(_c,m)=>m,principalFor:()=>({}),heldLeases:new Map(),draining:false,HEARTBEAT_MS:300000,LEASE_MS:1200000,
  answerItem:async ctx=>{
    if(spec.beforeIo)await fireBeat();
    if(spec.sourceAfterBeat){await ctx.search('exact search');await ctx.fetchSource('https://example.test');}
    let result=await s.askFor(ctx,'controlled prompt');if(!result)return false;
    return s.submitWithRepair(ctx,tool,result,()=> 'controlled repair prompt');
  },
  webSearchRefusing:()=>false,lineage:new Map(),rememberProduced:()=>memory.push('produced'),
  routeHold:()=>null,recordRouteOutcome:(_route,o)=>{memory.push(o.ok?'routeSuccess':'routeFailure');return true;},
  clearRouteCooldowns:()=>memory.push('clear'),recordBinEvent:async e=>events.push(e),
 };
 vm.createContext(s);vm.runInContext(compiled.outputText+'\nthis.askFor=askFor;this.submitWithRepair=submitWithRepair;this.failures=failedBy;',s);
 const one={workItemId:obs.current.lease.id,leaseId:'controlled-lease',leaseGeneration:obs.current.lease.generation,attemptNumber:1,workType:work,projectId:spec.standing?'standing':'ordinary'};
 const transport={completer:async(_c,m,sys,prompt)=>{io.push('model:'+prompt);
   if(spec.duringModel&&io.filter(x=>x.startsWith('model:')).length===1){await fireBeat();return '';}
   return spec.claimList?'{"claims":[{"claim":"one"},{"claim":"two"}]}':'{"answer":true}';},fetchSource:async()=>{io.push('fetch');return {readable:true,text:'source'};},search:async()=>{io.push('search');return ['https://example.test'];}};
 return s.run({worker:{model:spec.route||route,workerId:'controlled-worker'},one,config:{timeoutMs:30000},
 input:{...transport,systemCommercialIo:transport},routes:new Map(),producersOf:new Map(),systemCommercialGrants:new Map([[one.workItemId,'controlled-grant']]),projectIds:[],session:'controlled',standingProducerRoutes:new Map(),owners:new Map()})
   .then(r=>({ok:r.ok,io,tools,events:events.map(e=>({outcome:e.outcome,reason:e.reason,usage:e.measures.usage,leaseGeneration:e.leaseGeneration??null})),memory,failedModels:[...(s.failures.get(one.workItemId)||[])],grantCalls}));
}
const only=(r,n)=>r.tools.filter(x=>x===n).length;
const fence=(r,expectedModels=1)=>!r.ok&&r.io.filter(x=>x.startsWith('model:')).length===expectedModels&&only(r,'brain_fail_work')===0&&only(r,'brain_release_work')===0&&r.events[0]?.outcome==='LEASE_LOST'&&r.memory.length===0&&r.failedModels.length===0;
(async()=>{
 const results=[];async function test(name,spec,check){const result=await fixture(spec);results.push({name,pass:!!check(result),result});}
 for(const line of actual)await test('actual reason: '+line.match(/× (\S+)/)[1],{submit:'legacy',route:line.match(/× (\S+)/)[1]},r=>fence(r)&&only(r,'brain_submit_audit')===1);
 await test('typed fence refusal, no legacy wording',{submit:'category'},r=>fence(r)&&only(r,'brain_submit_audit')===1);
 await test('valid current lease, exact evidence validation repair remains',{submit:'validation'},r=>r.ok&&only(r,'brain_submit_audit')===2&&r.io.length===2);
 await test('non-fence missing claim still follows existing repair',{submit:'notfound'},r=>r.ok&&only(r,'brain_submit_audit')===2&&r.io.length===2);
 await test('confirmed heartbeat fence before IO, standing',{standing:true,beforeIo:true,sourceAfterBeat:true,beat:'lost'},r=>fence(r,0)&&r.io.length===0&&only(r,'brain_submit_claims')===0);
 await test('confirmed heartbeat missing target before ordinary model',{beforeIo:true,beat:'notfound'},r=>fence(r,0)&&r.io.length===0);
 await test('expired-generation callback while prior model is in flight; do not re-ask',{standing:true,duringModel:true,beat:'lost'},r=>fence(r,1)&&only(r,'brain_submit_claims')===0);
 await test('confirmed loss while grant read awaited, no physical request',{standing:true,duringGrant:true,beat:'lost'},r=>fence(r,0));
 await test('uncertain heartbeat failure is not confirmed loss',{standing:true,beforeIo:true,sourceAfterBeat:true,beat:'transient'},r=>r.ok&&r.io.length===3&&only(r,'brain_submit_claims')===1);
 await test('confirmed committed success wins over late heartbeat refusal',{submit:'completedRace',beat:'lost'},r=>r.ok&&r.events[0]?.outcome==='SUBMITTED'&&r.io.length===1);
 await test('definite indexed fence must not trigger claim-drop retries',{standing:true,claimList:true,submit:'indexedFence'},r=>fence(r)&&only(r,'brain_submit_claims')===1&&r.events[0].usage.modelCallsAvoided===0);
 await test('genuine indexed invalid claim still drops only refused claim',{standing:true,claimList:true,submit:'dropOne'},r=>r.ok&&only(r,'brain_submit_claims')===2&&r.io.length===1&&r.events[0].usage.modelCallsAvoided===1);
 await test('normal success control',{standing:true},r=>r.ok&&r.events[0]?.outcome==='SUBMITTED'&&r.io.length===1);
 const output={sourceBlob:blob(source),observationSha256:sha(raw),actualHistoricalReportedRefusals:25,currentElapsedSeconds:(Date.parse(obs.current.sampledAt)-Date.parse(obs.current.roundOpened))/1000,results,passed:results.filter(x=>x.pass).length,total:results.length};
 console.log(JSON.stringify(output,null,2));if(output.passed!==output.total)process.exitCode=1;
})().catch(e=>{console.error(e);process.exitCode=2});
