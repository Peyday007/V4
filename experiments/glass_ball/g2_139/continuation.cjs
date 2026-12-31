const fs=require('node:fs'),ts=require('typescript'),crypto=require('node:crypto'),assert=require('node:assert/strict');
const p=process.argv[2]+'/server/services/planning/sessionPlanning.ts';
const src=ts.createSourceFile(p,fs.readFileSync(p,'utf8'),ts.ScriptTarget.Latest,true);
const get=name=>src.statements.find(s=>s.name?.text===name)?.getText(src).replace(/^export\s+/,'').replaceAll('import(','mockImport(')||'';
const f=src.statements.find(s=>s.name?.text==='planningContinuation');
const lines=f.body.statements;
const start=lines.findIndex(s=>s.getText(src).startsWith('const staleCheck ='));
const finish=lines.findIndex(s=>s.getText(src).startsWith('const stopPoint ='));
const authority=lines.findIndex(s=>s.getText(src).startsWith('let authority'));
const pending=lines.findIndex(s=>s.getText(src).startsWith('const pending:'));
const fact=lines.find(s=>s.getText(src).startsWith('const facts:'));
const stale=fact.declarationList.declarations[0].initializer.properties.find(p=>p.name?.getText(src)==='stale').initializer.getText(src);
const extract=[...lines.slice(start,finish+1),...lines.slice(pending,authority+2)].map(s=>s.getText(src)).join('\n').replaceAll('import(','mockImport(');
const body=[get('activeIndependentReviews'), get('reviewCheckProblem'), get('checkedIndependentReviews'), 'async function replay(state,open,items){const current=state.current,goalId="g",projectId="p",authorPrincipal=principalOf(current.author.id),refusedKeys=new Set(),refusedOnCurrent=null;'+extract+'\nreturn {reviewed,judged,reviewPending,authority,stale:'+stale+'};}'].join('\n');
const js=ts.transpileModule(body,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});assert.equal(js.diagnostics.length,0);
let calls=0;
const deps={principalOf:s=>s.split('/')[0],sameExecutor:(a,b)=>a.id.split('/')[0]===b.id.split('/')[0],PLAN_REVIEW_WORK:'review',PLAN_VERIFY_WORK:'verify',reviewCorrelation:()=>'',reviewHoldOf:async()=>null,instructionDefects:()=>null,AUTHORITY_ACTION:{SPEND:'control'},mockImport:async()=>({BRAIN_PRINCIPAL:'brain',actionContext:()=>({}),checkCommercialAuthority:async()=>{calls++;return {ok:true}}}),sha256:s=>crypto.createHash('sha256').update(s).digest('hex'),canonicalJson:JSON.stringify};
const replay=new Function(...Object.keys(deps),js.outputText+';return replay;')(...Object.values(deps));
const author={id:'a/s'},rev={revisionId:'r',digest:'d',contractDigest:'c',author,ownerAction:{kind:'SPEND',gap:'controlled'}},check={revisionId:'r',digest:'d',contractDigest:'c',checkId:'new',checkedAt:'2026-12-20T12:00:00Z',problems:[],basis:{evidence:'control'},brain:{completed:true,financial:{status:'ACCEPTED'}}},pass={revisionId:'r',revisionDigest:'d',author,reviewer:{id:'b/s'},verdict:'PASS',checkId:'new',at:'2026-12-20T12:01:00Z'},base={current:rev,currentCheck:check,contract:{digest:'c',terms:{targetCents:100}},reviews:[pass],staleCheckBecause:[],staleFinal:null};
let ok=0,bad=0;async function test(name,a){try{calls=0;await a();console.log('PASS',name);ok++}catch(e){console.log('FAIL',name,e.message);bad++}}
(async()=>{
await test('exact current independent PASS keeps current authority assessment',async()=>{let x=await replay(base,[],[]);assert(x.reviewed);assert(x.authority?.granted);assert.equal(calls,1);assert.equal(x.stale,null)});
await test('unbound old PASS does not produce reviewed/authority and yields stale correction',async()=>{let x=await replay({...base,reviews:[{...pass,checkId:'old'}]},[],[]);assert(!x.reviewed);assert.equal(x.authority,null);assert.equal(calls,0);assert(x.stale.because[0].includes('exact latest saved check'))});
await test('G3 stale checked basis takes precedence even with a new exact PASS; no authority',async()=>{const x=await replay({...base,staleCheckBecause:['evidence changed'],staleCheckBasisDigest:'digest-A'},[],[]);assert(!x.reviewed);assert.equal(x.authority,null);assert.equal(calls,0);assert.equal(x.stale.basisDigest,'digest-A')});
await test('G3 stale prior publication retains digest and precedence; no authority',async()=>{const x=await replay({...base,staleFinal:{revisionId:'r'},staleBecause:['published basis changed'],staleFinalBasisDigest:'digest-B'},[],[]);assert(!x.reviewed);assert.equal(x.authority,null);assert.equal(calls,0);assert.equal(x.stale.basisDigest,'digest-B')});
console.log(JSON.stringify({pass:ok,fail:bad}));if(bad)process.exitCode=1;
})().catch(e=>{console.error(e);process.exitCode=2});
