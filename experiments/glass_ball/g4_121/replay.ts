import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {BASE,compareCapacity,compareTrustedPg} from './capacity_comparison.ts';
import {shrinkCauses} from './shrinkCauses-pinned.ts';
import {nativeRender} from './native-render-pinned.ts';
const since='2026-12-18T11:55:56.000Z', day=86400000;
const at=(d:number,delta=0)=>new Date(Date.parse(since)+d*day+delta).toISOString();
type Row=[string,string,string|null,string,string|null];
type Decision={outcome:string,reason:string|null};
const mk=(rows:Row[])=>{
 const db=new DatabaseSync(':memory:');
 db.exec("PRAGMA case_sensitive_like=ON; CREATE TABLE bin_events(at text,event_type text,workload_class text,outcome text,reason text,measures text); CREATE INDEX idx_bin_events_type ON bin_events(event_type,at);");
 const insert=db.prepare('INSERT INTO bin_events VALUES(?,?,?,?,?,NULL)');
 rows.forEach(r=>insert.run(...r));
 const query=(sql:string,args:string[])=>db.prepare(sql).all(...args) as Decision[];
 return {db,query};
};
const row=(d:number,outcome='SHRINK',reason:string|null='42 -> 1: database pool',cls:string|null='runpod/example',delta=0,type='FREE_LANE_CAPACITY'):Row=>[at(d,delta),type,cls,outcome,reason];
let count=0;
const test=async(name:string,body:()=>Promise<string>|string)=>{const r=await body();count++;console.log('PASS '+name+': '+r);};
async function check(rows:Row[],expected:number) {
 const {db,query}=mk(rows);
 try {
  const trace:{sql:string,args:string[]}[]=[];
  const result=await compareCapacity(async(sql,args)=>{trace.push({sql,args});return query(sql,args)},since,shrinkCauses);
  assert.equal(result.status,'PARITY_OBSERVED'); assert.equal(result.originalRows,expected);assert.equal(result.candidateRows,expected);
  assert.deepEqual(trace[0],{sql:BASE,args:[since]}); assert.equal(trace.length,15);
  for(let i=0;i<14;i++){
   assert.equal(trace[i+1].sql,BASE+(i===13?'':' AND at < ?'));
   assert.deepEqual(trace[i+1].args,i===13?[at(i)]:[at(i),at(i+1)]);
  }
  return nativeRender(query(BASE,[since]));
 } finally{db.close();}
}
await test('zero exact partitions',async()=>{assert.deepEqual(await check([],0),['  slots     highest GPU target n/a over 0 decision(s)']);return '0 rows; 15 exact statements';});
await test('source-pinned reducer',async()=>{assert.deepEqual(await check([row(0)],1),['  slots     highest GPU target 42 over 1 decision(s)','        1 × SHRINK held to its share of the database pool']);return '1 row, peak42, exact source render';});
await test('524 controlled rows, full bag and all boundaries',async()=>{
 const rows=Array.from({length:520},(_,i)=>row(i%14,'SHRINK','3 -> 2: database pool','runpod/example',Math.floor(i/14)));
 rows.push(row(14),row(20),row(5,'HOLD',null),rows[0],
   row(-1),row(0,'SHRINK','99 -> 1: database pool','RUNPOD/example'),row(0,'SHRINK','99 -> 1: database pool','runpod'),row(0,'SHRINK','99 -> 1: database pool',null),row(0,'SHRINK','99 -> 1: database pool','runpod/example',0,'NOT_CAPACITY'));
 const result=await check(rows,524); assert.match(result[0],/highest GPU target 42 over 524/);return 'boundary, future, duplicate, null, wrong-case, missing slash, wrong event';
});
await test('pressure query is a different surface',()=>{
 const rows=Array.from({length:500},(_,i)=>row(13,'HOLD','1 -> 1: no research waiting','research/example',i));rows.push(row(0));
 const {db,query}=mk(rows);try {
   const pressure=db.prepare("SELECT at, outcome, workload_class, measures, reason FROM bin_events WHERE event_type = 'FREE_LANE_CAPACITY' AND at >= ? ORDER BY at DESC LIMIT 500").all(since);
   assert.equal(pressure.length,500);assert.equal(pressure.filter(x=>String(x.workload_class).startsWith('runpod/')).length,0);
   const report=nativeRender(query(BASE,[since]));assert.deepEqual(report,['  slots     highest GPU target 42 over 1 decision(s)','        1 × SHRINK held to its share of the database pool']);
   return '500 pressure rows/0 runpod; actual capacity 1/peak42; old proof cannot cover failure';
 } finally{db.close();}
});
await test('candidate omission denied',async()=>{
 const {db,query}=mk([row(0),row(2)]);let call=0;try {const x=await compareCapacity(async(sql,args)=>{const q=query(sql,args);return ++call===2?[]:q;},since,shrinkCauses);assert.equal(x.status,'HOLD_DIFFERENCE');assert.equal(x.sameRows,false);return 'full bag detects omitted row';}finally{db.close();}
});
await test('equal-count ranked top tie reorder denied',async()=>{
 const {db,query}=mk([row(0,'SHRINK','2 -> 1: database pool'),row(0,'HOLD','1 -> 1: no research waiting')]);let call=0;try{const x=await compareCapacity(async(sql,args)=>{const q=query(sql,args);return ++call===2?q.reverse():q;},since,shrinkCauses);assert.equal(x.status,'HOLD_DIFFERENCE');assert.equal(x.sameRows,true);assert.equal(x.sameReport,false);return 'unchanged bag, changed rendered order; held';}finally{db.close();}
});
function adapter(cancelAt:number,execute:(sql:string,args:string[])=>Decision[]) {
 const statements:string[]=[];let selects=0;
 return {statements,get selects(){return selects;},client:{async query(sql:string,params?:string[]){
 const cmds=['BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY',"SET LOCAL lock_timeout = '2s'","SET LOCAL statement_timeout = '10s'",'ROLLBACK'];
 statements.push(sql);if(cmds.includes(sql))return {rows:[]};
 assert.match(sql,/^SELECT outcome, reason FROM bin_events/);const nativeSlots=[...sql.matchAll(/\$(\d+)/g)].map(m=>Number(m[1]));
 assert.deepEqual(nativeSlots,params?.map((_,i)=>i+1));
 if(++selects===cancelAt)throw Object.assign(Error('controlled cancellation; never printed'),{code:'57014'});
 return {rows:execute(sql.replace(/\$\d+/g,'?'),params??[])};
 }}};
}
await test('read-only mock client success boundary',async()=>{
 const {db,query}=mk([row(0),row(20)]);try{const a=adapter(-1,query);const x=await compareTrustedPg(a.client,since,shrinkCauses);assert.equal(x.status,'PARITY_OBSERVED');assert.equal(a.selects,15);assert.equal(x.statements,15);assert.deepEqual(a.statements.slice(0,3),['BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY',"SET LOCAL lock_timeout = '2s'","SET LOCAL statement_timeout = '10s'"]);assert.equal(a.statements.at(-1),'ROLLBACK');return '15 SELECTs, read-only repeatable read + local timeouts + rollback; mock only';}finally{db.close();}
});
for(const n of [1,2,15]) await test('injected 57014 at SELECT '+n,async()=>{
 const {db,query}=mk([row(0)]);try{const a=adapter(n,query);assert.deepEqual(await compareTrustedPg(a.client,since,shrinkCauses),{status:'HOLD_NOT_PROVEN',sqlstate:'57014'});assert.equal(a.selects,n);assert.equal(a.statements.at(-1),'ROLLBACK');return 'no retry, no success marker, rollback';}finally{db.close();}
});
await test('invalid cutoff refused before any query',async()=>{
 const a=adapter(-1,()=>[]);await assert.rejects(()=>compareTrustedPg(a.client,'2026-12-18',shrinkCauses));assert.deepEqual(a.statements,[]);return 'no BEGIN/SELECT';
});
console.log('CONTROLLED_DIAGNOSTIC_RESULT '+count+'/'+count+'; native PG snapshot/plan/parity/latency NOT_RUN; no real outcome or speed claim');
