'use strict';
// The audit anchors reported payout timing. All transaction schedules below are controlled diagnostics.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),ts=require('typescript'),assert=require('node:assert/strict');
const [root,auditPath,mode]=process.argv.slice(2),audit=fs.readFileSync(auditPath);
assert.equal(crypto.createHash('sha1').update('blob '+audit.length+'\0').update(audit).digest('hex'),'c03b4d06a9f5c95681a79c25307bea2b281f465a');
assert(audit.toString().includes('Cash in 3.87 days (arr_f3a2). arr_96aa: 8–21 days.'));
assert(audit.toString().includes('eligible for deposit 14 days after a sale'));
const read=p=>fs.readFileSync(path.join(root,p),'utf8');
const parse=(p)=>ts.createSourceFile(p,read(p),ts.ScriptTarget.Latest,true);
const declaration=(a,n)=>a.statements.find(st=>ts.isFunctionDeclaration(st)&&st.name?.text===n);
const compile=(s)=>{const r=ts.transpileModule(s,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});assert.equal(r.diagnostics.length,0);return r.outputText};
const d=parse('server/domain/sessionPlanning.ts'),f=parse('server/services/planning/revisionForecast.ts');
const ds=['cashTrace','cashEntryProblem','cashSettlementDay'].filter(n=>declaration(d,n));
const domain=new Function(compile(ds.map(n=>declaration(d,n).getText(d).replace(/^export /,'')).join('\n')+'\nreturn {'+ds.join(',')+'};'))();
const ev=declaration(f,'evaluateRevision');
function findIn(root,pred){let result;function walk(n){if(result)return;if(pred(n))result=n;else ts.forEachChild(n,walk)}walk(root);return result}
const variable=(name)=>findIn(ev,x=>ts.isVariableDeclaration(x)&&x.name.getText(f)===name);
const preBank=variable('preBankVariable'),beforeBank=variable('beforeBank');
const sum=xs=>xs.reduce((a,b)=>a+b,0);
const forecastVar=(name,args,val)=>new Function(...args,compile('const '+variable(name).getText(f)+';return '+name+';'))(...val);
const trace=(cash,{windowDays=14,exposureCapCents=6000,totalSpendCapCents=100000,proofDay=14}={})=>domain.cashTrace({cash,proofDay},{windowDays,exposureCapCents,totalSpendCapCents});
const out=(day,amountCents,stepId='deliver',kind='SPEND')=>({day,amountCents,kind,stepId,label:'controlled cost'});
const bank=(day,settlesDay,amountCents)=>({day,settlesDay,amountCents,kind:'RECEIPT',label:'controlled receipt',stepId:'collect'});
const fnd=(day,amountCents)=>({day,amountCents,kind:'FUNDING',label:'controlled float'});
const leg={stepIds:['deliver','collect'],settlesDay:14};
const steps=[{id:'deliver',kind:'DELIVER'},{id:'collect',kind:'COLLECT'}];
let passed=0,failed=[];
function test(name,fn){try{fn();passed++;console.log('PASS',name)}catch(e){failed.push(name);console.log('FAIL',name,String(e.message).split('\n')[0])}}
test('actual payout contradiction 3.87 vs 14 days: same-bank-day supplier spend cannot assume bank cash already available',()=>{
 const v=trace([bank(4,14,9000),out(14,8000)]);assert.equal(v.maxExposureCents,8000);assert.equal(v.minCashCents,-2000);assert.equal(v.minCashDay,14);
 const reverse=trace([out(14,8000),bank(4,14,9000)]);assert.deepEqual(reverse,v);
});
test('receipt already settled on earlier day can finance next-day cash safely',()=>{
 const v=trace([bank(4,13,9000),out(14,8000)]);assert.equal(v.maxExposureCents,0);assert(v.minCashCents>=0);
});
test('invoice inside target is not collected when bank date outside target',()=>{
 const v=trace([bank(4,14,9000)],{windowDays:10});assert.equal(v.collectedInWindowCents,0);assert.equal(v.collectedCents,9000);
});
test('invalid reversed dates and noninteger cash rejected, valid receipt control',()=>{
 assert(domain.cashEntryProblem);assert(domain.cashEntryProblem(bank(14,4,9000)));assert(domain.cashEntryProblem(out(4,0.1)));assert(domain.cashEntryProblem(out(-1,9000)));assert(!domain.cashEntryProblem(bank(4,14,9000)));
 assert.equal(trace([bank(14,4,9000)],{windowDays:10}).collectedInWindowCents,0);
});
test('both aggregate and per-leg before-bank reserves include same-day variable cash and fees',()=>{
 const cash=[out(13,1000),out(14,7000),out(14,300,'collect','FEE'),out(15,9000)],r={cash,steps};
 assert.equal(forecastVar('preBankVariable',['r','legs','sum'],[r,[leg],sum]),8300);
 assert.deepEqual(forecastVar('beforeBank',['r','l'],[r,leg]).map(e=>e.amountCents),[1000,7000,300]);
});
test('planned same-day funding is not assumed available for that day, but prior-day funding still covers spend in structural trace',()=>{
 const terms={exposureCapCents:null,totalSpendCapCents:null};
 assert.equal(trace([fnd(4,8000),out(4,8000)],terms).minCashCents,-8000);assert.equal(trace([fnd(3,8000),out(4,8000)],terms).minCashCents,0);
});
test('fixed forecast explicitly refuses unverified owner float and cash shortfall, not an optimistic aggregate total',()=>{
 const funding=findIn(ev,x=>ts.isIfStatement(x)&&x.expression.getText(f).includes("c.kind === 'FUNDING'"));
 const shortage=findIn(ev,x=>ts.isIfStatement(x)&&x.expression.getText(f).includes('trace.minCashCents < 0'));
 const entry=findIn(ev,x=>ts.isIfStatement(x)&&x.expression.getText(f).includes('cashEntryProblem'));
 assert(funding&&shortage&&entry);const gaps=[];const go=(n,args,vals)=>new Function(...args,compile(n.getText(f)))(...vals);
 go(funding,['r','gap'],[{cash:[fnd(3,8000)]},(...x)=>gaps.push(x)]);assert.equal(gaps.length,1);
 go(funding,['r','gap'],[{cash:[bank(4,14,9000)]},(...x)=>gaps.push(x)]);assert.equal(gaps.length,1);
 go(shortage,['trace','gap'],[{minCashCents:-2000,minCashDay:14},(...x)=>gaps.push(x)]);assert.equal(gaps.length,2);
 go(shortage,['trace','gap'],[{minCashCents:0},(...x)=>gaps.push(x)]);assert.equal(gaps.length,2);
});
console.log(JSON.stringify({mode,passed,failed}));if(mode==='red')assert(failed.length>=5);else assert.deepEqual(failed,[]);
