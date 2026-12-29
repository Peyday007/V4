'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),ts=require('typescript');
const [root,mode]=process.argv.slice(2);
const text=fs.readFileSync(root+'/server/services/planning/revisionModel.ts','utf8'),ast=ts.createSourceFile('revisionModel.ts',text,ts.ScriptTarget.Latest,true);
const items=ast.statements.filter(s=>ts.isFunctionDeclaration(s)&&['revisionEvidenceFingerprint','sourceValidity'].includes(s.name?.text));
const compiled=ts.transpileModule(items.map(s=>s.getText(ast).replace(/^export /,'')).join('\n').replace(/\bimport\(/g,'readModule(')+'\nreturn revisionEvidenceFingerprint;', {compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});assert.equal(compiled.diagnostics.length,0);
const day=86400000,origin=Date.parse('2026-12-28T12:00:00Z');
const base={sourceUrl:'https://fixture.example/quote',sourceDate:new Date(origin).toISOString()},card=[{id:'card',kind:'EVIDENCE',claimId:'c'}],graph=[{id:'g',status:'OBSERVED',sourceClaimId:'graph',low:20,high:40}],opening=[{id:'o',sourceClaimId:'opening',payer:'fixture buyers',priceCents:100000,currency:'USD'}];
async function fingerprint({c=base,g=base,o=base,now=origin+day,graphRows=graph,openingRows=opening,withdrawn=[]}={}){
 const sourceMap=new Map([['c',c],['graph',g],['opening',o]]);
 const deps={'../../repos/cashCardFacts.ts':{cardFactsForProject:async()=>card},'../../repos/research.ts':{claimSources:async ids=>new Map(ids.filter(x=>sourceMap.has(x)).map(id=>[id,sourceMap.get(id)]))},'../../repos/construction.ts':{listProjectConstructionFacts:async()=>graphRows},'../../repos/cashPortfolio.ts':{listOpportunities:async()=>openingRows}};
 const get=new Function('readModule','claimStates','digestOf','Date',compiled.outputText)(async p=>deps[p],async ids=>ids.map(id=>({id,accepted:withdrawn.includes(id)?0:1,sourced:1})),JSON.stringify,{now:()=>now,parse:Date.parse});return get('controlled');
}
const change=async(a,b)=>assert.notEqual(await fingerprint(a),await fingerprint(b));
const unchanged=async(a,b)=>assert.equal(await fingerprint(a),await fingerprint(b));
(async()=>{const expired={...base,validUntil:new Date(origin+10*day).toISOString()};
 const cases=[
 ['graph-only source expiry changes fingerprint',()=>change({g:expired,now:origin+10*day},{g:expired,now:origin+10*day+1})],
 ['graph claim withdrawal changes fingerprint',()=>change({}, {withdrawn:['graph']})],
 ['opening claim invalidation changes fingerprint',()=>change({}, {o:{...base,invalidationMetAt:new Date(origin).toISOString()}})],
 ['changed graph observation bounds changes fingerprint',()=>change({}, {graphRows:[{...graph[0],high:41}]})],
 ['removed or demoted graph observation changes fingerprint',()=>change({}, {graphRows:[{...graph[0],status:'ASSUMED'}]})],
 ['changed opening price changes fingerprint',()=>change({}, {openingRows:[{...opening[0],priceCents:100001}]})],
 ['card direct three-year cutoff retained',()=>change({now:origin+1095*day},{now:origin+1095*day+1})],
 ['card operational one-year cutoff retained',()=>change({now:origin+365*day},{now:origin+365*day+1})],
 ['card explicit expiry retained',()=>change({c:expired,now:origin+10*day},{c:expired,now:origin+10*day+1})],
 ['unchanged fingerprint',()=>unchanged({},{now:origin+day+1})],
 ['new unsourced/assumed graph row not included',()=>unchanged({},{graphRows:[...graph,{id:'x',status:'ASSUMED',sourceClaimId:'unknown'}]})],
 ];
 let passed=0,failed=[];for(const [n,test] of cases){try{await test();passed++;console.log('PASS',n)}catch(e){failed.push(n);console.log('FAIL',n)}}console.log(JSON.stringify({mode,passed,failed}));assert.equal(failed.length,mode==='red'?6:0);
})().catch(e=>{console.error(e);process.exitCode=1});
