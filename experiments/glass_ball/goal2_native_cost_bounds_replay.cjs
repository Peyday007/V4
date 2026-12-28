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
const actual=audit.toString().split('\n').filter(x=>x.includes('They do not deduct outreach cost or payment fees')||x.includes('The plan\'s $0.47 direct cost understates this.')||x.includes('They omit Stripe fees'));
assert.equal(actual.length,3);
const failures=[];
const test=(name,fn)=>{try{fn();console.log('PASS',name)}catch(e){failures.push(name);console.log('FAIL',name,e.message)}};
const read=(l,ev={},answers=[])=>committee.reviewRole('INVESTOR',{...input([l],{},ev,'FULL'),answers});
const known=leg({path:{acquisitionCost:fact(0,'PROVEN','controlled explicit zero per purchase')}});
const missing=leg({path:{acquisitionCost:fact(null,'UNKNOWN',actual[0])}});
const template=audited.evidence.legs.find(x=>x.opportunityId==='cop_templates');
const critical=(r,f)=>r.defects.some(x=>x.fact===f&&x.critical);
const opens=(r,f)=>r.open.some(x=>x.fact===f);
test('actual audit omission projection: $9 minus $0.47 is not established full economics without acquisition/fee binding',()=>{
 const l={...template,pathway:{...template.pathway,acquisitionCost:fact(null,'UNKNOWN',actual[0])}};
 const r=read(l,{remaining:10000,daysLeft:16});assert(opens(r,'economics'));
});
test('missing fulfilment or acquisition and estimated zero are not proven costs',()=>{
 for(const p of [{acquisitionCost:fact(null,'UNKNOWN')},{fulfilmentCost:fact(null,'UNKNOWN')},{acquisitionCost:fact(0,'ESTIMATED','owned inbox, no cash per contact')},{acquisitionCost:fact(5,'PROVEN','missing adverse high',2,null)}]){
  const r=read(leg({path:{acquisitionCost:fact(0),...p}}));assert(opens(r,'economics'),JSON.stringify(p));
 }
});
test('adverse acquisition high, not its centre, can eliminate margin',()=>{
 const p=leg({path:{acquisitionCost:fact(1,'PROVEN','measured acquisition range',1,40)}});
 assert(critical(read(p),'economics'));
});
test('known costs alone can show adverse loss even when another cost is unknown',()=>{
 assert(critical(read(leg({path:{fulfilmentCost:fact(40),acquisitionCost:fact(null,'UNKNOWN')}})),'economics'));
});
test('negative, nonfinite, inverted or contested supported cost cannot prove margin',()=>{
 for(const f of [fact(-1),fact(Infinity),fact(5,'PROVEN','inverted',10,2),{...fact(2),contested:'new quote'}]){
  const r=read(leg({path:{acquisitionCost:f}}));assert(opens(r,'economics'));
 }
});
test('unestablished capital and modeled/proven capital discrepancy under cap are held; actual over-cap is still critical',()=>{
 let l=leg({path:{capital:fact(null,'UNKNOWN'),acquisitionCost:fact(0)},demand:{capitalAtStart:0,unestablished:['money tied up']}});
 assert(opens(read(l,{capitalCeiling:375}),'capital'));
 l=leg({path:{capital:fact(400),acquisitionCost:fact(0)},demand:{capitalAtStart:0}});
 assert(critical(read(l,{capitalCeiling:375}),'capital'));
 assert(critical(read(leg({path:{acquisitionCost:fact(0)},demand:{capitalAtStart:500}}),{capitalCeiling:375}),'capital'));
 // Buyer-funded supplier commitments cannot be double charged against owner funding,
 // but are not certified without the actual dated funding/exposure sequence.
 const offset=leg({path:{capital:fact(400),acquisitionCost:fact(0)},demand:{capitalAtStart:0,cashStructure:'EVIDENCE: buyer pays first'}});
 const held=read(offset,{capitalCeiling:375});assert(opens(held,'capital'));assert(!critical(held,'capital'));
 const first=leg({id:'one',path:{capital:fact(120,'PROVEN','bounded capital',100,250),acquisitionCost:fact(0)},demand:{capitalAtStart:100}});
 const second=leg({id:'two',path:{capital:fact(120,'PROVEN','bounded capital',100,250),acquisitionCost:fact(0)},demand:{capitalAtStart:100}});
 const aggregate=committee.reviewRole('INVESTOR',input([first,second],{}, {capitalCeiling:375}, 'FULL'));
 assert(opens(aggregate,'capital'));assert(!critical(aggregate,'capital'));

});
test('generic sourced answer does not settle unbound economics or tied-money constraints',()=>{
 const r=read(missing);const q=r.open.find(x=>x.fact==='economics');assert(q);
 const ans={ideaTitle:committee.committeeIdeaTitle(q.research),claimId:'clm_control',text:actual[2],sourceUrl:'https://example.org/control'};
 const after=read(missing,{},[ans]);assert(opens(after,'economics'));assert.equal(after.settled[0].outcome,'UNKNOWN');
});
test('positive explicit zero acquisition, supported positive upper cost and capital withstand proof; historic audit still refused',()=>{
 assert.equal(read(known,{capitalCeiling:375}).verdict,'PASS');
 assert.equal(read(leg({path:{acquisitionCost:fact(4,'PROVEN','range',3,7)}}),{capitalCeiling:375}).verdict,'PASS');
 assert.equal(committee.reviewPlan(audited).blocks,true);
});
console.log(JSON.stringify({mode,failures}));
if(mode==='red'){assert.equal(failures.length,6);process.exitCode=1;}else assert.deepEqual(failures,[]);
