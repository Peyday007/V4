/** Exact current target arithmetic, opening-ledger projection, current plan
 * composition and complete planSet module. Controlled ledger/pathway inputs;
 * actual workflow receipt only proves current observed plan-read boundary. */
const fs=require('node:fs'),assert=require('node:assert/strict'),crypto=require('node:crypto'),ts=require('typescript');
const file=p=>fs.readFileSync(p,'utf8'),sha=s=>crypto.createHash('sha256').update(s).digest('hex'),blob=s=>crypto.createHash('sha1').update('blob '+Buffer.byteLength(s)+'\0').update(s).digest('hex');
function compile(src,path){
 const tree=ts.createSourceFile(path,src,ts.ScriptTarget.Latest,true);assert.equal(tree.parseDiagnostics.length,0,path);
 const out=ts.transpileModule(src,{fileName:path,compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});
 assert.equal(out.diagnostics.filter(d=>d.category===ts.DiagnosticCategory.Error).length,0,path);return out.outputText;
}
function load(src,path,globals={}){
 const e={};new Function('exports','require',...Object.keys(globals),compile(src,path))(e,p=>{throw Error('unexpected dependency: '+p)},...Object.values(globals));return e;
}
function extract(src,path,names){
 const sf=ts.createSourceFile(path,src,ts.ScriptTarget.Latest,true);
 return sf.statements.filter(n=>names.includes(n.name?.text)||n.declarationList?.declarations.some(d=>names.includes(d.name?.text))).map(n=>n.getText(sf)).join('\n');
}
const [basePath,nextPath,targetPath,setPath,actualPath,wiringPath]=process.argv.slice(2);
const [base,next,target,set,actual,wiring]=[basePath,nextPath,targetPath,setPath,actualPath,wiringPath].map(file);
assert.equal(blob(base),'196e4ba699914f2f54bf5bb7edda1a2dd2ca7952');
assert.equal(blob(target),'6441d48af3e3864c24ae52ebdff5256c210cf562');
assert.equal(blob(set),'1c6e5458712b3672920c667617dd48443a901d49');
assert.equal(sha(actual),'ec43ddfad11ea293b5f82281175ee1374abc8822a92bbd46c2b0ae531db736c8');
assert.equal([...actual.matchAll(/^INTEGRITY .* OK CANDIDATE_ONLY/gm)].length,6);
assert.match(actual,/INTEGRITY wst_24d10f739866438190f3 INCOMPLETE the plan read did not finish within 296s/);
assert.match(actual,/GOALS: INTEGRITY INCOMPLETE/);
const tsTimes=[...actual.matchAll(/trace plan \+(\d+)ms \(\d+ms\) reconstruction/g)].map(m=>Number(m[1]));
const t=load(extract(target,'target.ts',['METRIC_RULES','achievedFrom']),'target-exact.ts');
const ps=load(set,'planSet.ts');
for(const [src,path] of [[base,'base-plan.ts'],[next,'next-plan.ts'],[wiring,'wiring.test.ts']])compile(src,path);
const make=src=>load(extract(src,'plan.ts',['EXECUTED_KINDS','openingLedgerFrom','reconcileObservedPlanSet','composeGoalReadings']),
 'plan-exact.ts',{achievedFrom:t.achievedFrom,...ps,
 planCalibration:()=>null,readTimelines:()=>({}),heldDistribution:()=>null,
 outcomeSupport:()=>null,tradeOffs:()=>[],legsOf:()=>null,readOutcome:()=>{throw Error('unexpected forecast')},
 });
