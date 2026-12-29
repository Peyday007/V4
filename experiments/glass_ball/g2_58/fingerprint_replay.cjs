'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),ts=require('typescript');
const [root,mode]=process.argv.slice(2);
const text=fs.readFileSync(root+'/server/services/planning/revisionModel.ts','utf8');
const ast=ts.createSourceFile('revisionModel.ts',text,ts.ScriptTarget.Latest,true);
const items=ast.statements.filter(s=>ts.isFunctionDeclaration(s)&&['revisionEvidenceFingerprint','sourceValidity'].includes(s.name?.text));
const compiled=ts.transpileModule(items.map(s=>s.getText(ast).replace(/^export /,'')).join('\n').replace(/\bimport\(/g,'readModule(')+'\nreturn revisionEvidenceFingerprint;', {compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});assert.equal(compiled.diagnostics.length,0);
const day=86400000,origin=Date.parse('2026-12-28T12:00:00Z');
async function fingerprint(source,now){const deps={'../../repos/cashCardFacts.ts':{cardFactsForProject:async()=>[{id:'card',kind:'EVIDENCE',claimId:'c'}]},'../../repos/research.ts':{claimSources:async()=>new Map([['c',source]])}}; const get=new Function('readModule','claimStates','digestOf','Date',compiled.outputText)(async p=>deps[p],async()=>[{id:'c',accepted:1,sourced:1}],JSON.stringify,{now:()=>now,parse:Date.parse});return get('controlled')}
(async()=>{const s={sourceUrl:'https://fixture.example/quote',sourceDate:new Date(origin).toISOString()};const expired={...s,validUntil:new Date(origin+10*day).toISOString()};const cases=[
 ['direct three-year age transition invalidates current fingerprint', async()=>assert.notEqual(await fingerprint(s,origin+1095*day),await fingerprint(s,origin+1095*day+1))],
 ['existing operational one-year transition retained',async()=>assert.notEqual(await fingerprint(s,origin+365*day),await fingerprint(s,origin+365*day+1))],
 ['existing explicit expiry retained',async()=>assert.notEqual(await fingerprint(expired,origin+10*day),await fingerprint(expired,origin+10*day+1))],
 ['unchanged source and validity keeps fingerprint',async()=>assert.equal(await fingerprint(s,origin+day),await fingerprint(s,origin+day+1))],
 ];let passed=0,failed=[];for(const [n,test] of cases){try{await test();passed++;console.log('PASS',n)}catch(e){failed.push(n);console.log('FAIL',n)}}console.log(JSON.stringify({mode,passed,failed}));assert.equal(failed.length,mode==='red'?1:0)})().catch(e=>{console.error(e);process.exitCode=1});
