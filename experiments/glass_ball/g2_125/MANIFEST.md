# G2-125 — conservative settlement interval, not exact receipt
Owner: existing Goal 2 isolated writer. Starting V4 G2 d535cebaa776c751ec83f14c4fdce9c65ed20ba3. No protected integration or external action. **NOT_PROVEN** commercial/independent acceptance gate.

## Cause and decisions
The exact previous G2-124 six-row saved diagnostic returned the lower hyphen/en dash endpoint (7 from 7–14, 7 from 1–2 weeks) or UNKNOWN for 0–7. This produces false source-bound 7-day usable cash in the existing point-shaped model (e.g. 10-day deadline falsely 3 selling days, 1 modeled in-time; adverse bound 14 yields 0, not established in deadline). Preserve stated source and original scope; a valid bounded interval is evaluated at the adverse endpoint, not claimed a deterministic date or a proof of impossibility earlier. Incomplete, malformed, contradictory, conditional, clock/role/denial, business-day/month bounds without calendar basis are UNKNOWN; request full sale-to-usable-funds timing. No generic readDays change. Strict whole-range grammar deliberately holds complex text rather than guess. Original card text/source retains lower and upper endpoints. Scope/model note says modeled timing and receipt not established, not actual receipt. No change to model math or authorization. Unknown sweep remains model-only, not empirical probability.

## Exact projected source
Apply after G2-124 figures and native tests. goalScenario exact projection G2-70 (3f4277b75b453e9bcae0301d895f4e8dd6afc389) plus exact G2-113/114/115/116/118 context deltas (1198a331/83335f8b/38d3bc0e/b1e9e8f7/c660c5da); independently composed using git apply --check. No current G3 plan/learning hunk overlap. Native prior test search was focused, not exhaustive. Final combined patch full-index exact forward, reverse, reapply parity and 4/4 native TypeScript stripped syntax; no app semantic typecheck, Vitest or PG integration.

| Path | Before | After |
|---|---|---|
| server/services/cash/figures.ts | 597a91b9c8d1b87f9d8030733f8baea68a0df36c | a7b89af523e24c7e371f3ee6252ad8d88e5bc65f |
| server/services/cash/goalScenario.ts | ebbd95b9f5e55e58a5633822af69d4a1c9cbc129 | 2577b0ce3ff250d97ff1acd9238e374e408c9fcf |
| tests/decisiveReaders.test.ts | 878966cb23dccfc5f8fc0c739840d124ae605291 | 62170b40de42a6b7522837ccdfd613639833e54b |
| tests/settlementInvoiceScope.test.ts | b21a9057fce89c984eb5ed0531439c3f532f49eb | 4ba915c90b0f17383bd970abe4ed79ebe0cb2942 |

## Reproduce (Node v24.24.0; controlled source-slice regressions)
Run from folder with copied exact before/after source(s), use absolute arguments or paths relative to working directory. No runtime/model/provider calls. Full native app proposed persisted-card/reader test additions are in patch, supervisor only to compose and run.
- `node replay.mjs <figures.ts>`: 12/62 → 62/62, saved initial 2/6 → 6/6.
- Existing G2-124 `node ../g2_124/replay.cjs <after figures.ts>`: 33/33 retained.
- `node role-review.mjs <figures.ts>`: independent 12/55 → 55/55.
- `node consumer-replay.mjs <figures.ts>` (adjacent consumer.ts): independently executed exact prior projected model/authority/deadline/scope slice with controlled holder/source IDs 10/44 → 44/44; no authentic reviewer/actual payout.
- `node wording-replay.mjs <after figures.ts> <before goalScenario.ts> <after goalScenario.ts>`: 2/11 → 11/11 text accuracy, 11/11 model/source/scope semantic parity.
- `node range-role-clock.mjs <figures.ts>`: range review 1/40 → 40/40; generic readDays controls 3/3 unchanged.

Exact receipts:
- g2-125.patch 7e1f052b2c360fddce973c34fe426d2846ccd406
- replay.mjs 393e2d70f6ca77cc1671e69520e5a5bedc457e68
- before.json cfea95f5227714d18f2fd24102b0679284af88fe
- after.json e505bb45e150350636968a6048099f28a97d7e3a
- prior-124.json 32a9771eed746bb5a91c9f386cb7a838516bb157
- role-review.mjs 7a56fdbebfb90e9e3f985f3544202e31d052287a
- role-red.json 1c65cf49a401d92fc47fd0f812525ed880097792
- role-green.json 2122c78947bab3fba0c235667465c053958f2134
- consumer.ts ccb26f2077b4bf030c548f8e6088663641dd9fa6
- consumer-replay.mjs 5abbd08c32132eff3fa8c9290021387e7e6a87e9
- consumer-red.json 2535d94c66f3cc9944d30a6c82411ec48a0e5df4
- consumer-green.json 001e2fad9eb9819fd6abf07db1d96f18eeaa20bd
- wording-replay.mjs ed58c315e982400df45c427f8d0b53d4a15584d7
- wording-result.json ad91444455eb57cbbb0ce19a717920137632fd0e
- range-role-clock.mjs 43b6a5a42bad52e27e1234b8c78aa29940b1aeba
- range-role-red.json dba58403b26f7fa6fd906ba24c02ddbca4209c04
- range-role-green.json 2bf2211b3a7faa49b07196f09e9f056d4749d02c
- saved-six-green.json dd397edf7b9e5aeb19ed3c5217ed128d7943e6b7

No newly qualified candidate or actual cash receipt. Retain historical Nov25 invoice/Lugg/Lead Smart control wording (not evidence that a modeled point is an actual receipt). Next inspect actual legacy approximate monthly cadence and point business-day/incomplete clock where existing reader may still supply unsupported certainty; pin one direct native boundary and fix on actual source before general changes. New qualifying packet takes precedence. Existing sole supervisor composes and independently verifies, never this isolated writer.