'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const {select, replay} = require('./handoff_delta.cjs');
const url = 'https://github.com/example/project/issues/1';
const time = n => new Date(n*60000).toISOString();
const row = (id, updated=id, body='ok') => ({id, body, user:{login:'operator', id:7}, url:url+'#issuecomment-'+id, created_at:time(id), updated_at:time(updated)});
const shot = (...comments) => ({issue: {url,comments:comments.length, updated_at:time(30),body:'contract'},comments});
const initial = shot(row(1), row(2), row(4));
test('first read is complete and ordered by creation', () => {
  const s = select(null, shot(row(2), row(1)), [], 0);
  assert.equal(s.fullRead, true);
  assert.deepEqual(s.rows.map(r=>r.id),[1,2]);
});
test('keep outstanding, tail, edits at same timestamp and late arrivals', () => {
  const s = select(initial, shot(row(1,1,'changed'),row(2),row(3),row(4)),[2],1);
  assert.deepEqual([s.edited,s.added,s.rows.map(r=>r.id)],[[1],[3],[1,2,3,4]]);
});
test('no repeated unchanged output outside tail and outstanding', () => {
  const s = select(initial, initial, [1], 1);
  assert.deepEqual(s.rows.map(r=>r.id),[1,4]);
});
test('missing records and changed contract force reread', () => {
  const s = select(initial,shot(row(1),row(2)),[],0);
  assert.deepEqual([s.missing,s.fullRead,s.rows.length],[[4],true,2]);
  const other = structuredClone(initial); other.issue.body = 'updated';
  assert.equal(select(initial,other,[],0).fullRead,true);
});
test('reject missing pin, duplicate, bad count, stale, or mixed snapshots', () => {
  assert.throws(()=>select(initial,initial,[99]));
  assert.throws(()=>select(initial,shot(row(2),row(2)),[]));
  assert.throws(()=>select(initial,{issue:initial.issue,comments:[]},[]));
  assert.throws(()=>select(shot(row(1,8)),shot(row(1,7)),[]));
  assert.throws(()=>select(initial,shot({...row(1),url:'wrong'}),[]));
  assert.throws(()=>select(null,shot(row(1,31)),[]));
});
test('literal window boundary deduplicates same-window edits', () => {
  assert.deepEqual(replay(shot(row(1,8),row(10,11),row(12,20)),0,20*60000,10),
    {minutes:10,windows:2,fullRows:5,createOnly:3,withFinalEdits:4,missedIds:[10],tail:8,tailRows:5,tailMisses:[],changedPlusTail:5});
});

test('held-out burst and late edits survive an eight-row tail', () => {
  const old = shot(row(1),row(2),row(3));
  const next = shot(row(1,20),row(2),row(3),...Array.from({length:11},(_,i)=>row(10+i)));
  const result = select(old,next,[3]);
  assert.deepEqual(result.rows.map(r=>r.id),[1,3,10,11,12,13,14,15,16,17,18,19,20]);
  const stats = replay(next,9*60000,20*60000,11);
  assert.deepEqual(stats.missedIds,[1]);
  assert.deepEqual(stats.tailMisses,[1,10,11,12]);
  assert.equal(stats.changedPlusTail,12);
});
test('every changed record retained, including metadata and same-second edits', () => {
  const old = shot(row(1),row(2),row(3));
  const next = shot({...row(1),review:1},row(2,2,'revised'),row(3));
  assert.deepEqual(select(old,next,[],0).edited,[1,2]);
});
