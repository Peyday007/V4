'use strict';
const fs=require('node:fs'),crypto=require('node:crypto'),assert=require('node:assert/strict'),ts=require('typescript'),{Worker:RealWorker}=require('node:worker_threads');
const [file,trace,mode]=process.argv.slice(2);
assert.equal(crypto.createHash('sha256').update(fs.readFileSync(trace)).digest('hex'),'bf70107eee0b79d93827318761d597b58c280f581b5f6e592e0658ee214b4ea4');
const source=fs.readFileSync(file,'utf8'),ast=ts.createSourceFile(file,source,ts.ScriptTarget.Latest,true);assert.equal(ast.parseDiagnostics.length,0);
const names=['NO_THREAD','POOL_CLOSED','openEvaluator','BOOT_TIMEOUT_MS','nextTimingPoolId','newEvaluatorTiming','timingSnapshot','EvaluationThreadFault','EvaluationThreadTimeout','NoEvaluationThread'];
const st=ast.statements.filter(s=>((ts.isFunctionDeclaration(s)||ts.isClassDeclaration(s))&&names.includes(s.name?.text))||(ts.isVariableStatement(s)&&s.declarationList.declarations.some(d=>names.includes(d.name.getText(ast)))));
let code=st.map(s=>s.getText(ast).replace(/^export /,'')).join('\n').replace("new URL('./evaluator-boot.mjs', import.meta.url)","'controlled-worker'");
const compiled=ts.transpileModule(code+'\nreturn openEvaluator;',{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});assert.equal(compiled.diagnostics.length,0);
const pause=ms=>new Promise(r=>setTimeout(r,ms));const deadline=(p,ms=2400)=>{let timer;return Promise.race([p,new Promise((_,r)=>{timer=setTimeout(()=>r(new Error('TEST_DEADLINE')),ms)})]).finally(()=>clearTimeout(timer));};
function setup(opts={}){
 let spawned=0,terminated=0,inline=0;const jobTimers=new Set(),all=[];
 class Worker extends RealWorker {
 constructor(){const n=++spawned;if(opts.failSpawnAll||opts.failSpawnAt===n||(Array.isArray(opts.failSpawnAt)&&opts.failSpawnAt.includes(n)))throw Error('controlled startup failure');
 super(`const {parentPort,workerData}=require('node:worker_threads');
 const init=()=>{
   if(workerData.noReady){setInterval(()=>{},1000);return;}
   if(workerData.idleExit)setTimeout(()=>process.exit(0),15);
   parentPort.on('message',async m=>{
     if((m.input?.kind==='exit'||m.job?.kind==='exit')&&workerData.n===1)process.exit(0);
     if(m.input?.kind==='hang'||m.job?.kind==='hang')return;
     const start=performance.now(), delay=m.input?.delay??m.job?.delay??0;
     if(delay)await new Promise(r=>setTimeout(r,delay));
     if(m.input?.kind==='error'||m.job?.kind==='error')return parentPort.postMessage({id:m.id,ok:false,message:m.input?.message??m.job?.message??'controlled evaluation error',workMs:performance.now()-start});
     parentPort.postMessage({id:m.id,ok:true,result:{value:m.input?.value??m.job?.value??null,...(m.kind==='construct'?{plan:m.plan??null}:{})},workMs:performance.now()-start});
   });
   parentPort.postMessage({kind:'ready'});
   if(workerData.duplicateReady)parentPort.postMessage({kind:'ready'});
 };
 setTimeout(init,workerData.bootDelay);`,{eval:true,workerData:{n,bootDelay:opts.bootDelay??0,noReady:opts.noReady===true||opts.firstNoReady&&n===1,idleExit:opts.idleExit&&n===1,duplicateReady:opts.duplicateReady}});all.push(this);}
 terminate(){terminated++;return super.terminate();}
 }
 const set=(fn,ms)=>{const t=setTimeout(()=>{jobTimers.delete(t);fn()},ms);jobTimers.add(t);return t};const clear=t=>{clearTimeout(t);jobTimers.delete(t)};
 const open=new Function('Worker','threadsAvailable','inlineEvaluator','EVALUATION_TIMEOUT_MS','EVALUATION_ATTEMPTS','THREAD_FAULT','REPLACEMENT_WINDOW_MS','REPLACEMENTS_PER_WINDOW','CONSTRUCTION_TIMEOUT_MS','DEFAULT_SWEEP_MS','setTimeout','clearTimeout',compiled.outputText)(Worker,()=>1,()=>({evaluate:async()=>{inline++;return {inline:true}},construct:async(job,plan)=>{inline++;return {inline:true,job,plan}},close:async()=>{}}),opts.evalMs??180,2,/timed out on its thread|its thread failed/,600000,3,600,600,set,clear);
 const pool=open(opts.threads??1,{evaluationTimeoutMs:opts.evalMs??180,bootTimeoutMs:opts.bootMs??600});
 return {pool,counts:()=>({spawned,terminated,inline,timers:jobTimers.size}),clean:async()=>{await pool.close();for(const t of jobTimers)clear(t);await Promise.all(all.map(w=>w.terminate().catch(()=>0)));}};
}
let passed=0;const failed=[],receipts=[];
async function test(name,fn,opts){const x=setup(opts);try{await fn(x);passed++;console.log('PASS',name)}catch(e){failed.push(name);console.log('FAIL',name,e.message)}finally{const snap=x.pool.timings?.();receipts.push({name,counts:x.counts(),timing:snap??null});await x.clean()}}
(async()=>{
 await test('cold boot longer than evaluation timeout still runs exact job once after readiness',async({pool,counts})=>{const start=performance.now();assert.deepEqual(await deadline(pool.evaluate({value:42})),{value:42});assert.equal(counts().spawned,1);assert.equal(counts().inline,0);assert(performance.now()-start>=250);const t=pool.timings();assert.equal(t.boot.ready,1);assert.equal(t.kinds.evaluate.dispatches,1);assert(t.kinds.evaluate.queueWaitMs>=250);assert(t.kinds.evaluate.serviceWallMs<180);},{bootDelay:280,evalMs:180});
 await test('two queued jobs report separate queue wait and worker wall, no extra computation',async({pool,counts})=>{const a=pool.evaluate({value:1,delay:80}),b=pool.evaluate({value:2,delay:20});assert.deepEqual(await deadline(Promise.all([a,b])),[{value:1},{value:2}]);const t=pool.timings();assert.equal(t.kinds.evaluate.attempts,2);assert.equal(t.kinds.evaluate.dispatches,2);assert.equal(t.kinds.evaluate.completed,2);assert.equal(t.kinds.evaluate.workerReports,2);assert(t.kinds.evaluate.workerWorkWallMs>=90);assert(t.kinds.evaluate.serviceWallMs>=t.kinds.evaluate.workerWorkWallMs-3);assert(t.kinds.evaluate.queueWaitMs>=70);assert.equal(counts().spawned,1);},{evalMs:500});
 await test('boot failure is bounded separately from evaluation timeout and reuses replacement',async({pool,counts})=>{assert.deepEqual(await deadline(pool.evaluate({value:17})),{value:17});const t=pool.timings();assert.equal(t.boot.timedOut,1);assert.equal(t.boot.ready,1);assert.equal(t.kinds.evaluate.dispatches,1);assert.equal(t.kinds.evaluate.timeouts,0);assert.equal(counts().spawned,2);assert.equal(counts().inline,0);},{firstNoReady:true,bootMs:250,evalMs:500});
 await test('duplicate ready does not let two jobs occupy same worker',async({pool})=>{const a=pool.evaluate({value:10,delay:75}),b=pool.evaluate({value:20,delay:10});assert.deepEqual(await deadline(Promise.all([a,b])),[{value:10},{value:20}]);const t=pool.timings();assert.equal(t.boot.ready,1);assert.equal(t.kinds.evaluate.dispatches,2);assert(t.kinds.evaluate.queueWaitMs>=70);},{duplicateReady:true,evalMs:500});
 await test('close during boot rejects queued work, clears boot timers, no replacement/inline',async({pool,counts})=>{const a=pool.evaluate({value:3}),b=pool.construct({value:2});const settled=Promise.allSettled([a,b]);await pause(30);await pool.close();assert((await deadline(settled)).every(x=>x.status==='rejected'&&/pool closed/.test(x.reason.message)));assert.equal(counts().timers,0);assert.equal(counts().spawned,1);assert.equal(counts().inline,0);},{bootDelay:400,bootMs:800,evalMs:500});
 await test('all stalled boot attempts exhaust bounded startup budget and use only existing inline fallback',async({pool,counts})=>{assert.deepEqual(await deadline(pool.evaluate({value:3})),{inline:true});const t=pool.timings();assert.equal(t.boot.timedOut,4);assert.equal(t.boot.ready,0);assert.equal(t.kinds.evaluate.dispatches,0);assert.equal(t.kinds.evaluate.noThread,1);assert.equal(t.kinds.evaluate.inlineCalls,1);assert.equal(counts().spawned,4);assert.equal(counts().inline,1);assert.equal(counts().timers,0);},{noReady:true,bootMs:120,evalMs:180});
 await test('per-kind counters separate app error, thread timeout, clone rejection and successful work',async({pool,counts})=>{await deadline(pool.evaluate({value:1}));await assert.rejects(deadline(pool.evaluate({kind:'error'})),/controlled evaluation error/);await assert.rejects(deadline(pool.evaluate({value:()=>1})),/could not be cloned/);assert.deepEqual(await deadline(pool.revision({value:9})),{value:9});await assert.rejects(deadline(pool.evaluate({kind:'hang'})),/abandoned/);const t=pool.timings();assert.equal(t.kinds.evaluate.completed,1);assert.equal(t.kinds.evaluate.applicationErrors,1);assert.equal(t.kinds.evaluate.cloneErrors,1);assert.equal(t.kinds.evaluate.timeouts,2);assert.equal(t.kinds.revision.completed,1);assert.equal(t.kinds.evaluate.workerReports,2);assert.equal(counts().inline,0);},{evalMs:140,bootMs:600});
 await test('real failed worker with impossible replacement never retries its job inline; later jobs also fail closed',async({pool,counts})=>{
   await assert.rejects(deadline(pool.evaluate({kind:'exit',value:3})),/no evaluation thread is running/);
   await assert.rejects(deadline(pool.evaluate({value:4})),/no evaluation thread is running/);
   const t=pool.timings();assert.equal(t.kinds.evaluate.dispatches,1);assert.equal(t.kinds.evaluate.threadFaults,1);assert.equal(t.kinds.evaluate.noThread,2);assert.equal(counts().inline,0);assert.equal(counts().spawned,2);
 },{failSpawnAt:2,evalMs:500});
 await test('worker application timeout-shaped message does not trigger transport retries or replacement',async({pool,counts})=>{
   await assert.rejects(deadline(pool.evaluate({kind:'error',message:'timed out on its thread'})),/timed out on its thread/);
   assert.deepEqual(await deadline(pool.evaluate({value:44})),{value:44});
   const t=pool.timings();assert.equal(t.kinds.evaluate.applicationErrors,1);assert.equal(t.kinds.evaluate.dispatches,2);assert.equal(t.kinds.evaluate.threadFaults,0);assert.equal(counts().spawned,1);assert.equal(counts().inline,0);
 },{evalMs:500});
 await test('worker application no-thread-shaped message is not an inline permission',async({pool,counts})=>{
   await assert.rejects(deadline(pool.evaluate({kind:'error',message:'no evaluation thread is running'})),/no evaluation thread is running/);
   assert.deepEqual(await deadline(pool.evaluate({value:45})),{value:45});
   const t=pool.timings();assert.equal(t.kinds.evaluate.applicationErrors,1);assert.equal(t.kinds.evaluate.noThread,0);assert.equal(t.kinds.evaluate.dispatches,2);assert.equal(counts().spawned,1);assert.equal(counts().inline,0);
 },{evalMs:500});
 await test('genuine dispatched thread fault retries once on healthy replacement',async({pool,counts})=>{
   assert.deepEqual(await deadline(pool.evaluate({kind:'exit',value:46})),{value:46});
   const t=pool.timings();assert.equal(t.kinds.evaluate.threadFaults,1);assert.equal(t.kinds.evaluate.dispatches,2);assert.equal(t.kinds.evaluate.completed,1);assert.equal(counts().spawned,2);assert.equal(counts().inline,0);
 },{evalMs:500});
 
 await test('construct success preserves exact job/parent composition plan',async({pool,counts})=>{
   const plan=[{stored:true,key:'g'}];assert.deepEqual(await deadline(pool.construct({value:4},plan)),{value:4,plan});
   const t=pool.timings();assert.equal(t.kinds.construct.dispatches,1);assert.equal(t.kinds.construct.completed,1);assert.equal(counts().inline,0);
 },{evalMs:500});
 await test('construct worker application error is not hidden by rerunning inline',async({pool,counts})=>{
   await assert.rejects(deadline(pool.construct({kind:'error',message:'controlled invalid construction'})),/controlled invalid construction/);
   assert.deepEqual(await deadline(pool.construct({value:5})),{value:5,plan:null});
   const t=pool.timings();assert.equal(t.kinds.construct.applicationErrors,1);assert.equal(t.kinds.construct.dispatches,2);assert.equal(counts().spawned,1);assert.equal(counts().inline,0);
 },{evalMs:500});
 await test('construct fake no-thread application error cannot grant inline',async({pool,counts})=>{
   await assert.rejects(deadline(pool.construct({kind:'error',message:'no evaluation thread is running'})),/no evaluation thread is running/);
   assert.deepEqual(await deadline(pool.construct({value:6})),{value:6,plan:null});
   const t=pool.timings();assert.equal(t.kinds.construct.applicationErrors,1);assert.equal(t.kinds.construct.noThread,0);assert.equal(counts().inline,0);
 },{evalMs:500});
 await test('construct clone error never recomputes on main loop; next valid job still works',async({pool,counts})=>{
   await assert.rejects(deadline(pool.construct({value:()=>1})),/could not be cloned/);
   assert.deepEqual(await deadline(pool.construct({value:7})),{value:7,plan:null});assert.equal(pool.timings().kinds.construct.cloneErrors,1);assert.equal(counts().inline,0);assert.equal(counts().spawned,1);
 },{evalMs:500});
 await test('construct timeout retires slow thread without redoing heavy computation inline or retry',async({pool,counts})=>{
   await assert.rejects(deadline(pool.construct({kind:'hang'})),/construction abandoned: timed out/);
   const t=pool.timings();assert.equal(t.kinds.construct.timeouts,1);assert.equal(t.kinds.construct.dispatches,1);assert.equal(counts().inline,0);
   assert.deepEqual(await deadline(pool.construct({value:8})),{value:8,plan:null});
 },{evalMs:500});
 await test('construct true crash can recover once on healthy replacement, with exact plan',async({pool,counts})=>{
   const plan=[{stored:false,key:'a'}];assert.deepEqual(await deadline(pool.construct({kind:'exit',value:9},plan)),{value:9,plan});
   const t=pool.timings();assert.equal(t.kinds.construct.threadFaults,1);assert.equal(t.kinds.construct.dispatches,2);assert.equal(t.kinds.construct.completed,1);assert.equal(counts().inline,0);
 },{evalMs:500});
 await test('construct ready-pool exhaustion fails closed both dispatched and next requests',async({pool,counts})=>{
   await assert.rejects(deadline(pool.construct({kind:'exit',value:10})),/no evaluation thread is running/);
   await assert.rejects(deadline(pool.construct({value:11})),/no evaluation thread is running/);
   assert.equal(counts().inline,0);const t=pool.timings();assert.equal(t.kinds.construct.dispatches,1);assert.equal(t.kinds.construct.noThread,2);
 },{failSpawnAt:2,evalMs:500});
 await test('construct cold all-stalled boot retains bounded documented inline with exact input',async({pool,counts})=>{
   const plan=[{key:'b'}];assert.deepEqual(await deadline(pool.construct({value:12},plan)),{inline:true,job:{value:12},plan});
   const t=pool.timings();assert.equal(t.boot.ready,0);assert.equal(t.boot.timedOut,4);assert.equal(t.kinds.construct.dispatches,0);assert.equal(t.kinds.construct.inlineCalls,1);assert.equal(counts().inline,1);
 },{noReady:true,bootMs:120,evalMs:500});

 await test('first synchronous spawn failure preserves second configured worker',async({pool,counts})=>{
   assert.deepEqual(await deadline(pool.evaluate({value:13})),{value:13});
   assert.deepEqual(await deadline(pool.construct({value:14},[{key:'x'}])),{value:14,plan:[{key:'x'}]});
   const t=pool.timings();assert.equal(t.boot.spawnFailed,1);assert.equal(t.boot.spawned,1);assert.equal(t.boot.ready,1);assert.equal(counts().spawned,2);assert.equal(counts().inline,0);
 },{threads:2,failSpawnAt:1,evalMs:500});
 await test('later synchronous spawn failure retains already-starting worker and no termination',async({pool,counts})=>{
   assert.deepEqual(await deadline(pool.construct({value:15})),{value:15,plan:null});
   const t=pool.timings();assert.equal(t.boot.spawnFailed,1);assert.equal(t.boot.ready,1);assert.equal(counts().terminated,0);assert.equal(counts().inline,0);assert.equal(counts().spawned,2);
 },{threads:2,failSpawnAt:2,evalMs:500});
 await test('multi-slot startup failures are bounded and one healthy slot still serves both jobs',async({pool,counts})=>{
   const jobs=await deadline(Promise.all([pool.evaluate({value:16}),pool.construct({value:17})]));
   assert.deepEqual(jobs,[{value:16},{value:17,plan:null}]);
   const t=pool.timings();assert.equal(t.boot.spawnFailed,2);assert.equal(t.boot.spawned,1);assert.equal(t.boot.ready,1);assert.equal(counts().spawned,3);assert.equal(counts().inline,0);
 },{threads:3,failSpawnAt:[1,3],evalMs:500});
 await test('all synchronous launch failures retain existing inline behavior with provenance and no extra attempts',async({pool,counts})=>{
   assert.deepEqual(await deadline(pool.evaluate({value:18})),{inline:true});
   assert.deepEqual(await deadline(pool.construct({value:19},[{key:'z'}])),{inline:true,job:{value:19},plan:[{key:'z'}]});
   const t=pool.timings?.();assert(t);assert.equal(t.boot.spawnFailed,2);assert.equal(t.boot.ready,0);assert.equal(t.kinds.evaluate.inlineCalls,1);assert.equal(t.kinds.construct.inlineCalls,1);assert.equal(counts().spawned,2);assert.equal(counts().inline,2);
 },{threads:2,failSpawnAll:true});
 await test('explicit zero-thread inline configuration stays unchanged',async({pool,counts})=>{
   assert.deepEqual(await deadline(pool.evaluate({value:20})),{inline:true});assert.equal(counts().spawned,0);assert.equal(counts().inline,1);
 },{threads:0});
 console.log(JSON.stringify({mode,passed,failed,receipts}));if(mode==='red')assert.equal(failed.length,4);else assert.deepEqual(failed,[]);
})().catch(e=>{console.error(e);process.exitCode=1});
