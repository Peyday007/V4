# G2-148 — receiving legacy undated dissent correction

Observed 2026-12-31 23:55 UTC. Exact starting G2 owner head 337ed1a992d37deb542039d7fed0e995deb08dc5 and starting local sessionPlanning e40dd83a81b4030560cad4c03f370a5c123c3eba. Existing register 447a9410eacee010b442f561dcd49dcd017a86f6 unchanged. Supervisor handoff #8268086206 demonstrated native PG legacy unresolved dissent. This is independently executed **controlled local SQLite source-slice receiving replay**, NOT a new independent human reviewer, PG run, real GB2 qualification, or live outcome.

## Reproduce and correct exact failure

Native actual register appends/readers, SqliteAdapter, recordReview, planningState and finalizePlan, including underlying review and qualification logic, were exercised. Existing controlled harness supplies synthetic financial, reviewer, fidelity and downstream continuation, PLAN bind and notice sinks. Imported historical unreadable timestamp REVISE stands against dated REVISE and a later dated PASS from the same principal (session suffixes vary). Both import orders were entered separately with real register append and native dated recordReview path. The e40 code incorrectly accepted the later PASS in all four conditional/qualifying cases, produced one FINAL, PLAN binding and continuation each, with notice for qualifying. A single unreadable REVISE remained blocking; genuinely later valid dated PASS still resolved an ordinary dated same-principal objection.

Verified exact supervisor legacy patch SHA256 4cdcd85476847e737bce6af19de20425c0bd96a3973437a9d5e2f1ae703256de, e40dd83a81b4030560cad4c03f370a5c123c3eba -> 429da7456c580fb897c4f681d613b1b6eab584c4. Separate undated objection fold prevents a subsequent dated fold from losing unresolved undated uncertainty; the dated-resolution and single undated-objection controls retained. Actual local SQLite 4/8 -> 8/8. In the four corrected failure cases zero FINAL, continuation, PLAN binding, notice, or current FINAL.

Exact G3 continuation patch SHA256 233c70fe10cba346d58819c5728a5fe7f4dce76f0dcd320dbeb270dca812fe39 applied on corrected local source to joint df1af07357296e9377683fb44ff35d544540d0ca, yielding 8/8. Reverse exact supervisor patch on joint yielded continuation-only 975de8a6c2b9598b01830dd2a2736d46a1f2b5ad and local independent red 4/8 exit1; reapply produced df1af07357296e9377683fb44ff35d544540d0ca exactly. Confirms order commutation and preserves corrected verdicts on current composed continuation. This replay's downstream sinks are controlled; the existing G3 continuation's separate real-source replay and supervisor PG remain the receipts for those actual effect paths.

## Exact artifact SHA256

- legacy-dissent.patch 4cdcd85476847e737bce6af19de20425c0bd96a3973437a9d5e2f1ae703256de
- legacy-dissent-replay.cjs 8f2f7c068f16ea4f1d452ad467cab52ee2fa35e9b96c19d88cb1cb280b6095e0
- run.sh fe9efd1624b8be8479c6febdfbdb0a407d0acd8d66869aaad2c3a4a9311a6045
- red.json 8f37e6c78d3eef394392c46534fdebb7528fa73260f220bceecb5f456cf56cd8
- green.json 6de2f11bbb91a9d6e82b56e78077c59d91d9659cfe38772ef3af6a60fee7915d
- joint-red.json 7d2eecfdce047094a469e1dd226f9ecf2d7bbd3691d21926263e28713b9d8969
- joint-green.json 68112f6dddbe5242cbe3ca0fcb1f6fa9698c96015e719bf61a7fdd84eb897db7

Run existing native SQLite harness with explicit session input or default app path: ./run.sh baseline-sessionPlanning.ts, ./run.sh. Inputs pinned in JSON; native supporting sources and initial composition same as G2-147 previous receipt (review-policy-replay.cjs origin, before/server/db/adapters/sqlite.ts, driver, cashLock and domain/planReady). New replay only changes data sequence and assertions. No remote writes, external operations or additional owner. Reuse supervisor's independently verified native PG 12/12 joint receipt; real qualification, live integration/release and outcome gates remain open.
