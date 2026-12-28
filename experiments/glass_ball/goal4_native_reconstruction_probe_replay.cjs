'use strict';
// Exact source quant + challenge engine, controlled activity economics on actual trace cohorts.
// No database, model calls, market outcomes or measured production savings claimed.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),assert=require('node:assert/strict'),ts=require('typescript');
const [root,receipt,mode]=process.argv.slice(2); const raw=fs.readFileSync(receipt);
assert.equal(crypto.createHash('sha256').update(raw).digest('hex'),'5d9421c2cf6546d5d43d2b8423cb6c973cc63b35a0bb844b6cbaf890c4939984');
const lines=raw.toString().split('\n');let count=0,ms=null,quant=null;const cohorts=[];
for(const l of lines){let m=l.match(/trace compose \+\d+ms .*shared frontier: (\d+) opening/);if(m) count=+m[1];
m=l.match(/trace plan \+(\d+)ms .*reconstruction$/);if(m)ms=+m[1];m=l.match(/trace compose \+(\d+)ms .*quant portfolio$/);if(m)quant=+m[1];
m=l.match(/^INTEGRITY (\S+) OK (\S+)/);if(m){if(ms!==null)cohorts.push({id:m[1],frontier:count,ms,quant,status:m[2]});ms=null;quant=null;count=0;}}
assert.equal(cohorts.length,12);assert.equal(Math.max(...cohorts.map(x=>x.ms)),111291);
console.log('Actual trace cohorts:',JSON.stringify(cohorts));
const load=p=>fs.readFileSync(path.join(root,p),'utf8');
function compile(s,file){const r=ts.transpileModule(s,{fileName:file,compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});assert.equal(r.diagnostics.length,0,file);return r.outputText}
const counter={eval:0,extend:0,model:0};
function parsed(s,file){const f=ts.createSourceFile(file,s,ts.ScriptTarget.Latest,true);assert.equal(f.parseDiagnostics.length,0);return f}
const cache=new Map();
function native(file){
 if(cache.has(file))return cache.get(file);
 const m={exports:{}};cache.set(file,m.exports);
 let s=load(file);
 if(file==='server/services/quant/portfolio.ts'){
  const f=parsed(s,file);const insert=[];
  for(const [n,k] of [['evaluate','eval'],['evaluateExtending','extend']]){
   const st=f.statements.find(x=>ts.isFunctionDeclaration(x)&&x.name?.text===n);assert(st?.body);insert.push([st.body.getStart(f)+1,'\n__counter.'+k+'++;\n']);
  }
  for(const [at,v] of insert.sort((a,b)=>b[0]-a[0]))s=s.slice(0,at)+v+s.slice(at);
 }
 const req=p=>{
  if(p==='./modelChallenge.ts') return {modelChallengeFor:(...args)=>{counter.model++;return undefined}};
  if(p.startsWith('../../repos/')) return new Proxy({}, {get(){return ()=>{throw Error('database not allowed')}}});
  if(p.startsWith('.'))return native(path.posix.normalize(path.posix.join(path.posix.dirname(file),p)));
  return require(p);
 };
 new Function('require','module','exports','__counter',compile(s,file))(req,m,m.exports,counter);return m.exports;
}
const quantEngine=native('server/services/quant/portfolio.ts');
const goalSource=load('server/services/goals/portfolio.ts');const goalAST=parsed(goalSource,'portfolio.ts');
const engineFn=goalAST.statements.find(s=>ts.isFunctionDeclaration(s)&&s.name?.text==='evaluateGoalPortfolio');
const findDecl=(n,root=engineFn)=>{let found;function visit(x){if(found)return;if(ts.isVariableDeclaration(x)&&x.name.getText(goalAST)===n)found=x;else ts.forEachChild(x,visit)}visit(root);return found};
const probe= findDecl('probe');
const result= findDecl('result');assert(result?.initializer);
const guard=engineFn.body.statements.find(s=>ts.isIfStatement(s)&&s.expression.getText(goalAST).includes('input.reconstructionProbe'));
const measuredIf=engineFn.body.statements.find(s=>ts.isIfStatement(s)&&s.expression.getText(goalAST).includes("measuredRates.applied === 'AS_IS_FLOOR_ONLY'"));assert(measuredIf);
const alternatives=findDecl('alternatives');assert(alternatives);
const reconstruction=load('server/services/goals/reconstruction.ts');
const adapterFn=new Function('input','problem','parameterReach','priced','optimizePortfolio',compile((probe?'const '+probe.getText(goalAST)+';':'const probe=false;')+'\nreturn '+result.initializer.getText(goalAST)+';','probe.ts'));
const floorFn=new Function('input','measuredRates','worlds','evaluateGoalPortfolio',compile((probe?'const '+probe.getText(goalAST)+';':'const probe=false;')+'\n'+measuredIf.getText(goalAST)+'\nreturn measuredRates;','floor.ts'));
const failed=[];function test(n,f){try{f();console.log('PASS',n)}catch(e){failed.push(n);console.log('FAIL',n,String(e.message).split('\n')[0])}}
function run(problem,priced,probe){counter.eval=counter.extend=counter.model=0;const begin=performance.now();const v=adapterFn({causal:false,reconstructionProbe:probe},problem,undefined,priced,quantEngine.optimizePortfolio);return {v,calls:{...counter},ms:performance.now()-begin}}
const profile=(n,which='mixed',seed=199)=>{
 const activities=Array.from({length:n},(_,i)=>({key:'controlled_'+i,label:'controlled '+i,
 cash:Array.from({length:24},(_,j)=>i===0?100+((j+seed)%3)*20:10+(i%7)*3+((j+i+seed)%4)*2),
 days:Array.from({length:24},(_,j)=>(i+j)%9),spend:Array.from({length:24},(_,j)=>1+(i%5)),
 justified:i!==0||which==='all-priced',uses:{outreach:1/n},riskGroup:i%4===0?'same-channel':undefined,capital:i%3,
 sampleSize:25,market:i%6===0?'shared-market':undefined}));
 const priced=k=>which==='all-priced'||which==='mixed'&&k!=='controlled_0'&&+k.split('_')[1]%4!==0;
 return {problem:{activities,target:60,deadlineDays:8,startingCapital:10,spendCeiling:60,capacity:{outreach:1},riskCorrelation:{'same-channel':.4},reachOn:'KEPT',fixedCost:3,worlds:24,seed},priced};
};
let saved=0,asks=0,oldCalls=0,newCalls=0,totalOldMs=0,totalNewMs=0;
test('actual 12 goal IDs/timing cohort, controlled variant activity sets preserve best and challenge exactly',()=>{
 for(const [i,c] of cohorts.entries()){
  const {problem,priced}=profile(Math.min(18,Math.max(13,Math.floor(c.frontier/8))), 'mixed',i+199);
  const old=run(problem,priced,false),next=run(problem,priced,true);
  assert.deepEqual(next.v.best,old.v.best,c.id);
  assert.deepEqual(next.v.assurance,old.v.assurance,c.id);
  assert.deepEqual(next.v.ranked,old.v.ranked,c.id);
  assert.equal(next.v.searched,old.v.searched,c.id);
  assert(old.v.bestEligible, 'positive priced alternate control');
  oldCalls+=old.calls.eval+old.calls.extend;newCalls+=next.calls.eval+next.calls.extend;
  asks+=old.calls.model-next.calls.model;totalOldMs+=old.ms;totalNewMs+=next.ms;
  saved+=(old.calls.eval+old.calls.extend)-(next.calls.eval+next.calls.extend);
 }
 console.log(JSON.stringify({oldCalls,newCalls,saved,dueChallengeLookupsAvoided:asks,localOldMs:Math.round(totalOldMs),localNewMs:Math.round(totalNewMs),label:'controlled activity projection, not production'}));
 assert(saved>0,'duplicate eligible-only world evaluations still performed');assert(asks>=0);
});
test('full no-probe, all-priced, all-unpriced, exhaustive and zero-activity controls preserve unrestricted ranking and priced default',()=>{
 for(const [n,which] of [[18,'all-priced'],[15,'all-unpriced'],[6,'mixed'],[0,'mixed']]){
  const {problem,priced}=profile(n,which);
  const full=run(problem,priced,false),partial=run(problem,priced,true);
  assert.deepEqual(partial.v.best,full.v.best);
  assert.deepEqual(partial.v.assurance,full.v.assurance);
  if(n&&which==='all-priced')assert.deepEqual(full.v.bestEligible,full.v.best);
  if(n&&which==='all-unpriced')assert.equal(full.v.bestEligible,null);
  if(n&&which==='mixed')assert(full.v.bestEligible);
  if(n)assert.equal(partial.v.bestEligible,undefined);
 }
});
test('measured record floor retained for full read and forced floor remains a distinct evaluation; no unused repeated floor for probe',()=>{
 let calls=0;
 const evaluate=i=>{calls++;assert(i.forceMeasured);assert.equal(i.causal,false);return {best:{reach:.2,settledP10:1,settledP50:2,settledP90:3}}};
 const mk=()=>({applied:'AS_IS_FLOOR_ONLY'});
 assert.deepEqual(floorFn({causal:false},mk(),900,evaluate).asIs,{reach:.2,settledP10:1,settledP50:2,settledP90:3});assert.equal(calls,1);
 assert.equal(floorFn({causal:false,reconstructionProbe:true},mk(),900,evaluate).asIs,undefined);assert.equal(calls,1);
 assert.equal(floorFn({causal:false,reconstructionProbe:true,forceMeasured:true},mk(),900,evaluate).asIs,undefined);assert.equal(calls,1);
});
test('reconstruction opts in only at variant evaluator and still keeps best/basis, measured robustness and committee checks',()=>{
 assert.match(reconstruction,/causal: false,\s*reconstructionProbe: true,/);
 assert.match(reconstruction,/const b = p.best;/);
 assert.match(reconstruction,/basis: p.basis,/);
 assert.match(reconstruction,/flagsOf\(state, p\)/);
 assert.match(reconstruction,/input.defectsOf\(reading\)/);
 assert.match(reconstruction,/evaluate\(bare, worlds, true, ' @as-is-record'\)/);
 assert(guard);const guardFn=new Function('input',compile(guard.getText(goalAST),'guard.ts'));
 assert.throws(()=>guardFn({reconstructionProbe:true}),/cannot be a full plan/);
 assert.throws(()=>guardFn({reconstructionProbe:true,causal:true}),/cannot be a full plan/);
 assert.doesNotThrow(()=>guardFn({reconstructionProbe:true,causal:false}));
 assert.doesNotThrow(()=>guardFn({causal:true}));
 assert.match(alternatives.getText(goalAST),/probe \? \[\] : result.ranked/);
 assert.match(goalSource,/probe \? \{ reconstructionProbe: true as const \} : \{ pricedBest \}/);
});
test('material adverse, budget and past-deadline controls have identical best, not a newly qualified plan',()=>{
 for(const modify of [
 p=>({...p,startingCapital:0,spendCeiling:0}),
 p=>({...p,deadlineDays:0}),
 p=>({...p,activities:p.activities.map(a=>({...a,justified:false,cash:a.cash.map(()=>0),spend:a.spend.map(()=>50)}))}),
 p=>({...p,capacity:{outreach:0}})]){
  const x=profile(15);const p=modify(x.problem);const full=run(p,x.priced,false),partial=run(p,x.priced,true);
  assert.deepEqual(full.v.best,partial.v.best);assert.deepEqual(full.v.assurance,partial.v.assurance);
  assert.equal(partial.v.assurance?.claimsAtLeast90??false,false);
 }
});
test('controlled supplied challenger PROCEED and REVISE remain primary checks; no new approval',()=>{
 for(const verdict of ['PROCEED','REVISE']){
  const x=profile(15);
  const p={...x.problem,challenge:{modelChallenge:{verdict,model:'CONTROLLED_TEST_ONLY',hiddenAssumptions:['controlled risk'],strongerAlternative:null,reasons:'controlled response'}}};
  const full=run(p,x.priced,false),partial=run(p,x.priced,true);
  assert.deepEqual(partial.v.best,full.v.best);
  assert.deepEqual(partial.v.assurance,full.v.assurance);
  assert.equal(partial.calls.model,0);
 }
});
console.log(JSON.stringify({mode,passed:6-failed.length,failed}));if(mode==='red')assert(failed.length>=3);else assert.deepEqual(failed,[]);
