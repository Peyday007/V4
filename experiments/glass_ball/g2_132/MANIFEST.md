# G2-132 — bounded offer strategy, funding minima, screen claims, signed own ledger

Scope: isolated V4 codex/goal-2-plan-integration only; parent 3598e8afc7189c5150461e8b3e0f68365fcf15e7. This is a cumulative V5 native source projection **patch**, not a V5 write or protected integration. Apply after G2-131. Exact before → after:
- server/services/cash/goalScenario.ts 625ce4fd29df93197ee18bdd4090f6cc46783551 → ec864555c8fc1a717634b7916beafebe146b1e79
- server/services/goals/plan.ts 9940b1309279af8e431d5ba10b4228691ea0dbda → 5821e0356f8cccb81af58f8803e71ebae612d8ed
- patch 06ff660149d1becf7d4398d4e295168af59a95eb; forward apply/reverse check/diff check and both complete TS strip/syntax checked.

Four disjoint native-source controlled tests (actual native functions/closure sections, explicitly controlled amounts/rows; not real market observations or an independent authenticated review):
1. Funding minimum with unknown upper skipped direct, before-proof, or weekly limit; value-null bound independently refutes source-specific unaffordable lots (42/47→47/47, prior 32 preserved). Lower bound below budget is not proof of affordability; wrong/contested source and viable alternatives retained.
2. Historical Lugg no-lead-fee negative wording: modeled stress coverage presented as worst case or money allowed. Screen disclosure now explicitly limited to modeled range/ranking; all 15 paired numerical/cut values unchanged (0/15→15/15 wording). No change to admission.
3. Measured close path bypassed the existing strategy offer ceiling; controlled 1% cold example asked 10,000 against max 200. Positive sub-dollar gross/net incorrectly rounded divisor up to $1; controlled $0.25 target $100 requires 400 deals and 1600 offers at 25%, not 400 offers. Capped repeatable route stopped combination search while a separate route was available. Correct existing ceiling, actual positive unit divisor and sizing residual; no forecast/probability, measured source or authority inferred. 7/15→15/15, including marketplace existing expanded limit, sufficient first route, gross/net and unknown controls.
4. Signed own ledger falsely clamped cost and refunds, over/under-counted modeled alternatives. Native grouped SQLite controlled $200 paid−$100 cost now reconciles $100; adverse-only −$70, refund net −$30; $90+$120 distinct receipts now $210; overlapping strategies counted once and signed residual, booked vs paid vs settled and scope controls. 3/11→11/11. Preserve immutable receipts; actual vs modeled distinct.

Runner arguments on exact composed projection:
- node funding-floor.mjs PLAN SCENARIO TOWARD_TARGET
- node modeled-screen.mjs SCENARIO BASELINE_SCENARIO
- node offer-composition.mjs SCENARIO TOWARD_TARGET PATHWAYS
- node signed-ledger.mjs PLAN TARGET PLAN_SET CASH_LEDGER
Source hashes and exact cases are in each red/final JSON. TOWARD_TARGET ec9ecf8a5bf8e243bbaf9341dc053e0b921c3e0c; PATHWAYS 2ee788db029cfd148de4dece357404b6f40ad7eb; TARGET 6441d48af3e3864c24ae52ebdff5256c210cf562; PLAN_SET 1c6e5458712b3672920c667617dd48443a901d49; CASH_LEDGER 36aa17ed9f29e4427236f8ac9e4a37a94a5d5f58. Prior focused final pass: direct funding 36/36, strategy reach 30/30, reach 21/21, settlement interval 21/21, held 20/20, authority 34/34, exact ledger/route fallback 18/18 (prior runners and source hashes in G2-131/G2-130 records). No full application semantic/DB CI or real commercial qualification. No protected mutation or live effects.

Remaining: confirmed new qualified GB2 packet supersedes. Otherwise examine actual planning collection/execution stage currency/date scope on native exact input, and native screen model-only cut vs actual impossibility only where reproduced. Joint G2/G3 prior receipt retained; G3 separately #8246252750.
