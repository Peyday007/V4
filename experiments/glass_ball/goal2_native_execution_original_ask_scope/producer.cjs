'use strict';
const fs=require('node:fs'),assert=require('node:assert/strict'),ts=require('typescript');
const [root,discovery]=process.argv.slice(2);
const load=p=>fs.readFileSync(p,'utf8');
const extract=(path,names,cs=[])=>{
 const sf=ts.createSourceFile(path,load(path),ts.ScriptTarget.Latest,true);assert.equal(sf.parseDiagnostics.length,0);
 const found=sf.statements.filter(x=>ts.isFunctionDeclaration(x)&&names.includes(x.name?.text)||ts.isVariableStatement(x)&&x.declarationList.declarations.some(d=>cs.includes(d.name.getText(sf)))).map(x=>x.getText(sf).replace(/^export /,''));
 assert.equal(found.length,names.length+cs.length);return found.join('\n');
};
const model=root+'/server/services/planning/revisionModel.ts',operate=root+'/server/services/cash/operate.ts',plan=root+'/server/services/goals/plan.ts';
const code=[
 extract(model,['executionAskScopeSuffix','scopeExecutionAsk','executionAskScopeMatches'],['EXECUTION_EVIDENCE_FIELDS','EXECUTION_ASK_SCOPE_FIELDS','EXECUTION_ASK_SCOPE_MARKER','EXECUTION_ASK_SCOPE_END']),
 extract(operate,['dependentQuestion','scopedDependentQuestion'],['OPENING_NAMED']),
 extract(discovery,['questionFor','goalBucket']),
 'return {scopeExecutionAsk,executionAskScopeMatches,scopedDependentQuestion,questionFor,goalBucket,EXECUTION_EVIDENCE_FIELDS};'
].join('\n');
const tr=ts.transpileModule(code,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});assert.equal(tr.diagnostics.length,0);
const api=new Function('questionKey','GOAL_BUCKET_PREFIX','MARKET_PREFERENCE_SENTENCE','OPERATING_MODEL_SENTENCE','exclusionSentence',tr.outputText)((id,f)=>'question:'+id+':'+f,'goal-','CONTROLLED market preference','CONTROLLED operating frame',()=>'');
let checks=0;const test=(label,fn)=>{fn();checks++;console.log('PASS',label)};
const opening={id:'o',projectId:'p',title:'CONTROLLED opening',mechanism:'OTHER',payer:'CONTROLLED buyer',offerScope:'CONTROLLED exact order',currency:'USD',priceCents:500,paymentTerms:'net 10',buyingSignal:'CONTROLLED local request',source:'https://controlled.invalid/request',sourceClaimId:'claim',signalObservedAt:'2026-12-28'};
for(const field of api.EXECUTION_EVIDENCE_FIELDS){
 const need={id:'n',requestKey:'question:o:'+field,nextStep:'CONTROLLED exact requested '+field};
 test(field+' dependent producer binds original need and the actual opening',()=>{const q=api.scopedDependentQuestion(opening,need);assert.ok(q.includes(need.nextStep));assert.ok(q.includes(opening.payer));assert.ok(api.executionAskScopeMatches(q,opening,field,need));assert.ok(!api.executionAskScopeMatches(q,{...opening,priceCents:700},field,need));assert.ok(!api.executionAskScopeMatches(q,opening,field,{...need,nextStep:'changed'}));});
 test(field+' acquisition route retains original need even when asks are reframed',()=>{const q=api.scopedDependentQuestion(opening,need,'CONTROLLED reframe '+need.nextStep);assert.ok(q.includes('CONTROLLED reframe'));assert.ok(api.executionAskScopeMatches(q,opening,field,need));});
 test(field+' actual constructed-round framing retains scope and accepts no legacy question',()=>{const q=api.scopeExecutionAsk('CONTROLLED pathway question',opening,field,null);const actual=api.questionFor(api.goalBucket('g','goal',q,'mx-1'),'goal',1,[]);assert.ok(api.executionAskScopeMatches(actual,opening,field,null));assert.ok(!api.executionAskScopeMatches('legacy path question',opening,field,null));assert.ok(!api.executionAskScopeMatches(actual,{...opening,payer:'other'},field,null));});
}
test('normal question behavior unchanged',()=>{const need={id:'n',requestKey:'question:o:price',nextStep:'price question'};assert.ok(!api.scopedDependentQuestion(opening,need).includes('Execution ask scope'));});
test('the two real need launch callers and the pathway launch use scoped producer',()=>{const o=load(operate),p=load(plan);assert.match(o,/statement: scopedDependentQuestion\(opportunity, need\)/);assert.match(o,/statement: opportunity \? scopedDependentQuestion\(opportunity, need, ask\)/);assert.match(p,/question = scopeExecutionAsk\(question, opening, move.field, null\)/);assert.match(load(discovery),/statement: questionFor\(bucket, mode.objective, next, history, held, frame\)/);});
console.log(JSON.stringify({checks}));
