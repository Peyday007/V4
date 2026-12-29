'use strict';
const assert = require('node:assert/strict'), fs=require('node:fs'), ts=require('typescript');
const [root]=process.argv.slice(2);
const read=(p)=>ts.createSourceFile(p,fs.readFileSync(root+'/'+p,'utf8'),ts.ScriptTarget.Latest,true);
const files={plan:read('server/services/goals/plan.ts'),model:read('server/services/planning/revisionModel.ts')};
for(const f of Object.values(files))assert.equal(f.parseDiagnostics.length,0);
const funcs=new Set(['arrangementsFresh','goalArrangements','composedGoalArrangements']);
const owned=files.plan.statements.filter(x=>ts.isFunctionDeclaration(x)&&funcs.has(x.name?.text)).map(x=>x.getText(files.plan).replace(/^export /,'')).join('\n');
let expr; function walk(n){if(ts.isVariableDeclaration(n)&&n.name.getText(files.model)==='arrangements'&&n.initializer){assert.equal(expr,undefined);expr=n.initializer.getText(files.model)}ts.forEachChild(n,walk)} walk(files.model);assert(expr);
const code=owned+'\nasync function exact(ids,goal,target){return '+expr.replace(/\bimport\(/g,'readModule(')+';}\nreturn {goalArrangements,exact};';
const compiled=ts.transpileModule(code,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});assert.equal(compiled.diagnostics.length,0);
const now=Date.now(), clock=new Date(now), goal={id:'g'}, target={projectId:'p',daysLeft:20,remainingCents:50000};
function harness(){
 let value=100, runs=0, stored=0, notes=0, fit=true, goalIds=[];
 const cache=new Map();
 let api=new Function('lastArrangements','ARRANGEMENTS_FRESH_MS','ownerFit','planTrace','constructionInputFor','constructArrangements','namesABuyerPopulation','rememberArrangements','notePlanEffects','nextInputQuestion','errorText','readModule',compiled.outputText)(
 cache,600000,async(_g,_t,a)=>fit?a:[],()=>()=>{},async(g,t,now,best)=>({currency:'USD',goalId:g.id,daysLeft:t.daysLeft,best,now}),
 async(input)=>{runs++;goalIds.push(input.goalId);return [{key:'same',demand:{name:'buyer group'},value:{p50:value},readInput:input}]},()=>true,
 async()=>{stored++},async()=>{notes++},()=>null,String,async p=>{assert.equal(p,'../goals/plan.ts');return api});
 return {api,cache,change(v){value=v},rejectFit(){fit=false},counts(){return {runs,stored,notes,goalIds}}};
}
let pass=0,fail=0; async function test(name,fn){try{await fn();pass++;console.log('PASS',name)}catch(e){fail++;console.log('FAIL',name,e.message)}}
const price=r=>r[0]?.value.p50;
(async()=>{
 await test('ordinary exploratory reads reuse existing recent composition',async()=>{const h=harness();assert.equal(price(await h.api.goalArrangements(goal,target,clock)),100);h.change(125);assert.equal(price(await h.api.goalArrangements(goal,target,clock)),100);assert.equal(h.counts().runs,1)});
 await test('exact revision checks changed graph value despite recent exploratory cache',async()=>{const h=harness();await h.api.goalArrangements(goal,target,clock);h.change(125);assert.equal(price(await h.api.exact(['arr_same'],goal,target)),125);assert.equal(h.counts().runs,2)});
 await test('second exact revision checks new data while prior exact cache is still time-fresh',async()=>{const h=harness();assert.equal(price(await h.api.exact(['arr_same'],goal,target)),100);h.change(30);assert.equal(price(await h.api.exact(['arr_same'],goal,target)),30);assert.equal(h.counts().runs,2)});
 await test('ordinary read can reuse the latest exact composition',async()=>{const h=harness();await h.api.goalArrangements(goal,target,clock);h.change(125);await h.api.exact(['arr_same'],goal,target);assert.equal(price(await h.api.goalArrangements(goal,target,clock)),125);assert.equal(h.counts().runs,2)});
 await test('card-only exact revision does not invoke constructor',async()=>{const h=harness();assert.deepEqual(await h.api.exact(['cop_1'],goal,target),[]);assert.equal(h.counts().runs,0)});
 await test('no available time or already met objective never composes',async()=>{const h=harness();assert.deepEqual(await h.api.exact(['arr_same'],goal,{...target,daysLeft:0}),[]);assert.deepEqual(await h.api.exact(['arr_same'],goal,{...target,remainingCents:0}),[]);assert.equal(h.counts().runs,0)});
 await test('current owner fit is enforced for exact checks',async()=>{const h=harness();await h.api.goalArrangements(goal,target,clock);h.rejectFit();assert.deepEqual(await h.api.exact(['arr_same'],goal,target),[])});
 await test('cache is keyed to goal; separate goal does not reuse prior proposal',async()=>{const h=harness();await h.api.goalArrangements(goal,target,clock);h.change(25);assert.equal(price(await h.api.exact(['arr_same'],{id:'other'},target)),25);assert.deepEqual(h.counts().goalIds,['g','other'])});
 console.log(JSON.stringify({pass,fail}));if(fail)process.exitCode=1;
})().catch(e=>{console.error(e);process.exitCode=1});
