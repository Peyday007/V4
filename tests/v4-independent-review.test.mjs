import assert from 'node:assert/strict';
import test from 'node:test';
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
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

import { createHmac } from 'node:crypto';
import { authenticate, reviewEvent } from '../scripts/v4-review-webhook.mjs';

function unattended({ stale = false, decision = 'APPROVE', mismatch = false,
  alreadyReviewed = false, priorBase, truncation = false } = {}) {
  const base = 'b'.repeat(40);
  const posts = [];
  const event = { action: 'synchronize', repository: repo, pull_request: {
    number: 12, head: { sha: head }, base: { repo, ref: 'codex/isolated-glass-ball-baseline' },
  } };
  let invocations = 0;
  const api = async (endpoint, { body } = {}) => {
    if (endpoint === 'user') return { login: 'tonycapecod' };
    if (endpoint.endsWith('/permission')) return { permission: 'write' };
    if (endpoint.includes('/files?')) return [{ filename: 'app.py', patch: '@@ -0,0 +1 @@\n+x', additions: truncation ? 2 : 1, deletions: 0 }];
    if (endpoint.includes('/reviews?')) return (alreadyReviewed || priorBase) ? [{
      user: { login: 'tonycapecod' }, state: 'APPROVED', commit_id: head,
      body: 'V4 autonomous review base ' + (priorBase ?? base) + '\n\nExisting decision',
    }] : [];
    if (body) {
      posts.push(body);
      return { id: 1, commit_id: head, user: { login: 'tonycapecod' },
        state: body.event === 'APPROVE' ? 'APPROVED' : 'CHANGES_REQUESTED' };
    }
    return { number: 12, state: 'open', user: { login: 'crashdummybot' }, changed_files: 1,
      head: { sha: stale && invocations ? 'c'.repeat(40) : head, repo },
      base: { ref: event.pull_request.base.ref, sha: base, repo } };
  };
  const model = async input => {
    assert.equal(input.head, head);
    assert.equal(input.base, base);
    assert.equal(input.patches.length, 1);
    invocations++;
    return { head: mismatch ? 'f'.repeat(40) : head, base, decision, rationale: 'Fixture rationale' };
  };
  return { api, model, run: () => reviewEvent({ event, api, model }), posts, modelCalls: () => invocations };
}

for (const decision of ['APPROVE', 'REQUEST_CHANGES']) {
  test('unattended ' + decision, async () => {
    const f = unattended({ decision });
    await f.run();
    assert.equal(f.modelCalls(), 1);
    assert.equal(f.posts[0].event, decision);
    assert.equal(f.posts[0].commit_id, head);
  });
}

for (const option of ['stale', 'mismatch', 'truncation']) {
  test('unattended refuses ' + option, async () => {
    const f = unattended({ [option]: true });
    await assert.rejects(f.run());
    assert.equal(f.posts.length, 0);
  });
}

test('unattended deduplicates before model use', async () => {
  const f = unattended({ alreadyReviewed: true });
  assert.deepEqual(await f.run(), { duplicate: true });
  assert.equal(f.modelCalls(), 0);
});

test('webhook verifies raw payload and rejects tampering', () => {
  const raw = Buffer.from('payload');
  const signature = 'sha256=' + createHmac('sha256', 'test').update(raw).digest('hex');
  assert.equal(authenticate('test', raw, signature), true);
  assert.equal(authenticate('test', Buffer.from('changed'), signature), false);
});

test('unattended re-submits after reviewed base changes with unchanged PR head', async () => {
  const f = unattended({ priorBase: 'd'.repeat(40) });
  await f.run();
  assert.equal(f.modelCalls(), 1);
  assert.equal(f.posts.length, 1);
  assert.equal(f.posts[0].commit_id, head);
  assert.match(f.posts[0].body, /^V4 autonomous review base b{40}\n/);
});

