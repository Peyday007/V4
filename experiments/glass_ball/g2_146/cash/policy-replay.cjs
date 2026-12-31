'use strict';
// Exact native fingerprint and basis reader; controlled repository responses are identical across versions.
const assert=require('node:assert/strict'),fs=require('node:fs'),ts=require('typescript'),{createHash}=require('node:crypto');
const [oldRoot,newRoot]=process.argv.slice(2);
function compile(s){ const r=ts.transpileModule(s,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});assert.equal(r.diagnostics.length,0);return r.outputText; }
function extract(root,path,names,optional=[]){
 const file=ts.createSourceFile(path,fs.readFileSync(root+'/'+path,'utf8'),ts.ScriptTarget.Latest,true);
 assert.equal(file.parseDiagnostics.length,0);
 const namesIn=s=>ts.isVariableStatement(s)?s.declarationList.declarations.map(d=>d.name.getText(file)):s.name?[s.name.getText(file)]:[];
 const found=new Set();const selected=file.statements.filter(s=>namesIn(s).some(n=>[...names,...optional].includes(n))).map(s=>{for(const n of namesIn(s))found.add(n);return s.getText(file).replace(/^export /,'')});
 for(const n of names) assert(found.has(n),'missing '+path+' '+n);
 return selected.join('\n').replace(/await import\(/g,'await readModule(');
}
const stableBasis={intent:'same owner objective',terms:'same terms',financialFeedback:'same finance ledger',openings:{o:'card-v3:controlled-unchanged'}};
const row={id:'o',sourceClaimId:null,payer:'controlled exact buyer',industry:'controlled industry',currency:'USD',priceCents:100000,peakFundingCents:0,title:'controlled only',offerScope:'controlled offer',buyingSignal:'controlled signal',source:'controlled record',mechanism:null,opportunitySignal:null,deliveryMethod:'remote software',paymentTerms:'after delivery',duplicateOfId:null,state:'OPEN'};
const plan={strategy:{opportunityIds:['o']},chain:[{opportunityId:'o'}]};
function native(root){
 const modelPath='server/services/planning/revisionModel.ts';
 const domPath='server/domain/sessionPlanning.ts';
 const svcPath='server/services/planning/sessionPlanning.ts';
 const depsCode=[extract(root,domPath,['digestOf','canonical'],['EXACT_EXECUTION_FORECAST_POLICY']),extract(root,'server/services/quant/../goals/evidenceAuthority.ts',['OUTREACH_EVIDENCE_POLICY']),extract(root,'server/domain/executionAskTransport.ts',['EXECUTION_EVIDENCE_FIELDS']),extract(root,modelPath,['revisionEvidenceFingerprint','claimStates']),extract(root,svcPath,['basisChanges','publishedPlanEvidenceIdentity']),extract(root,'server/services/planning/contactAdmission.ts',['weighedBy']),extract(root,'server/services/scenario/model.ts',['sha256','canonicalJson'])].join('\n')+'\nreturn {revisionEvidenceFingerprint,basisChanges,publishedPlanEvidenceIdentity};';
 const projection={
 './revisionModel.ts':null,
 '../../repos/cashCardFacts.ts':{cardFactsForProject:async()=>[]},
 '../../repos/research.ts':{claimSources:async ids=>{assert.deepEqual(ids,[]);return new Map()}},
 '../../repos/construction.ts':{listProjectConstructionFacts:async()=>[]},
 '../../repos/cashPortfolio.ts':{listOpportunities:async()=>[row]},
 '../../repos/industry.ts':{listNodes:async()=>[]},
 '../../db/database.ts':{getDb:()=>{throw Error('unexpected row query: empty scope')}},
 '../cash/conditions.ts':{ordinaryEconomicField:()=>{throw Error('unexpected ordinary field')}},
 '../cash/answers.ts':{COLUMN:{},heldDeliveryProjectionWitnesses:async(_p,_openings,rows)=>{assert.deepEqual(rows,[]);return []}},
 '../cash/construct.ts':{PRICE_SHOWN_FIELDS:[]},
 };
 const deps={createHash,readModule:async p=>{assert.ok(Object.hasOwn(projection,p),'unexpected import '+p);return projection[p]},
   planBasis:async()=>structuredClone(stableBasis),openingRecords:async ids=>{assert.deepEqual(ids,['o']);return new Map([['o',{basisKey:stableBasis.openings.o}]])},
   executionAskWitnesses:async(_p,req)=>{assert.deepEqual(req,[]);return []},heldObsoleteProjectionWitnesses:(_project,_openings,rows)=>{assert.deepEqual(rows,[]);return []},
   executionRecordExcerptMatches:()=>{throw Error('unexpected exact record check')},sourceValidity:()=>{throw Error('unexpected claim source')},ageOf:()=>{throw Error('unexpected dated graph observation')},};
 const api=new Function(...Object.keys(deps),compile(depsCode))(...Object.values(deps));projection['./revisionModel.ts']=api;return api;
}
(async()=>{
 const oldApi=native(oldRoot),newApi=native(newRoot);
 const oldFp=await oldApi.revisionEvidenceFingerprint('controlled-p');const newFp=await newApi.revisionEvidenceFingerprint('controlled-p');
 assert.equal(oldFp,await oldApi.revisionEvidenceFingerprint('controlled-p'));assert.equal(newFp,await newApi.revisionEvidenceFingerprint('controlled-p'));assert.notEqual(oldFp,newFp);
 const oldBasis={...structuredClone(stableBasis),quantProjectId:'controlled-p',quantEvidence:oldFp};const newBasis={...oldBasis,quantEvidence:newFp};
 assert.deepEqual(await oldApi.basisChanges('g',oldBasis,plan,true),[]);
 const stale=await newApi.basisChanges('g',oldBasis,plan,true);assert.deepEqual(stale,['the quantitative evidence or source validity changed since the exact-plan forecast']);
 assert.deepEqual(await newApi.basisChanges('g',newBasis,plan,true),[]);
 assert.deepEqual(await newApi.basisChanges('g',oldBasis,plan,false),[]);
 const oldPublication=await oldApi.publishedPlanEvidenceIdentity(['o'],'controlled-p');const newPublication=await newApi.publishedPlanEvidenceIdentity(['o'],'controlled-p');assert.notEqual(oldPublication,newPublication);
 const a=await oldApi.publishedPlanEvidenceIdentity(['o']);const b=await newApi.publishedPlanEvidenceIdentity(['o']);assert.equal(a,b);
 console.log(JSON.stringify({oldFp,newFp,stale,oldPublication,newPublication,nonForecastPublication:a,scope:'exact fingerprint and basis comparison; controlled identical repository reads, no actual persisted approval or DB authorization tested'}));
 console.log('RESULT policy-fingerprint/old-saved-basis stale, new/ordinary stable');
})().catch(e=>{console.error(e.stack);process.exitCode=1});
