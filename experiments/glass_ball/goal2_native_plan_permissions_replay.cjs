/** Actual source/permission order, controlled repository IO, no real grants or effects.
 * Actual workflow receipt provides the latency boundary, never simulated live timings. */
const fs=require('node:fs'), assert=require('node:assert/strict'), crypto=require('node:crypto');
const ts=require('typescript'), {AsyncLocalStorage}=require('node:async_hooks');
const file=(p)=>fs.readFileSync(p,'utf8'), hash=(s)=>crypto.createHash('sha256').update(s).digest('hex');
const blob=s=>crypto.createHash('sha1').update('blob '+Buffer.byteLength(s)+'\0').update(s).digest('hex');
function compile(src,path){
 const sf=ts.createSourceFile(path,src,ts.ScriptTarget.Latest,true);assert.equal(sf.parseDiagnostics.length,0,path);
 const out=ts.transpileModule(src,{fileName:path,compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});
 assert.equal(out.diagnostics.filter(d=>d.category===ts.DiagnosticCategory.Error).length,0,path);
 return out.outputText;
}
function load(src,path,requireFn,globals={}){
 const exports={};new Function('exports','require',...Object.keys(globals),compile(src,path))(exports,requireFn,...Object.values(globals));return exports;
}
function runtime(authSrc,planSrc,scopeSrc,scenario={}){
 const scope=load(scopeSrc,'readScope.ts',p=>{assert.equal(p,'node:async_hooks');return {AsyncLocalStorage}});
 const stats={}, log=[], writes=[];
 let clock=Date.parse('2026-12-28T00:00:00Z');
 class FixedDate extends Date {constructor(...a){super(...(a.length?a:[clock]))} static now(){return clock}}
 const all=['CONTACT_BUYER','QUOTE_AND_INVOICE','ACCEPT_PAYMENT'];
 const defaultGrant={id:'grant-a',projectId:'a',currency:'USD',startsAt:'2026-01-01T00:00:00Z',expiresAt:null,allowedActions:[...all,'SPEND_FROM_ALLOWANCE'],prohibitions:[],maxPerActionCents:100,maxCommittedCents:100,policyVersion:2,state:'ACTIVE'};
 const state={a:{grant:defaultGrant,exists:true,stop:false,held:30,approval:{},...scenario},b:{grant:{...defaultGrant,id:'grant-b',projectId:'b',allowedActions:[],currency:'EUR'},exists:true,held:0,approval:{}}};
 const read=(key,p,fn)=>{stats[key]=(stats[key]||0)+1;log.push([key,p]);if(state[p]?.fail===key)throw Error('controlled '+key);return fn(state[p]||{});};
 const deps={
  '../../repos/cashAuthority.ts':{
   liveAuthority:async(p,at)=>read('live',p,s=>s.grant?.state==='ACTIVE'&&s.grant.startsAt<=(at??new FixedDate().toISOString())&&(!s.grant.expiresAt||s.grant.expiresAt>(at??new FixedDate().toISOString()))?s.grant:null),
   listAuthorities:async p=>read('authorities',p,s=>s.grant?[s.grant]:[]),
   heldCentsForProject:async(p,c)=>read('held:'+String(c),p,s=>s.held||0),
   listCommitments:async p=>read('commitments',p,s=>[{id:'held-'+p,state:'HELD'},{id:'old-'+p,state:'SETTLED'}]),
  },
  '../../repos/cashMode.ts':{
   cashEventsOfKindInProject:async(p,k)=>read('events:'+k,p,s=>k==='AUTHORITY_EMERGENCY_STOP'&&s.stop?[{createdAt:'2026-12-27T00:00:00Z'}]:[]),
   recordCashEvent:async x=>{writes.push(x);return {id:'event-'+writes.length}},
  },
  '../../repos/cashPortfolio.ts':{
   needForKey:async(p,k)=>read('need',p,s=>s.approval?.[k]??null),
   openNeedForKey:async(p,k)=>read('openNeed',p,s=>s.approval?.[k]?.state==='OPEN'?s.approval[k]:null),
  },
  '../../repos/projects.ts':{getProject:async p=>read('project',p,s=>s.exists?{id:p}:null)},
  './needs.ts':{closeNeed:async()=>({ok:true}),raiseNeed:async x=>{writes.push(x);return {ok:true,value:{id:'new-need'}}}},
  '../../repos/readScope.ts':scope,
 };
 const a=load(authSrc,'authority.ts',p=>{assert(p in deps,p);return deps[p]}, {Date:FixedDate});
 // Exact active plan helper and complete current missingPermissions routine.
 const sf=ts.createSourceFile('plan.ts',planSrc,ts.ScriptTarget.Latest,true);
 const names=['PLAN_AUTHORITY_MEMO_MS','planAuthorityMemo','planAuthority','missingPermissions'];
 const wanted=sf.statements.filter(n=>names.includes(n.name?.text)||n.declarationList?.declarations.some(d=>names.includes(d.name?.text)));
 assert.equal(wanted.length,4);
 compile(planSrc,'plan.ts');
 const planCode=wanted.map(n=>n.getText(sf)).join('\n');
 const caps=async ids=>{stats.capabilities=(stats.capabilities||0)+1;return ids.map(id=>({id,state:id==='SEND_A_MESSAGE'&&scenario.messaging?'PRESENT':id==='TAKE_A_PAYMENT'&&scenario.payment?'PRESENT':'MISSING'}))};
 const plan=load(planCode,'plan-exact.ts',p=>{throw Error(p)}, {...scope,checkCommercialAuthority:a.checkCommercialAuthority,readPlanCommercialAuthority:a.readPlanCommercialAuthority,readCapabilities:caps,Date:FixedDate});
 return {a,plan,scope,state,stats,log,writes,tick:ms=>clock+=ms,all};
}
const [baseA,baseP,nextA,nextP,scopePath,actualPath]=process.argv.slice(2);const [ba,bp,na,np,ss,actual]=[baseA,baseP,nextA,nextP,scopePath,actualPath].map(file);
assert.equal(blob(ba),'47559a2e8e719aa150ce4f5174d0a51220ca2fa5');assert.equal(blob(bp),'196e4ba699914f2f54bf5bb7edda1a2dd2ca7952');assert.equal(blob(ss),'66ce648569a2f97e9042c98caf3932878502f9fa');
assert.equal(hash(actual),'28b36e777bf9a9dbc9aab91ff9427963f7957ead4bb1e16178015c8b6746d7b5');
const times=[...actual.matchAll(/trace plan \+(\d+)ms \(\d+ms\) pathway permissions read/g)].map(m=>Number(m[1]));
assert.deepEqual(times,[11643,96637,28963,41830,82399]);
const baseline=(s)=>runtime(ba,bp,ss,s),candidate=(s)=>runtime(na,np,ss,s);
const read=(r,p='a')=>r.scope.withReadScope(()=>r.plan.missingPermissions(p));
const init=(r,kind)=>{
 const s=r.state.a,g=s.grant;
 switch(kind){
 case 'all-granted':break;
 case 'partial':g.allowedActions=['CONTACT_BUYER'];break;
 case 'owner-approved':
 case 'owner-withdrawn':
 case 'wrong-action-approval':
 case 'unknown-amount-approval':
  g.allowedActions=['CONTACT_BUYER'];
  s.approval[r.a.approvalScopeKey('a',kind==='wrong-action-approval'?'ACCEPT_PAYMENT':'QUOTE_AND_INVOICE','NOT_COVERED')]={id:'owner-need',state:kind==='owner-withdrawn'?'WITHDRAWN':'RESOLVED',resolvedByUserId:'owner',expectedCostCents:kind==='unknown-amount-approval'?10:null};break;
 case 'revoked':g.state='REVOKED';break;
 case 'stop':s.stop=true;break;
 case 'expired':g.expiresAt='2026-12-27T23:59:59Z';break;
 case 'future':g.startsAt='2026-12-29T00:00:00Z';break;
 case 'missing-grant-approved':
  s.grant=null;s.approval[r.a.approvalScopeKey('a','CONTACT_BUYER','NO_AUTHORITY')]={id:'owner-need',state:'RESOLVED',resolvedByUserId:'owner',expectedCostCents:null};break;
 case 'absent-project':s.grant=null;s.exists=false;break;
 default:throw Error(kind);
 }
};
(async()=>{
 const cases=['all-granted','partial','owner-approved','owner-withdrawn','wrong-action-approval','unknown-amount-approval','revoked','stop','expired','future','missing-grant-approved','absent-project'];
 const rows=[];
 for(const kind of cases){
  const a=baseline({messaging:true,payment:false}),b=candidate({messaging:true,payment:false});init(a,kind);init(b,kind);
  const x=await read(a),y=await read(b);assert.deepEqual(x,y,kind);assert.equal(a.writes.length,0);assert.equal(b.writes.length,0);
  assert.equal(a.stats.live,kind==='absent-project'?3:6,kind);
  const aa=Object.values(a.stats).reduce((s,n)=>s+n,0),bb=Object.values(b.stats).reduce((s,n)=>s+n,0);
  rows.push({kind,missing:x,baselineRepoCalls:a.stats,proposedRepoCalls:b.stats,baselineCalls:aa,proposedCalls:bb});
 }
 // Exact source concrete performance failure: one logical grant read instead of six.
 assert.equal(rows[0].proposedRepoCalls.live,1,'duplicate live grant reads persist');
 assert.equal(rows[0].proposedRepoCalls['held:USD'],1);
 assert.equal(rows[0].proposedRepoCalls['events:AUTHORITY_EMERGENCY_STOP'],1);
 assert.equal(rows.find(x=>x.kind==='partial').proposedRepoCalls.need,2); // action-specific exceptions unchanged
 assert.equal(rows.find(x=>x.kind==='revoked').proposedRepoCalls.commitments,1);
 // Read-scope-only: no stale decision or inputs on a subsequent actual effect check.
 const r=candidate({messaging:true,payment:true});
 await r.scope.withReadScope(async()=>{
  assert.deepEqual(await r.plan.missingPermissions('a'),[]);
  const other=await r.plan.missingPermissions('b');assert.deepEqual(other,r.all);
  r.state.a.grant.state='REVOKED';
  const real=await r.a.checkCommercialAuthority({projectId:'a',action:'CONTACT_BUYER'});
  assert.equal(real.ok,false);assert(r.writes.some(x=>x.detail?.cause==='REVOKED'));
  const ordinary=await r.a.checkCommercialAuthority({projectId:'a',action:'CONTACT_BUYER'},{record:false});assert.equal(ordinary.ok,false);
 });
 assert.deepEqual(await read(r),r.all);
 const t=candidate({messaging:true,payment:true});
 await t.scope.withReadScope(async()=>{
  assert.deepEqual(await t.plan.missingPermissions('a'),[]);
  t.state.a.stop=true;
  assert.equal((await t.a.decideAction({projectId:'a',action:'CONTACT_BUYER'})).ledger.cause,'EMERGENCY_STOP');
 });
 assert.deepEqual(await read(t),t.all);
 const spend=candidate();
 await spend.scope.withReadScope(async()=>{
  await spend.plan.missingPermissions('a');spend.state.a.held=95;
  const effect=await spend.a.decideAction({projectId:'a',action:'SPEND_FROM_ALLOWANCE',amountCents:10});
  assert.equal(effect.ok,false);assert.equal(effect.ledger.cause,'OVER_COMMITTED_CEILING');
 });
 const exp=candidate();
 exp.state.a.grant.expiresAt='2026-12-28T00:00:01.000Z';
 await exp.scope.withReadScope(async()=>{
  const first=await exp.a.readPlanCommercialAuthority('a','CONTACT_BUYER');assert(first.ok);
  exp.tick(2000);
  const second=await exp.a.readPlanCommercialAuthority('a','QUOTE_AND_INVOICE');assert.equal(second.ok,false);
 });
 const fail=candidate();fail.state.a.fail='live';
 await fail.scope.withReadScope(async()=>{
  await assert.rejects(fail.plan.missingPermissions('a'),/controlled live/);
  delete fail.state.a.fail;const recovered=await fail.plan.missingPermissions('a');assert.deepEqual(recovered,['Instantly connected (messaging)','a billing provider']);
 });
 const outScope=candidate();await outScope.a.readPlanCommercialAuthority('a','CONTACT_BUYER');outScope.state.a.stop=true;
 assert.equal((await outScope.a.readPlanCommercialAuthority('a','ACCEPT_PAYMENT')).ok,false);
 assert.equal(outScope.stats.live,4);
 console.log(JSON.stringify({actualArtifactSha256:hash(actual),actualStageMs:times,actualStateNotAvailable:true,baseBlobs:[blob(ba),blob(bp)],proposedBlobs:[blob(na),blob(np)],readScopeBlob:blob(ss),cases:rows,controls:['cross-project scope','recording effect fresh revocation','record=false ordinary fresh revocation','new scope fresh revocation','effect fresh emergency stop','new scope stop','held budget fresh effect','grant expiry evaluated against current clock','failed promise evicted','outside scope no snapshot'],effectWritesOnlyMocked:true},null,2));
})().catch(e=>{console.error(e);process.exitCode=1});
