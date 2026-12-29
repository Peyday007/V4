'use strict';
const fs=require('node:fs'),ts=require('typescript'),assert=require('node:assert/strict'),crypto=require('node:crypto');
const [root,mode]=process.argv.slice(2);
const text=fs.readFileSync(root+'/server/services/goals/plan.ts','utf8');
const ast=ts.createSourceFile('plan.ts',text,ts.ScriptTarget.Latest,true);
assert.equal(ast.parseDiagnostics.length,0);
const st=ast.statements.find(s=>ts.isFunctionDeclaration(s)&&s.name?.text==='forecastRevisionUnscoped');
assert(st);
const code=ts.transpileModule(st.getText(ast)+'\nreturn forecastRevisionUnscoped;', {compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});
assert.equal(code.diagnostics.length,0);
const trace=fs.readFileSync(process.env.G2_TRACE_PATH || '../g2-native-dec28-524128-owned/evidence/goals.txt');
assert.equal(crypto.createHash('sha256').update(trace).digest('hex'),'50e5759664abf9afcc83a756eaebcf6bfecceccc737472a879fcebd2b3db1d95');
// Controlled read of an already-attained goal and the exact native judgeAcceptance
// TARGET_MET contract. Actual case trace is candidate-only, not an attained goal.
const met={status:'ACCEPTED',required:null,probability:{value:1,lowerBound:1,basis:'TARGET_MET',sample:1,note:'the ledger already holds the target'}};
const m=new Function('getWorkstream','readTarget','goalObjective','requiredProbabilityOf','contractRequirement','judgeAcceptance','grounded',code.outputText)(
 async()=>({id:'controlled-goal'}),async()=>({achieved:true,targetCents:1000000}),()=>({requiredConfidence:{value:null}}),()=>null,()=>null,()=>met,(basis,detail)=>({basis,detail,evidence:[]}));
(async()=>{const x=await m({goalId:'controlled-goal',revision:{digest:'controlled-new-revision'},contract:{}});
 let passed=0,failed=[];const checks=[['goal attainment still visible separately',()=>assert.deepEqual(x.acceptance,met)],['exact unforecast revision is candidate-only, no accepted IDs or probability',()=>{assert.equal(x.financial.status,'CANDIDATE_ONLY');assert.equal(x.financial.probability,null);assert.equal(x.financial.acceptedIds,null);assert.equal(x.financial.revisionForecast,null);assert(x.financial.gaps.some(s=>/not a forecast of this exact/.test(s)))}]];
 for(const [n,f] of checks)try{f();passed++;console.log('PASS',n)}catch(e){failed.push(n);console.log('FAIL',n,e.message)}console.log(JSON.stringify({mode,passed,failed,financial:x.financial,acceptance:x.acceptance}));assert.equal(failed.length,mode==='red'?1:0)})().catch(e=>{console.error(e);process.exitCode=1});