const a=make(base),b=make(next);
const fact=(value,status='PROVEN')=>({value,status,basis:'controlled fixture',low:null,high:null});
function path(id,{buyer=id,executable=false,missing=['CONTACT_BUYER'],p50=1000,channel='EMAIL'}={}){
 return {opportunityId:id,title:id,origin:'EXISTING',producedBy:'SPREADSHEET',buyer:fact(buyer),channel:fact(channel),acquisition:{method:channel,basis:'controlled'},
  fulfiller:fact('operator'),frequency:fact('once'),correlationGroup:id,
  acquisitionCost:fact(10),fulfilmentCost:fact(20),capital:fact(20),daysToCash:fact(1),rights:fact(null,'UNKNOWN'),counts:{proven:5,estimated:0,unknown:1},
  contribution:{p10:0,p50,p90:p50+100},permissionsMissing:missing,executable,motivation:fact('need'),moves:[],notExecutable:[]};
}
const row=(opportunityId,kind,cents)=>({opportunityId,kind,cents});
function held(metric,rows){
 const totals={};for(const r of rows)totals[r.kind]=(totals[r.kind]||0)+r.cents;return t.achievedFrom(metric,totals);
}
const variant=(key,members)=>({key,members,changes:[],settledP10:0,settledP50:1,settledP90:2,committed:0});
function read(api,{metric='SETTLED_CASH',rows=[],paths=[],strategy=null,unavailable=false}){
 const amount=held(metric,rows),withIds=rows.filter(x=>x.opportunityId!==null);
 const ledger=unavailable?null:api.openingLedgerFrom(metric,withIds);
 const objective={requiredConfidence:{value:null},targets:{upside:{source:'UNSTATED'},downsideProtection:{source:'UNSTATED'}}};
 const rt=api.composeGoalReadings({objective,target:{achievedCents:amount,remainingCents:Math.max(0,100000-amount),daysLeft:30,capitalCeilingCents:null},
 portfolio:null,pathways:{pathways:paths},arrangements:[],reconstruction:strategy?{baseline:strategy,best:strategy,rounds:[]}:null,
 acceptance:{status:'CANDIDATE_ONLY',candidate:null,accepted:null},ledger});
 return {heldCents:amount,observed:rt.planSet.collections.observed,residual:rt.planSet.unattributedObserved,
 basis:rt.planSet.observedAttribution??null,plans:rt.planSet.plans.map(p=>({id:p.id,members:p.members,observed:p.observedCollections,authorized:p.attempts.authorized,executed:p.attempts.executed,acceptance:p.acceptance})),modelled:rt.planSet.collections.modelledP50};
}
const cases=[
 {name:'legacy positive',rows:[row('a','SETTLEMENT',60000),row(null,'SETTLEMENT',20000)],paths:[path('a')],want:[600,200]},
 {name:'unassigned refund',rows:[row('a','SETTLEMENT',60000),row(null,'REFUND',25000)],paths:[path('a')],want:[600,-250]},
 {name:'loss remains signed',metric:'CONTRIBUTION',rows:[row('a','CUSTOMER_PAYMENT',100000),row('b','COST',30000)],paths:[path('a'),path('b')],want:[700,0]},
 {name:'overlapping strategy',rows:[row('a','SETTLEMENT',60000),row('b','SETTLEMENT',20000)],paths:[path('a'),path('b')],strategy:variant('ab',['a','b']),want:[800,0]},
 {name:'distinct original rows on one shared customer grouping',rows:[row('a','SETTLEMENT',60000),row('b','SETTLEMENT',20000)],paths:[path('a',{buyer:'shared'}),path('b',{buyer:'shared'})],want:[800,0]},
 {name:'nonadditive commitment reconciliation',metric:'CONTRIBUTION',rows:[row('a','CUSTOMER_PAYMENT',100000),row('a','UNPAID_COMMITMENT',50000),row('b','COMMITMENT_PAID',50000)],paths:[path('a'),path('b')],want:[500,500]},
 {name:'unavailable ledger',rows:[row('a','SETTLEMENT',60000)],paths:[path('a')],unavailable:true,want:[0,600]},
 {name:'ledger row no current pathway',rows:[row('unknown','SETTLEMENT',40000)],paths:[path('a')],want:[0,400]},
 {name:'current authority remains granted',rows:[row('a','PIPELINE_AGREED',20000)],paths:[path('a',{executable:true,missing:[]})],want:[0,0]},
 {name:'revoked but prior payment',rows:[row('a','SETTLEMENT',60000)],paths:[path('a')],want:[600,0]},
 {name:'unsold current permission',rows:[],paths:[path('a',{executable:true,missing:[]})],want:[0,0]},
 {name:'negative total exact cents',rows:[row('a','REFUND',201),row(null,'REFUND',302)],paths:[path('a')],want:[-2.01,-3.02]},
];
const results=cases.map(c=>({name:c.name,before:read(a,c),after:read(b,c),want:c.want}));
console.log(JSON.stringify({actualRun:52290442643,actualArtifact:18050867334,actualWorkflowTextSha256:sha(actual),
 actualOutcome:'6 OK CANDIDATE_ONLY, 29 INCOMPLETE, no accepted plan proof',actualReconstructionMs:tsTimes,
 sourceBlobs:{base:blob(base),proposed:blob(next),target:blob(target),planSet:blob(set),wiring:blob(wiring)},controlled:results},null,2));
for(const c of results){
 assert.deepEqual([c.after.observed,c.after.residual],c.want,c.name);
 assert.equal(Math.round(c.after.observed*100)+Math.round(c.after.residual*100),c.after.heldCents,c.name);
 assert.equal(c.after.modelled,c.before.modelled,c.name);
 assert.deepEqual(c.after.plans.map(p=>[p.id,p.acceptance]),c.before.plans.map(p=>[p.id,p.acceptance]),c.name);
}
for(const c of results) assert.equal(c.after.basis,c.name==='unavailable ledger'?'OPENING_LEDGER_UNAVAILABLE':'OPENING_LEDGER_METRIC',c.name);
assert.equal(results.find(c=>c.name==='overlapping strategy').before.observed,1000);
assert.equal(results.find(c=>c.name==='revoked but prior payment').before.plans[0].authorized,true);
assert.deepEqual(results.find(c=>c.name==='revoked but prior payment').after.plans.map(p=>[p.authorized,p.executed]),[[false,true]]);
assert.deepEqual(results.find(c=>c.name==='current authority remains granted').after.plans.map(p=>[p.authorized,p.executed]),[[true,true]]);
assert.deepEqual(results.find(c=>c.name==='unsold current permission').after.plans.map(p=>[p.authorized,p.executed]),[[true,false]]);
