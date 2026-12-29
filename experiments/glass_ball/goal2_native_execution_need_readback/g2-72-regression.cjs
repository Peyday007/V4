'use strict';
const fs=require('node:fs'),assert=require('node:assert/strict'),ts=require('typescript'),crypto=require('node:crypto');
const [root,ledgerPath,nativeReport]=process.argv.slice(2);if(!root||!ledgerPath||!nativeReport)throw Error('usage: node replay.cjs <root> <D9 ledger> <native report>');
const read=p=>fs.readFileSync(root+'/'+p,'utf8');
const compile=src=>{const r=ts.transpileModule(src,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});assert.equal(r.diagnostics.length,0);return r.outputText};
function extract(p,names,constants=[]){const sf=ts.createSourceFile(p,read(p),ts.ScriptTarget.Latest,true);assert.equal(sf.parseDiagnostics.length,0);
 const chosen=sf.statements.filter(x=>(ts.isFunctionDeclaration(x)&&names.includes(x.name?.text))||(ts.isVariableStatement(x)&&x.declarationList.declarations.some(d=>constants.includes(d.name.getText(sf))))).map(x=>x.getText(sf).replace(/^export /,''));
 assert.equal(chosen.length,names.length+constants.length);return chosen.join('\n');
}
const mp='server/services/planning/revisionModel.ts',ap='server/services/cash/answers.ts';
const names=['validExecutionEvidence','canonicalExecutionRecord','executionEvidenceValue'];for(const name of ['assessedExecutionRecord','executionEvidenceConflict','sourceValidity','currentExecutionClaim','executionClaimEligible'])if(read(mp).includes('function '+name+'('))names.push(name);
const model=extract(mp,names,['integer','EXECUTION_EVIDENCE_FIELDS','OUTCOME_DEFINITION','EXECUTION_RECORD_KEYS']);
const flow=extract(ap,['clamp','assessResearch','fieldOf','applyOne','applyResearchAnswers','applyPathwayAnswers','writeEvidenceAnswerOrWhy'],['BRAIN','COLUMN','MONEY_FIELD','EVIDENCE_REFUSAL_TEXT','PATHWAY_ROUND_ASKED']).replace(/\bimport\(/g,'readModule(');
const code=compile(model+'\n'+flow+'\nreturn {applyResearchAnswers,applyPathwayAnswers,writeEvidenceAnswerOrWhy,EXECUTION_EVIDENCE_FIELDS};');
const rec={paymentFees:'{"basisPoints":290,"fixedCents":30}',deliveryCapacity:'{"orders":10,"withinDays":5,"ownerHoursPerOrder":0,"recurringCostAfterWindowCents":0,"recurringPayer":"NONE"}',executionSuccess:'{"successes":99,"trials":100,"unit":"ORDER","definition":"DELIVERED_ACCEPTED_SETTLED_NO_REFUND","withinDays":10,"refundDays":30}'};
const op={id:'o',projectId:'p',title:'controlled',currency:'USD',humanHours:null,duplicateOfId:null};
const date=new Date(Date.now()-86400000).toISOString();
const claim=(id,text,patch={})=>({id,claim:text,sourceUrl:'https://controlled.invalid/'+id,sourceDate:date,claimType:'SOURCED_FACT',accepted:true,sourced:true,validationState:'SOURCED',derived:false,contradictionState:'UNCHALLENGED',...patch});
function fixture(field,claims,pathway=false){
 const writes=[],closed=[],events=[],handoffs=[],candidate='candidate';
 const need={id:'need',candidateId:candidate,opportunityId:'o',requestKey:'question:o:'+field};
 const readModule=async p=>{assert.equal(p,'../failureMemory/cycles.ts');return {purchasesOnly:async x=>({allowed:x.claims,refused:[]}),consumedOnResearchPath:async(_p,rows)=>handoffs.push(...rows)}};
 const deps={readModule,listNeeds:async()=>pathway?[]:[need],missionsForRounds:async ids=>new Map(ids.map(id=>[id,{latest:{state:'DONE',orchestrationId:'r2'},orchestrationIds:['r1','r2']} ])),getOpportunity:async id=>(assert.equal(id,'o'),op),citableClaims:async id=>id==='r1'?claims.slice(0,1):claims.slice(1),evidenceCard:()=>({fields:field==='price'?[{key:'price'}]:[]}),questionKey:(id,key)=>'question:'+id+':'+key,estimateQuestionField:()=>null,NEED_RESEARCHABLE_ENGINE_FIELDS:[],COMPARABLE_DEMAND_FIELD:'comparableDemand',cardFact:async()=>null,mayReplace:()=>true,recordCardFact:async x=>writes.push(x),recordCashEvent:async x=>events.push(x),closeNeed:async x=>{closed.push(x);return {ok:true}},cashEventsOfKindInProject:async()=>pathway?[{opportunityId:'o',detail:{field,candidateId:candidate,bucketId:'b'}}]:[],figureFor:()=>3000,updateOpportunity:async()=>{}};
 const api=new Function(...Object.keys(deps),code)(...Object.values(deps));
 return {writes,closed,events,handoffs,api,run:()=>api.applyResearchAnswers('p','RESEARCH')};
}
let pass=0,fail=0;
async function test(name,fn){try{await fn();pass++;console.log('PASS',name)}catch(e){fail++;console.log('FAIL',name,e.message)}}
async function assertHold(field,claims,pathway){
 const h=fixture(field,claims,pathway);const out=await h.run();
 assert.equal(h.writes.length,0);assert.equal(h.closed.length,0);assert.equal(h.events.length,0);assert.equal(out.applied.length,0);assert.equal((out.pathways??[]).length,0);
 assert(h.handoffs.some(x=>!x.applied&&x.field===field&&x.unanswered?.state==='NO_SUPPORT'));
}
async function assertWrites(field,claims,pathway){
 const h=fixture(field,claims,pathway);const out=await h.run();assert.equal(h.writes.length,1);assert.equal(h.events.length,1);assert.equal(h.closed.length,pathway?0:1);assert.equal(pathway?(out.pathways??[]).length:out.applied.length,1);
}
(async()=>{
 for(const path of [false,true]){
 const label=path?'actual pathway round':'actual need research';
 const c=(a,b)=>[claim('a',a),claim('b',b)];
 await test(label+' refuses different exact fees across rounds',()=>assertHold('paymentFees',c(rec.paymentFees,'{"basisPoints":0,"fixedCents":0}'),path));
 await test(label+' reversed candidate order still refuses',()=>assertHold('paymentFees',c('{"basisPoints":0,"fixedCents":0}',rec.paymentFees),path));
 await test(label+' refuses relevant partial competitor next to valid fee',()=>assertHold('paymentFees',c(rec.paymentFees,'{"basisPoints":0}'),path));
 await test(label+' refuses nested or duplicate-key competitor next to valid fee',()=>assertHold('paymentFees',c(rec.paymentFees,'{"basisPoints":0,"basisPoints":300,"fixedCents":50}'),path));
 await test(label+' refuses dissimilar capacity and scope rather than select first',()=>assertHold('deliveryCapacity',c(rec.deliveryCapacity,rec.deliveryCapacity.replace('"orders":10','"orders":2')),path));
 await test(label+' differing outcome counts need cohort resolution not favorable first claim',()=>assertHold('executionSuccess',c(rec.executionSuccess,rec.executionSuccess.replace('"successes":99','"successes":30')),path));
 await test(label+' accepts two equivalent canonical records',()=>assertWrites('paymentFees',c(rec.paymentFees,'{"fixedCents":30,"basisPoints":290}'),path));
 await test(label+' accepts valid record with unrelated accepted information',()=>assertWrites('paymentFees',c('A separate source mentions gross sector value.',rec.paymentFees),path));
 await test(label+' accepts exact distinct other execution record with requested one',()=>assertWrites('paymentFees',c(rec.deliveryCapacity,rec.paymentFees),path));
 await test(label+' does not use noncitable/missing-source or negative-existence competitor',()=>assertWrites('paymentFees',[claim('a',rec.paymentFees),claim('b','{"basisPoints":0,"fixedCents":0}',{sourceUrl:null}),claim('c','{"basisPoints":0,"fixedCents":0}',{claimType:'NEGATIVE_EXISTENCE'})],path));
 const stale=[['expired',{validUntil:new Date(Date.now()-1000).toISOString()}],['older than 365 days',{sourceDate:new Date(Date.now()-366*86400000).toISOString()}],['invalidated',{invalidationMetAt:date}],['undated',{sourceDate:null}],['future',{sourceDate:new Date(Date.now()+86400000).toISOString()}],['malformed expiry',{validUntil:'invalid'}],['withdrawn',{accepted:false}],['unsourced',{sourced:false}],['unverified',{validationState:'NO_EVIDENCE'}],['derived',{derived:true}],['forecast',{claimType:'FORECAST'}]];
 for(const [name,change] of stale){
   await test(label+' does not resolve from '+name+' exact record',()=>assertHold('paymentFees',[claim('a',rec.paymentFees,change)],path));
   await test(label+' ignores '+name+' conflicting historical/nonadmissible record and accepts current one',()=>assertWrites('paymentFees',[claim('a','{"basisPoints":0,"fixedCents":0}',change),claim('b',rec.paymentFees)],path));
 }
 await test(label+' does not choose favourable record beside current disputed one',()=>assertHold('paymentFees',[claim('a',rec.paymentFees),claim('b','{"basisPoints":0,"fixedCents":0}',{contradictionState:'CONTESTED'})],path));
 await test(label+' does not resolve from disputed record alone',()=>assertHold('paymentFees',[claim('a',rec.paymentFees,{contradictionState:'CONTESTED'})],path));
 await test(label+' accepts a sourced quotation explicitly confirmed',()=>assertWrites('paymentFees',[claim('a',rec.paymentFees,{claimType:'QUOTATION',contradictionState:'SUPPORTED'})],path));
 await test(label+' preserves nonexecution money path',()=>assertWrites('price',c('$30 per one unit','$50 per one unit'),path));
 }
 for(const [label,change] of [['expired',{validUntil:new Date(Date.now()-1000).toISOString()}],['disputed',{contradictionState:'CONTESTED'}],['unsourced',{sourced:false}]])await test('direct harvest writer rejects '+label+' record',async()=>{const h=fixture('paymentFees',[]);const result=await h.api.writeEvidenceAnswerOrWhy({opportunity:op,field:'paymentFees',claim:claim('a',rec.paymentFees,change),needId:null});assert.notEqual(result,true);assert.equal(h.writes.length,0);assert.equal(h.events.length,0)});
 const raw=fs.readFileSync(nativeReport,'utf8');assert.match(raw,/aud_1ab09d6ad88c4962962b.*REDO/);
 const actual=[...raw.matchAll(/^\s+claim\s+(clm_[0-9a-f]+) economics signal — · (.+)$/gm)].map(([,id,text])=>claim(id,text));assert.equal(actual.length,2);
 const ledger=JSON.parse(fs.readFileSync(ledgerPath,'utf8'));const ledgerActual=Object.values(ledger.claims).flatMap(c=>['statement','quote'].filter(k=>typeof c[k]==='string').map(k=>claim(c.id+':'+k,c[k])));assert.equal(ledgerActual.length,458);
 for(const pathway of [false,true])for(const [label,claims] of [['actual D9 statements/quotes',ledgerActual],['actual native economics display snippets',actual]])await test(label+' never answers any execution question via '+(pathway?'pathway':'need'),async()=>{for(const field of fixture('paymentFees',[]).api.EXECUTION_EVIDENCE_FIELDS)await assertHold(field,claims,pathway)});
 console.log('REAL_NEGATIVES',JSON.stringify({D9_sha256:crypto.createHash('sha256').update(fs.readFileSync(ledgerPath)).digest('hex'),native_sha256:crypto.createHash('sha256').update(raw).digest('hex'),D9_text_rows:458,native_display_rows:2,fields:7,paths:2,writes:0}));
 console.log(JSON.stringify({pass,fail}));if(fail)process.exitCode=1;
})().catch(e=>{console.error(e);process.exitCode=1});
