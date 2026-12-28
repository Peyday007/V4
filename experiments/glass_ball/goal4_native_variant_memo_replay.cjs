'use strict';
const fs = require('node:fs');
const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');
const { serialize } = require('node:v8');
const ts = require(process.env.TYPESCRIPT_PATH || 'typescript');
const [basePath, fixedPath, tracePath] = process.argv.slice(2);
function extract(path) {
  const source = fs.readFileSync(path, 'utf8');
  const sf = ts.createSourceFile(path, source, ts.ScriptTarget.Latest, true);
  assert.equal(sf.parseDiagnostics.length, 0);
  let evaluate, key, flagged;
  function visit(n) {
    if (ts.isVariableDeclaration(n) && n.name.getText(sf)==='evaluate' && n.initializer && ts.isArrowFunction(n.initializer)) evaluate=n.initializer.getText(sf);
    if (ts.isFunctionDeclaration(n) && n.name?.text==='variantMemoKey') key=n.getText(sf);
    if (ts.isFunctionDeclaration(n) && n.name?.text==='flagged') flagged=n.getText(sf);
    ts.forEachChild(n, visit);
  }
  visit(sf); assert.ok(evaluate && flagged);
  const body = `
    let evaluations=0, committeeReviews=0, uncached=0, headroomReach=null;
    const seen = new Map(), worlds=32, limits={beforeProof:100}, input={baseline:{}};
    const money=n=>String(n), budgetsAllowed=()=>({ceiling:100,beforeProof:100});
    const gatesOf=(s)=>s.changes.filter(c=>c.afterProof).map(c=>({id:c.gate,cost:c.cost}));
    const flagsOf=(s,p)=>headroomReach!==null && p.best.reach>headroomReach?[{kind:'HEADROOM',detail:String(headroomReach)}]:[];
    const COMMITTEE_REVIEWS_PER_PASS=5;
    const evaluator={evaluate:async p=>{
      const o=p.openings[0];
      const value=(o.price.value-o.directCost.value)*(p.contactsPerDay?.value??1)+(p.forceMeasured?-20:0)-(p.committed?.spend??0)-10*(p.gates?.length??0);
      return {basis:p.forceMeasured?'MEASURED':'COVERAGE',best:{reach:o.price.value/200,settledP10:value/2,settledP50:value,settledP90:value*2,members:[{opportunityId:o.opportunity.id,title:o.opportunity.title}],keptP50:value,dealsP50:o.volume.high??0}};
    }};
    ${key||''}
    const evaluate=${evaluate};
    ${flagged}
    return {evaluate,flagged,values:()=>[...seen.values()],count:()=>evaluations,head:v=>{headroomReach=v}};
  `;
  const tx=ts.transpileModule(body,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.None},reportDiagnostics:true});
  assert.equal(tx.diagnostics.filter(d=>d.category===ts.DiagnosticCategory.Error).length,0);
  return new Function('createHash','serialize',tx.outputText).bind(null,createHash,serialize);
}
function cases(trace) {
  const result=[]; let n=0,ms=0,ids=[];
  for(const l of trace.split('\n')) {
    let m=l.match(/shared frontier: (\d+) opening\(s\)/); if(m){n=+m[1];ids=[];ms=0;}
    m=l.match(/modelled (cop_[a-z0-9]+)/); if(m)ids.push(m[1]);
    m=l.match(/trace plan \+(\d+)ms .* reconstruction/); if(m)ms=+m[1];
    m=l.match(/INTEGRITY (wst_[a-z0-9]+) OK CANDIDATE_ONLY/); if(m && ids.length && ms)result.push({goal:m[1],frontier:n,ids,ms});
  } return result;
}
function state(c) {
  return {openings:c.ids.map((id,i)=>({opportunity:{id,title:id}, price:{value:75+i}, directCost:{value:3.88}, volume:{high:100}, evidence:{source:'controlled not market evidence'}})),contactsPerDay:{value:2},committed:10,changes:[{dimension:'PRICE',label:'same display label',detail:'controlled',cost:10,basis:'ASSUMPTION'}],program:[]};
}
const clone=structuredClone;
const controls=[
  ['price',s=>{s.openings[0].price.value=111;}],
  ['direct cost',s=>{s.openings[0].directCost.value=30;}],
  ['contact capacity',s=>{s.contactsPerDay.value=1;}],
  ['commitment over ceiling',s=>{s.committed=101;}],
  ['after-proof gate',s=>{s.changes[0].afterProof=true;s.changes[0].gate='x';}],
  ['order',s=>{s.openings.reverse();}],
  ['force measured',s=>{},true],
  ['headroom',s=>{},false,0.1],
  ['nonfinite vs null',s=>{s.openings[0].volume.high=Infinity;}],
  ['evidence change',s=>{s.openings[0].evidence.source='contradiction';}],
  ['program change',s=>{s.program=[{name:'changed'}];}],
  ['unencodable',s=>{s.openings[0].evidence.extra=()=>0;}],
];
async function run(factory,cohort){
  const rows=[];
  for(const c of cohort) {
    const s=state(c), warm=factory(), first=await warm.evaluate(s);
    const before=warm.count(); assert.deepEqual(await warm.evaluate(clone(s)),first);
    const dupHit=warm.count()===before;
    let mismatches=[],ignoredChanges=[],totalMs=0,fallback=true;
    for(const [name,mut,force=false,h=null] of controls){
      const f=factory(), g=factory(); await f.evaluate(s); const variant=clone(s);mut(variant); f.head(h);g.head(h);
      const t=process.hrtime.bigint();
      const actual=await f.evaluate(variant,32,force);
      totalMs+=Number(process.hrtime.bigint()-t)/1e6;
      const expected=await g.evaluate(variant,32,force);
      try{assert.deepEqual(actual,expected);}catch{mismatches.push(name);}
      // Cost of matching: unchanged engine output does not establish identical evidence.
      if(f.values().length!==2)ignoredChanges.push(name);
      if(name==='unencodable'){await f.evaluate(variant,32,force);fallback=f.values().length===3;}
    }
    const flagRows=[{key:'same',reach:.1,settledP50:1,implausible:[{kind:'RETURN',detail:'one'}]},{key:'same',reach:.2,settledP50:2,implausible:[{kind:'HEADROOM',detail:'two'}]}];
    rows.push({goal:c.goal,frontier:c.frontier,modelled:c.ids.length,reconstruction_ms:c.ms,dupHit,mismatches,ignoredChanges,unencodableRetained:fallback,distinctWarnings:warm.flagged([...flagRows,flagRows[0]],null).length,totalMs});
  }
  return rows;
}
(async()=>{
  const cohort=cases(fs.readFileSync(tracePath,'utf8'));assert.ok(cohort.length>=14);
  const old=await run(extract(basePath),cohort), fixed=await run(extract(fixedPath),cohort);
  assert.ok(old.every(r=>r.mismatches.length>=9 && r.distinctWarnings===1 && r.dupHit));
  assert.ok(fixed.every(r=>r.mismatches.length===0 && r.ignoredChanges.length===0 && r.distinctWarnings===2 && r.dupHit && r.unencodableRetained));
  console.log(JSON.stringify({scope:'captured goal and opening identifiers with controlled mutations and deterministic evaluator; not real native economics, actual stale hit incidence, or model qualification',cohort:cohort.length,reconstruction_ms:cohort.reduce((a,c)=>a+c.ms,0),old,fixed},null,2));
})().catch(e=>{console.error(e);process.exit(1);});
