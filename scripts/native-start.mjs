// A prompt selects a bootstrap ledger. Only the private records writer grants a start.
import { createHash } from 'node:crypto';
import { execFileSync } from 'node:child_process';

export const digest = text => createHash('sha256').update(text).digest('hex');
export const validId = value => typeof value === 'string' && /^[a-zA-Z0-9_-]{1,128}$/.test(value);
export const nativePrompt = origin => 'Native V4 recovery of ' + origin +
  '. Follow docs/engineering-trial/CONTINUATION.md. Your first operation must be node scripts/engineering-trial.mts continue ' +
  origin + '. If the launcher grant is still pending, retry only that command once after 15 seconds. Stop on refusal. Verify the original checkpoint, requirements and sole live holder independently before doing any work. Keep all records private and preserve every existing constraint.';

export function nativeOrigin(ledger) {
  const text = ledger?.requirements?.[0]?.text;
  const origin = /^Native V4 recovery of ([a-zA-Z0-9_-]{1,128})\./.exec(text)?.[1];
  return origin && text === nativePrompt(origin) ? origin : null;
}

export function carrierHead(root) {
  const git = (...args) => execFileSync('git', args, {cwd: root, encoding: 'utf8', timeout: 10000}).trim();
  if (git('status', '--porcelain', '--untracked-files=no')) throw Error('carrier has tracked changes');
  return git('rev-parse', '--verify', 'HEAD');
}

export function freshNativeLedger(ledger, origin, session) {
  const r = ledger?.requirements?.[0];
  return validId(session) && validId(origin) &&
    nativeOrigin(ledger) === origin && ledger.sessionId === session && ledger.status === 'ACTIVE' &&
    ledger.nativeSession === session && !ledger.continuation && ledger.requirements.length === 1 &&
    ledger.ownerDigests?.length === 1 && ledger.ownerDigests[0] === digest(nativePrompt(origin)) &&
    Array.isArray(r.evidence) && !r.evidence.length && !r.wait && !r.block;
}

export function eligible(grant, ledger, origin, session, destination, revision, now, env = process.env) {
  return !!grant && freshNativeLedger(ledger, origin, session) && !!destination &&
    env.ENGINEERING_TRIAL_CHECKPOINTS === '1' && !env.ENGINEERING_TRIAL_STORE &&
    env.CODEX_THREAD_ID === session && !env.CLAUDE_CODE_SESSION_ID &&
    grant.origin === origin && grant.session === session && grant.destination === destination &&
    /^[a-f0-9]{40}$/.test(revision) && grant.revision === revision &&
    Number.isSafeInteger(grant.issued) && now >= grant.issued && now < grant.issued + 300000;
}
