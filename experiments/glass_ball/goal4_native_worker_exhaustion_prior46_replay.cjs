'use strict';
// Exact native openEvaluator source with real Node worker_threads and a controlled
// no-data worker body that injects clean exit, hang, error and normal responses.
// Historical workflow is a timing anchor, not proof an exit caused that timeout.
const fs=require('node:fs'),crypto=require('node:crypto'),assert=require('node:assert/strict'),ts=require('typescript'),{Worker:RealWorker}=require('node:worker_threads');
const [file,trace,mode]=process.argv.slice(2);assert.equal(crypto.createHash('sha256').update(fs.readFileSync(trace)).digest('hex'),'f8fe1d7e684c199b5e308519dbb522842297fdbf3844e806f6977e0f184e1849');
const source=fs.readFileSync(file,'utf8'),ast=ts.createSourceFile(file,source,ts.ScriptTarget.Latest,true);assert.equal(ast.parseDiagnostics.length,0);
const names=['NO_THREAD','POOL_CLOSED','openEvaluator','BOOT_TIMEOUT_MS','nextTimingPoolId','newEvaluatorTiming','timingSnapshot','EvaluationThreadFault','NoEvaluationThread'];const st=ast.statements.filter(s=>((ts.isFunctionDeclaration(s)||ts.isClassDeclaration(s))&&names.includes(s.name?.text))||(ts.isVariableStatement(s)&&s.declarationList.declarations.some(d=>names.includes(d.name.getText(ast)))));
let code=st.map(s=>s.getText(ast).replace(/^export /,'')).join('\n').replace("new URL('./evaluator-boot.mjs', import.meta.url)","'controlled-worker'");
const compiled=ts.transpileModule(code+'\nreturn openEvaluator;',{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});assert.equal(compiled.diagnostics.length,0);
const pause=ms=>new Promise(r=>setTimeout(r,ms));
const deadline=(p,ms=1500)=>{let timer;return Promise.race([p,new Promise((_,r)=>{timer=setTimeout(()=>r(new Error('TEST_DEADLINE')),ms)})]).finally(()=>clearTimeout(timer));};
function setup(opts={}){
 let spawned=0,terminated=0,inline=0;const jobTimers=new Set(),all=[];
 class Worker extends RealWorker{
  constructor(){const n=++spawned;if(opts.failSpawnAt===n)throw Error('controlled startup failure');
   super(`const {parentPort,workerData}=require('node:worker_threads');
   if(workerData.idleExit)setTimeout(()=>process.exit(0),10);
   parentPort.on('message',m=>{
    if(m.input?.kind==='exit'&&workerData.n===1)process.exit(0);
    if(m.input?.kind==='hang'||m.job?.kind==='hang')return;
    if(m.input?.kind==='error')return parentPort.postMessage({id:m.id,ok:false,message:'controlled evaluation error'});
    parentPort.postMessage({id:m.id,ok:true,result:{value:m.input?.value??null}});
   });
   parentPort.postMessage({kind:'ready'});`,{eval:true,workerData:{n,idleExit:opts.idleExit&&n===1}});all.push(this);}
   terminate(){terminated++;return super.terminate();}
 }
 const set=(fn,ms)=>{const t=setTimeout(()=>{jobTimers.delete(t);fn()},ms);jobTimers.add(t);return t};
 const clear=t=>{clearTimeout(t);jobTimers.delete(t)};
 const open=new Function('Worker','threadsAvailable','inlineEvaluator','EVALUATION_TIMEOUT_MS','EVALUATION_ATTEMPTS','THREAD_FAULT','REPLACEMENT_WINDOW_MS','REPLACEMENTS_PER_WINDOW','CONSTRUCTION_TIMEOUT_MS','DEFAULT_SWEEP_MS','setTimeout','clearTimeout',compiled.outputText)(Worker,()=>1,()=>({evaluate:async()=>{inline++;return {inline:true}},construct:async()=>{inline++;return []},close:async()=>{}}),600,2,/timed out on its thread|its thread failed/,600000,3,600,600,set,clear);
 const pool=open(opts.threads??1,{evaluationTimeoutMs:600});
 return {pool,counts:()=>({spawned,terminated,inline,timers:jobTimers.size}),clean:async()=>{await pool.close();for(const t of jobTimers)clear(t);await Promise.all(all.map(w=>w.terminate().catch(()=>0)));}};
}
const failed=[];
async function test(name,fn,opts){const x=setup(opts);try{await fn(x);console.log('PASS',name,JSON.stringify(x.counts()))}catch(e){failed.push(name);console.log('FAIL',name,e.message,JSON.stringify(x.counts()))}finally{await x.clean()}}
(async()=>{
 await test('normal healthy result and application error do not replace worker',async({pool,counts})=>{assert.deepEqual(await deadline(pool.evaluate({value:42})),{value:42});await assert.rejects(deadline(pool.evaluate({kind:'error'})),/controlled evaluation error/);assert.deepEqual(await deadline(pool.evaluate({value:23})),{value:23});assert.equal(counts().spawned,1);assert.equal(counts().timers,0)});
 await test('actual clean exit while busy: immediate retry on replacement, no 600ms timeout or inline',async({pool,counts})=>{const start=performance.now();assert.deepEqual(await deadline(pool.evaluate({kind:'exit',value:17})),{value:17});const ms=performance.now()-start;console.log('busy exit recovery ms',ms.toFixed(1));assert(ms<550,'exit waited for original 600ms job timer: '+ms.toFixed(1));assert.equal(counts().spawned,2);assert.equal(counts().inline,0);});
 await test('actual clean exit while idle: retires without occupying new request timeout',async({pool,counts})=>{await pause(200);assert.equal(counts().spawned,2);assert.deepEqual(await deadline(pool.evaluate({value:3})),{value:3});assert.equal(counts().inline,0);},{idleExit:true});
 await test('close settles busy and queued callers, rejects later requests and never invokes inline construct',async({pool,counts})=>{
  const a=pool.evaluate({kind:'hang'}),b=pool.construct({kind:'hang'}),c=pool.evaluate({value:1});
  const settled=Promise.allSettled([a,b,c]);await pause(60);await pool.close();const res=await deadline(settled,300);assert(res.every(r=>r.status==='rejected'&&/evaluation pool closed/.test(r.reason.message)));await assert.rejects(deadline(pool.evaluate({value:9}),300),/evaluation pool closed/);await assert.rejects(deadline(pool.construct({kind:'hang'}),300),/evaluation pool closed/);assert.equal(counts().inline,0);assert.equal(counts().timers,0);assert.equal(counts().spawned,1);
 });
 await test('real structured clone failure immediately removes pending timer, worker remains useful',async({pool,counts})=>{await assert.rejects(deadline(pool.evaluate({value:()=>1})),/could not be cloned/);assert.equal(counts().timers,0);assert.deepEqual(await deadline(pool.evaluate({value:4})),{value:4});assert.equal(counts().spawned,1);});
 await test('failed startup after first worker cannot respawn during cleanup; configured fallback unchanged',async({pool,counts})=>{assert.deepEqual(await pool.evaluate({value:7}),{inline:true});await pause(100);assert.equal(counts().spawned,2);},{threads:2,failSpawnAt:2});
 console.log(JSON.stringify({mode,passed:6-failed.length,failed}));if(mode==='red')assert.equal(failed.length,4);else assert.deepEqual(failed,[]);
})().catch(e=>{console.error(e);process.exitCode=1});
