'use strict';
// Exact production pure checker (not a reimplemented arithmetic function) and pinned Dec 2 defect-injection fixture.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),assert=require('node:assert/strict'),ts=require('typescript');
const [root,fixturePath,auditPath,mode]=process.argv.slice(2);
const blob=b=>crypto.createHash('sha1').update('blob '+b.length+'\0').update(b).digest('hex');
const audit=fs.readFileSync(auditPath),fixture=fs.readFileSync(fixturePath);
assert.equal(blob(audit),'c03b4d06a9f5c95681a79c25307bea2b281f465a');
assert(audit.toString().includes('$0.47 a deal. No acquisition cost modelled.'));
assert.equal(blob(fixture),'6b6f03097ce57b7bb4c7b56425e22a26bd1ccfc8');
const {cashTrace,checkRevision,contractDigest}=require(path.resolve(root,'server/domain/sessionPlanning.ts'));
const ast=ts.createSourceFile(fixturePath,fixture.toString(),ts.ScriptTarget.Latest,true);
const names=['TODAY','exec','contractOf','src','inferenceOf','baseA','baseB','baseC','baseD','bases','clone','preProofOf'];
const get=n=>ast.statements.find(s=>ts.isFunctionDeclaration(s)&&s.name?.text===n||ts.isVariableStatement(s)&&s.declarationList.declarations.some(d=>d.name.getText(ast)===n));
const operators=get('OPERATORS').declarationList.declarations[0].initializer.elements;
const uc2=operators.find(e=>e.properties?.some(p=>p.name?.getText(ast)==='id'&&p.initializer?.text==='UC-2'));
assert(uc2);
const code=names.map(n=>get(n).getText(ast).replace(/^export /,'')).join('\n')+'\nreturn {bases,uc2:'+uc2.getText(ast)+'};';
const compile=ts.transpileModule(code,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});assert.equal(compile.diagnostics.length,0);
const {bases,uc2:mutator}=new Function('contractDigest',compile.outputText)(contractDigest);
const BASE=bases()[0];
const money=(kind,day,amountCents,stepId)=>({kind,day,amountCents,stepId,label:'controlled '+kind});
const C=(d,a,s='package')=>money('COMMIT',d,a,s),R=(d,a,s='package')=>money('RELEASE',d,a,s),S=(d,a,s='package')=>money('SPEND',d,a,s),F=(d,a,s='package')=>money('FEE',d,a,s);
const step=(id,day,costCents,kind='REACH')=>({id,kind,label:'controlled '+id,performer:'BRAIN',costCents,day,dependsOn:null,evidence:['diagnostic only'],executor:{operation:'REACH_BUYERS',performedBy:'BRAIN',provider:null,capabilities:[],routine:true}});
function calc(cash,steps,cap=6000,proofDay=5){
 const terms={...BASE.contract.terms,preProofSpendCapCents:cap,totalSpendCapCents:100000,exposureCapCents:100000};
 const contract={...BASE.contract,terms,digest:contractDigest({goalId:BASE.contract.goalId,words:BASE.contract.words,terms})};
 const r={...structuredClone(BASE.revision),contractDigest:contract.digest,cash,steps,proofDay};
 const tr=cashTrace(r,terms);
 const issues=checkRevision(contract,r,null,'2026-12-02');
 return {tr,hold:issues.some(i=>i.code==='PRE_PROOF_SPEND_OVER'),issues:issues.map(i=>i.code)};
}
let passed=0,failed=[];
function test(n,fn){try{fn();passed++;console.log('PASS',n)}catch(e){failed.push(n);console.log('FAIL',n,String(e.message).split('\n')[0])}}
test('exact historical UC-2 mutation still refused in all four Dec 2 objectives; base preproof gate unchanged',()=>{
 for(const b of bases()){
  const good=checkRevision(b.contract,b.revision,null,'2026-12-02');
  assert(!good.some(i=>i.code==='PRE_PROOF_SPEND_OVER'),b.key);
  const r=mutator.apply(b); const bad=checkRevision(b.contract,r,null,'2026-12-02');
  assert(bad.some(i=>i.code==='PRE_PROOF_SPEND_OVER'),b.key);
  console.log('UC-2',b.key,'cap',b.contract.terms.preProofSpendCapCents,'mutated preproof',cashTrace(r,b.contract.terms).preProofCents);
 }
});
test('matched earlier reservation and later same-step payment count the $60 once (not $120)',()=>{
 const x=calc([C(2,6000),R(6,6000),S(6,6000)],[step('package',2,6000)]);
 assert.equal(x.tr.preProofCents,6000);assert.equal(x.hold,false);assert.equal(x.tr.totalSpentCents,6000);
});
test('unreserved delayed invoice is incurred before proof and remains a genuine cap failure',()=>{
 const x=calc([S(6,8000)],[step('package',2,8000)]);
 assert.equal(x.tr.preProofCents,8000);assert.equal(x.hold,true);
});
test('partial reserve conversion only deducts the converted amount, not full payment',()=>{
 const x=calc([C(2,4000),R(6,4000),S(6,7000)],[step('package',2,7000)]);
 assert.equal(x.tr.preProofCents,7000);assert.equal(x.hold,true);
});
test('new deferred commitment converted next day is incurred once, even with no explicit preproof entry',()=>{
 const x=calc([C(6,6000),R(7,6000),S(7,6000)],[step('package',2,6000)]);
 assert.equal(x.tr.preProofCents,6000);assert.equal(x.hold,false);
});
test('unrelated early cancelled reserve does not consume a later step incurred after its cancellation',()=>{
 const x=calc([C(1,6000,'A'),R(2,6000,'A'),S(6,5000,'B')],[step('A',1,0),step('B',4,5000)]);
 assert.equal(x.tr.preProofCents,6000);assert.equal(x.hold,false);
});
test('same-day cancellation cannot fund another deferred step; cross-step reserve cannot offset invoice',()=>{
 const x=calc([C(1,6000,'A'),R(4,6000,'A'),S(6,5000,'B')],[step('A',1,0),step('B',4,5000)]);
 assert.equal(x.tr.preProofCents,11000);assert.equal(x.hold,true);
 const y=calc([C(1,6000,'A'),R(6,6000,'A'),S(6,5000,'B')],[step('A',1,0),step('B',4,5000)]);
 assert.equal(y.tr.preProofCents,11000);assert.equal(y.hold,true);
});
test('unsupported release not counted as conversion; actual chronology error retained',()=>{
 const x=calc([C(2,2000),R(6,4000),S(6,4000)],[step('package',2,2000)]);
 assert.equal(x.tr.preProofCents,6000);assert(x.issues.includes('SCHEDULE_CONFLICT'));
});
test('noncollection deferred fees are real obligations; genuine post-proof steps do not inflate pilot',()=>{
 const x=calc([F(6,8000)],[step('package',2,8000)]);assert.equal(x.tr.preProofCents,8000);assert.equal(x.hold,true);
 const y=calc([S(6,8000)],[step('package',6,8000)]);assert.equal(y.tr.preProofCents,0);assert.equal(y.hold,false);
});
test('negative control: swapped input order preserves totals, separate collection-stage convention unchanged',()=>{
 const c=[C(2,4000),R(6,4000),F(6,4000),S(6,3000)];
 const s=[step('package',2,7000)];assert.equal(calc(c,s).tr.preProofCents,7000);
 assert.deepEqual(calc(c,s).tr,calc([...c].reverse(),s).tr);
 const y=calc([F(6,1000)],[step('package',3,1000,'COLLECT')]);assert.equal(y.tr.preProofCents,0);
});
test('pre-proof incurred invoice consumes exposure before same-day or later bank funding, not retroactive financing',()=>{
 const receipt={kind:'RECEIPT',day:3,settlesDay:4,amountCents:10000,label:'controlled customer receipt'};
 const x=calc([receipt,S(6,8000)],[step('package',2,8000)],10000);
 assert.equal(x.tr.maxExposureCents,8000);assert.equal(x.tr.preProofCents,8000);
 const y=calc([{...receipt,day:0,settlesDay:1},S(6,8000)],[step('package',2,8000)],10000);
 assert.equal(y.tr.maxExposureCents,0);
});
test('peak exposure includes synthetic step day and concurrent recorded obligations only once',()=>{
 const x=calc([C(4,3000,'A'),R(6,3000,'A'),C(6,6000),R(7,6000),S(7,6000)],[step('A',4,0),step('package',2,6000)],10000);
 assert.equal(x.tr.peakSpendCommittedCents,9000);assert.equal(x.tr.maxExposureCents,9000);
 assert.equal(x.tr.totalSpentCents,6000);assert.equal(x.tr.committedOpenCents,0);
});
console.log(JSON.stringify({mode,passed,failed}));if(mode==='red')assert(failed.length>=7);else assert.deepEqual(failed,[]);
