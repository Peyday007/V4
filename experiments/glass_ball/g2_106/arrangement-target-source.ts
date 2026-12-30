const payerIndexCache = new WeakMap<ReadonlyMap<string, CashOpportunity>, { size: number; index: Map<string, string[]> }>();
export function openingsByPayer(opportunities: ReadonlyMap<string, CashOpportunity>): Map<string, string[]> {
  const hit = payerIndexCache.get(opportunities);
  if (hit && hit.size === opportunities.size) return hit.index;
  const index = new Map<string, string[]>();
  for (const o of opportunities.values()) {
    if (o.duplicateOfId || !o.payer) continue;
    for (const key of new Set([payerKey(o.payer), payerKey(buyerPopulationName(o.payer))])) {
      if (!key) continue;
      const ids = index.get(key);
      if (ids) ids.push(o.id);
      else index.set(key, [o.id]);
    }
  }
  payerIndexCache.set(opportunities, { size: opportunities.size, index });
  return index;
}

/**
 * The opening the knowledge inference reads an arrangement as (F2): its own
 * id, its sector, its price band, and the mechanism its structure is already
 * held as — the one its buyers' related openings are sold through when they
 * are, else its precedent's, else the structure's first. A structure held as
 * no mechanism stays OTHER, so every observation is broad: bounds, never a
 * distribution. Only `inferCashQuantity`'s context reads it; it is never a row.
 * Pure.
 */
export function arrangementTarget(one: ConstructedArrangement, knowledge: Pick<CashKnowledge, 'opportunities' | 'projectId'>, price: ModelInput, currency: string): InferenceTarget {
  const held: readonly string[] = one.structure ? (STRUCTURES[one.structure]?.alreadyHeldAs ?? []) : [];
  /*
   * The openings of these very buyers (W2b): its related openings, and any
   * opening whose payer is this population by the map's identity. What is
   * evidenced on them is evidence about the arrangement's own buyers, so the
   * inference reads it as its own (`sameBuyer`) instead of only through
   * project-wide comparables.
   */
  const buyer = payerKey(one.demand.name);
  const sameBuyer = new Set((one.relatedOpenings ?? []).filter((id) => knowledge.opportunities.has(id)));
  if (buyer) for (const id of openingsByPayer(knowledge.opportunities).get(buyer) ?? []) sameBuyer.add(id);
  const counts = new Map<string, number>();
  const signals = new Map<string, number>();
  for (const id of sameBuyer) {
    const o = knowledge.opportunities.get(id);
    if (o?.mechanism && held.includes(o.mechanism)) counts.set(o.mechanism, (counts.get(o.mechanism) ?? 0) + 1);
    if (o?.opportunitySignal) signals.set(o.opportunitySignal, (signals.get(o.opportunitySignal) ?? 0) + 1);
  }
  const top = (m: Map<string, number>) => [...m].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))[0]?.[0];
  const related = top(counts);
  const precedent = one.precedent ? knowledge.opportunities.get(one.precedent.opportunityId)?.mechanism : undefined;
  const mechanism = related ?? (precedent && held.includes(precedent) ? precedent : undefined) ?? held[0] ?? 'OTHER';
  const p50 = price.inferred?.p50 ?? price.value ?? null;
  return {
    id: `${ARRANGEMENT_ID_PREFIX}${one.key}`,
    projectId: knowledge.projectId,
    title: one.label,
    mechanism,
    industry: one.sector,
    // These buyers' own buying signal, when their openings state one.
    opportunitySignal: top(signals) ?? null,
    priceCents: p50 !== null && p50 > 0 ? Math.round(p50 * 100) : null,
    currency,
    duplicateOfId: null,
    sameBuyer: [...sameBuyer].sort(),
  } as unknown as InferenceTarget;
}
