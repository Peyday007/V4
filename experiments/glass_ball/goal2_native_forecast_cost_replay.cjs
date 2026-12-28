'use strict';
// node runner TREE ORIGINAL_AUDIT_PATH red|green
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),assert=require('node:assert/strict'),ts=require('typescript');
const [root,auditFile,mode]=process.argv.slice(2);
const load=p=>fs.readFileSync(path.join(root,p),'utf8');
const audit=fs.readFileSync(auditFile);
assert.equal(crypto.createHash('sha1').update('blob '+audit.length+'\0').update(audit).digest('hex'),'c03b4d06a9f5c95681a79c25307bea2b281f465a');
assert(audit.toString().includes('They do not deduct outreach cost or payment fees'));
assert(audit.toString().includes('$0.47 a deal. No acquisition cost modelled.'));
const src=load('server/services/planning/revisionForecast.ts');
const file=ts.createSourceFile('forecast.ts',src,ts.ScriptTarget.Latest,true);assert.equal(file.parseDiagnostics.length,0);
const fixture=load('tests/fixtures/revisionForecast.ts');assert.match(fixture,/costCents: 10_000, maxContacts: 2000, windowDays: 30/);assert.match(fixture,/basisPoints: 290, fixedCents: 30/);assert.match(fixture,/maxOrders: 10, priceCents: 100_000/);
function statement(name){let found;function visit(n){if(found)return;if(ts.isVariableStatement(n)&&n.declarationList.declarations.some(x=>x.name.getText(file)===name))found=n;else ts.forEachChild(n,visit)}visit(file);return found?.getText(file)}
function fn(name){return file.statements.find(x=>ts.isFunctionDeclaration(x)&&x.name?.text===name)?.getText(file)?.replace(/^export /,'')||''}
function prop(name){let found;function visit(n){if(found)return;if(ts.isPropertyAssignment(n)&&n.name.getText(file)===name)found=n.initializer.getText(file);else ts.forEachChild(n,visit)}visit(file);return found}
function assignment(name){let found;function visit(n){if(found)return;if(ts.isExpressionStatement(n)&&ts.isBinaryExpression(n.expression)&&n.expression.left.getText(file)===name)found=n.getText(file);else ts.forEachChild(n,visit)}visit(file);return found}
function compile(s){let r=ts.transpileModule(s,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});assert.equal(r.diagnostics.length,0);return r.outputText}
function call(s,args,values){return new Function(...args,compile(s))(...values)}
const names=['sum','integer'];const helpers=names.map(statement).join('\n')+'\n'+fn('fixedExecutionCostShares')+'\n'+fn('reservedAcquisitionFact');
const allocationCode=[statement('costs'),statement('sharedFixedCents'),statement('fixedByLeg'),statement('fixedCents'),statement('fixedFor')].filter(Boolean).join('\n');
const allocate=(legs,steps)=>call(helpers+'\n'+allocationCode+'\nreturn {total:fixedCents, forecast:legs.map(l=>('+prop('fixedCost')+'))};',['legs','r','covered'],[legs,{steps},legs.flatMap(l=>l.stepIds)]);
const mkPath=(status='ESTIMATED')=>({channel:{status:'PROVEN',value:'published email'},acquisition:{method:'COLD_OUTREACH'},acquisitionCost:{status,value:0,low:0,high:0,basis:'direct contact hypothesis'}});
function cost(fixed,price,cap,fee,path=mkPath()){
 const old=statement('perOrder'); const stmt=assignment('path.acquisitionCost');assert(stmt);
 return call(helpers+'\n'+(old||'')+'\n'+stmt+'\nreturn path.acquisitionCost;',['path','l','fee','costs','fixedFor'],[path,{priceCents:price,maxOrders:cap},fee,()=>fixed,()=>fixed]);
}
const fail=[];const test=(n,f)=>{try{f();console.log('PASS '+n)}catch(e){fail.push(n);console.log('FAIL '+n+': '+e.message)}};
const fees={basisPoints:290,fixedCents:30};
const same=(a,b)=>assert(Math.abs(a-b)<1e-9,JSON.stringify({actual:a,expected:b}));
test('actual fixture reserve and fee: 10-order cap is not observed 10 orders; 1..10 bounds',()=>{const c=cost(10000,100000,10,fees);same(c.low,39.3);same(c.high,129.3);assert.equal(c.value,null);assert.equal(c.status,'PROVEN')});
test('explicit zero fixed cost gives exact sourced fee, not a fabricated acquisition observation',()=>{const c=cost(0,100000,10,fees);same(c.value,29.3);same(c.low,29.3);same(c.high,29.3)});
test('Nov23 missing fee inputs never convert the $9/$0.47 audit partial margin into a full supported cost',()=>{const c=cost(0,900,10,null);assert.equal(c.status,'UNKNOWN');assert.equal(c.value,null)});
test('malformed fee/reserve or zero cap cannot become established cost',()=>{for(const [f,p,q,v] of [[-1,100000,10,fees],[0,100000,0,fees],[0,100000,10,{basisPoints:10100,fixedCents:30}],[0,100000,10,{basisPoints:10,fixedCents:-30}]])assert.equal(cost(f,p,q,v).status,'UNKNOWN')});
test('uncosted route is not certified by fixed/fee evidence from direct-outreach schedule',()=>{const p=mkPath('UNKNOWN');p.acquisition.method='MARKETPLACE';const c=cost(10000,100000,10,fees,p);assert.equal(c.status,'UNKNOWN');assert.equal(c.value,null)});
test('two exact legs each pay their own reserve; common owner setup allocated once',()=>{const l=[{opportunityId:'a',stepIds:['a']},{opportunityId:'b',stepIds:['b']}];const x=allocate(l,[{id:'a',kind:'REACH',performer:'BRAIN',costCents:10000},{id:'b',kind:'REACH',performer:'BRAIN',costCents:8000},{id:'g',kind:'SETUP',performer:'OWNER',costCents:2000}]);assert.equal(x.total,20000);assert.deepEqual(x.forecast,[120,80]);assert.equal(x.forecast.reduce((a,b)=>a+b,0),200)});
test('single leg pays all fixed cost exactly once',()=>{const l=[{opportunityId:'a',stepIds:['a']}];const x=allocate(l,[{id:'a',kind:'REACH',performer:'BRAIN',costCents:10000},{id:'g',kind:'SETUP',performer:'OWNER',costCents:2000}]);assert.equal(x.total,12000);assert.deepEqual(x.forecast,[120])});
test('exact revision model identity changes when only the fixed cost record changes, even under unchanged watermark',()=>{
 const src=load('server/services/planning/revisionModel.ts');
 const f=ts.createSourceFile('revisionModel.ts',src,ts.ScriptTarget.Latest,true);
 const fn=f.statements.find(x=>ts.isFunctionDeclaration(x)&&x.name?.text==='loadRevisionModel');assert(fn);
 let expr;function seek(n){if(expr)return;if(ts.isPropertyAssignment(n)&&n.name.getText(f)==='identity'&&n.initializer.getText(f).startsWith('digestOf({ goal:'))expr=n.initializer.getText(f);else ts.forEachChild(n,seek)}seek(fn);assert(expr);
 const identity=new Function('goal','contract','knowledge','profileClaims','legs','digestOf',compile('return '+expr+';'));
 const args=[{intent:'same'},{digest:'same'},{watermark:'same',sources:new Map()},[]];
 const digestOf=x=>crypto.createHash('sha256').update(JSON.stringify(x)).digest('hex');
 const leg={model:{id:'same'},capacity:null,fees:{basisPoints:290,fixedCents:30},executionSuccess:null};
 const a=identity(...args,[{...leg,fixedCosts:{costCents:10000,maxContacts:2000,windowDays:30}}],digestOf);
 const b=identity(...args,[{...leg,fixedCosts:{costCents:20000,maxContacts:2000,windowDays:30}}],digestOf);
 assert.notEqual(a,b);
});
console.log((8-fail.length)+'/8 pass, failures='+JSON.stringify(fail));process.exitCode=mode==='red'?(fail.length?0:1):(fail.length?1:0);
