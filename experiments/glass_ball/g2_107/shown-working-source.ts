export const PRICE_SHOWN_FIELDS: readonly string[] = ['revenueRange', 'price', 'buyingEvidence'];

/**
 * The openings whose design is shown working, by evidence production actually
 * writes (F1, 2026-11-15). Either a buyer has paid on it (a customer payment,
 * net of refunds), or a gated claim established who pays *and* a gated claim
 * established that they pay for it at a price — EVIDENCE card facts, which the
 * deep dive's payer and price lanes and research answers write.
 *
 * The capture thesis is not read here, and that is deliberate: production only
 * ever writes it as Brain's RECOMMENDATION (`proposeEngineTerms`, composed from
 * the evidenced payer), so requiring it as EVIDENCE made every precedent
 * unreachable, and accepting the recommendation would let Brain's own proposal
 * stand as proof. A recommendation alone is never a precedent; neither is a
 * payer with no price, nor a price nobody is shown paying.
 */
export function shownWorking(
  facts: readonly Pick<CashCardFact, 'opportunityId' | 'field' | 'kind'>[],
  paid: ReadonlySet<string> = new Set(),
): Set<string> {
  const payer = new Set<string>();
  const price = new Set<string>();
  for (const one of facts) {
    if (one.kind !== 'EVIDENCE') continue;
    if (one.field === 'payer') payer.add(one.opportunityId);
    else if (PRICE_SHOWN_FIELDS.includes(one.field)) price.add(one.opportunityId);
  }
  const out = new Set(paid);
  for (const id of payer) if (price.has(id)) out.add(id);
  return out;
}


