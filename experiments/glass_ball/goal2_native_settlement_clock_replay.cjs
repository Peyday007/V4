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
const lines=audit.toString().split('\n');
const etsy=lines.find(x=>x.includes('generally be eligible for deposit 14 days after a sale'));
const stripe=lines.find(x=>x.includes('first payout typically arrives'));
assert(etsy&&stripe);
const failures=[];
const test=(name,fn)=>{try{fn();console.log('PASS',name)}catch(e){failures.push(name);console.log('FAIL',name,e.message)}};
const qleg=leg({path:{daysToCash:fact(null,'UNKNOWN','original settlement not established',3,60)}});
const role=(l,days=30,answers=[])=>committee.reviewRole('OPERATOR',{...input([l],{}, {daysLeft:days}, 'FULL'),answers});
const q=role(qleg).open.find(x=>x.fact==='payment');
assert(q);
const answer=(text,id='clm_1')=>({ideaTitle:committee.committeeIdeaTitle(q.research),claimId:id,text,sourceUrl:'https://example.org/'+id});
const verifyUnknown=(texts,days=30)=>{
 const r=role(qleg,days,texts.map((t,i)=>answer(t,'clm_'+i)));
 assert.equal(r.verdict,'UNKNOWN');assert(r.open.some(x=>x.fact==='payment'));
 assert(r.settled.every(x=>x.outcome==='UNKNOWN'));
};
test('actual audit: Etsy eligibility and uncertain payout cannot establish cash in 16 days',()=>verifyUnknown([etsy],16));
test('actual audit: Stripe typical payout is not a guaranteed usable-cash latest day',()=>verifyUnknown([stripe],16));
test('checkout, invoice terms, delivery days and precise text-only cash claim do not replace the structured clock',()=>{
 for(const t of ['Buyers pay at checkout through the marketplace','Buyers in this channel pay on net 60 terms after delivery','Delivery takes 3 days and invoice terms are net 60','Funds are usable in the owner bank account within 3 calendar days after agreement','Paid within 14 business days']) verifyUnknown([t]);
});
test('contradictory source claims retain an open clock instead of first-answer pass',()=>verifyUnknown(['Buyers pay at checkout','Funds are not available for 60 days']));
test('PROVEN range crossing window is UNKNOWN; malformed/partial/contested clocks are not passes',()=>{
 for(const f of [
  fact(12,'PROVEN','payment deadline range',3,45),
  fact(-2,'PROVEN','invalid negative clock',-2,-2),
  fact(5,'PROVEN','inverted range',8,2),
  fact(4,'PROVEN','only a lower bound',3,null),
  {...fact(3),contested:'provider terms conflict'},
 ]) assert.equal(role(leg({path:{daysToCash:f}})).verdict,'UNKNOWN',JSON.stringify(f));
});
test('already-agreed amount plus unknown remaining clock remains held, including a generic sourced-payment reply',()=>{
 const l=leg({path:{agreed:{deals:2,gross:3000,net:2500},daysToCash:qleg.pathway.daysToCash}});
 assert.equal(role(l,16,[answer('Buyers pay at checkout through the marketplace')]).verdict,'UNKNOWN');
 const whole=committee.reviewPlan({...input([l],{}, {daysLeft:16}, 'FULL'),answers:[answer('Buyers pay at checkout through the marketplace')]});
 assert.equal(whole.blocks,true);
});
test('actual historical audited candidate remains refused',()=>{assert.equal(committee.reviewPlan(audited).blocks,true);});
test('valid proven point and known bounded range inside deadline pass; known late minimum blocks',()=>{
 assert.equal(role(leg({path:{daysToCash:fact(0)}})).verdict,'PASS');
 assert.equal(role(leg({path:{daysToCash:fact(30)}})).verdict,'PASS');
 assert.equal(role(leg({path:{daysToCash:fact(15,'PROVEN','bounded actual cash clock',5,30)}})).verdict,'PASS');
 const late=role(leg({path:{daysToCash:fact(45,'PROVEN','documented earliest cash',35,55)}}));
 assert.equal(late.verdict,'FAIL');assert(late.defects.some(x=>x.fact==='payment'&&x.critical));
 // Exact receipt evidence changes the structured pathway; earlier unresolved text cannot prevent positive clock.
 assert.equal(role(leg({path:{agreed:{deals:2,gross:3000,net:2500},daysToCash:fact(2)}}),16,[answer('Buyers pay at checkout')]).verdict,'PASS');
});
console.log(JSON.stringify({mode,failures}));
if(mode==='red'){assert.equal(failures.length,6);process.exitCode=1;}else assert.deepEqual(failures,[]);
