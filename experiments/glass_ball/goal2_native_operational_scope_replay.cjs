'use strict';
// Exact saved source with actual audit payment timing; structured outcome counts/profiles are controlled.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),ts=require('typescript');
const [root,auditPath,mode]=process.argv.slice(2);
const audit=fs.readFileSync(auditPath);
assert.equal(crypto.createHash('sha1').update('blob '+audit.length+'\0').update(audit).digest('hex'),'c03b4d06a9f5c95681a79c25307bea2b281f465a');
const auditText=audit.toString();
assert(auditText.includes('Cash in 3.87 days (arr_f3a2). arr_96aa: 8–21 days.'));
assert(auditText.includes('eligible for deposit 14 days after a sale'));
assert(auditText.includes('They do not deduct outreach cost or payment fees'));
const read=p=>fs.readFileSync(path.join(root,p),'utf8');
const compile=(s,f)=>{const r=ts.transpileModule(s,{fileName:f,compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});assert.equal(r.diagnostics.length,0,f);return r.outputText};
const parse=(s,f)=>{const a=ts.createSourceFile(f,s,ts.ScriptTarget.Latest,true);assert.equal(a.parseDiagnostics.length,0);return a};
const src=(f)=>parse(read(f),f);
const cache=new Map();
function native(f){if(cache.has(f))return cache.get(f);const m={exports:{}};cache.set(f,m.exports);new Function('require','module','exports',compile(read(f),f))(p=>p.startsWith('.')?native(path.posix.normalize(path.posix.join(path.posix.dirname(f),p))):require(p),m,m.exports);return m.exports}
const quant=native('server/services/quant/reconstruct.ts');
const knowledgeAST=src('server/services/quant/knowledge.ts');
const sourceDecl=(a,n)=>a.statements.find(st=>(ts.isFunctionDeclaration(st)&&st.name?.text===n)||(ts.isVariableStatement(st)&&st.declarationList.declarations.some(d=>d.name.getText(a)===n)));
const extract=(a,names)=>names.map(n=>{const st=sourceDecl(a,n);assert(st,n);return st.getText(a).replace(/^export /,'')}).join('\n');
const kNames=['CASH_QUANTITIES','priceBand','contextOf','executionContext','lineageOf','factObservationCache','factObservations','holdsOwnEvidence','observationsFor','nodeFor','inferCashQuantity'];
const {nodeFor,inferCashQuantity}=new Function('reconstruct',compile(extract(knowledgeAST,kNames)+'\nreturn {nodeFor,inferCashQuantity};','knowledge-slice.ts'))(quant.reconstruct);
const d=src('server/domain/sessionPlanning.ts');const domainNames=['canonical','digestOf'];
for(const n of ['executionOutcomeScope','matchesExecutionOutcomeScope'])if(sourceDecl(d,n))domainNames.push(n);
const domain=new Function('createHash',compile(extract(d,domainNames)+'\nreturn {'+domainNames.join(',')+'};','domain-slice.ts'))(crypto.createHash);
const rm=src('server/services/planning/revisionModel.ts');
const opDecl=sourceDecl(rm,'operationalEstimate');assert(opDecl);
const rmNames=['integer','operationalEstimate'];
const method=new Function('inferCashQuantity','nodeFor','reconstruct',compile(extract(rm,rmNames)+'\nreturn operationalEstimate;','revisionModel-slice.ts'))(inferCashQuantity,nodeFor,quant.reconstruct);
const loadFn=sourceDecl(rm,'loadRevisionModel');
let init, scopeDecl;
function visit(x){if(ts.isPropertyAssignment(x)&&x.name.getText(rm)==='executionSuccess')init=x.initializer;if(ts.isVariableDeclaration(x)&&x.name.getText(rm)==='operationalScope')scopeDecl=x;ts.forEachChild(x,visit)}
visit(loadFn);assert(init);
const evaluateModel=new Function('l','one','contract','operationalKnowledge','operationalEstimate','executionOutcomeScope',compile((scopeDecl?'const '+scopeDecl.getText(rm)+';\n':'')+'return '+init.getText(rm)+';','load-slice.ts'));
const schedule=(delivery,payment,refund=30)=>({l:{stepIds:[],opportunityId:'o',startDay:1,lastContactDay:10,deliveryDay:10+delivery,settlesDay:10+payment},contract:{terms:{windowDays:refund}}});
const opportunity={id:'o',title:'CONTROLLED audit timing template',mechanism:'SERVICE_FEE',industry:'bookkeeping',priceCents:900,deliveryMethod:'remote',paymentTerms:'card'};
const def={executionSuccess:'DELIVERED_ACCEPTED_SETTLED_NO_REFUND',executionDelivery:'DELIVERED_ACCEPTED_ON_TIME',executionPayment:'SETTLED_ON_TIME',executionRefund:'NO_REFUND'};
const row=(field,withinDays,refundDays=30,successes=999999,trials=1000000,id=field)=>({field,id,claimId:id,opportunityId:'o',kind:'EVIDENCE',createdAt:'2026-11-23',value:JSON.stringify({definition:def[field],unit:'ORDER',successes,trials,...(field==='executionRefund'?{}:{withinDays}),...(field==='executionRefund'||field==='executionSuccess'?{refundDays}: {})})});
const readModel=(sched,rows)=>{
 const k={facts:rows,opportunities:new Map([['o',opportunity]]),sources:new Map(rows.map(r=>[r.id,{sourceUrl:'https://controlled.invalid/'+r.id,sourceDate:'2026-11-23'}])),estimates:new Map(),routeMoney:new Map()};
 return evaluateModel(sched.l,{opportunity},sched.contract,k,method,domain.executionOutcomeScope);
};
const valid=e=>Boolean(e?.distributionJustified&&!e.contested);
const records=(d,p,refund=30)=>[row('executionDelivery',d),row('executionPayment',p),row('executionRefund',undefined,refund)];
const f=src('server/services/planning/revisionForecast.ts');const evalFn=sourceDecl(f,'evaluateRevision');
let guard;function v(x){if(ts.isIfStatement(x)&&x.expression.getText(f).includes('matchesExecutionOutcomeScope'))guard=x;ts.forEachChild(x,v)}v(evalFn);
let passed=0;const fails=[];
function test(name,fn){try{fn();passed++;console.log('PASS',name)}catch(e){fails.push(name);console.log('FAIL',name,String(e.message).split('\n')[0])}}
test('actual Nov23 audit 3.87 day assumed payout vs published 14 day eligibility: longer joint outcome record cannot certify four-day bank schedule',()=>{
 const out=readModel(schedule(14,4),[row('executionSuccess',14)]);
 assert(!valid(out),'accepted later joint horizon');
});
test('late delivery hidden by longer scheduled settlement rejected',()=>{
 assert(!valid(readModel(schedule(4,14),[row('executionSuccess',14)])));
});
test('separately timed delivery and settlement components can establish unequal deadlines without multiplying independence',()=>{
 const out=readModel(schedule(14,4),records(14,4));
 assert(valid(out),'matching scoped component evidence did not reconstruct');
 assert.equal(out.tier,'COMPONENT');assert.match(out.trace.join(' '),/independence is not assumed/);
});
test('wrong payment component cannot masquerade as matched delivery horizon, even when joint missing',()=>{
 assert(!valid(readModel(schedule(14,4),records(14,14))));
});
test('same-window valid joint and different refund horizon negative',()=>{
 assert(valid(readModel(schedule(10,10),[row('executionSuccess',10)])));
 assert(!valid(readModel(schedule(10,10),[row('executionSuccess',10,45)])));
});
test('explicit joint contested record cannot be replaced by favourable components',()=>{
 const out=readModel(schedule(10,10),[row('executionSuccess',10,30,999999,1000000,'joint-a'),row('executionSuccess',10,30,1,1000000,'joint-b'),...records(10,10)]);
 assert(!valid(out),'contradictory joint was overwritten by components');
 assert(out?.contested);
});
test('exact scope is carried and forecast rejects stale schedule binding (including date or refund horizon changes)',()=>{
 assert(domain.executionOutcomeScope&&domain.matchesExecutionOutcomeScope&&guard);
 const sc=schedule(14,4);const scope=domain.executionOutcomeScope(sc.l,sc.contract.terms.windowDays);assert.deepEqual(scope,{deliveryWithinDays:14,paymentWithinDays:4,refundObservationDays:30});
 const run=new Function('l','t','b','gap','executionOutcomeScope','matchesExecutionOutcomeScope',compile(guard.getText(f),'guard.ts'));
 const gaps=[];const go=(l,t,b)=>run(l,t,b,(...a)=>gaps.push(a),domain.executionOutcomeScope,domain.matchesExecutionOutcomeScope);
 go(sc.l,sc.contract.terms,{operationalScope:scope});assert.equal(gaps.length,0);
 go({...sc.l,settlesDay:13},sc.contract.terms,{operationalScope:scope});assert.equal(gaps.length,1);
 go(sc.l,{windowDays:31},{operationalScope:scope});assert.equal(gaps.length,2);
 go(sc.l,sc.contract.terms,{});assert.equal(gaps.length,3);
 assert.equal(domain.executionOutcomeScope({...sc.l,settlesDay:10},30),null);
});
console.log(JSON.stringify({mode,passed,failed:fails}));if(mode==='red')assert(fails.length>=4);else assert.deepEqual(fails,[]);
