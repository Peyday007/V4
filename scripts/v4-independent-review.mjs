import { execFileSync } from 'node:child_process';
import { pathToFileURL } from 'node:url';

const repository = 'Peyday007/V4';
const base = 'codex/isolated-glass-ball-baseline';
// Only the independently controlled host sets this value. Never read it from an event.
const reviewer = (process.env.V4_REVIEW_LOGIN ?? 'tonycapecod').toLowerCase();
function requireIndependent(actor) {
  if (!/^[a-z0-9](?:[a-z0-9-]{0,37}[a-z0-9])?$/.test(reviewer) ||
      ['crashdummybot', 'peyday007'].includes(reviewer) || actor !== reviewer) {
    throw new Error('Unexpected authenticated reviewer');
  }
}

export async function checkReviewer(api) {
  const actor = (await api('user')).login.toLowerCase();
  requireIndependent(actor);
  const permission = (await api(`repos/${repository}/collaborators/${reviewer}/permission`)).permission;
  if (!['write', 'maintain', 'admin'].includes(permission)) {
    throw new Error('Independent V4 reviewer requires repository write access');
  }
  return { actor, permission };
}
const oversight = /^(?:\.github\/|(?:docs\/)?CODEOWNERS$|scripts\/.*(?:judge|review)|tests\/.*(?:judge|review)|docs\/engineering-trial\/)/i;

// Advisory only. No verdict, review request or merge authorization.
export async function planReview(read, author, paths) {
  if (!author || !paths.length || paths.some(path => !path)) {
    throw new Error('Author and complete path inventory required');
  }
  const login = author.toLowerCase();
  const manual = reason => ({
    route: login === 'peyday007' ? 'independent-owner-required' : 'owner-review', reason,
  });
  if (paths.some(path => oversight.test(path))) return manual('oversight');
  if (login === reviewer) return manual('self-review');
  try {
    requireIndependent(reviewer);
    const { permission } = await read(`repos/${repository}/collaborators/${reviewer}/permission`);
    if (!['write', 'maintain', 'admin'].includes(permission)) return manual('reviewer-permission');
    return { route: 'check-service', reviewer };
  } catch {
    return manual('reviewer-unavailable');
  }
}

function changedPaths(baseSha, headSha) {
  if (![baseSha, headSha].every(sha => /^[a-f0-9]{40}$/.test(sha ?? ''))) {
    throw new Error('Supply full base and head commit IDs');
  }
  // A rename is a deletion plus an addition. Check both paths.
  try {
    // Local diff settings must not hide paths outside the current directory or gitlinks.
    const names = execFileSync('git', ['diff', '--no-ext-diff', '--no-textconv', '--no-renames',
      '--no-relative', '--ignore-submodules=none', '--name-only', '-z', baseSha + '...' + headSha, '--'],
      { encoding: 'utf8', stdio: 'pipe' });
    return names.split('\0').slice(0, -1);
  } catch {
    throw new Error('Git path inventory unavailable');
  }
}

export function verify({ pr, files, actor, permission, number, head, decision, evidence }) {
  requireIndependent(actor);
  if (!['write', 'maintain', 'admin'].includes(permission)) {
    throw new Error('Authenticated independent V4 reviewer with repository write access required');
  }
  if (pr.number !== number || pr.state !== 'open' || pr.draft || pr.user.login.toLowerCase() === actor ||
      pr.base.repo.full_name !== repository || pr.head.repo?.full_name !== repository ||
      pr.base.ref !== base || pr.head.sha !== head) {
    throw new Error('PR scope, independence or exact head mismatch');
  }
  if (!files.length || files.length !== pr.changed_files ||
      files.some(file => oversight.test(file.filename) || oversight.test(file.previous_filename ?? ''))) {
    throw new Error('Incomplete inventory or oversight change requires separate human review');
  }
  if (decision !== undefined && (!['APPROVE', 'REQUEST_CHANGES'].includes(decision) || !evidence?.trim())) {
    throw new Error('Explicit independent decision and rationale required');
  }
}

export async function submit({ api, number, head, decision, evidence, baseSha }) {
  if (!Number.isSafeInteger(number) || number <= 0 || !/^[a-f0-9]{40}$/.test(head)) {
    throw new Error('PR number and full reviewed SHA required');
  }
  if (decision === undefined) throw new Error('Review decision required');
  const root = `repos/${repository}/pulls/${number}`;
  const { actor, permission } = await checkReviewer(api);
  const before = await api(root);
  if (baseSha && before.base.sha !== baseSha) throw new Error('Reviewed base advanced');
  const files = await api(`${root}/files?per_page=100`, { paginate: true });
  verify({ pr: before, files, actor, permission, number, head, decision, evidence });
  const reviews = await api(`${root}/reviews?per_page=100`, { paginate: true });
  const state = decision === 'APPROVE' ? 'APPROVED' : 'CHANGES_REQUESTED';
  const last = reviews.filter(review => review.user.login.toLowerCase() === actor &&
    ['APPROVED', 'CHANGES_REQUESTED', 'DISMISSED'].includes(review.state)).at(-1);
  const current = await api(root);
  verify({ pr: current, files, actor, permission, number, head, decision, evidence });
  if (current.base.sha !== before.base.sha) throw new Error('Base advanced during review');
  const sameReviewedBase = !baseSha || last?.body?.split('\n', 1)[0] === `V4 autonomous review base ${baseSha}`;
  if (last?.commit_id === head && last.state === state && sameReviewedBase) return { duplicate: true };
  const result = await api(`${root}/reviews`, {
    body: { commit_id: head, event: decision, body: evidence },
  });
  if (result.commit_id !== head || result.state !== state || result.user?.login?.toLowerCase() !== actor) {
    throw new Error('GitHub did not confirm the submitted exact-head decision');
  }
  const after = await api(root);
  if (after.head.sha !== head || after.base.sha !== current.base.sha) {
    throw new Error('PR advanced after submission; the pinned review requires reconciliation');
  }
  return { id: result.id, state: result.state };
}

export function api(endpoint, { paginate, body } = {}) {
  const args = ['api', '--hostname', 'github.com', endpoint];
  if (paginate) args.push('--paginate', '--slurp');
  if (body) args.push('--method', 'POST', '--input', '-');
  try {
    // Implicit execFileSync stderr is forwarded even when the caller catches the error.
    const result = JSON.parse(execFileSync('gh', args, {
      stdio: 'pipe', input: body && JSON.stringify(body), encoding: 'utf8',
      timeout: 15_000, maxBuffer: 32 * 1024 * 1024,
    }));
    return paginate ? result.flat() : result;
  } catch {
    // The CLI also prints error.message, which can include the child's stderr.
    throw new Error('GitHub reviewer API unavailable');
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const args = process.argv.slice(2);
  try {
    if (args[0] === '--plan') {
      const [, baseSha, headSha] = args;
      const paths = changedPaths(baseSha, headSha);
      console.log(JSON.stringify(await planReview(api, api('user').login, paths)));
    } else {
      const [number, head, decision, evidence = ''] = args;
      console.log(await submit({ api, number: Number(number), head, decision, evidence }));
    }
  } catch (error) {
    console.error(error.message);
    process.exitCode = 1;
  }
}
