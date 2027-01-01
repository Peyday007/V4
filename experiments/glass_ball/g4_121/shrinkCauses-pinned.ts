type CapacityDecisionRow={outcome:string,reason:string};
export function shrinkCauses(rows: readonly CapacityDecisionRow[]): Map<string, number> {
  const out = new Map<string, number>();
  for (const row of rows) {
    if (row.outcome !== 'SHRINK' && row.outcome !== 'HOLD' && row.outcome !== 'GROW') continue;
    const why = row.reason.replace(/^\d+ -> \d+: /, '');
    const cause = /database pool/.test(why)
      ? 'held to its share of the database pool'
      : /GPU's floor/.test(why)
        ? 'kept at the GPU floor while work waits'
        : /stepping back/.test(why)
          ? 'stepped back: fewer slots accepted as much'
          : /starting up/.test(why)
        ? 'boot grace after a restart'
        : /Brain CPU/.test(why)
          ? 'Brain CPU over 85%'
          : /event loop lagging/.test(why)
            ? 'Brain event loop lagging'
            : /database saturated/.test(why)
              ? 'Brain database saturated'
              : /provider overloaded/.test(why)
                ? 'GPU calls failing (overloaded)'
                : /GPU answer time/.test(why)
                  ? 'held: GPU answer time over its baseline'
                  : /no research waiting/.test(why)
                  ? 'nothing waiting'
                  : /useful research waiting/.test(why)
                    ? 'grew: research waiting'
                    : why.replace(/\d+(\.\d+)?/g, 'N').slice(0, 80);
    const key = `${row.outcome} ${cause}`;
    out.set(key, (out.get(key) ?? 0) + 1);
  }
  return out;
}
