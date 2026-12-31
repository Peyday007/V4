import assert from 'node:assert/strict';
import test from 'node:test';
import { submit } from '../scripts/v4-independent-review.mjs';

const head = 'a'.repeat(40);
const repo = { full_name: 'Peyday007/V4' };

function fixture({ actor = 'tonycapecod', permission = 'write', file = 'app.py',
  previous, stale = false, prior = [], author = 'crashdummybot', fork = false } = {}) {
  let reads = 0;
  const posts = [];
  const api = async (endpoint, { body } = {}) => {
    if (endpoint === 'user') return { login: actor };
    if (endpoint.endsWith('/permission')) return { permission };
    if (endpoint.includes('/files?')) return [{ filename: file, previous_filename: previous }];
    if (endpoint.includes('/reviews?')) return prior;
    if (body) {
      posts.push(body);
      return { id: 1, commit_id: body.commit_id, state: body.event === 'APPROVE' ?
        'APPROVED' : 'CHANGES_REQUESTED', user: { login: actor } };
    }
    reads += 1;
    return { number: 12, state: 'open', user: { login: author }, changed_files: 1,
      head: { sha: stale && reads > 1 ? 'b'.repeat(40) : head, repo: fork ? {} : repo },
      base: { ref: 'codex/isolated-glass-ball-baseline', sha: 'c'.repeat(40), repo } };
  };
  return { posts, run: decision => submit({ api, number: 12, head, decision, evidence: 'Reviewed exact diff' }) };
}

for (const decision of ['APPROVE', 'REQUEST_CHANGES']) {
  test(decision, async () => {
    const { run, posts } = fixture();
    await run(decision);
    assert.deepEqual(posts, [{ commit_id: head, event: decision, body: 'Reviewed exact diff' }]);
  });
}

for (const [name, changes] of Object.entries({
  stale: { stale: true },
  'foreign repository': { fork: true },
  'wrong identity': { actor: 'crashdummybot' },
  'read-only reviewer': { permission: 'read' },
  'self approval': { author: 'tonycapecod' },
  'oversight edit': { file: 'scripts/merge-judge.mjs' },
  'oversight rename': { previous: '.github/CODEOWNERS' },
})) {
  test(name, async () => {
    const { run, posts } = fixture(changes);
    await assert.rejects(run('APPROVE'));
    assert.equal(posts.length, 0);
  });
}

test('deduplicate same effective verdict', async () => {
  const { run, posts } = fixture({ prior: [{ commit_id: head, state: 'APPROVED',
    user: { login: 'tonycapecod' } }] });
  assert.deepEqual(await run('APPROVE'), { duplicate: true });
  assert.equal(posts.length, 0);
});
