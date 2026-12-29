'use strict';
// D9 decisions, mapped source receipts and real excerpts are authentic. Applying
// the V5 worker's cache to these V4 contexts and feeding no-claim replies are
// controlled counterfactuals, not historical V5 cache events.
const fs=require('node:fs'),assert=require('node:assert/strict'),crypto=require('node:crypto'),ts=require(process.env.TYPESCRIPT_MODULE||'typescript');
const [file,discoverPath,ledgerPath]=process.argv.slice(2);
const d=JSON.parse(fs.readFileSync(ledgerPath,'utf8')),worker=fs.readFileSync(file,'utf8'),discover=fs.readFileSync(discoverPath,'utf8');
function declarations(src,names){
 const ast=ts.createSourceFile('source.ts',src,ts.ScriptTarget.Latest,true);
 return ast.statements.filter(n=>(ts.isFunctionDeclaration(n)&&names.includes(n.name?.text))||(ts.isVariableStatement(n)&&n.declarationList.declarations.some(x=>names.includes(x.name.getText(ast))))).map(n=>n.getText(ast).replace(/^export /,'')).join('\n');
}
const decl=declarations(worker,['fragmentNoAnswerKey','explicitEmptyClaims']);
const fragmentAst=ts.createSourceFile('worker.ts',worker,ts.ScriptTarget.Latest,true);
const fragment=fragmentAst.statements.find(x=>ts.isFunctionDeclaration(x)&&x.name?.text==='fragment').getText(fragmentAst);
const keyLine=fragment.match(/const noAnswerKey = [\s\S]*?;\n/)?.[0]??'';
const lookup=fragment.match(/const readBefore = [^;]+;/)[0];
const write=fragment.match(/rememberReadWithoutAnswer\([^;]+;/)[0];
const condition=fragment.match(/else if \(([^\n]+)\) \{\n\s*\/\/ The model read these pages/)[1];
const finalizer=fragment.match(/lastExplicitEmpty = explicitEmptyClaims\(raw\);/)?.[0]??'';
const cache=declarations(discover,['READ_WITHOUT_ANSWER_TTL_MS','READ_WITHOUT_ANSWER_MAX','readWithoutAnswer','questionKey','freshWithoutAnswer','rememberReadWithoutAnswer','readWithoutAnswerFor']);
const code=decl+'\n'+cache+'\nreturn {apply(ctx,brief,packetText,question,evidence,readable,raw){let lastExplicitEmpty=false; '+keyLine+'\n'+lookup+'\n'+finalizer+'\nif('+condition+'){'+write+'}return readBefore}, clear(){readWithoutAnswer.clear()}}';
const tr=ts.transpileModule(code,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});
assert.equal(tr.diagnostics.length,0);
let now=1_000_000;
const api=new Function('createHash','Date',tr.outputText)(crypto.createHash,{now:()=>now});
let checks=0,failures=[],scopePairs=0,exactRepeats=0,actualExcerpts=new Set(),groups=[];
function check(label,actual,expected){checks++;try{assert.deepEqual(actual,expected)}catch{failures.push({label,actual,expected})}}
function inputs(q,model,overrides={}){
 const evidence=[{id:'unit',description:'Evidence for the stated commercial mechanism',necessity:'REQUIRED'}];
 return {question:q,packetText:model,ctx:{claimed:{projectId:'project-diagnostic'},route:'configured-route',worker:{model:'configured-route'},why:"the answer did not survive Brain's own checks: 0 claim(s) offered, dropped {}"},brief:{question:q,scope:{geography:null,timeframe:null,population:model,definitions:null},acceptableSourceTypes:[],excludedSourceTypes:[],prohibitedEvidence:[]},evidence,...overrides};
}
function apply(input,urls=[],raw={claims:[]}){return [...api.apply(input.ctx,input.brief,input.packetText,input.question,input.evidence,urls.map(url=>({asked:url,url})),raw)]}
const byQuestion=new Map();
for(const row of d.research_decisions){let q=row.question;if(!byQuestion.has(q))byQuestion.set(q,[]);byQuestion.get(q).push(row)}
for(const [q,rows] of byQuestion){
 const models=[...new Set(rows.map(x=>x.model))];if(models.length<2)continue;
 groups.push({question:q,rows:rows.length,models:models.length});
 for(const b of models){
  const ids=d.commercial_model_maps[b]?.evidence_ids??[];
  const claims=ids.map(x=>d.claims[x]).filter(x=>x&&x.quote&&x.url);
  const urls=[...new Set(claims.map(x=>x.url))];
  if(!urls.length)continue;
  for(const x of claims)actualExcerpts.add(x.id);
  for(const a of models.filter(a=>a!==b)){
   api.clear();const ia=inputs(q,a),ib=inputs(q,b);
   apply(ia,urls);scopePairs++;
   check('real context: different mechanism '+a+' -> '+b+' '+q,apply(ib),[]);
   check('same brief retains source avoidance '+a+' '+q,apply(ia),urls);exactRepeats++;
  }
 }
}
// Explicit source/contract/route changes each invalidate the optimization.
const base=inputs('Which source proves a material claim?','real-scope'), u='https://example.invalid/controlled';
const variants=[
 ['project',{ctx:{...base.ctx,claimed:{projectId:'other'}}}],
 ['route',{ctx:{...base.ctx,route:'other-route'}}],
 ['packet',{packetText:'new exact context'}],
 ['geography',{brief:{...base.brief,scope:{...base.brief.scope,geography:'other'}}}],
 ['timeframe',{brief:{...base.brief,scope:{...base.brief.scope,timeframe:'other'}}}],
 ['definitions',{brief:{...base.brief,scope:{...base.brief.scope,definitions:['changed']}}}],
 ['required lane',{evidence:[{...base.evidence[0],description:'different required claim'}]}],
 ['acceptable',{brief:{...base.brief,acceptableSourceTypes:['published contract']}}],
 ['excluded',{brief:{...base.brief,excludedSourceTypes:['news']}}],
 ['prohibited',{brief:{...base.brief,prohibitedEvidence:['traffic']}}],
 ['long question tail',{question:'x'.repeat(601)+'one'}],
];
for(const [axis,ov] of variants){
 api.clear(); const a=axis==='long question tail'?{...base,question:'x'.repeat(601)+'two'}:base; const b={...base,...ov};
 apply(a,[u]);check('changed '+axis,apply(b),[]);check('same '+axis,apply(a),[u]);
}
for(const raw of [{},{claims:null},{claims:[null]},{claims:[1]},{claims:'none'},{claims:[],claim:'contradiction'},{claims:[],foo:'wrong'},{claims:[],Claims:[{claim:'contradiction'}]}]){
 api.clear();apply(base,[u],raw);check('malformed reply must not exclude source '+JSON.stringify(raw),apply(base),[]);
}
for(const raw of [{claims:[]},{claims:[],none_because:'off scope'}]){
 api.clear();apply(base,[u],raw);check('explicit no-claim response retained',apply(base),[u]);
}
api.clear();apply({...base,ctx:{...base.ctx,why:'no JSON in a 0-character reply: empty'}},[u],{claims:[]});check('provider empty does not cache',apply(base),[]);
api.clear();apply(base,[u]);now+=6*60*60_000-1;check('same exact context retains cache just before TTL',apply(base),[u]);now+=1;check('cache expires at original six-hour boundary',apply(base),[]);
api.clear();apply(base,[u]);check('repair/guidance wording does not defeat exact scope reuse',apply({...base,brief:{...base.brief,repair:{reason:'changed'},searchStrategy:'changed'}}),[u]);
// Reuse exact previous G4-11 per-address implementation, together with G4-75's
// actual worker hashed scope. Controlled clocks and negative completions, authentic
// retained source IDs/URLs in each mechanism; not observed historical TTL events.
const ttl=6*60*60_000;let timed=0,sourceIds=new Set();
for(const [model,map] of Object.entries(d.commercial_model_maps)){
 const receipts=(map.evidence_ids??[]).map(id=>d.claims[id]).filter(x=>x?.quote&&x?.url);
 const distinct=[...new Map(receipts.map(x=>[x.url,x])).values()];
 const q=d.research_decisions.find(x=>x.model===model)?.question;
 if(!q||distinct.length<2)continue;
 for (let i=0;i<distinct.length-1;i++){
   const a=distinct[i],b=distinct[i+1],ctx=inputs(q,model);
   timed++;sourceIds.add(a.id);sourceIds.add(b.id);api.clear();
   apply(ctx,[a.url]);now+=ttl-1;apply(ctx,[b.url]);
   check('both fresh '+a.id,apply(ctx),[a.url,b.url]);
   now+=1;
   check('aged source becomes eligible '+a.id,apply(ctx),[b.url]);
   // Actual re-observation renews precisely that URL, not an unrelated old entry.
   apply(ctx,[a.url]);check('actual new observation '+a.id,apply(ctx),[b.url,a.url]);
   now+=ttl-1;check('other source expires independently '+b.id,apply(ctx),[a.url]);
   const snapshot=api.apply(ctx.ctx,ctx.brief,ctx.packetText,ctx.question,ctx.evidence,[],{claims:[]});
   snapshot.add(b.url);check('reader mutation cannot poison cache '+b.id,apply(ctx),[a.url]);
   now+=1;check('both expire '+a.id,apply(ctx),[]);
 }
}
console.log(JSON.stringify({checks,passed:checks-failures.length,scopePairs,exactRepeats,actualExcerpts:actualExcerpts.size,groups,timed,sourceIds:sourceIds.size,failures},null,2));process.exitCode=failures.length?1:0;
