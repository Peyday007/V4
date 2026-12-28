'use strict';
// node replay.cjs TREE ORIGINAL_AUDIT_PATH red|green
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),ts=require('typescript');
const [root,auditFile,mode]=process.argv.slice(2);
const load=p=>fs.readFileSync(path.join(root,p),'utf8');
const audit=fs.readFileSync(auditFile);
const blob=crypto.createHash('sha1').update('blob '+audit.length+'\0').update(audit).digest('hex');
assert.equal(blob,'c03b4d06a9f5c95681a79c25307bea2b281f465a');
assert.match(audit.toString(),/wst_7b4fcbb5f2384f31b6c3/);
assert.match(audit.toString(),/gpr_7f5449d0d203428494f9/);
assert.match(audit.toString(),/CANDIDATE_ONLY/);
assert.match(audit.toString(),/spreadsheet-template buyers/i);
console.log('Actual Nov23 audit verified; native audited leg is existing projection, not original private rows.');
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

const fixture=new Function(compile(extracted(load('tests/investmentCommittee.test.ts'),['fact','leg','input','github','templates','audited'])+'\nreturn {fact,leg,input,audited};','fixture.ts'))();
const {fact,leg,input,audited}=fixture;
const reach=(l,metric='NET_CASH',days=30)=>committee.evidencedReach([l],metric,days);
const fail=[];
function test(name,fn){try{fn();console.log('PASS',name)}catch(e){fail.push(name);console.log('FAIL',name,e.message)}}
const quant=(l,days=30,remaining=1)=>committee.reviewRole('QUANT',input([l],{}, {remaining,daysLeft:days})).defects.some(x=>x.fact==='reach'&&x.critical);
test('actual audit projection: buyer class without order evidence contributes zero',()=>{
  assert.equal(committee.evidencedReach(audited.evidence.legs,'NET_CASH',16).total,0);
  assert.equal(committee.reviewRole('QUANT',audited).critical,true);
});
const counted=leg({path:{population:40,volume:fact(40),conversion:fact(null,'UNKNOWN')}});
test('reachable count without measured conversion contributes zero',()=>assert.equal(reach(counted).total,0));
test('explicit zero orders and zero measured conversion never become one sale',()=>{
  assert.equal(reach(leg({path:{volume:fact(0)}})).total,0);
  assert.equal(reach(leg({path:{population:40,volume:fact(40),conversion:fact(0)}})).total,0);
  assert.equal(reach(leg({path:{population:40,volume:fact(0),conversion:fact(0.5)}})).total,0);
});
test('known acquisition lower bound deducted for prospective net, gross unchanged',()=>{
  const l=leg({path:{acquisitionCost:fact(4)}});
  assert.equal(reach(l).total,880); assert.equal(reach(l,'GROSS_RECEIPTS').total,1160);
});
test('known late and closed legs cannot supply within-window reach, including agreements',()=>{
  const agreed={deals:2,gross:3000,net:2500};
  const late=leg({path:{daysToCash:fact(45),agreed}});
  assert.equal(reach(late).total,0);assert.equal(quant(late),true);
  assert.equal(reach(leg({path:{gaps:['CLOSED'],agreed}})).total,0);
  assert.equal(reach(leg({path:{gaps:['NOT_A_PURCHASE'],agreed}})).total,0);
});
test('invalid conversion does not manufacture demand',()=>assert.equal(reach(leg({path:{population:40,volume:fact(40),conversion:fact(1.5)}})).total,0));
test('positive controls: actual purchase-volume evidence, measured funnel and agreements survive',()=>{
  assert.equal(reach(leg()).total,1040);
  assert.equal(reach(leg({path:{population:40,volume:fact(40),conversion:{...fact(0.2,'ESTIMATED','measured range',0.1,0.25),measured:true}}})).total,260);
  assert.equal(reach(leg({path:{population:100,volume:fact(5),conversion:fact(0.25)}})).total,130);
  assert.equal(reach(leg({path:{volume:fact(12),gaps:['ONE_PAYER_REPEATS']}})).total,26);
  const agreement=leg({path:{volume:fact(null,'UNKNOWN'),agreed:{deals:2,gross:3000,net:2500}}});
  assert.equal(reach(agreement).total,2500);
  assert.equal(reach(agreement,'GROSS_RECEIPTS').total,3000);
  assert.equal(reach(leg({path:{daysToCash:fact(30)}})).total,1040);
});
console.log(JSON.stringify({fail,mode}));
if(mode==='red'){assert.equal(fail.length,6);process.exitCode=1;}else assert.deepEqual(fail,[]);