test('a reviewer without write access fails before any diff or model call', async () => {
  const seen = [];
  const { checkReviewer } = await import('../scripts/v4-independent-review.mjs');
  await assert.rejects(checkReviewer(async endpoint => {
    seen.push(endpoint);
    return endpoint === 'user' ? { login: 'tonycapecod' } : { permission: 'read' };
  }), /write access/);
  assert.equal(seen.length, 2);
});

import { execFileSync, spawnSync } from 'node:child_process';
import { reason } from '../scripts/v4-review-webhook.mjs';

test('configured replacement must match the host and cannot be author bot or owner', () => {
  for (const login of ['review-alt', 'other', 'crashdummybot', 'Peyday007', '../bad', '']) {
    const child = spawnSync(process.execPath, ['--input-type=module', '-e', `
      import { checkReviewer } from './scripts/v4-independent-review.mjs';
      const actor = process.env.V4_REVIEW_LOGIN === 'other' ? 'someone' : process.env.V4_REVIEW_LOGIN;
      await checkReviewer(async path => path === 'user'
        ? { login: actor.toUpperCase() } : { permission: 'write' });
    `], { env: { V4_REVIEW_LOGIN: login }, encoding: 'utf8' });
    if (login === 'review-alt') assert.equal(child.status, 0, child.stderr);
    else assert.match(child.stderr, /Unexpected authenticated reviewer/);
  }
});

test('permission check is read only and does not require adapter credentials', () => {
  const result = spawnSync(process.execPath, ['scripts/v4-review-webhook.mjs', '--check-reviewer'],
    { encoding: 'utf8', env: { PATH: '' } });
  assert.equal(result.status, 1);
  assert.equal(result.stderr.trim(), 'review_unavailable');
});

test('classifies failures without disclosing arbitrary errors', () => {
  assert.equal(reason(new Error('Independent V4 reviewer requires repository write access')), 'reviewer_permission');
  assert.equal(reason(new Error('Missing or incomplete text patch')), 'human_review');
  assert.equal(reason(new Error('Reviewed base advanced')), 'recheck_scope_and_revision');
  assert.equal(reason(new Error('private detail')), 'review_unavailable');
});

test('case variants cannot make the author independent', async () => {
  await assert.rejects(fixture({ author: 'TonyCapeCod' }).run('APPROVE'), /independence/);
});

test('Git and GitHub diagnostics stay private in reviewer commands', { skip: process.platform === 'win32' }, t => {
  const dir = mkdtempSync(join(tmpdir(), 'v4-review-'));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  writeFileSync(join(dir, 'gh'), '#!/bin/sh\necho diagnostic-canary >&2\nexit 1\n', { mode: 0o700 });
  writeFileSync(join(dir, 'git'), '#!/bin/sh\necho diagnostic-canary >&2\nexit 1\n', { mode: 0o700 });
  for (const [args, expected] of [
    [['scripts/v4-independent-review.mjs', '--plan', head, head], 'Git path inventory unavailable'],
    [['scripts/v4-review-webhook.mjs', '--check-reviewer'], 'review_unavailable'],
    [['scripts/v4-independent-review.mjs', '12', head, 'APPROVE', 'fixture'], 'GitHub reviewer API unavailable'],
  ]) {
    const child = spawnSync(process.execPath, args, { encoding: 'utf8', env: { PATH: dir } });
    assert.equal(child.status, 1);
    assert.equal(child.stdout, '');
    assert.equal(child.stderr.trim(), expected);
  }
});

import { planReview } from '../scripts/v4-independent-review.mjs';

