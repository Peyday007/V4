'use strict';
// Actual audit's historical price/cost are preserved; reserve, fees and order counts below are CONTROLLED diagnostics.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),ts=require('typescript');
const [root,auditPath,mode]=process.argv.slice(2);
const audit=fs.readFileSync(auditPath);
assert.equal(crypto.createHash('sha1').update('blob '+audit.length+'\0').update(audit).digest('hex'),'c03b4d06a9f5c95681a79c25307bea2b281f465a');
assert(audit.toString().includes('$0.47 a deal. No acquisition cost modelled.'));
assert(audit.toString().includes('They do not deduct outreach cost or payment fees'));
const load=p=>fs.readFileSync(path.join(root,p),'utf8');
function extract(src,names){const f=ts.createSourceFile('native.ts',src,ts.ScriptTarget.Latest,true);assert.equal(f.parseDiagnostics.length,0);return names.map(n=>{const s=f.statements.find(s=>(ts.isFunctionDeclaration(s)&&s.name?.text===n)||(ts.isVariableStatement(s)&&s.declarationList.declarations.some(d=>d.name.getText(f)===n)));assert(s,n);return s.getText(f).replace(/^export /,'')}).join('\n')}
function compile(src,file){const r=ts.transpileModule(src,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true,fileName:file});assert.equal(r.diagnostics.length,0);return r.outputText}
const cache=new Map();
function native(file){if(cache.has(file))return cache.get(file);const m={exports:{}};cache.set(file,m.exports);let src=load(file);if(file==='server/domain/types.ts'){const names=['CAPITAL_MECHANISMS','CAPITAL_REQUIREMENTS','CONSTRAINT_KINDS','INDUSTRY_NODE_KINDS','STRUCTURAL_FINDINGS'];src=extract(src,names)+'\nexport {'+names.join(',')+'};'}if(file==='server/services/goals/reconstruction.ts')src=extract(src,['IMPLAUSIBLE_MULTIPLE','reconstructionImplausibility'])+'\nexport {IMPLAUSIBLE_MULTIPLE,reconstructionImplausibility};';const req=p=>p.startsWith('.')?native(path.posix.normalize(path.posix.join(path.posix.dirname(file),p))):require(p);new Function('require','module','exports',compile(src,file))(req,m,m.exports);return m.exports}
const committee=native('server/services/goals/committee.ts');
const {fact,leg,input,audited}=new Function(compile(extract(load('tests/investmentCommittee.test.ts'),['fact','leg','input','github','templates','audited'])+'\nreturn {fact,leg,input,audited};','fixture.ts'))();
const reserve=new Function(compile(extract(load('server/services/planning/revisionForecast.ts'),['integer','reservedAcquisitionFact'])+'\nreturn reservedAcquisitionFact;','fixture.ts'))();
const template=audited.evidence.legs.find(x=>x.opportunityId==='cop_templates');
const cost=(fixed=2000,cap=10,fee={basisPoints:0,fixedCents:50})=>reserve({channel:{status:'PROVEN'},acquisition:{method:'COLD_OUTREACH'},acquisitionCost:{status:'ESTIMATED'}},fixed,900,cap,fee);
const controlled=(acquisitionCost=cost(),volume=3)=>leg({path:{...template.pathway,channel:fact('controlled exact channel'),acquisitionCost,volume:fact(volume),capital:fact(20)},demand:{capitalAtStart:20,deals:{p10:0,p50:3,p90:10}}});
const read=l=>committee.reviewRole('INVESTOR',input([l],{},{capitalCeiling:375},'FULL'));
const critical=r=>r.defects.some(d=>d.fact==='economics'&&d.critical);
const open=r=>r.open.find(q=>q.fact==='economics');
const reach=(l,metric='NET_CASH')=>committee.evidencedReach([l],metric).total;
const same=(a,b)=>assert(Math.abs(a-b)<1e-8,JSON.stringify({a,b}));
const failed=[];function test(n,f){try{f();console.log('PASS',n)}catch(e){failed.push(n);console.log('FAIL',n,e.message)}}
test('historical $9/$0.47 omitted fees: unchanged real-audit negative control',()=>{assert(open(read({...template,pathway:{...template.pathway,acquisitionCost:cost(2000,10,null)}})));assert(committee.reviewPlan(audited).blocks)});
test('controlled 3-order possible positive batch: one-order loss holds rather than irreversibly rejects',()=>{const r=read(controlled());assert(!critical(r));assert(open(r));assert.match(open(r).question,/3 completed/);});
test('known max two orders cannot clear fixed cost at adverse price and direct costs',()=>{assert(critical(read(controlled(cost(2000,2),2))))});
test('positive one-order downside retains economics pass',()=>{const r=read(controlled(cost(300,10)));assert(!critical(r));assert(!open(r));});
test('supported order count below cap: subtract full reserve once, not reserve divided by max capacity',()=>{same(reach(controlled(cost(),2)),0);same(reach(controlled(cost(),3)),4.09);same(reach(controlled(cost(),10)),60.3);same(reach(controlled(cost(),2),'GROSS_RECEIPTS'),18)});
test('supported volume over hard schedule cap never increases projected or gross reach',()=>{same(reach(controlled(cost(2000,3),13)),4.09);same(reach(controlled(cost(2000,3),13),'GROSS_RECEIPTS'),27)});
test('malformed allocation metadata cannot become positive economics or net reach',()=>{const c=cost();const bad={...c,windowCost:{...c.windowCost,fixedReserveCents:0}};assert(open(read(controlled(bad))));same(reach(controlled(bad)),0)});
test('zero orders and at exact break-even not profit; cap cannot turn a loss into reach',()=>{same(reach(controlled(cost(),0)),0);assert(critical(read(controlled(cost(1606,2),2))));same(reach(controlled(cost(1606,2),2)),0)});
test('new reserve/fee assumptions bind specialist input fingerprint',()=>{const a=input([controlled(cost())]);const b=input([controlled(cost(2100))]);assert.notEqual(committee.committeeFingerprint(a),committee.committeeFingerprint(b))});
test('agreement scoped to same schedule pays fixed and fees once; no net without valid metadata',()=>{const l=controlled(cost(),0);l.pathway.agreed={deals:3,gross:27,net:25.59};same(reach(l),4.09);same(reach(l,'GROSS_RECEIPTS'),27);l.pathway.acquisitionCost.windowCost={...l.pathway.acquisitionCost.windowCost,fixedReserveCents:0};same(reach(l),0);same(reach(l,'GROSS_RECEIPTS'),0)});
console.log(JSON.stringify({mode,passed:10-failed.length,failed}));if(mode==='red')assert(failed.length>=3);else assert.deepEqual(failed,[]);
