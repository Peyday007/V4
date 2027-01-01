import { createHmac, timingSafeEqual } from 'node:crypto';
import { createServer } from 'node:http';
import { pathToFileURL } from 'node:url';
import { api, submit, verify } from './v4-independent-review.mjs';

const repo = 'Peyday007/V4';
const branch = 'codex/isolated-glass-ball-baseline';
const reviewer = 'tonycapecod';
const limit = 128 * 1024;
const actions = new Set(['opened', 'synchronize', 'reopened', 'ready_for_review']);

export function authenticate(secret, raw, signature) {
  if (!secret || !/^sha256=[0-9a-f]{64}$/.test(signature ?? '')) return false;
  return timingSafeEqual(Buffer.from(signature.slice(7), 'hex'),
    createHmac('sha256', secret).update(raw).digest());
}

export async function reviewEvent({ event, api, model }) {
  const { action, pull_request: source, repository } = event;
  if (!actions.has(action) || repository?.full_name !== repo ||
      source?.base?.repo?.full_name !== repo || source.base.ref !== branch) return { ignored: true };
  const { number, head: { sha: head } } = source;
  if (!Number.isSafeInteger(number) || number < 1 || !/^[a-f0-9]{40}$/.test(head)) {
    throw new Error('Invalid PR event pin');
  }
  const root = `repos/${repo}/pulls/${number}`;
  const actor = (await api('user')).login;
  if (actor !== reviewer) throw new Error('Unexpected authenticated reviewer');
  const permission = (await api(`repos/${repo}/collaborators/${reviewer}/permission`)).permission;
  const pr = await api(root);
  const files = await api(`${root}/files?per_page=100`, { paginate: true });
  const base = pr.base.sha;
  verify({ pr, files, actor, permission, number, head });
  const reviews = await api(`${root}/reviews?per_page=100`, { paginate: true });
  const last = reviews.filter(r => r.user.login === actor &&
    ['APPROVED', 'CHANGES_REQUESTED', 'DISMISSED'].includes(r.state)).at(-1);
  const pin = `V4 autonomous review base ${base}`;
  if (last?.commit_id === head && last.state !== 'DISMISSED' &&
      last.body?.startsWith(pin + '\n')) return { duplicate: true };
  const patches = files.map(({ filename, previous_filename, additions, deletions, patch }) => {
    const lines = patch?.split('\n') ?? [];
    if (!patch || lines.filter(line => line.startsWith('+')).length !== additions ||
        lines.filter(line => line.startsWith('-')).length !== deletions) {
      throw new Error('Missing or incomplete text patch');
    }
    return { filename, previous_filename, patch };
  });
  const input = { repository: repo, number, base, head, patches };
  if (Buffer.byteLength(JSON.stringify(input)) > limit) throw new Error('Review input exceeds supported size');
  const verified = await api(root);
  verify({ pr: verified, files, actor, permission, number, head });
  if (verified.base.sha !== base) throw new Error('Base advanced before model review');
  const verdict = await model(input);
  if (verdict?.head !== head || verdict.base !== base ||
      !['APPROVE', 'REQUEST_CHANGES'].includes(verdict.decision) ||
      typeof verdict.rationale !== 'string' || !verdict.rationale.trim() ||
      verdict.rationale.length > 4000) throw new Error('Invalid structured model verdict');
  return submit({ api, number, head, baseSha: base, decision: verdict.decision,
    evidence: pin + '\n\n' + verdict.rationale });
}

async function reviewModel(input, endpoint, token) {
  const response = await fetch(endpoint, {
    method: 'POST', redirect: 'error', signal: AbortSignal.timeout(60_000),
    headers: { authorization: `Bearer ${token}`, 'content-type': 'application/json' },
    body: JSON.stringify(input),
  });
  if (!response.ok) throw new Error(`Review service status ${response.status}`);
  const reader = response.body.getReader();
  const chunks = [];
  let size = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    size += value.length;
    if (size > 8192) {
      await reader.cancel();
      throw new Error('Review response too large');
    }
    chunks.push(value);
  }
  return JSON.parse(Buffer.concat(chunks).toString('utf8'));
}

function serve() {
  const { V4_REVIEW_WEBHOOK_SECRET: secret, V4_REVIEW_MODEL_URL: url,
    V4_REVIEW_MODEL_TOKEN: token } = process.env;
  const endpoint = url && new URL(url);
  if (!secret || !token || endpoint?.protocol !== 'https:' || endpoint.username || endpoint.password) {
    throw new Error('Owner-controlled webhook and authorized HTTPS independent model adapter required');
  }
  let queue = Promise.resolve();
  let pending = 0;
  const server = createServer({ requestTimeout: 15_000 }, async (req, res) => {
    if (req.method !== 'POST' || req.url !== '/github' || req.headers['x-github-event'] !== 'pull_request') {
      return res.writeHead(404).end();
    }
    try {
      const chunks = [];
      let size = 0;
      for await (const chunk of req) {
        size += chunk.length;
        if (size > limit) {
          res.writeHead(413).end();
          return;
        }
        chunks.push(chunk);
      }
      const raw = Buffer.concat(chunks);
      if (!authenticate(secret, raw, req.headers['x-hub-signature-256'])) return res.writeHead(401).end();
      const event = JSON.parse(raw);
      if (pending >= 16) return res.writeHead(503).end();
      pending += 1;
      queue = queue.then(async () => {
        try {
          const result = await reviewEvent({ event, api, model: input => reviewModel(input, endpoint, token) });
          console.log(JSON.stringify({ delivery: req.headers['x-github-delivery'], ...result }));
        } catch {
          console.error(JSON.stringify({ delivery: req.headers['x-github-delivery'], withheld: true }));
        } finally {
          pending -= 1;
        }
      });
      res.writeHead(202).end();
    } catch {
      res.writeHead(422).end('Invalid delivery');
    }
  });
  server.listen(8787, '127.0.0.1');
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) serve();
