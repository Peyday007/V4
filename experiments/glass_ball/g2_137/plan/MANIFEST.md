# G2 cumulative planning composition on current G3 interface (controlled offline)

Exact GitHub current G3 source: `Peyday007/V5@c0ed3375c692a49960a612f70ea861bd5a81017f:server/services/goals/plan.ts`, Git blob `368a15abe6c317bf76a0d4603e237a4183aaa7c6`. This is the G3 handoff #8251543198/#8251189678; no stale whole-file replacement.

Reference G2 cumulative base `g2-68-owned/before/server/services/goals/plan.ts` blob `196e4ba699914f2f54bf5bb7edda1a2dd2ca7952`; cumulative G2 through G2-134 `g2-134-owned/adopt/server/services/goals/plan.ts` blob `6bc39525299fbf3be87e21524249a1428d88f5cc`. Both locally hash-verified. `git merge-file --diff3 -p current.ts base.ts cumulative.ts` yielded nine conflict sections. Kept eight overlapping exact current-G3 ledger / clock / observed cash sections verbatim, since G3 already supersedes or adopts those G2 changes (avoids duplicated or stale ledger logic), and combined imports in the remaining section (`cardFactsForProject` from G3 plus `getOpportunity`, `EXECUTION_EVIDENCE_FIELDS`, `scopeExecutionAsk` from G2). Non-overlapping cumulative G2 source improvements preserved for inference evidence, conservative sizing and chronology, authority/member scope and direct-vs-clone execution.

Result `merged.ts`, Git blob `bf929139f4a82293a9b39a683f012092c58f62fb`. Patch `g2-137-plan.patch` is relative to repository root, with original input exactly `368a15abe6c317bf76a0d4603e237a4183aaa7c6`; `git apply --check`, apply, hash-object, reverse-check all passed in isolated fixture. Node strip-types transformed selected complete merged source to `merged.mjs`; syntax check passed. No remote writes performed by this worker.

Controlled native source-slice test commands from workspace root (all exit 0; JSON receipts in this directory):

```sh
D=g2-137-plan-owned; P=$D/merged.ts
S=g2-135-operator-owned/after.ts; R=g2-69-owned/after/server/services/goals/reconstruction.ts
Q=g2-134-clone-readonly/directions.ts; T=g2-135-joint-owned/before/server/services/goals/target.ts
L=g2-135-joint-owned/before/server/repos/cashLedger.ts; PS=g2-133-owned/projection/server/services/goals/planSet.ts
node g2-134-clone-readonly/replay.mjs "$P" "$R" "$Q" # 14/14 clone replay
node g2-133-execution-readonly/replay.mjs "$P" # 10/10 execution replay
node g2-133-execution-readonly/scope-replay.mjs "$P" g2-133-execution-readonly/arrangementSteps.ts # 15/15 transactional scope
node g2-135-joint-owned/replay.mjs "$P" "$T" "$PS" "$L" # 46/46 joint SQLite
node g2-135-review-readonly/review.mjs "$P" "$T" "$PS" "$L" # 13/13 independent fixture review
node g2-129-owned/held-replay.mjs "$P" "$S" g2-69-owned/after/server/services/cash/towardTarget.ts # 20/20 held/authority
node g2-132-floor-readonly/replay.mjs "$P" "$S" g2-69-owned/after/server/services/cash/towardTarget.ts # 47/47 floor and feasibility
```

These are controlled native source slices on exact composed planning source, not genuine market outcomes, full native production integration, authenticated human/reviewer approval, or scope closure. Joint SQLite suite retains actual native cash-ledger implementation but uses explicitly controlled receipt rows. Scenario, revision model, and native planSet are separately owned dependencies in this composition; the merged planning source imports `measuredReachTimingBounds`, `ArrangementSelection`, `EXECUTION_EVIDENCE_FIELDS`, `scopeExecutionAsk`. Re-run affected tests against the final exact composed dependency blobs if different from those above, verify imports/production native integration separately. The patch does not merge any protected branch or grant external action.

## Cross-projection / current native readback

G3 ref above remote blob readback confirmed target `e51bcb45fdd5a97a1203c83b51d9657d34c2a8ca`, cashLedger `eada2850ba3bbbf3a02b739e382fb6e1a5e87107`, planSet base `c6c50896fb29ce7c7c320ccfa6c5bc707b844593`, towardTarget `ec9ecf8a5bf8e243bbaf9341dc053e0b921c3e0c`. Reconstructed current producer from exact G3 ref (verified Git blob `d5c9d7e7082f3a94d51ea542efd17c9286adbefc`); clone replay on exact producer and composed plan passes 14/14 (`clone-current-native.json`). Current producer already binds `memberIds` and does not need whole-file replacement for these tests.

Earlier held and floor tests repeated against scenario sibling projection `g2-137-scenario-owned/composed.ts` Git blob `7d82839745c56c66b6fe0e0b424ca82d3e9b4972`, pass 20/20 and 47/47; `held-composed-scenario.json`, `floor-composed-scenario.json`. Verified required scenario exports. Revision sibling's `final.ts` blob `2be0f9f9ab4d3751c634f8dec92ac6ea44f47b9f` exports required scope symbols. Joint/review SQLite source-slice tests repeated against sibling projected native planSet `g2-137-rebuild-owned/after.ts` Git blob `afbeb326224d330fc524563240446ab997f8a38b`, passes 46/46 and 13/13; `joint-composed-planSet.json`, `review-composed-planSet.json`.
