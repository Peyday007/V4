// Diagnostic only; not a deployed reader. Caller supplies one trusted, fixed read-only snapshot.
// Exact production/approved predicate retained; reduce only the newest 500, not all rows.
export const BASE = `SELECT at, outcome, workload_class, measures, reason FROM bin_events
      WHERE event_type = 'FREE_LANE_CAPACITY' AND at >= ? ORDER BY at DESC LIMIT 500`;
export const IDLE = `SELECT COUNT(*) AS n FROM bin_events WHERE event_type = 'FREE_LANE_IDLE' AND at >= ?`;
const TOP = `SELECT at, outcome, workload_class, measures, reason FROM bin_events
      WHERE event_type = 'FREE_LANE_CAPACITY' AND at >= ? ORDER BY at DESC LIMIT ?`;
const RANGE = `SELECT at, outcome, workload_class, measures, reason FROM bin_events
      WHERE event_type = 'FREE_LANE_CAPACITY' AND at >= ? AND at < ? ORDER BY at DESC LIMIT ?`;
type Reader = (sql: string, params: (string|number)[]) => Promise<any[]>;
export async function boundedRead(read: Reader, since: string, hours: number) {
  if (new Date(since).toISOString() !== since || !Number.isInteger(hours) || hours < 1 || hours > 336) throw new Error('exact canonical since and 1..336h required');
  const start = Date.parse(since), day = 86400000;
  const now = start + hours*3600000; // report's exact once-computed cutoff, not observed wall time
  let upper = now, first = true, decisions: any[] = [], slices = 0;
  do {
    const lower = Math.max(start, upper-day), low = new Date(lower).toISOString();
    const remaining = 500-decisions.length;
    const rows = await read(first ? TOP : RANGE, first ? [low, remaining] : [low,new Date(upper).toISOString(),remaining]);
    if (rows.length > remaining) throw new Error('invalid bounded result');
    decisions.push(...rows); slices++;
    if (decisions.length===500 || lower===start) break;
    upper=lower; first=false;
  } while (true);
  return {decisions,slices};
}
const num = (x: number | string | null | undefined): number => Number(x ?? 0) || 0;
function parseJson(text: string | null | undefined): Record<string, unknown> {
  try {
    const value = text ? (JSON.parse(text) as unknown) : {};
    return value && typeof value === 'object' ? (value as Record<string, unknown>) : {};
  } catch {
    return {};
  }
}
export function render(decisions: any[], idle: {n: number|string}|undefined, hours: number): string[] {
  const output: string[] = []; const console = { log: (line: string) => output.push(line) };
  const counts = new Map<string, number>();
  let maxCpu = 0;
  let maxLoop = 0;
  let maxMachine: number | null = null;
  let maxLag = 0;
  let maxWaiting = 0;
  const dbStates = new Map<string, number>();
  for (const d of decisions) {
    counts.set(d.outcome, (counts.get(d.outcome) ?? 0) + 1);
    const m = parseJson(d.measures);
    maxCpu = Math.max(maxCpu, num(m['cpu'] as number));
    maxLoop = Math.max(maxLoop, num(m['loop'] as number));
    if (m['machine'] !== undefined) maxMachine = Math.max(maxMachine ?? 0, num(m['machine'] as number));
    maxLag = Math.max(maxLag, num(m['lagMs'] as number));
    maxWaiting = Math.max(maxWaiting, num(m['waiting'] as number));
    if (m['db'] !== undefined) dbStates.set(String(m['db']), (dbStates.get(String(m['db'])) ?? 0) + 1);
  }

  console.log(`PRESSURE over ${hours}h (free-lane controller's measured decisions${decisions.length === 500 ? ', newest 500' : ''})`);
  console.log(`  decisions ${decisions.length ? [...counts].map(([k, v]) => `${k.toLowerCase()}=${v}`).join(' ') : 'none'} · peak brain cpu ${Math.round(maxCpu * 100)}% (event loop ${Math.round(maxLoop * 100)}%, machine ${maxMachine === null ? '-' : `${Math.round(maxMachine * 100)}%`}) · peak loop lag ${Math.round(maxLag)}ms · peak waiting items ${maxWaiting} · database ${dbStates.size ? [...dbStates].map(([k, v]) => `${k}=${v}`).join(' ') : '-'} · idle with work queued ~${num(idle?.n) * 10} min`);
  for (const d of decisions.filter((one) => one.outcome === 'SHRINK').slice(0, 5)) {
    console.log(`  shrink ${d.at} ${d.workload_class ?? '?'}: ${String(d.reason ?? '').slice(0, 200)}`);
  }
  return output;
}

// Requires an already-authorized PG client connected to a trusted snapshot; no connection,
// credential discovery, schema migration, write, or invocation is performed by this module.
// Read-only fixed-snapshot comparison. A timeout or any row/report divergence is NOT parity.
// Only the caller may run this after the exact predicates' plans are found safe. No raw row output.
export async function compareTrustedPg(client: {query(sql: string, params?: (string|number)[]): Promise<{rows:any[]}>}, since: string, hours=336) {
  if (hours!==336 || new Date(since).toISOString()!==since) throw new Error('supply exact 14-day window since');
  let begun=false;
  try {
    await client.query('BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY'); begun=true;
    await client.query("SET LOCAL lock_timeout = '2s'");
    await client.query("SET LOCAL statement_timeout = '10s'");
    let statements=0;
    const read: Reader = async (sql,params) => {
      if (++statements>16) throw new Error('statement cap');
      let slot=0;
      return (await client.query(sql.replace(/\?/g,()=>'$'+(++slot)),params)).rows;
    };
    const original = await read(BASE,[since]);
    const candidate = await boundedRead(read,since,hours);
    const idle=(await read(IDLE,[since]))[0];
    const sameRows=JSON.stringify(original)===JSON.stringify(candidate.decisions);
    const sameReport=JSON.stringify(render(original,idle,hours))===JSON.stringify(render(candidate.decisions,idle,hours));
    return {status:sameRows&&sameReport?'PARITY_OBSERVED':'HOLD_DIFFERENCE', originalRows:original.length, candidateRows:candidate.decisions.length, slices:candidate.slices, statements, sameRows, sameReport};
  } catch(e) {
    // Do not print exception text/rows/credentials or continue to any success marker.
    return {status:'HOLD_NOT_PROVEN',sqlstate:typeof (e as any)?.code==='string' && /^[0-9A-Z]{5}$/.test((e as any).code)?(e as any).code:null};
  } finally { if(begun) await client.query('ROLLBACK'); }
}

