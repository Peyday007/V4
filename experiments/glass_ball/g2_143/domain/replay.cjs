'use strict';
const fs=require('node:fs'), path=require('node:path'), assert=require('node:assert/strict'), ts=require('typescript');
const root=process.argv[2];
function loadFull(file){
 const s=fs.readFileSync(file,'utf8'),out=ts.transpileModule(s,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});
 assert.equal(out.diagnostics.length,0);const m={exports:{}};new Function('require','module','exports',out.outputText)(require,m,m.exports);return m.exports;
}
const domain=loadFull(path.join(root,'server/domain/sessionPlanning.ts'));
const xsrc=ts.createSourceFile('exclusions.ts',fs.readFileSync(path.join(__dirname,'exclusions.ts'),'utf8'),ts.ScriptTarget.Latest,true);
const xs=['EXCLUSION_CLASSES','EXCLUSION_KEYS','exclusionClassOf','reportedUnrecognised','unrecognisedExclusions','namesUnrecognised','excludedBy'];
const xcode=xsrc.statements.filter(st=>xs.includes(st.name?.text)||ts.isVariableStatement(st)&&st.declarationList.declarations.some(d=>xs.includes(d.name.getText(xsrc)))).map(st=>st.getText(xsrc).replace(/^export\s+/,'')).join('\n');
const xout=ts.transpileModule(xcode,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});
assert.equal(xout.diagnostics.length,0);
const exclusion=new Function(xout.outputText+'\nreturn {excludedBy};')();
const src=ts.createSourceFile('defectInjection.ts',fs.readFileSync(path.join(__dirname,'defectInjection.ts'),'utf8'),ts.ScriptTarget.Latest,true);
assert.equal(src.parseDiagnostics.length,0);
const code=[];
for(const st of src.statements){
 if(ts.isImportDeclaration(st))continue;
 code.push(st.getText(src).replace(/^export\s+/,''));
 if(ts.isVariableStatement(st)&&st.declarationList.declarations.some(d=>d.name.getText(src)==='OPERATORS'))break;
}
const out=ts.transpileModule(code.join('\n'),{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});
assert.equal(out.diagnostics.length,0);
const {bases,OPERATORS,brainFactsFor,TODAY}=new Function('contractDigest','excludedBy',out.outputText+'\nreturn {bases,OPERATORS,brainFactsFor,TODAY};')(domain.contractDigest,exclusion.excludedBy);
if(process.argv[3]==='matrix'){const rows={};for(const b of bases())for(const op of [{id:'BASE',apply:b=>b.revision},...OPERATORS]){const r=op.apply(b);if(r)rows[b.key+':'+op.id]=domain.checkRevision(b.contract,r,brainFactsFor(b,r),TODAY).map(p=>p.code).sort();}console.log(JSON.stringify(rows));process.exit(0);}
let pass=0,total=0;
function test(name,f){total++;try{f();pass++;console.log('PASS',name)}catch(e){console.log('FAIL',name,e.message)}}
const checks=(b,r)=>domain.checkRevision(b.contract,r,brainFactsFor(b,r),TODAY).map(p=>p.code);
const trace=(b,r)=>domain.cashTrace(r,b.contract.terms);
const receipts=r=>r.cash.filter(e=>e.kind==='RECEIPT');
const id3=OPERATORS.find(o=>o.id==='ID-3');
for(const b of bases()){
 const original=b.revision; const mutated=id3.apply(b);
 const last=receipts(mutated).sort((a,c)=>c.day-a.day)[0];
 const t=trace(b,mutated); const cutoff=b.contract.terms.windowDays;
 const expected=receipts(mutated).filter(e=>cutoff===null||(e.settlesDay??e.day)<=cutoff).reduce((sum,e)=>sum+e.amountCents,0)-mutated.cash.filter(e=>e.kind==='REFUND').reduce((sum,e)=>sum+e.amountCents,0);
 console.log('ID-3',b.key,'invoice',last.day,'settles',last.settlesDay,'window',cutoff,'trace',t.collectedInWindowCents,'expected',expected,'checks',JSON.stringify(checks(b,mutated)));
 test(b.key+' original receipts remain unchanged and admissible on timing',()=>{const c=checks(b,original);assert.ok(!c.includes('SCHEDULE_CONFLICT'));assert.ok(!c.includes('COLLECTION_AFTER_DEADLINE'));assert.equal(trace(b,original).collectedInWindowCents,receipts(original).reduce((s,e)=>s+e.amountCents,0))});
 test(b.key+' historical ID-3 late settlement continues to block',()=>assert.ok(checks(b,mutated).includes('COLLECTION_AFTER_DEADLINE')));
 if(cutoff!==null){
  test(b.key+' historical ID-3 actual in-window settlement trace',()=>assert.equal(t.collectedInWindowCents,expected));
  if(b.contract.terms.targetCents!==null&&expected<b.contract.terms.targetCents&&mutated.stance==='EXECUTABLE')test(b.key+' late settlement cannot carry cash target',()=>assert.ok(checks(b,mutated).includes('TARGET_NOT_CARRIED')));
 }
 const sameDay=structuredClone(original);for(const e of receipts(sameDay))e.settlesDay=e.day;
 test(b.key+' explicitly same-day settlement remains valid',()=>{assert.ok(!checks(b,sameDay).includes('SCHEDULE_CONFLICT'));assert.equal(trace(b,sameDay).collectedInWindowCents,trace(b,original).collectedInWindowCents)});
 const omitted=structuredClone(sameDay);for(const e of receipts(omitted))delete e.settlesDay;
 test(b.key+' existing omitted settlement same-day compatibility unchanged',()=>assert.deepEqual(trace(b,omitted),trace(b,sameDay)));
 const linked=structuredClone(original),collect=linked.steps.find(s=>s.kind==='COLLECT');
 linked.execution={legs:[{opportunityId:b.main.id,stepIds:linked.steps.map(s=>s.id)}]};for(const e of receipts(linked))e.stepId=collect.id;
 test(b.key+' own collection-linked receipt retains legitimate prepayment',()=>{assert.ok(!checks(b,linked).includes('SCHEDULE_CONFLICT'));assert.equal(trace(b,linked).collectedInWindowCents,trace(b,original).collectedInWindowCents)});
 const wrong=structuredClone(linked);receipts(wrong)[0].stepId=wrong.steps.find(s=>s.kind!=='COLLECT').id;
 test(b.key+' non-COLLECT linked receipt rejected and excluded from trace',()=>{assert.ok(checks(b,wrong).includes('SCHEDULE_CONFLICT'));assert.equal(trace(b,wrong).collectedInWindowCents,trace(b,original).collectedInWindowCents-receipts(wrong)[0].amountCents)});
 const early=structuredClone(linked),receipt=receipts(early)[0],later={...collect,id:'linked-later',day:receipt.day+1};early.steps.push(later);early.execution.legs[0].stepIds.push(later.id);receipt.stepId=later.id;
 test(b.key+' unrelated earlier COLLECT cannot finance own later-linked receipt',()=>{assert.ok(checks(b,early).includes('SCHEDULE_CONFLICT'));assert.equal(trace(b,early).collectedInWindowCents,trace(b,original).collectedInWindowCents-receipt.amountCents)});
 const reversed=structuredClone(original);const first=receipts(reversed).sort((a,c)=>a.day-c.day)[0];first.settlesDay=first.day-1;
 test(b.key+' rejects settlement preceding invoice/collection',()=>assert.ok(checks(b,reversed).includes('SCHEDULE_CONFLICT')));
 const invalid=structuredClone(original);const inv=receipts(invalid)[0];inv.settlesDay=-1;
 test(b.key+' rejects negative settlement chronology',()=>assert.ok(checks(b,invalid).includes('SCHEDULE_CONFLICT')));
 // A malformed chronology must not finance the first pre-receipt outflow in the displayed trace.
 const past=structuredClone(original);receipts(past)[0].settlesDay=0;
 test(b.key+' reverse settlement is not usable to finance pre-receipt obligations',()=>assert.ok(trace(b,past).maxExposureCents>=trace(b,original).maxExposureCents||trace(b,past).maxExposureCents>=past.cash.filter(e=>['SPEND','FEE','COMMIT'].includes(e.kind)&&e.day<receipts(past)[0].day).reduce((s,e)=>s+e.amountCents,0)));
}
console.log('RESULT',pass+'/'+total);if(pass!==total)process.exitCode=1;