for (const [name, author, paths, permission, expected] of [
  ['workflow', 'crashdummybot', ['.github/workflows/check.yml'], 'write', 'owner-review'],
  ['mixed changes', 'crashdummybot', ['app.js', 'scripts/v4-review-webhook.mjs'], 'write', 'owner-review'],
  ['owner cannot review self', 'Peyday007', ['.github/CODEOWNERS'], 'write', 'independent-owner-required'],
  ['reviewer is author', 'TonyCapeCod', ['app.js'], 'write', 'owner-review'],
  ['read access', 'crashdummybot', ['scripts/engineering-trial.mts'], 'read', 'owner-review'],
  ['unknown permission', 'crashdummybot', ['app.js'], null, 'owner-review'],
  ['eligible only', 'crashdummybot', ['app.js'], 'write', 'check-service'],
]) {
  test('preflight ' + name, async () => {
    const route = await planReview(async endpoint => {
      assert.equal(endpoint, 'repos/Peyday007/V4/collaborators/tonycapecod/permission');
      if (!permission) throw new Error('private detail');
      return { permission };
    }, author, paths);
    assert.equal(route.route, expected);
    assert.doesNotMatch(JSON.stringify(route), /private detail/);
  });
}

test('preflight rejects an empty path list', async () => {
  await assert.rejects(planReview(null, 'author', []), /inventory/);
});

test('plan includes the old oversight path from a subdirectory with diff.relative', { skip: process.platform === 'win32' }, t => {
  const dir = mkdtempSync(join(tmpdir(), 'v4-plan-'));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  const env = { HOME: dir, PATH: process.env.PATH, GIT_CONFIG_NOSYSTEM: '1' };
  const git = (...args) => execFileSync('git', args, { cwd: dir, env, encoding: 'utf8' }).trim();
  git('init', '-q');
  git('config', 'user.name', 'fixture');
  git('config', 'user.email', 'fixture@example.invalid');
  git('config', 'diff.relative', 'true');
  mkdirSync(join(dir, '.github'));
  mkdirSync(join(dir, 'src'));
  writeFileSync(join(dir, '.github/check.yml'), 'fixture');
  git('add', '.github/check.yml');
  git('commit', '-qm', 'base');
  const base = git('rev-parse', 'HEAD');
  git('mv', '.github/check.yml', 'src/check.yml');
  git('commit', '-qm', 'rename');
  const tip = git('rev-parse', 'HEAD');
  writeFileSync(join(dir, 'gh'), `#!/bin/sh
case "$4" in
  user) echo '{"login":"fixture"}' ;;
  *) echo '{"permission":"write"}' ;;
esac
`, { mode: 0o700 });
  const script = join(process.cwd(), 'scripts/v4-independent-review.mjs');
  const output = execFileSync(process.execPath, [script, '--plan', base, tip], {
    cwd: join(dir, 'src'), env: { ...env, PATH: dir + ':' + env.PATH }, encoding: 'utf8',
  });
  assert.deepEqual(JSON.parse(output), { route: 'owner-review', reason: 'oversight' });
});

import { reviewOpen } from '../scripts/v4-review-webhook.mjs';

test('startup reviews an open revision once and skips drafts and other branches', async () => {
  const f = unattended();
  const pr = await f.api('repos/Peyday007/V4/pulls/12');
  const read = (path, opts) => {
    if (path.includes('/pulls?')) {
      assert.equal(opts.paginate, true);
      return [pr, {...pr, draft:true}, {...pr, base:{...pr.base,ref:'unrelated'}}];
    }
    return f.api(path,opts);
  };
  await reviewOpen({api:read,model:f.model,report:()=>{}});
  assert.equal(f.modelCalls(),1);
  assert.equal(f.posts.length,1);
  assert.equal(f.posts[0].commit_id,head);
});

test('startup isolates stale records and does not repeat an existing decision', async () => {
  const f = unattended({alreadyReviewed:true});
  const pr = await f.api('repos/Peyday007/V4/pulls/12');
  const reports = [];
  await reviewOpen({
    api:(path,opts)=>path.includes('/pulls?')?[{...pr,head:{...pr.head,sha:'f'.repeat(40)}},pr]:f.api(path,opts),
    model:f.model, report:r=>reports.push(r),
  });
  assert.equal(reports[0].reason,'recheck_scope_and_revision');
  assert.equal(reports[1].duplicate,true);
  assert.equal(f.modelCalls(),0);
  assert.equal(f.posts.length,0);
});
