import {test} from 'node:test';
import assert from 'node:assert/strict';
import {dirStore, unfinished, takeLease, nativeGrantPending} from '../scripts/engineering-trial.mts';
import {mkdtempSync, rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';

test('a previous expired grant leaves the single pending retry available without taking ownership', t => {
  const dir = mkdtempSync(join(tmpdir(), 'grant-selection-'));
  t.after(() => rmSync(dir, {recursive:true, force:true}));
  const store = dirStore(dir);
  const key = 'continuations/pilot.json';
  const now = Date.parse('2026-01-01T00:00:00Z');
  const at = new Date(now).toISOString();
  const record = {origin:'pilot', leases:[], checkpoint:{id:'saved', at}};
  const grant = {origin:'pilot', session:'prior', issued:now-300000};
  const put = nativeGrant => store.put(key, JSON.stringify({...record, nativeGrant}), 'fixture');
  const pending = () => nativeGrantPending(store, 'pilot', 'next', now);
  put(undefined);
  assert.equal(pending(), true);
  put(grant);
  const before = store.get(key);
  const [job] = unfinished(store, now);
  assert.equal(job.verdict, 'INTERRUPTED');
  assert.equal(job.leasedBy, null);
  const attempt = () => takeLease(store, 'pilot', 'next', now, at, undefined,
    job.claimId, job.recordVersion, undefined, undefined, () => assert.fail('unexpected admission'));
  assert.equal(attempt(), null);
  assert.equal(store.get(key), before);
  assert.equal(pending(), true);
  assert.equal(store.get(key), before);
  for (const change of [{issued:now-299999}, {issued:now+1}, {issued:null},
                        {origin:'other'}, {session:''}, {session:'next'}]) {
    put({...grant, ...change});
    assert.equal(pending(), false);
  }
  // A replacement never makes the earlier selection writable.
  put({...grant, session:'next', issued:now});
  const replaced = store.get(key);
  assert.equal(pending(), false);
  assert.equal(attempt(), null);
  assert.equal(store.get(key), replaced);
});
