'use strict';
// Actual goal trace and audit identify measured reconstruction path and observed rejected price/cost case;
// exact model values below are CONTROLLED, not the unavailable private historical world arrays.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),assert=require('node:assert/strict'),ts=require('typescript');
const [root,receiptPath,auditPath,mode]=process.argv.slice(2),receipt=fs.readFileSync(receiptPath),audit=fs.readFileSync(auditPath);
const sha=b=>crypto.createHash('sha256').update(b).digest('hex');
assert.equal(sha(receipt),'5d9421c2cf6546d5d43d2b8423cb6c973cc63b35a0bb844b6cbaf890c4939984');
assert.equal(crypto.createHash('sha1').update('blob '+audit.length+'\0').update(audit).digest('hex'),'c03b4d06a9f5c95681a79c25307bea2b281f465a');
assert(audit.toString().includes('**Plan value:** $75 price, $3.88 cost, $71.12 net per deal.'));
assert(audit.toString().includes('**Unestablished, likely $0–$50.**'));
const text=p=>fs.readFileSync(path.join(root,p),'utf8'),ast=p=>ts.createSourceFile(p,text(p),ts.ScriptTarget.Latest,true);
const d=ast('server/services/goals/portfolio.ts'),rank=ast('server/services/goals/reasoning/rank.ts'),vol=ast('server/services/cash/volume.ts'),target=ast('server/services/cash/towardTarget.ts'),random=ast('server/services/scenario/random.ts');
const decl=(a,n)=>a.statements.find(st=>(ts.isFunctionDeclaration(st)&&st.name?.text===n)||(ts.isVariableStatement(st)&&st.declarationList.declarations.some(x=>x.name.getText(a)===n)));
const extract=(a,names)=>names.map(n=>{const s=decl(a,n);assert(s,n);return s.getText(a).replace(/^export /,'')}).join('\n');
const deps=extract(rank,['isEstablished'])+'\n'+extract(vol,['contactsWithin'])+'\n'+extract(target,['agreedCostUnits','costedDeals'])+'\n'+extract(random,['splitmix32','rotl','makeRng']);
const names=['centreOf','heldCentreOf','sampler','drawOf','poisson','binomial','DEMAND_CACHE_WORLDS','demandCache','demandCached','drawn','demandWorlds','drawDemandWorlds','paymentSchedule'];
for(const optional of ['demandKeyReplacer'])if(decl(d,optional))names.push(optional);
const compile=s=>{const r=ts.transpileModule(s,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});assert.equal(r.diagnostics.length,0);return r.outputText};
const {cached,fresh,clear}=new Function(compile(deps+'\n'+extract(d,names)+'\nreturn {cached:demandWorlds,fresh:drawDemandWorlds,clear:()=>{demandCache.clear();demandCached=0;}};'))();
const fixed=(n)=>({value:n,low:n,high:n,provenance:'EVIDENCE',source:null,note:'CONTROLLED'});
const band=(provenance='EVIDENCE',p90=50)=>({value:null,low:0,high:75,distribution:{kind:'RANGE',min:0,max:75},provenance,inferred:{p90,p10:0,justified:false},source:null});
const one=(idx=1)=>({index:idx,repeatable:false,agreedValue:0,agreedDeals:0,opportunity:{id:'controlled-'+idx,paymentTerms:'net 14'},price:band(),daysToCash:fixed(14),respond:fixed(.25),close:fixed(1),directCost:fixed(3.88),volume:fixed(10)});
const args=[1,30,fixed(25),64,20261103];
const run=x=>cached(x,...args),raw=x=>fresh(x,...args);
let passed=0,failed=[];
function test(n,fn){clear();try{fn();passed++;console.log('PASS',n)}catch(e){failed.push(n);console.log('FAIL',n,String(e.message).split('\n')[0])}}
test('actual audit rejected $75 standalone broker price: evidenced warm cache cannot leak favourable draws into unsupported same-range price',()=>{
 const a=one(),b={...a,price:band('UNKNOWN')};const good=run(a),held=run(b),expected=raw(b);
 assert.notDeepEqual(good,expected);assert.deepEqual(held,expected);assert(Math.max(...held.price)<=37.5);
});
test('reverse order cannot suppress supported opportunity or ignore revised inferred centre',()=>{
 const a=one(),b={...a,price:band('UNKNOWN',20)},c={...a,price:band('UNKNOWN',35)};
 run(b);assert.deepEqual(run(c),raw(c));assert.deepEqual(run(a),raw(a));assert.notDeepEqual(raw(b),raw(c));
});
test('inferred justified status changes the cap even on unchanged numbers/source',()=>{
 const a=one(),b={...a,price:band('UNKNOWN',20)},c={...b,price:{...b.price,inferred:{...b.price.inferred,justified:true}}};
 run(b);assert.deepEqual(run(c),raw(c));assert.notDeepEqual(raw(b),raw(c));
});
test('agreed order count changes the actual direct cost of the same contracted gross',()=>{
 const a={...one(),agreedValue:112.5,agreedDeals:1,price:fixed(75)},b={...a,agreedDeals:2};
 run(a);assert.deepEqual(run(b),raw(b));assert.equal(raw(a).spend[0],5.82);assert.equal(raw(b).spend[0],7.76);
});
test('finite values and RNG branch preserve exact fresh draw for range versus fixed and fixed-contact versus unconstrained',()=>{
 const a={...one(),repeatable:true,price:fixed(75),population:50},b={...a,fixedContactDays:10};
 run(a);assert.deepEqual(run(b),raw(b));assert.notDeepEqual(raw(a),raw(b));
 const c={...a,price:{...fixed(75),value:null,distribution:{kind:'RANGE',min:75,max:75}}};
 assert.deepEqual(run(c),raw(c));
});
test('all six sampled fields re-read their own adverse clamp and do not transfer old provenance',()=>{
 const a={...one(),repeatable:true,population:50};
 for(const name of ['price','daysToCash','respond','close','directCost','volume']){
   const min=name==='respond'||name==='close'?0:1,max=name==='respond'||name==='close'?1:20;
   const f={value:null,low:min,high:max,distribution:{kind:'RANGE',min,max},provenance:'EVIDENCE'};
   const x={...a,[name]:f};const y={...x,[name]:{...f,provenance:'UNKNOWN'}};
   clear();run(x);assert.deepEqual(run(y),raw(y),name);assert.notDeepEqual(raw(x)[name==='directCost'?'spend':name==='daysToCash'?'days':name],raw(y)[name==='directCost'?'spend':name==='daysToCash'?'days':name],name);
 }
});
test('unbounded numeric volume does not alias missing/null zero fallback',()=>{
 const a={...one(),repeatable:true,price:fixed(75),population:50,volume:fixed(Infinity)};
 const b={...a,volume:{value:null,low:null,high:null,provenance:'UNKNOWN'}};
 run(a);assert.deepEqual(run(b),raw(b));assert.notDeepEqual(raw(a),raw(b));
});
test('true identical fixed draw survives irrelevant price range, provenance, estimate and label metadata changes',()=>{
 const a={...one(),price:fixed(75)},b={...a,price:{...a.price,low:0,high:500,provenance:'UNKNOWN',note:'changed note',inferred:{p10:20,p90:500}}};
 assert.deepEqual(raw(a),raw(b));assert.equal(run(a),run(b));
});
test('actual 12 reconstruction frontier sizes as projection: exact identical fixed-draw work reuses arrays, all values remain cold parity',()=>{
 const counts=[...receipt.toString().matchAll(/shared frontier: (\d+) opening\(s\)/g)].map(m=>Number(m[1]));assert.equal(counts.length,12);assert(counts.includes(140));let baselineDraws=0,repeatMiss=0,idx=1;
 for(const n of counts){
   clear();const arr=Array.from({length:n},()=>({...one(idx++),price:fixed(75)}));const first=arr.map(run);baselineDraws+=n;
   arr.forEach((o,i)=>{const b={...o,price:{...o.price,low:0,high:500,note:'irrelevant range metadata change'}};const v=run(b);if(v!==first[i])repeatMiss++;assert.deepEqual(v,raw(b));});
 }
 console.log(JSON.stringify({actualFrontiers:counts,controlledInitialDraws:baselineDraws,controlledRepeatedMisses:repeatMiss,localProjection:true}));assert.equal(repeatMiss,0);
});
console.log(JSON.stringify({mode,passed,failed}));if(mode==='red')assert(failed.length>=5);else assert.deepEqual(failed,[]);
