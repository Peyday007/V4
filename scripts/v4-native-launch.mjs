// Invoke only from the authorized private host, outside any agent session.
// No session identifier or arbitrary prompt is accepted from the caller.
import { spawn, spawnSync, execFileSync } from 'node:child_process';
import { constants, fstatSync, openSync, readFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { join } from 'node:path';
import { setTimeout as delay } from 'node:timers/promises';
import { createInterface } from 'node:readline';
import { fileURLToPath } from 'node:url';
import { storeFor, unfinished } from './engineering-trial.mts';
import { verifyPrivateTrialDestination } from './engineering-trial-destination.mjs';
import { carrierHead, digest, freshNativeLedger, nativePrompt, validId } from './native-start.mjs';

export function grantStart(store, job, event, destination, revision, now = Date.now) {
  const session = event?.thread_id;
  if (event?.type !== 'thread.started' || !validId(session) || session === job.origin ||
      job.verdict !== 'INTERRUPTED' || job.leasedBy || !job.recordVersion) return false;
  return store.update('continuations/' + job.origin + '.json', 'V4: authorize fresh native recovery', raw => {
    const record = JSON.parse(raw);
    const issued = now();
    if (!record || record.origin !== job.origin || record.cancelled || record.terminalClaim ||
        digest(JSON.stringify(record)) !== job.recordVersion || record.checkpoint?.id !== job.claimId ||
        record.leases.some(l => l.session === session || !(Date.parse(l.until) <= issued)) ||
        (record.nativeGrant && !(record.nativeGrant.issued + 300000 <= issued))) return null;
    record.nativeGrant = { origin: job.origin, session, destination, revision, issued,
      checkpoint: digest(JSON.stringify(record.checkpoint)) };
    return JSON.stringify(record, null, 2) + '\n';
  });
}

export function childHasNotExited(child) {
  return child.exitCode === null && child.signalCode === null && !child.killed;
}

// Bound the pre-grant wait even if the child ignores TERM or a descendant
// holds stdout. A signal request is not proof of exit. Keep the parent and
// its lock alive until exit is observed, even if escalation fails.
export function guardStartup(child, timeoutMs = 120000, graceMs = 5000) {
  const lines = createInterface({input:child.stdout});
  const deadline = performance.now() + timeoutMs;
  let stopped = false, granted = false, escalation;
  const exited = () => child.exitCode !== null || child.signalCode !== null;
  function stop() {
    if (stopped || granted) return;
    stopped = true;
    lines.close();
    child.stdout.destroy();
    if (child.pid && !exited()) {
      child.kill('SIGTERM');
      escalation = setTimeout(() => {
        if (!exited()) child.kill('SIGKILL');
      }, graceMs);
    }
  }
  // EOF can arrive while the first-line handler awaits the native ledger.
  // Veto and clean up immediately, before that handler checks grant eligibility.
  lines.once('close', stop);
  const timer = setTimeout(stop, timeoutMs);
  const exit = new Promise(resolve => {
    child.on('error', () => {
      stop();
      if (!child.pid) resolve(1); // spawn failed, no process to reap
    });
    child.once('exit', code => {
      clearTimeout(escalation);
      stop();
      resolve(code);
    });
  });
  return {
    lines, exit,
    live: () => !stopped && performance.now() < deadline && childHasNotExited(child),
    get granted() { return granted; },
    markGranted() { granted = true; clearTimeout(timer); },
    async finish() {
      clearTimeout(timer);
      stop();
      await exit;
    }
  };
}

async function launch(origin, revision) {
  const root = fileURLToPath(new URL('../', import.meta.url));
  const env = process.env;
  if (!validId(origin) || env.CODEX_THREAD_ID || env.CLAUDE_CODE_SESSION_ID ||
      env.ENGINEERING_TRIAL_CHECKPOINTS !== '1' || env.ENGINEERING_TRIAL_STORE ||
      !/^[a-f0-9]{40}$/.test(revision) || carrierHead(root) !== revision)
    throw Error('expected authorized standalone host, original assignment and clean reviewed revision');
  // The private grant fences ownership only after thread.started. Serialize even
  // the read-before-spawn interval across checkouts on the sole authorized host.
  // flock locks the open file description. Keep it until process exit and share
  // it with the foreground child so a lost caller cannot admit a second start.
  const lock = openSync(join(homedir(), '.v4-native-launch.lock'),
    constants.O_RDONLY | constants.O_CREAT | constants.O_NOFOLLOW | constants.O_NONBLOCK, 0o600);
  if (!fstatSync(lock).isFile() ||
      spawnSync('flock', ['-n', '3'], {stdio:['ignore','ignore','ignore',lock],timeout:5000}).status !== 0)
    throw Error('native launch lock busy or unavailable; reconcile before retry');
  const tip = execFileSync('gh', ['api','--hostname','github.com',
    'repos/Peyday007/V4/commits/codex/isolated-glass-ball-baseline','--jq','.sha'],
    {encoding:'utf8',timeout:20000}).trim();
  const login = spawnSync('codex',['login','status'],{encoding:'utf8',timeout:10000});
  if (tip !== revision || login.status !== 0 || !/^Logged in using ChatGPT\s*$/.test(login.stdout + login.stderr))
    throw Error('check baseline and subscription login');
  const dest = verifyPrivateTrialDestination(root);
  if (!dest) throw Error('missing private destination');
  const store = storeFor(root, true, dest);
  const job = unfinished(store).find(j => j.origin === origin && j.verdict === 'INTERRUPTED' && !j.leasedBy);
  if (!job) throw Error('no matching interrupted and unheld assignment');
  const prior = JSON.parse(store.get('continuations/' + origin + '.json'));
  if (prior?.terminalClaim || (prior?.nativeGrant && !(prior.nativeGrant.issued + 300000 <= Date.now())))
    throw Error('terminal claim or pending launch; reconcile before retry');
  const ledger = sid => {
    try { return JSON.parse(readFileSync(root + '.claude/finish-job/' + sid + '.json', 'utf8')); }
    catch { return null; }
  };
  const child = spawn('codex',['exec','--json',nativePrompt(origin)],{cwd:root,stdio:['ignore','pipe','inherit',lock]});
  const startup = guardStartup(child);
  let session;
  try {
    for await (const line of startup.lines) {
      if (startup.granted) continue;
      if (!startup.live()) throw Error('native startup stopped');
      const event = JSON.parse(line);
      session = event.thread_id;
      if (event.type !== 'thread.started' || !validId(session)) throw Error('missing native session identity');
      // The hook must actually run before even a temporary grant can touch private records.
      const deadline = Date.now() + 60000;
      let first = ledger(session);
      while (!first && startup.live() && Date.now() < deadline) {
        await delay(100);
        first = ledger(session);
      }
      if (!startup.live() || !freshNativeLedger(first, origin, session))
        throw Error('missing fresh native hook ledger');
      if (carrierHead(root) !== revision || !startup.live() || !grantStart(store,job,event,dest.id,revision))
        throw Error('no native start granted');
      startup.markGranted();
      console.error('Native start granted. Check private lease and restored assignment separately.');
    }
    if (!startup.granted || await startup.exit !== 0) throw Error('native invocation did not complete cleanly');
    const fresh = storeFor(root, true, dest);
    const record = JSON.parse(fresh.get('continuations/' + origin + '.json'));
    const held = record?.leases.at(-1);
    const restored = ledger(session)?.continuation;
    if (held?.session !== session || !(Date.parse(held.until) > Date.now()) ||
        restored?.origin !== origin || restored.claimId !== job.claimId)
      throw Error('child exited without a live restored assignment; reconcile private state before retry');
    console.error('Restoration observed. Continued progress after exit still requires independent verification.');
  } finally {
    await startup.finish();
  }
}
if (fileURLToPath(import.meta.url) === process.argv[1]) await launch(...process.argv.slice(2));
