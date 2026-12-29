'use strict';
// Exact production repository queries/mappers + actual new reader, controlled
// SQLite rows. No production database, no asserted real commercial evidence.
const fs=require('node:fs'),ts=require('typescript'),assert=require('node:assert/strict');
const {DatabaseSync}=require('node:sqlite');
const [root,refs]=process.argv.slice(2);
function extract(file,names,constants=[]){
 const sf=ts.createSourceFile(file,fs.readFileSync(file,'utf8'),ts.ScriptTarget.Latest,true);
 assert.equal(sf.parseDiagnostics.length,0);
 const nodes=sf.statements.filter(n=>ts.isFunctionDeclaration(n)&&names.includes(n.name?.text)||ts.isVariableStatement(n)&&n.declarationList.declarations.some(d=>constants.includes(d.name.getText(sf))));
 assert.equal(nodes.length,names.length+constants.length);
 return nodes.map(n=>n.getText(sf).replace(/^export /,'')).join('\n');
}
const db=new DatabaseSync(':memory:');const calls=[];
db.exec(`CREATE TABLE cash_needs(id TEXT PRIMARY KEY, project_id TEXT, opportunity_id TEXT, candidate_id TEXT, request_key TEXT, state TEXT, created_at TEXT, updated_at TEXT, blocker_key TEXT);
CREATE TABLE cash_events(id TEXT PRIMARY KEY, project_id TEXT, opportunity_id TEXT, kind TEXT, actor_ref TEXT, detail TEXT, created_at TEXT);
CREATE TABLE russell_missions(id TEXT PRIMARY KEY, project_id TEXT, candidate_id TEXT, orchestration_id TEXT, state TEXT, attempt INTEGER, created_at TEXT, updated_at TEXT);`);
const api={};
const src=[
 extract(root+'/server/services/planning/revisionModel.ts',['executionAskWitnesses'],['EXECUTION_EVIDENCE_FIELDS']),
 extract(root+'/server/services/cash/conditions.ts',['questionKey']),
 extract(refs+'/server/repos/cashPortfolio.ts',['mapNeed','listNeeds']),
 extract(refs+'/server/repos/cashMode.ts',['mapEvent','cashEventsOfKindInProject']),
 extract(refs+'/server/repos/russellMissions.ts',['mapMission','missionsForCandidates']),
 'return {executionAskWitnesses,questionKey,listNeeds,cashEventsOfKindInProject,missionsForCandidates}'
].join('\n').replace(/\bimport\(/g,'reader(');
const js=ts.transpileModule(src,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});assert.equal(js.diagnostics.length,0);
Object.assign(api,new Function('getDb','parseJson','parseBlockerKey','reader',js.outputText)(
 ()=>({all:async(sql,params)=>{calls.push({sql,params});return db.prepare(sql).all(...params)}}),
 (x,d)=>{try{return JSON.parse(x)}catch{return d}},()=>null,async()=>api));
const addNeed=(i,project='p',op='o'+i,field='paymentFees',c='c'+i)=>db.prepare('INSERT INTO cash_needs VALUES (?,?,?,?,?,?,?,?,?)').run('n'+i,project,op,c,api.questionKey(op,field),'OPEN','t','t',null);
const addMission=(id,c,o,project='p',attempt=1,state='DONE')=>db.prepare('INSERT INTO russell_missions VALUES (?,?,?,?,?,?,?,?)').run(id,project,c,o,state,attempt,'t','t');
const ref=i=>({projectId:'p',opportunityId:'o'+i,field:'paymentFees',needId:'n'+i,orchestrationId:'r'+i});
(async()=>{
 for(let i=0;i<405;i++){addNeed(i);addMission('m'+i,'c'+i,'r'+i)}
 addNeed(999,'another-project','o0','paymentFees','c0');addMission('other-p','unrelated','r0','another-project');
 const refs=Array.from({length:405},(_,i)=>ref(i));
 const witnesses=await api.executionAskWitnesses('p',refs);
 assert.equal(witnesses.filter(Boolean).length,405);assert.equal(witnesses[0].sourceMissionId,'m0');
 const batches=calls.filter(c=>c.sql.includes('FROM russell_missions')).map(c=>c.params.length);assert.deepEqual(batches,[200,200,5]);
 assert.equal(calls.filter(c=>c.sql.includes('FROM cash_needs')).length,1);
 assert.equal(calls.filter(c=>c.sql.includes('FROM cash_events')).length,1);
 addMission('redo','c0','redo-r','p',2,'DONE');
 let w=await api.executionAskWitnesses('p',[ref(0)]);assert.equal(w[0].sourceMissionId,'m0');assert.equal(w[0].missionId,'redo');
 db.exec("UPDATE russell_missions SET project_id='wrong' WHERE id='m0'");assert.deepEqual(await api.executionAskWitnesses('p',[ref(0)]),[null]);
 db.exec("UPDATE russell_missions SET project_id='p' WHERE id='m0'; UPDATE russell_missions SET state='RUNNING' WHERE id='redo'");
 assert.deepEqual(await api.executionAskWitnesses('p',[ref(0)]),[null]);
 db.exec("UPDATE russell_missions SET state='DONE' WHERE id='redo'");
 addNeed(1000,'p','different','paymentFees','c0');assert.deepEqual(await api.executionAskWitnesses('p',[ref(0)]),[null]);
 db.exec("DELETE FROM cash_needs WHERE id='n1000'");
 const e=(id,field,project='p',actor='BRAIN',bucketId='b')=>db.prepare('INSERT INTO cash_events VALUES (?,?,?,?,?,?,?)').run(id,project,'o0','CASH_PATHWAY_ROUND_ASKED',actor,JSON.stringify({field,candidateId:'c0',bucketId}),'t');
 e('evt','paymentFees');w=await api.executionAskWitnesses('p',[{...ref(0),needId:null}]);assert.deepEqual(w[0].eventIds,['evt']);
 e('bad','executionRefund');assert.deepEqual(await api.executionAskWitnesses('p',[{...ref(0),needId:null}]),[null]);
 db.exec("DELETE FROM cash_events WHERE id='bad'; UPDATE cash_events SET actor_ref='PERSON' WHERE id='evt'");
 assert.deepEqual(await api.executionAskWitnesses('p',[{...ref(0),needId:null}]),[null]);
 console.log(JSON.stringify({controlledExactRepositorySQL:true,needAndPathwayProvenance:true,sourceAndLatestDistinct:true,wrongProjectAndCurrentAndAmbiguousHeld:true,batchSizes:batches,positiveControlledReferences:405}));
})().catch(e=>{console.error(e);process.exitCode=1}).finally(()=>db.close());
