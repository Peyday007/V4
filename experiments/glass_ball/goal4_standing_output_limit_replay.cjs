const fs=require('fs'),ts=require('typescript'),assert=require('assert/strict');
const source=fs.readFileSync(process.argv[2],'utf8'), observed=JSON.parse(fs.readFileSync(process.argv[3],'utf8'));
const tree=ts.createSourceFile('source.ts',source,ts.ScriptTarget.Latest,true);
const names=['standingOutputLimits','gateGrowth'];
const selected=tree.statements.filter(s=>ts.isFunctionDeclaration(s)&&names.includes(s.name?.text)).map(s=>s.getText(tree)).join('\n');
const transpile=ts.transpileModule(selected,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022}}).outputText;
const moduleObj={exports:{}};
new Function('exports','module','LANE_STAGES','gpuGain','freeGain','round2','routeOfReason','ROUTE_RECENT_MS',transpile)(moduleObj.exports,moduleObj,()=>[{id:'model-interpretation'}],()=>({measured:true,value:{acceptedFactsPerHour:1,dollars:1}}),()=>({measured:true,value:{acceptedFactsPerHour:1,dollars:0}}),x=>x,reason=>/^model (\S+?)(?::|$)/.exec(reason??'')?.[1]??null,1800000);
const {standingOutputLimits,gateGrowth}=moduleObj.exports;
const rows=observed, preferred=JSON.parse(rows[0].measures).standingProducerRoute.selected, item=rows[0].work_item_id;
const at=Date.parse(rows[2].at), late=Date.parse('2026-12-27T22:02:04.121Z');
function read(rs,now){return standingOutputLimits?standingOutputLimits(rs,now):[];}
function growth(limits,model=preferred,proposed=3,answering=true,stale=false){
 return gateGrowth({model,gpu:false,current:2,stableHigh:2,proposed,answering,recorded:{at:new Date(at).toISOString(),ageMinutes:0,stale,report:{diagnosis:{primary:null,standingOutputLimits:limits},constrained:{stage:'model-interpretation'},stages:[{stage:'model-interpretation'}],windowHours:6}}});
}
function mutate(row,fn){const x=structuredClone(row),m=JSON.parse(x.measures);fn(x,m);x.measures=JSON.stringify(m);return x;}
const current=read(rows,at);
const observedLate=read(rows,late);
const one=read([rows[0]],at);
const duplicate=read([rows[0],rows[0],rows[0]],at);
const missing=read(rows.slice(0,3).map(r=>mutate(r,(_x,m)=>delete m.standingCompletion)),at);
const mismatch=read(rows.slice(0,3).map(r=>mutate(r,(_x,m)=>m.standingProducerRoute.selected='other')),at);
const nonempty=read(rows.slice(0,3).map(r=>mutate(r,(_x,m)=>m.standingCompletion.calls[1].result='nonempty')),at);
const phase=read(rows.slice(0,3).map(r=>mutate(r,(_x,m)=>m.standingCompletion.calls[1].phase='standing source discovery')),at);
const badOrdinal=read(rows.slice(0,3).map(r=>mutate(r,(_x,m)=>m.standingCompletion.calls[1].itemCallOrdinal=3)),at);
const different=read(rows.slice(0,3).map((r,i)=>mutate(r,x=>x.work_item_id+='-'+i)),at);
const success=mutate(rows[2],(x,m)=>{x.outcome='SUBMITTED';x.reason='model '+preferred;x.at=new Date(at+1000).toISOString();m.standingProducerRoute.leaseGeneration=4;m.standingCompletion={total:2,calls:[m.standingCompletion.calls[0],{...m.standingCompletion.calls[1],result:'nonempty',metadata:{maxTokens:8000,finishReason:'stop',completionTokens:1200}}]};});
const sameRecovered=read([...rows,success],at+1000);
const conflictingRecovery=read([...rows,success,mutate(rows[2],(x,m)=>{x.at=success.at;m.standingProducerRoute.leaseGeneration=4;})],at+1000);
const changedBudget=read(rows.slice(0,3).map((r,i)=>mutate(r,(_x,m)=>{for(const c of m.standingCompletion.calls.slice(1))c.metadata.maxTokens+=i*100;})),at);
const otherRecovered=read([...rows,mutate(success,x=>x.work_item_id='other-item')],at+1000);
const decisions={realEarlier:growth(current),realLatest:growth(observedLate),otherRoute:growth(current,'auto/best-coding'),stable:growth(current,preferred,2),single:growth(one),duplicate:growth(duplicate),missing:growth(missing),mismatch:growth(mismatch),nonempty:growth(nonempty),phase:growth(phase),badOrdinal:growth(badOrdinal),different:growth(different),sameRecovered:growth(sameRecovered),otherRecovered:growth(otherRecovered),conflictingRecovery:growth(conflictingRecovery),changedBudget:growth(changedBudget),stale:growth(current,preferred,3,false,true)};
const result={diagnosticAvailable:!!standingOutputLimits,current,observedLate,decisions};
console.log(JSON.stringify(result,null,2));
if(process.argv[4]==='green'){
  assert.equal(current.length,1);assert.equal(current[0].generations,3);assert.equal(current[0].emptyLengthCalls,6);
  assert.equal(decisions.realEarlier.held,true);assert.equal(decisions.otherRecovered.held,true);assert.equal(decisions.conflictingRecovery.held,true);
  for(const key of ['realLatest','otherRoute','stable','single','duplicate','missing','mismatch','nonempty','phase','badOrdinal','different','sameRecovered','changedBudget'])assert.equal(decisions[key].held,false,key);
  assert.equal(decisions.stale.held,true);
}
