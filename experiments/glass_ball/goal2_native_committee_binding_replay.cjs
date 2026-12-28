'use strict';
// node replay.cjs TREE ACTUAL_TERMINAL_LOG ACTUAL_CHEAP_LOG ACTUAL_GOALS3_TXT red|green
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),ts=require('typescript');
const [root,terminalFile,cheapFile,goalsFile,mode]=process.argv.slice(2);
const load=p=>fs.readFileSync(path.join(root,p),'utf8');
const sha=s=>crypto.createHash('sha256').update(s).digest('hex');
const terminal=fs.readFileSync(terminalFile,'utf8'),cheap=fs.readFileSync(cheapFile,'utf8'),goals=fs.readFileSync(goalsFile,'utf8');
assert.equal(sha(terminal),'019c24f77c3ed5da061bc2105ea6867eb58a7097558c01399f44335dcf2f4eb7');
assert.equal(sha(cheap),'ba2f9d38b8354b8ce118c0385d95ba1575c260fbe89cddbd328ad542ca601a09');
assert.equal(sha(goals),'f80afbf4699f2d5fc1d62ae716d00b3c7123175ef9aad1da2227fee49c6db5de');
const coverage=JSON.parse(terminal.match(/^\S+ GOALS_INTEGRITY_COVERAGE (\{.*\})$/m)[1]);
assert.equal(coverage.ids.length,35);assert.equal(coverage.results.filter(x=>x==='FAILED').length,5);
const id='wst_5e3a85b8ae854e2a9cc4';
assert.equal(coverage.results[coverage.ids.indexOf(id)],'FAILED');
assert.match(cheap,new RegExp('GOAL '+id+' Collect \\$10,000 in customer revenue within 30 days'));
assert.match(goals,new RegExp('INTEGRITY '+id+' ERROR the plan read did not finish within 360s'));
console.log('Actual objective/header and terminal timeout verified; 30/35 integrity reads OK, 5 failed. Controlled pathway below, not recovered private rows.');
function ast(src){const f=ts.createSourceFile('native.ts',src,ts.ScriptTarget.Latest,true);assert.equal(f.parseDiagnostics.length,0);return f;}
function extracted(src, names){
 const f=ast(src);return names.map(n=>{
 const s=f.statements.find(s=>(ts.isFunctionDeclaration(s)&&s.name?.text===n)||(ts.isVariableStatement(s)&&s.declarationList.declarations.some(d=>d.name.getText(f)===n)));
 assert(s,n);return s.getText(f).replace(/^export /,'');
 }).join('\n');
}
function compile(src,filename){const r=ts.transpileModule(src,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true,fileName:filename});assert.equal(r.diagnostics.length,0);return r.outputText;}
const cache=new Map();
function native(file){
 if(cache.has(file))return cache.get(file);
 const m={exports:{}};cache.set(file,m.exports);
 let src=load(file);
 if(file==='server/domain/types.ts') { const names=['CAPITAL_MECHANISMS','CAPITAL_REQUIREMENTS','CONSTRAINT_KINDS','INDUSTRY_NODE_KINDS','STRUCTURAL_FINDINGS']; src=extracted(src,names)+'\nexport {'+names.join(',')+'};'; }
 if(file==='server/services/goals/reconstruction.ts')src=extracted(src,['IMPLAUSIBLE_MULTIPLE','reconstructionImplausibility'])+'\nexport {IMPLAUSIBLE_MULTIPLE,reconstructionImplausibility};';
 const req=p=>p.startsWith('.')?native(path.posix.normalize(path.posix.join(path.posix.dirname(file),p))):require(p);
 new Function('require','module','exports',compile(src,file))(req,m,m.exports);
 return m.exports;
}
const committee=native('server/services/goals/committee.ts');
const toward=native('server/services/cash/towardTarget.ts');
const testSrc=load('tests/investmentCommittee.test.ts');
const fixture=new Function(compile(extracted(testSrc,['fact','leg'])+'\nreturn {fact,leg};','fixture.ts'))();
const {fact,leg}=fixture;
const controlled=leg({id:'cop_control',path:{
 revenuePerDeal:fact(300,'PROVEN','Comparable allergen meal-plan spreadsheets sell for $300 on the marketplace'),
 fulfilmentCost:fact(60),volume:fact(40),contribution:{p10:5000,p50:9600,p90:9600}},
 demand:{price:{p10:300,p50:300,p90:300},deals:{p10:40,p50:40,p90:40}}});
const pathway={...controlled.pathway,opportunityId:controlled.opportunityId},demand={...controlled.demand,opportunityId:controlled.opportunityId};
const model={portfolio:{demand:[demand]},portfolioInput:{openings:[{id:controlled.opportunityId}],days:30}};
const reading=(metric,pathwayOverride=pathway,targetOverride={})=>({goalId:id,target:{metric,metricLabel:metric==='CONTRIBUTION'?'contribution':'collected customer payments',remainingCents:1000000,daysLeft:30,capitalCeilingCents:200000,currency:'USD',...targetOverride},
 acceptance:{candidate:{opportunityIds:[controlled.opportunityId],reach:0.8,reachBasis:'COVERAGE',settledP50:12000}},portfolio:{demand:[demand],basis:'COVERAGE'},pathways:{pathways:[pathwayOverride]}});
