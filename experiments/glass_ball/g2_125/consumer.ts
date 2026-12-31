function known(value: number, provenance: VariableProvenance, source: SourceRef | null, note: string): ModelInput {
  return { value, low: value, high: value, provenance, source, note };
}

function unknown(low: number, high: number, note: string): ModelInput {
  return { value: null, low, high, provenance: 'UNKNOWN', source: null, note };
}

function kindToProvenance(fact: CashCardFact | null): { provenance: VariableProvenance; source: SourceRef | null } {
  if (!fact) return { provenance: 'UNKNOWN', source: null };
  if (fact.kind === 'EVIDENCE') return { provenance: 'EVIDENCE', source: fact.claimId ? { kind: 'CLAIM', ref: fact.claimId } : { kind: 'CARD_FACT', ref: fact.id } };
  return { provenance: 'ASSUMPTION', source: { kind: 'CARD_FACT', ref: fact.id, note: fact.kind === 'PERSON' ? 'a person said so' : "Brain's proposal" } };
}

function inferOr(knowledge: CashKnowledge | null, quantity: CashQuantity, opportunity: InferenceTarget, now: Date, fallback: ModelInput, scale = 1, what = ''): ModelInput {
  if (!knowledge) return fallback;
  let est: Estimate | null = null;
  try {
    est = inferCashQuantity(knowledge, quantity, opportunity, now);
  } catch {
    est = null;
  }
  if (!est) return fallback;
  return estimateInput(est, scale, what);
}

function sellingDays(daysToCash: ModelInput, daysLeft: number): { selling: number; inTime: number } {
  const a = daysToCash.low ?? daysToCash.value ?? 0;
  const b = Math.max(a, daysToCash.high ?? daysToCash.value ?? a);
  if (b - a < 1e-9) return { selling: Math.max(0, daysLeft - a), inTime: daysLeft >= a ? 1 : 0 };
  if (daysLeft <= a) return { selling: 0, inTime: 0 };
  if (daysLeft >= b) return { selling: daysLeft - (a + b) / 2, inTime: 1 };
  return { selling: (daysLeft - a) ** 2 / (2 * (b - a)), inTime: (daysLeft - a) / (b - a) };
}

function evidenceCount(one: ModelledOpportunity): number {
  return [one.price, one.close, one.daysToCash, one.directCost, one.capital, one.hours].filter(
    (input) => !input.inferred && (input.provenance === 'EVIDENCE' || input.provenance === 'HISTORICAL'),
  ).length;
}

function fixture(row: any, readSettlementDays: (t: string) => number | null){const fact=()=>row;const knowledge=null,opportunity={},now=new Date();  const ttc = fact('timeToFirstCash');
  const ttcDays = ttc ? readSettlementDays(ttc.value) : null;
  const daysToCash =
    ttcDays !== null
      ? known(ttcDays, kindToProvenance(ttc).provenance, kindToProvenance(ttc).source, 'days from start to usable cash')
      : inferOr(knowledge, 'daysToCash', opportunity, now, unknown(3, 60, 'nobody has established when the money would settle; swept from 3 to 60 days'));
return daysToCash;
}
export {fixture, sellingDays,evidenceCount};

function arrangementOutOfScope(
  scope: TargetReading['scope'],
  arrangement: ConstructedArrangement,
  openings: ReadonlyMap<string, HeldTerms>,
  daysLeft: number | null = null,
  upFront: number | null = null,
): string | null {
  /*
   * The deadline: what it sells is a held opening whose own card says the
   * money takes longer than the days left. Selling it under another design
   * does not make the lot arrive sooner (rehearsal, 2026-11-18: a 7-day goal's
   * plan brought in a fee on a 21-day equipment resale).
   */
  const need = arrangement.need?.from === 'OPENING' ? openings.get(arrangement.need.ref) : undefined;
  if (daysLeft !== null && need?.days != null && need.days > daysLeft) return `what it sells ("${need.title.slice(0, 60)}") takes ${need.days} days to cash, after the ${daysLeft} left`;
  // Up-front money: a design in which Brain delivers that need itself buys what the need's own card says it ties up.
  if (upFront !== null && need?.capital != null && need.capital > upFront && !STRUCTURES[arrangement.design.base].needsSupply) {
    return `delivering what it sells ("${need.title.slice(0, 60)}") ties up ${Math.round(need.capital)} before money comes in, more than the ${Math.round(upFront)} this goal allows`;
  }
  if (!scope) return null;
  const sources = [arrangement.need, arrangement.demand, arrangement.supply].filter((p): p is NonNullable<typeof p> => !!p && p.from === 'OPENING').map((p) => openings.get(p.ref)).filter((o): o is NonNullable<typeof o> => !!o);
  if (scope.industry) {
    const named =
      namesIndustry(scope.industry, arrangement.sector) ||
      sources.some((o) => namesIndustry(scope.industry!, o.industry ?? o.title)) ||
      namesIndustry(scope.industry, `${arrangement.label} ${arrangement.demand.name}`);
    if (!named) return `outside the one industry this goal names (${scope.industry})`;
  }
  if (scope.recurring === 'MONTHLY') {
    /*
     * What it sells decides: a held opening's own price says whether its buyers
     * pay again. Renaming a one-off's design a subscription evidences nothing
     * about those buyers paying monthly (its price was paid once, GH2), so only
     * a need no held opening prices is read from the design.
     */
    const sold = arrangement.need?.from === 'OPENING' ? openings.get(arrangement.need.ref) : undefined;
    const recurs = sold ? sold.recurring : arrangement.design.repeat === 'SUBSCRIPTION';
    if (!recurs) return 'its revenue does not recur from the same buyer: this goal counts a monthly recurring run-rate';
  }
  return null;
}

export {arrangementOutOfScope};
