import { shrinkCauses } from './shrinkCauses-pinned.ts';
type Decision={outcome:string,reason:string|null};
export function nativeRender(decisions:Decision[]) {
  const lines:string[]=[];
  const console={log:(line:string)=>lines.push(line)};
  const peak = decisions.reduce((m, d) => Math.max(m, ...[...String(d.reason ?? '').matchAll(/(\d+) -> (\d+)/g)].flatMap((x) => [Number(x[1]), Number(x[2])])), 0);
  console.log(`  slots     highest GPU target ${peak || 'n/a'} over ${decisions.length} decision(s)`);
  for (const [cause, n] of [...shrinkCauses(decisions.map((d) => ({ outcome: d.outcome, reason: String(d.reason ?? '') })))].sort((a, b) => b[1] - a[1]).slice(0, 10)) {
    console.log(`    ${String(n).padStart(5)} × ${cause}`);
  }
  return lines;
}
