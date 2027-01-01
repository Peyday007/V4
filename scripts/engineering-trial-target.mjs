import fs from 'node:fs';
import path from 'node:path';
import { spawnSync } from 'node:child_process';

// The carrier, ledger and private store stay in V4. A path is a locator only.
export function inspectCheckout(directory, target) {
  if (!directory || !path.isAbsolute(directory) || !target?.repo || !target.branch ||
      !/^[0-9a-f]{40}$/.test(target.headSha ?? '')) return null;
  let cwd;
  try { cwd = fs.realpathSync(directory); } catch { return null; }
  const git = (...args) => {
    const result = spawnSync('git', ['-c','core.fsmonitor=false','-c','core.hooksPath=/dev/null',...args],
      {cwd, encoding:'utf8', timeout:3000, env:{PATH:process.env.PATH, GIT_NO_REPLACE_OBJECTS:'1',
        GIT_CONFIG_NOSYSTEM:'1', GIT_CONFIG_GLOBAL:'/dev/null', GIT_OPTIONAL_LOCKS:'0'}});
    return result.status === 0 ? result.stdout.trim() : null;
  };
  if (git('rev-parse','--show-toplevel') !== cwd) return null;
  const remote = git('remote','get-url','--all','origin');
  const repo = remote?.match(/^(?:https:\/\/github\.com\/|git@github\.com:|ssh:\/\/git@github\.com\/)([\w.-]+\/[\w.-]+?)(?:\.git)?$/)?.[1];
  const branch = git('symbolic-ref','--short','HEAD');
  const head = git('rev-parse','--verify','HEAD^{commit}');
  if (repo !== target.repo || branch !== target.branch || !/^[0-9a-f]{40}$/.test(head ?? '') ||
      git('status','--porcelain','--untracked-files=normal') !== '') return null;
  return {cwd,repo,branch,head};
}

// Verify the two distinct revisions of a protected merge. Scope is intentionally
// limited to the registered production pilot. The fresh judge decides relevance.
export function reviewedMerge(target, head, number, {branch, compare, commit, pr, reviews}) {
  const repo = 'Peyday007/V5';
  if (target?.repo !== repo || target.branch !== 'production' ||
      !/^[0-9a-f]{40}$/.test(target.headSha ?? '') || target.sourceRecord?.canonicalHead !== target.headSha ||
      !/^[0-9a-f]{40}$/.test(head ?? '') || head === target.headSha ||
      branch?.name !== target.branch || branch.protected !== true || branch.commit?.sha !== head ||
      compare?.base_commit?.sha !== target.headSha || compare.merge_base_commit?.sha !== target.headSha ||
      compare.status !== 'ahead' || !Number.isSafeInteger(number) || number < 1 ||
      pr?.number !== number || pr.merged !== true || pr.merge_commit_sha !== head ||
      pr.base?.ref !== target.branch || pr.base.repo?.full_name !== repo || pr.head?.repo?.full_name !== repo ||
      !/^[0-9a-f]{40}$/.test(pr.head.sha ?? '') || commit?.sha !== head || commit.parents?.length !== 2 ||
      commit.parents[1]?.sha !== pr.head.sha || !pr.user?.login || pr.user.login === 'tonycapecod' ||
      !Array.isArray(reviews) || reviews.length >= 100) return null;
  const decisions = reviews.filter(r => r?.user?.login === 'tonycapecod' && r.commit_id === pr.head.sha &&
    ['APPROVED','CHANGES_REQUESTED','DISMISSED'].includes(r.state));
  const review = decisions.at(-1);
  if (review?.state !== 'APPROVED' || !Number.isSafeInteger(review.id) ||
      !(Date.parse(review.submitted_at) <= Date.parse(pr.merged_at))) return null;
  return {base:target.headSha, head, number, reviewedHead:pr.head.sha, review:review.id,
    approvedAt:review.submitted_at, mergedAt:pr.merged_at};
}
