'use strict';
// Controlled in-memory SQL schema, exact projected production claimStates query.
const fs=require('fs'),assert=require('assert/strict'),ts=require('typescript'),{DatabaseSync}=require('node:sqlite');
const path=process.argv[2]+'/server/services/planning/revisionModel.ts';
const sf=ts.createSourceFile(path,fs.readFileSync(path,'utf8'),ts.ScriptTarget.Latest,true);
assert.equal(sf.parseDiagnostics.length,0);
const fn=sf.statements.find(x=>ts.isFunctionDeclaration(x)&&x.name?.text==='claimStates');
const src=ts.transpileModule(fn.getText(sf).replace(/\bimport\(/g,'readModule(')+'\nreturn claimStates',{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});
assert.equal(src.diagnostics.length,0);
const db=new DatabaseSync(':memory:');
db.exec(`CREATE TABLE research_claims(id TEXT PRIMARY KEY, accepted INTEGER,sourced INTEGER, claim TEXT, derived INTEGER,claim_type TEXT,validation_state TEXT,contradiction_state TEXT,retrieval_state TEXT,evidence_excerpt TEXT,fragment_id TEXT,orchestration_id TEXT,geography TEXT,timeframe TEXT,population TEXT,definition TEXT,scope_match TEXT);
CREATE TABLE research_fragments(id TEXT PRIMARY KEY,orchestration_id TEXT,project_id TEXT,geography TEXT,timeframe TEXT,population TEXT,definitions TEXT);
INSERT INTO research_fragments VALUES ('f','r','p','CONTROLLED market','CONTROLLED time','CONTROLLED buyer','CONTROLLED unit');
INSERT INTO research_claims VALUES ('c',1,1,'controlled',0,'SOURCED_FACT','SOURCED','UNCHALLENGED','RETRIEVED','controlled passage','f','r','CONTROLLED market','CONTROLLED time','CONTROLLED buyer','CONTROLLED unit','{}');
INSERT INTO research_claims SELECT 'detached',accepted,sourced,claim,derived,claim_type,validation_state,contradiction_state,retrieval_state,evidence_excerpt,'absent',orchestration_id,geography,timeframe,population,definition,scope_match FROM research_claims WHERE id='c';`);
let calls=0;const claimStates=new Function('readModule',src.outputText)(async()=>({getDb:()=>({all:async(sql,ids)=>{calls++;return db.prepare(sql).all(...ids)}})}));
(async()=>{
 const rows=await claimStates(['c','detached','c','other']);assert.equal(rows.length,2);assert.equal(calls,1);
 const c=rows.find(x=>x.id==='c'),d=rows.find(x=>x.id==='detached');
 assert.equal(c.witness_id,'f');assert.equal(c.witness_project_id,'p');assert.equal(c.witness_orchestration_id,'r');assert.equal(c.witness_definitions,'CONTROLLED unit');assert.equal(d.witness_id,null);
 db.exec("UPDATE research_fragments SET project_id='different', population='changed buyer' WHERE id='f'");
 const again=(await claimStates(['c']))[0];assert.equal(again.witness_project_id,'different');assert.equal(again.witness_population,'changed buyer');
 db.exec("DELETE FROM research_fragments WHERE id='f'");
 const removed=(await claimStates(['c']))[0];assert.equal(removed.witness_id,null);
 const every=await claimStates(Array.from({length:405},(_,i)=>i===0?'c':i===1?'detached':'n'+i));
 assert.equal(every.length,2);assert.equal(calls,6);
 console.log('PASS exact SQLite join, detached, mutated, deleted fragment, deduplication and batching. Controlled database; no production access.');db.close()
})().catch(e=>{console.error(e);process.exitCode=1});
