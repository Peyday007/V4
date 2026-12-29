'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),ts=require('typescript'),crypto=require('node:crypto'),{Worker}=require('node:worker_threads');
const [root,propertiesPath,tracePath,mode]=process.argv.slice(2);
const read=p=>fs.readFileSync(p,'utf8');
const native=read(root+'/server/services/cash/construct.ts'),pool=read(root+'/server/services/goals/reasoning/evaluatorPool.ts'),worker=read(root+'/server/services/goals/reasoning/evaluatorWorker.ts'),props=read(propertiesPath),trace=read(tracePath);
assert.equal(crypto.createHash('sha256').update(trace).digest('hex'),'50e5759664abf9afcc83a756eaebcf6bfecceccc737472a879fcebd2b3db1d95');
assert.equal(crypto.createHash('sha1').update('blob '+Buffer.byteLength(props)+'\0').update(props).digest('hex'),'05da5acff639b9e1181a9548cf209772f75b98f0');
const ast=(name,t)=>{const x=ts.createSourceFile(name,t,ts.ScriptTarget.Latest,true);assert.equal(x.parseDiagnostics.length,0);return x};
const get=(tree,name)=>{const x=tree.statements.find(s=>ts.isFunctionDeclaration(s)&&s.name?.text===name);assert(x,name);return x.getText(tree).replace(/^export /,'')};
const transpile=s=>{const t=ts.transpileModule(s.replace(/await import\(/g,'await readModule('),{fileName:'slice.ts',compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});assert.equal(t.diagnostics.length,0,t.diagnostics.map(d=>d.messageText).join(';'));return t.outputText};
const n=ast('construct.ts',native), p=ast('props.ts',props), w=ast('worker.ts',worker), poolAST=ast('pool.ts',pool);
const hasAttach=n.statements.some(s=>ts.isFunctionDeclaration(s)&&s.name?.text==='attachCompositionReuse');
const cp=get(n,'compositionPlan').replace('function compositionPlan(','function nativeCompositionPlan('), digest=get(n,'digestOf').replace('function digestOf(','function nativeDigestOf(');
const version=n.statements.find(s=>ts.isVariableStatement(s)&&s.declarationList.declarations.some(d=>d.name.getText(n)==='COMPOSITION_VERSION')).getText(n).replace(/^export /,'');
const helper=transpile([get(p,'designKey'),version,digest,cp,hasAttach?get(n,'attachCompositionReuse'):'',get(n,'reuseFor')].join('\n'));
const parentTx=native.slice(native.indexOf('  const selection = selectCandidates(job);',native.indexOf('export async function constructArrangements')),native.indexOf('  // The goal\'s leaders are marked',native.indexOf('export async function constructArrangements')));
assert(parentTx.includes('evaluator.construct'));
const parent=transpile('async function parent(job,reusable) {\n'+parentTx+'\nreturn ranked;\n}\nreturn parent;');
const handler=w.statements.find(s=>ts.isExpressionStatement(s)&&s.getText(w).startsWith("parentPort!.on('message'"));assert(handler);
const workerHandler=transpile(handler.getText(w));
const methodCandidates=[];
function visit(x){if(ts.isPropertyAssignment(x)&&x.name.getText(poolAST)==='construct'&&ts.isArrowFunction(x.initializer))methodCandidates.push(x.initializer.getText(poolAST));ts.forEachChild(x,visit)}visit(poolAST);
assert.equal(methodCandidates.length,2);
const poolDispatch=transpile('return '+methodCandidates.find(x=>x.includes('onThread')));
const sharedDispatch=transpile('return '+methodCandidates.find(x=>x.includes('s.evaluator')));
const composeDecl=n.statements.find(s=>ts.isFunctionDeclaration(s)&&s.name?.text==='composeConstruction');
const defaultPlan=composeDecl.parameters[2].initializer.getText(n);
assert.equal(defaultPlan,'compositionPlan(job)');
// Exact library/identity functions and exact parent, shared pool forwarding and worker
// message handler. Only candidate enumeration, IO and expensive numerical composition
// are controlled stand-ins; no market facts or private arrangements are reconstructed.
const support=`
const counters={selections:0,plans:0,digests:0};
const selectCandidates=job=>{counters.selections++;return {selected:job.controlledSelected,considered:job.controlledSelected.length}};
function digestOf(x){counters.digests++;return nativeDigestOf(x)}
function compositionPlan(job,selection){counters.plans++;return nativeCompositionPlan(job,selection)}
const {createHash}=require('node:crypto');
${helper}
const composeConstruction=async (job,yieldEveryMs=null,plan=${defaultPlan})=>plan.map(s=>({ref:s.one.demand.ref,under:s.under,stored:s.stored?.key??null}));
`;
const workerCode=`const {parentPort}=require('node:worker_threads'); ${support}
const readModule=async()=>({composeConstruction:async (...args)=>({rows:await composeConstruction(...args),counts:{...counters}})});
${workerHandler}
parentPort.postMessage({kind:'ready'});
`;
const t0=performance.now();
const workerThread=new Worker(workerCode,{eval:true});
let next=0,pend=new Map();
const ready=new Promise((resolve,reject)=>{workerThread.on('message',msg=>{if(msg.kind==='ready')resolve();else{const x=pend.get(msg.id);pend.delete(msg.id);if(x)msg.ok?x.resolve(msg.result):x.reject(Error(msg.message))}});workerThread.on('error',reject)});
const dispatch=async msg=>{await ready;return new Promise((resolve,reject)=>{let id=++next;pend.set(id,{resolve,reject});workerThread.postMessage({...msg,id})})};
function fixture(key,count){
 const selected=Array.from({length:count},(_,i)=>{const demand={ref:key+':'+i,name:'controlled buyer '+i,path:key+'>'+i,claimId:i%3===0?'fixture-claim-'+i:null}, design={base:'BROKER',funding:'ON_DELIVERY',aggregation:'SINGLE',repeat:'ONE_OFF'};return {design,transfer:i%7===0?{id:'fixture-transfer'}:null,sector:'controlled',demand,need:{ref:'need',name:'controlled work'},supply:i%3?null:{ref:'supplier'},related:[{id:key}]}});
 return {controlledSelected:selected,priced:[],tiedUp:[],input:{currency:'USD',daysLeft:30},limits:{remainingCents:100000},targets:['LOW_CAPITAL'],exclusions:[],now:new Date('2026-12-28T12:00:00Z'),reuse:[]};
}
function rowsFor(plan,policy){
 const reuse=new Map(),stored=new Map();
 for(let i=0;i<plan.length;i++){
  if(policy==='none'||policy==='mixed'&&i%3===0)continue;
  const s=plan[i],id='r'+i;reuse.set(s.under,id);
  stored.set(id,{pathId:id,design:{arrangement:{key:id,composedUnder:policy==='mixed'&&i%11===0?'stale':s.under,...(policy==='mixed'&&i%17===0?{leverage:{}}:{})}}});
 }
 return {reuse,stored};
}
const factory=new Function('require','readModule','trace','sharedEvaluator','INLINE_COMPOSITIONS','MAX_REVERSE','YIELD_EVERY_MS',support+'\n'+parent.replace(/return parent;\s*$/,'')+'\nreturn {parent,compositionPlan,counters,composeConstruction};');
let workerPrevious={selections:0,plans:0,digests:0};
async function execute(key,count,policy){
 let stored,workerDelta=null;
 const onThread=async(msg,timeout,fallback)=>{const x=await dispatch(msg);workerDelta=Object.fromEntries(Object.keys(workerPrevious).map(k=>[k,x.counts[k]-workerPrevious[k]]));workerPrevious=x.counts;return x.rows};
 const nativeDispatch=new Function('onThread','CONSTRUCTION_TIMEOUT_MS','runInline','inline',poolDispatch)(onThread,1000,()=>{throw Error('unexpected inline')},{});
 const nativeShared=new Function('s','inlineEvaluator',sharedDispatch)({evaluator:{construct:nativeDispatch}},()=>{throw Error('unexpected missing construct')});
 const sharedEvaluator=()=>({construct:nativeShared,close:async()=>{}});
 const readModule=async name=>name.includes('monetization')?{constructedArrangementsByIds:async ids=>ids.map(id=>stored.get(id)).filter(Boolean)}:{sharedEvaluator};
 const job=fixture(key,count);
 const ctx=factory(require,readModule,()=>{},sharedEvaluator,24,4,25);
 const expectedPlan=ctx.compositionPlan(job);
 const rows=rowsFor(expectedPlan,policy);stored=rows.stored;
 const available=new Map([...stored.values()].filter(row=>row.design.arrangement.composedUnder!=='stale').map(row=>[row.design.arrangement.composedUnder,row.design.arrangement]));
 const expected=expectedPlan.map(s=>({ref:s.one.demand.ref,under:s.under,stored:available.get(s.under)&&!available.get(s.under).leverage?available.get(s.under).key:null}));
 Object.keys(ctx.counters).forEach(k=>ctx.counters[k]=0);
 const result=await ctx.parent(job,rows.reuse);
 assert.deepEqual(result,expected);
 const local={...ctx.counters};return {local,thread:workerDelta,output:result};
}
const ids=[...trace.matchAll(/^INTEGRITY (wst_\w+) OK CANDIDATE_ONLY reach (.*)$/gm)].map(m=>m[1]);assert.equal(ids.length,12);
const composed=[...trace.matchAll(/trace construct \+\d+ms \(\d+ms\) composed (\d+)/g)].map(x=>+x[1]);assert.equal(composed.length,13);assert(composed.every(x=>x===404));
const ext=trace.match(/alive (wst_6ab1335417764e8c9286)/);assert(ext);ids.push(ext[1]);
(async()=>{await ready;const runs=[];let failures=[];for(let i=0;i<ids.length;i++){const r=await execute(ids[i],400,'mixed');runs.push({goalId:ids[i],observedComposed:composed[i],local:r.local,thread:r.thread,outputSha:crypto.createHash('sha256').update(JSON.stringify(r.output)).digest('hex')});assert(r.thread);if(r.local.plans!==1||r.thread.plans!==0||r.local.selections!==1||r.thread.selections!==0)failures.push(ids[i]);}
 const inline=await execute('controlled-all-reused',400,'all');assert.equal(inline.thread,null);if(inline.local.plans!==1)failures.push('inline');
 const none=await execute('controlled-none-reused',400,'none');assert(none.thread);if(none.local.plans!==1||none.thread.plans!==0)failures.push('none');
 const direct=await dispatch({kind:'construct',job:fixture('legacy-caller',5)});assert.equal(direct.rows.length,5);assert.equal(direct.counts.plans-workerPrevious.plans,1);assert.equal(direct.counts.selections-workerPrevious.selections,1);
 const total=runs.reduce((o,r)=>{for(const k of ['selections','plans','digests'])o[k]+=(r.local[k]+r.thread[k]);return o},{selections:0,plans:0,digests:0});
 console.log(JSON.stringify({mode,cohorts:runs,failures,totals:total,inline:{local:inline.local,thread:inline.thread},none:{local:none.local,thread:none.thread},legacyDirect:true,wallMs:performance.now()-t0}));
 assert.equal(failures.length,mode==='red'?15:0);
})().catch(e=>{console.error(e);process.exitCode=1}).finally(()=>workerThread.terminate());
