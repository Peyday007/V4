'use strict';
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),assert=require('node:assert/strict'),ts=require('typescript');
const [root,auditPath,mode]=process.argv.slice(2),audit=fs.readFileSync(auditPath);
assert.equal(crypto.createHash('sha1').update('blob '+audit.length+'\0').update(audit).digest('hex'),'c03b4d06a9f5c95681a79c25307bea2b281f465a');
assert(audit.toString().includes('$0.47 a deal. No acquisition cost modelled.'));
const source=p=>ts.createSourceFile(p,fs.readFileSync(path.join(root,p),'utf8'),ts.ScriptTarget.Latest,true);
const d=source('server/domain/sessionPlanning.ts'),f=source('server/services/planning/revisionForecast.ts');
const decl=(a,n)=>a.statements.find(st=>ts.isFunctionDeclaration(st)&&st.name?.text===n);
const compile=s=>{const r=ts.transpileModule(s,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});assert.equal(r.diagnostics.length,0);return r.outputText};
const names=['cashEntryProblem','cashSettlementDay','cashTrace'];
const cashTrace=new Function(compile(names.map(n=>decl(d,n).getText(d).replace(/^export /,'')).join('\n')+'\nreturn cashTrace;'))();
const entry=(kind,day,amountCents,stepId='supplier')=>({day,kind,amountCents,label:'controlled obligation',stepId});
const C=(d,a,s)=>entry('COMMIT',d,a,s),R=(d,a,s)=>entry('RELEASE',d,a,s),S=(d,a,s)=>entry('SPEND',d,a,s);
const trace=(cash,proofDay=5)=>cashTrace({cash,proofDay},{windowDays:30,totalSpendCapCents:6000,exposureCapCents:6000});
let passed=0,failed=[];
function test(n,fn){try{fn();passed++;console.log('PASS',n)}catch(e){failed.push(n);console.log('FAIL',n,String(e.message).split('\n')[0])}}
test('cross-step releases cannot erase a genuine vendor obligation',()=>{const t=trace([C(1,8000,'A'),R(2,8000,'B')]);assert.equal(t.committedOpenCents,8000);assert(t.commitmentProblems?.length===1);assert.equal(t.preProofCents,8000)});
test('early release not backed by earlier or same-day commitments is rejected and cannot offset a later booking',()=>{const t=trace([R(1,4000),C(2,8000)]);assert.equal(t.committedOpenCents,8000);assert(t.commitmentProblems?.length===1);assert.equal(t.maxExposureCents,8000)});
test('valid eventual cancellation does not hide peak commitments or pre-proof exposure',()=>{const t=trace([C(1,8000),R(3,8000)]);assert.equal(t.committedOpenCents,0);assert.equal(t.peakSpendCommittedCents,8000);assert.equal(t.preProofCents,8000);assert.equal(t.maxExposureCents,8000);assert.deepEqual(t.commitmentProblems,[])});
test('matched reservation converted to actual same-step spend exactly once on release day',()=>{const t=trace([C(1,6000),R(2,6000),S(2,6000)]);assert.equal(t.peakSpendCommittedCents,6000);assert.equal(t.totalSpentCents,6000);assert.equal(t.committedOpenCents,0);assert.equal(t.maxExposureCents,6000);assert.equal(t.preProofCents,6000);assert.deepEqual(t.commitmentProblems,[])});
test('same-day cancellation cannot hide transient exposure or fund spend by a different step',()=>{const input=[C(1,6000,'A'),C(2,5000,'B'),R(2,6000,'A'),S(2,1000,'B')];const t=trace(input);assert.equal(t.peakSpendCommittedCents,12000);assert.equal(t.maxExposureCents,12000);assert.equal(t.committedOpenCents,5000);assert.deepEqual(t,trace([...input].reverse()))});
test('over-release and split releases conserve outstanding amounts; valid partial release works',()=>{const t=trace([C(1,8000),R(2,5000),R(2,4000)]);assert.equal(t.committedOpenCents,8000);assert.equal(t.commitmentProblems.length,1);const ok=trace([C(1,8000),R(2,3000)]);assert.equal(ok.committedOpenCents,5000);assert.deepEqual(ok.commitmentProblems,[])});
test('structural check and native fixed forecast use chronological peak and error record, not final open balance alone',()=>{
 const ch=decl(d,'checkRevision').getText(d),ev=decl(f,'evaluateRevision').getText(f);
 assert(ch.includes('trace.peakSpendCommittedCents'));assert(ch.includes('trace.commitmentProblems'));assert(ch.includes('trace.committedOpenCents > 0'));
 assert(ev.includes('trace.peakSpendCommittedCents'));assert(ev.includes('trace.commitmentProblems'));
});
console.log(JSON.stringify({mode,passed,failed}));if(mode==='red')assert(failed.length>=5);else assert.deepEqual(failed,[]);
