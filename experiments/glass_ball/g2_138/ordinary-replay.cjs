'use strict';
const fs=require('node:fs'),assert=require('node:assert/strict'),ts=require('typescript');
const file=process.argv[2]+'/server/services/planning/revisionForecast.ts',s=ts.createSourceFile(file,fs.readFileSync(file,'utf8'),ts.ScriptTarget.Latest,true);
const f=s.statements.find(x=>ts.isFunctionDeclaration(x)&&x.name?.text==='raiseOrdinaryForecastNeed');assert.ok(f);
const code=ts.transpileModule(f.getText(s)+'\nreturn raiseOrdinaryForecastNeed;',{compilerOptions:{target:ts.ScriptTarget.ES2022}}).outputText.replaceAll('import(', 'mockImport(');
let fact,second,reads,refresh,history,calls,field;
const stale={kind:'EVIDENCE',id:'i',updatedAt:'t',claimId:'c',value:'v'};
const fn=new Function('mockImport',code)(async p=>({
 '../cash/needs.ts':{raiseNeed:async x=>calls.push(x)},
 '../cash/conditions.ts':{ordinaryEconomicField:x=>x==='price'},
 '../../repos/cashCardFacts.ts':{cardFact:async()=>++reads===1?fact:second},
 '../../db/database.ts':{getDb:()=>({dialect:'postgres',all:async()=>[],transaction:async callback=>callback()})},
 '../cash/answers.ts':{ordinaryEconomicRefreshQuestion:async()=>refresh},
 '../../repos/cashPortfolio.ts':{listNeeds:async()=>history},
})[p]);
const req={projectId:'p',opportunityId:'o',field:'price',requestKey:'stable',nextStep:'base'};
let n=0;
async function run(name,edit,expect){fact=stale;second=stale;reads=0;refresh={marker:'stable marker',instruction:'exact replacement marker'};history=[];calls=[];field='price';edit();await fn({...req,field});assert.equal(calls.length,expect);if(expect&&fact?.kind==='EVIDENCE')assert.equal(calls[0].nextStep,'base exact replacement marker');if(expect)assert.equal(calls[0].requestKey,'stable');console.log('PASS',name);n++;}
(async()=>{await run('existing obsolete row one bounded refresh',()=>{},1);await run('no row ordinary need',()=>fact=null,1);await run('PERSON source held',()=>fact={kind:'PERSON'},0);await run('nonordinary EVIDENCE held',()=>field='buyer',0);await run('changed row under lock held',()=>second={...stale,updatedAt:'new'},0);await run('current/no valid refresh held',()=>refresh=null,0);await run('open occurrence held',()=>history=[{state:'OPEN',nextStep:'different'}],0);await run('terminal same revision held',()=>history=[{state:'CLOSED',nextStep:'contains stable marker'}],0);await run('different old terminal occurrence permits current marker',()=>history=[{state:'CLOSED',nextStep:'old other'}],1);console.log('CONTROLLED ordinary guarded refresh:',n+'/9');})().catch(e=>{console.error(e);process.exitCode=1});
