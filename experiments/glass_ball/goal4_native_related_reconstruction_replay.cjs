'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),os=require('node:os'),crypto=require('node:crypto'),ts=require('typescript');
const [baseRoot,testRoot,tracePath,mode]=process.argv.slice(2);
const trace=fs.readFileSync(tracePath,'utf8');
assert.equal(crypto.createHash('sha256').update(trace).digest('hex'),'50e5759664abf9afcc83a756eaebcf6bfecceccc737472a879fcebd2b3db1d95');
const count=[...trace.matchAll(/trace construct \+\d+ms \(\d+ms\) composed (\d+)/g)].map(m=>+m[1]);assert.deepEqual(count,Array(13).fill(404));
function load(root,tag){
 const temp=fs.mkdtempSync(path.join(os.tmpdir(),'g4-related-'+tag+'-'));
 fs.cpSync(path.join(root,'server'),path.join(temp,'server'),{recursive:true});
 const f=path.join(temp,'server/services/quant/reconstruct.ts'),s=fs.readFileSync(f,'utf8');
 const mark='function climb(ctx: Context, node: QuantityNode, depth: number): Estimate {';
 assert(s.includes(mark));fs.writeFileSync(f,s.replace(mark,mark+'\n(globalThis as any).__g4Counts[node.formula ? "formula" : "leaf"]++;'));
 const code=fs.readFileSync(path.join(root,'server/services/cash/construct.ts'),'utf8');
 const i=code.indexOf('  let estimates: Record<string, Estimate> = {};',code.indexOf('function compose(args:'));
 assert(i>0);
 const block=code.slice(i,code.indexOf("  const value = estimates['a_value'];",i));
 const out=ts.transpileModule('function read(composed,args) {\n'+block+'\nreturn estimates;}',{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});
 assert.equal(out.diagnostics.length,0);
 const q=require(f),m=require(path.join(temp,'server/services/quant/mechanism.ts'));
 return {read:new Function('reconstruct','reconstructRelated',out.outputText+'\nreturn read')(q.reconstruct,q.reconstructRelated),compose:m.composeArrangement,q,temp};
}
const base=load(baseRoot,'base'),test=load(testRoot,'test');
const now=new Date('2026-12-28T12:00:00.000Z');
const obs=(id,value,extra={})=>({id,value,context:{payer:'fixture A'},source:{kind:'CLAIM',ref:'fixture-'+id},lineage:['controlled-'+id],observedAt:'2026-12-10',...extra});
const point=(id,x,more=[])=>({context:{payer:'fixture A'},material:['payer'],observations:[obs(id,{kind:'POINT',value:x,exact:true}),...more]});
const rate=(id,n,d)=>({context:{payer:'fixture A'},material:['payer'],observations:[obs(id,{kind:'COUNT',successes:n,trials:d})]});
function arrangement(i){
 const kind=i%4; const parts={key:'a',label:'controlled arrangement '+i,period:'goal window',currency:'USD',
 demand:{buyers:point('buyers',100+i),needRate:point('need',2),reach:rate('reach',50,100),conversion:rate('close',20,100)},
 supply:{units:point('supply',90),acceptance:rate('accept',80,100)},
 value:point('price',200+i),cost:point('cost',20),capture:{kind:'MARGIN',supplyCost:point('supplycost',90+i/2)},
 funding:{prepayShare:rate('prepay',20,100)},repeat:{rate:rate('repeat',10,100)}};
 if(kind===1)parts.pooling={fixedCost:point('fixed',70),minParticipants:point('floor',2),threshold:false};
 if(kind===2)parts.capture={kind:'FEE',fee:point('fee',60)};
 if(kind===3)parts.capture={kind:'COMMISSION',rate:rate('commission',15,100)};
 if(i%5===0)parts.value=point('price',300,[obs('conflicting-price',{kind:'POINT',value:35,exact:true}),obs('wrong',{kind:'POINT',value:999,exact:true},{context:{payer:'other'}})]);
 if(i%5===1)parts.funding={prepayShare:{assumed:{low:0.1,high:0.7},observations:[obs('no-sample',{kind:'POINT',value:.8})]}};
 if(i%5===2&&kind===0)parts.capture.supplyCost=point('aged',110,[obs('duplicate',{kind:'POINT',value:80,exact:true},{lineage:['controlled-aged']}),obs('expired',{kind:'POINT',value:50,exact:true},{observedAt:'2020-01-01',validUntil:'2020-03-01'}),obs('withdrawn',{kind:'POINT',value:1,exact:true},{invalidation:{condition:'quote withdrawn',metAt:'2026-12-20'}})]);
 if(i%5===3)parts.demand.conversion={};
 if(i%6===0)parts.correlations=[{a:'a_value',b:'a_supply_cost',rho:.5}];
 return parts;
}
function run(api,g,date=now){globalThis.__g4Counts={leaf:0,formula:0};const t=performance.now();const result=api.read(g,{now:date});return {result,counts:{...globalThis.__g4Counts},wall:performance.now()-t};}
function syntheticGraph(nodes,primary,exposure){return {graph:{nodes},contribution:primary,exposure};}
const leaf=(key,n)=>({key,label:key,unit:'USD',kind:'POSITIVE',min:0,...point(key,n)});
const formula=(key,f)=>({key,label:key,unit:'USD',kind:'REAL',formula:f});
const adversaries=[
 ['cycle after shared leaf',syntheticGraph([leaf('a_value',5),formula('a_cycle','a_cycle + a_value')],'a_value','a_cycle'),true],
 ['unknown referenced node',syntheticGraph([leaf('a_value',5),formula('a_exposure','a_value + a_missing')],'a_value','a_exposure'),true],
 ['duplicate graph key',syntheticGraph([leaf('a_value',5),leaf('a_value',8)],'a_value',null),true],
 ['invalid graph key',syntheticGraph([leaf('a_value',5),leaf('NotValid',8)],'a_value',null),true],
 ['depth guard despite cached leaf',syntheticGraph([leaf('a_value',5),...Array.from({length:9},(_,i)=>formula('n'+i,i?'n'+(i-1):'a_value'))],'a_value','n8'),true],
 ['shared leaf on independent roots',syntheticGraph([leaf('a_value',5),leaf('a_fixed_cost',2),formula('a_primary','a_value + a_fixed_cost'),formula('a_exposure','a_fixed_cost * 2')],'a_primary','a_exposure'),false],
 ['same keys changed graph',syntheticGraph([leaf('a_value',95),leaf('a_fixed_cost',22),formula('a_primary','a_value + a_fixed_cost'),formula('a_exposure','a_fixed_cost * 2')],'a_primary','a_exposure'),false],
 ['node budget despite shared leaf',syntheticGraph([leaf('a_value',5),...Array.from({length:201},(_,i)=>leaf('v'+i,i+1)),formula('a_exposure',Array.from({length:201},(_,i)=>'v'+i).join(' + '))],'a_value','a_exposure'),true],
];
const totals={old:{leaf:0,formula:0,wallMs:0},new:{leaf:0,formula:0,wallMs:0}},cohorts=[],cases=[];
const add=(a,x)=>{a.leaf+=x.counts.leaf;a.formula+=x.counts.formula;a.wallMs+=x.wall};
const digest=x=>crypto.createHash('sha256').update(JSON.stringify(x)).digest('hex');
try{
 // Use actual 13 construction stage counts and controlled varied graph cases
 // within each, not the inaccessible original candidate inputs.
 for(let j=0;j<count.length;j++){
  const rows=[];for(let k=0;k<8;k++){
   const i=8*j+k;globalThis.__g4Counts={leaf:0,formula:0};const g=base.compose(arrangement(i),{now});
   const a=run(base,g),b=run(test,g);assert.deepEqual(b.result,a.result,'cohort '+j+' case '+k);
   assert(Object.keys(a.result).length>0,'fixture unexpectedly failed '+i);
   add(totals.old,a);add(totals.new,b);rows.push(digest(b.result));
  }cohorts.push({observedComposed:count[j],controlledCases:rows.length,outputSha:digest(rows)});
 }
 for(const [name,g,held] of adversaries){const a=run(base,g),b=run(test,g);assert.deepEqual(b.result,a.result,name);assert.equal(Object.keys(b.result).length===0,held,name);cases.push({name,parity:true,held,old:a.counts,new:b.counts});}
 const g=base.compose(arrangement(0),{now});for(const date of [now,new Date('2028-12-28T12:00:00.000Z')]){const a=run(base,g,date),b=run(test,g,date);assert.deepEqual(b.result,a.result);cases.push({name:'date '+date.toISOString(),parity:true,held:false});}
 const reduction=totals.old.leaf-totals.new.leaf;assert.equal(totals.old.formula,totals.new.formula);
 console.log(JSON.stringify({mode,traceSha:'50e5759664abf9afcc83a756eaebcf6bfecceccc737472a879fcebd2b3db1d95',totals,leafReduction:reduction,cohorts,cases},null,2));assert(mode==='green'?reduction>0:reduction===0);
}finally{fs.rmSync(base.temp,{recursive:true,force:true});fs.rmSync(test.temp,{recursive:true,force:true});}
