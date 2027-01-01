type Decision = {outcome:string, reason:string|null};
type Read = (sql:string, params:string[])=>Promise<Decision[]>;
export const BASE = `SELECT outcome, reason FROM bin_events WHERE event_type = 'FREE_LANE_CAPACITY' AND workload_class LIKE 'runpod/%' AND at >= ?`;
export async function compareCapacity(read:Read,since:string,shrinkCauses:(rows:{outcome:string,reason:string}[])=>Map<string,number>){
  const start=Date.parse(since), day=86400000;
  if(new Date(start).toISOString()!==since) throw Error('invalid cutoff');
  const t0=performance.now();
  const original=await read(BASE,[since]);
  const t1=performance.now(), candidate:Decision[]=[];
  for(let i=0;i<14;i++){
    const low=new Date(start+i*day).toISOString();
    const rows=i===13 ? await read(BASE,[low])
      : await read(BASE+' AND at < ?',[low,new Date(start+(i+1)*day).toISOString()]);
    for(const row of rows) candidate.push(row);
  }
  const t2=performance.now();
  function report(decisions:Decision[]){
    const lines:string[]=[];
    const console={log:(s:string)=>lines.push(s)};
  const peak = decisions.reduce((m, d) => Math.max(m, ...[...String(d.reason ?? '').matchAll(/(\d+) -> (\d+)/g)].flatMap((x) => [Number(x[1]), Number(x[2])])), 0);
  console.log(`  slots     highest GPU target ${peak || 'n/a'} over ${decisions.length} decision(s)`);
  for (const [cause, n] of [...shrinkCauses(decisions.map((d) => ({ outcome: d.outcome, reason: String(d.reason ?? '') })))].sort((a, b) => b[1] - a[1]).slice(0, 10)) {
    console.log(`    ${String(n).padStart(5)} × ${cause}`);
  }
    return JSON.stringify(lines);
  }
  const bag=(rows:Decision[])=>JSON.stringify(rows.map(r=>JSON.stringify([r.outcome,r.reason])).sort());
  const sameRows=bag(original)===bag(candidate),sameReport=report(original)===report(candidate);
  return {status:sameRows&&sameReport?'PARITY_OBSERVED':'HOLD_DIFFERENCE',originalRows:original.length,
    candidateRows:candidate.length,sameRows,sameReport,baselineMs:t1-t0,slicedMs:t2-t1};
}
export async function compareTrustedPg(client: {query(sql: string, params?: (string|number)[]): Promise<{rows:any[]}>}, since:string, shrinkCauses:Parameters<typeof compareCapacity>[2]) {
  if (new Date(since).toISOString()!==since) throw new Error('supply exact 14-day window since');
  let begun=false;
  try {
    await client.query('BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY'); begun=true;
    await client.query("SET LOCAL lock_timeout = '2s'");
    await client.query("SET LOCAL statement_timeout = '10s'");
    let statements=0;
    const read: Read = async (sql,params) => {
      if (++statements>15) throw new Error('statement cap');
      let slot=0;
      return (await client.query(sql.replace(/\?/g,()=>'$'+(++slot)),params)).rows;
    };
    return {...await compareCapacity(read,since,shrinkCauses),statements};
  } catch(e) {
    // Do not print exception text/rows/credentials or continue to any success marker.
    return {status:'HOLD_NOT_PROVEN',sqlstate:typeof (e as any)?.code==='string' && /^[0-9A-Z]{5}$/.test((e as any).code)?(e as any).code:null};
  } finally { if(begun) await client.query('ROLLBACK'); }
}

