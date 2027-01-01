import {DatabaseSync} from 'node:sqlite';
import assert from 'node:assert/strict';
import {BASE,IDLE,boundedRead,render,compareTrustedPg} from './read-compare.ts';
const since='2026-12-18T11:50:00.000Z', hours=336, start=Date.parse(since), day=86400000, end=start+14*day;
const db=new DatabaseSync(':memory:');
db.exec('CREATE TABLE bin_events(event_type TEXT, at TEXT, outcome TEXT, workload_class TEXT, measures TEXT, reason TEXT)');
const insert=db.prepare('INSERT INTO bin_events VALUES(?,?,?,?,?,?)');
function push(at,i,event='FREE_LANE_CAPACITY') {insert.run(event,new Date(at).toISOString(),i%5?'GROW':'SHRINK',i%2?'research':null,i%11?JSON.stringify({cpu:i%31/100,loop:i%7/10, machine:i%9===0?null:i%8/10,lagMs:i%170,waiting:i%13,db:i%3?'OK':'SHEDDING'}):'{invalid',i%7?('controlled '+i):null)}
let checks=0;
const read=async(sql,params)=>db.prepare(sql).all(...params);
async function test(name,build,wantSlices) {
 db.exec('DELETE FROM bin_events'); build();
 const original=await read(BASE,[since]), actual=await boundedRead(read,since,hours), idle=(await read(IDLE,[since]))[0];
 assert.deepEqual(actual.decisions,original); assert.deepEqual(render(actual.decisions,idle,hours),render(original,idle,hours));
 assert.equal(actual.slices,wantSlices); checks++; console.log(JSON.stringify({name,rows:original.length,slices:actual.slices,idle:idle.n,result:'PARITY'}));
}
await test('empty',()=>{},14);
await test('cutoff inclusive, prior excluded, future preserved',()=>{push(start-1,1);push(start,2);push(end+day,3);push(start-1,4,'FREE_LANE_IDLE');push(end,5,'FREE_LANE_IDLE');},14);
await test('recent cap over 500',()=>{for(let i=0;i<750;i++)push(end-i*1000,i);push(start,9);},1);
await test('multi-day cap with sparse recent',()=>{for(let i=0;i<750;i++)push(end-2*day-i*1000,i);},3);
await test('exact day boundaries, unrelated rows, malformed measures',()=>{for(let i=0;i<=14;i++) {push(start+i*day,i);push(start+i*day,i,'OTHER');push(start+i*day,i,'FREE_LANE_IDLE');}},14);
await test('ties within and across cap, exact fixture comparison',()=>{for(let i=0;i<502;i++)push(end-day+1,i);},1);
let trace=[];
const fakePg={query:async(sql,params)=>{trace.push(sql);if(sql.startsWith('SELECT at')){const e=Error('private');e.code='57014';throw e;}return {rows:[]}}};
const hold=await compareTrustedPg(fakePg,since);assert.deepEqual(hold,{status:'HOLD_NOT_PROVEN',sqlstate:'57014'});assert.equal(trace.at(-1),'ROLLBACK');assert.equal(trace.filter(v=>v.startsWith('SELECT at')).length,1);checks++;console.log(JSON.stringify({name:'exact cancellation fails closed, no retry, rollback',result:hold}));
await assert.rejects(()=>boundedRead(read,new Date(start-1).toISOString(),337));checks++;console.log(JSON.stringify({name:'window bound',result:'REJECT'}));
console.log(JSON.stringify({checks,scope:'controlled SQLite and fake PG cancellation only, no real PG plan/latency'}));