const faulty=[];
const test=(name,fn)=>{try{fn();console.log('PASS',name)}catch(e){faulty.push(name);console.log('FAIL',name,e.message)}};
const gross=committee.committeeInputOf(reading('COLLECTED_CASH')), settled=committee.committeeInputOf(reading('SETTLED_CASH')), net=committee.committeeInputOf(reading('CONTRIBUTION'));
const role=(r,name)=>committee.reviewRole(name,r);
const reachDefect=r=>role(r,'QUANT').defects.some(d=>d.fact==='reach'&&d.critical);
test('actual objective kind retained; gross 12000 vs net 9600',()=>{
 assert.equal(gross.evidence.metric,'GROSS_RECEIPTS');assert.equal(settled.evidence.metric,'GROSS_RECEIPTS');assert.equal(net.evidence.metric,'NET_CASH');
 assert.equal(committee.evidencedReach(gross.evidence.legs,gross.evidence.metric).total,12000);
 assert.equal(committee.evidencedReach(net.evidence.legs,net.evidence.metric).total,9600);
 assert.equal(reachDefect(gross),false);assert.equal(reachDefect(settled),false);assert.equal(reachDefect(net),true);
 assert.equal(role(gross,'OWNER_PROXY').defects.some(d=>d.fact==='reach'),false);assert.equal(role(net,'OWNER_PROXY').defects.some(d=>d.fact==='reach'),true);
});
test('missing/unknown metric retains historical conservative default',()=>{
 for(const metric of [undefined,'NOT_A_METRIC']){const x=committee.committeeInputOf(reading(metric));assert.equal(x.evidence.metric,undefined);assert.equal(reachDefect(x),true)}
});
test('gross target still fails critical loss, late settlement, exceeded capital and unsupported price',()=>{
 const cases=[
 ['INVESTOR','economics',{...pathway,fulfilmentCost:fact(400)},{}],
 ['OPERATOR','payment',{...pathway,daysToCash:fact(45)},{}],
 ['INVESTOR','capital',{...pathway},{capitalCeilingCents:0}],
 ['SKEPTIC','price',{...pathway,gaps:['NOT_A_PURCHASE']},{}],
 ];
 for(const [roleName,kind,p,t] of cases){const x=committee.committeeInputOf(reading('COLLECTED_CASH',p,t));if(kind==='capital')x.evidence.legs[0].demand={...demand,capitalAtStart:500};assert(role(x,roleName).defects.some(d=>d.fact===kind&&d.critical),kind)}
});
const planSrc=load('server/services/goals/plan.ts');
const planText=extracted(planSrc,['EXPLORATION_HELD_MS','explored','INVENT_EVERY_MS','lastInvent','inventDue','reconstructionFor','committeeScorerOf','errorText']);
const run=new Function('sha256','committeeInputOf','variantDefectsScorer','sharedEvaluator','loadLibrary','loadStancePrior','reconstructPlan','inventEnabled','inventDirections','recordExploration',compile(planText+'\nreturn reconstructionFor;','native-plan.ts'))(
 sha,committee.committeeInputOf,committee.variantDefectsScorer,()=>({close:async()=>{}}),async()=>[],async()=>({}),()=>{throw Error('not injected')},()=>false,()=>{throw Error('not enabled')},async()=>{});
(async()=>{
 let n=0;
 const reconstruct=async p=>({marker:++n,defects:p.defectsOf({memberIds:[controlled.opportunityId],basis:'COVERAGE',reach:0.8,settledP50:12000,keptP50:9600}),exploration:null});
 const evalFor=async (metric,p,t={},m=model)=>run(m,0.9,{goalId:id,reconstruct,held:[controlled.opportunityId],executable:[controlled.opportunityId],committee:{goalId:id,target:reading(metric,p,t).target,pathways:[p]}});
 const a=await evalFor('COLLECTED_CASH',pathway),same=await evalFor('COLLECTED_CASH',structuredClone(pathway));
 const changed=await evalFor('COLLECTED_CASH',{...pathway,fulfilmentCost:fact(400)});
 const reverse=await evalFor('COLLECTED_CASH',pathway);
 const netChanged=await evalFor('CONTRIBUTION',pathway);
 const shortened=await evalFor('CONTRIBUTION',pathway,{daysLeft:1});
 const demandChanged=await evalFor('CONTRIBUTION',pathway,{daysLeft:1},{...model,portfolio:{demand:[{...demand,capitalAtStart:3000}]}});
 const repeat=await evalFor('CONTRIBUTION',pathway,{daysLeft:1},{...model,portfolio:{demand:[{...demand,capitalAtStart:3000}]}});
 test('unchanged read reuses, same-status economic change, objective and demand changes recompute',()=>{
 assert.equal(a.marker,same.marker);
 assert.notEqual(changed.marker,a.marker);
 assert(changed.defects.keys.some(k=>k.includes('economics')));
 assert.notEqual(reverse.marker,changed.marker);
 assert.notEqual(netChanged.marker,reverse.marker);
 assert(netChanged.defects.keys.some(k=>k.includes('reach')));
 assert.notEqual(shortened.marker,netChanged.marker);
 assert(shortened.defects.keys.some(k=>k.includes('payment')));
 assert.notEqual(demandChanged.marker,shortened.marker);
 assert(demandChanged.defects.keys.some(k=>k.includes('capital')));
 assert.equal(repeat.marker,demandChanged.marker);
 });
 console.log(JSON.stringify({gross:gross.evidence.metric??null,net:net.evidence.metric??null,grossQuantCritical:reachDefect(gross),netQuantCritical:reachDefect(net),reconstructionCalls:n,markers:[a,same,changed,reverse,netChanged,shortened,demandChanged,repeat].map(x=>x.marker),failed:faulty}));
 if(mode==='red'){assert.deepEqual(faulty,['actual objective kind retained; gross 12000 vs net 9600','unchanged read reuses, same-status economic change, objective and demand changes recompute']);process.exitCode=1;}
 else assert.deepEqual(faulty,[]);
})().catch(e=>{console.error(e);process.exitCode=1});
