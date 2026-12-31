# G2-143 — current G3 cash and learning dependencies (controlled joint handoff)

Observed 2026-12-31 17:55–17:57 UTC; local/read-only remote verification.
G2 `Peyday007/V4 codex/goal-2-plan-integration` 0af4634068721e741d6f9502fd772df9b761e328; G3 `Peyday007/V5 codex/goal-3-real-world-adaptation` 81b8ba07889c50c520c079b7a1f647d9e37c12bb.
Supervisor handoffs: [native delta](https://github.com/Peyday007/V4/issues/2#issuecomment-8260758961) and [precise-clock review](https://github.com/Peyday007/V4/issues/2#issuecomment-8261091032). No G3 edits, protected integration, provider action, private access, or remote writes.

## Exact composition and unchanged G2 projection
Seven latest native G3 changed paths fetched by immutable head (line 1 to obtain exact Git blob SHA) and verified full local bytes against that SHA. The unchanged native opportunities/operate identities independently verified at the same head. See `remote-verified.tsv` and `identities.tsv`. Apply existing G2-140 and G2-138 patches once to exact updated native source; reverse recovers the updated native tree, and previous exact projection + G3 03cg and 03ci patches reproduces the same full 21-path tree byte-for-byte. G3 03ch quant ledger/forecast/native-test patches forward/reverse reproduce exact remote bytes; three quant paths do not overlap the 34-file G2 projection and G2 knowledge.ts uses unchanged public readLearningLedger / keepCashLedger-admitted ledger and compareAfterCorrection interfaces. Retain already verified exact native changed quant 133/133 (`/workspace/scratch/a7b973be068c/g3-03ch-learning-owned/green.json`, blob 4b7aefe2ac9b59b9c714adba2377e0aa51b8f354, SHA256 931248a7e4812f47660b148b3e0357204d79b1cf15ea9217d0b540e52a9ac0f8); no redundant rerun of unaltered native learning code. All seven delta paths strip TypeScript syntax successfully. No full product semantic/typecheck asserted.
All eight common paths with prior G2-142 combined projection unchanged. In particular projected opportunities f57996d660a35388937fbc4d1757bc894abc9bd2, operate 0f92d69cb16e28d45ff2144aa3f614cb504a170a, validation ceab21db84e2935f0af79b03dc57bdc357799bad. Prior remaining projected identities/evidence stand.

## Focused changed cash-path execution
Run from `g2-143-g3-owned`:
```sh
n=projected/server
node --disable-warning=ExperimentalWarning proof/g3-03ci-spend.cjs "$n/services/cash/opportunities.ts" "$n/repos/cashAuthority.ts" "$n/services/cash/authority.ts" "$n/repos/cashMode.ts" "$n/services/planning/contactAdmission.ts" "$n/repos/register.ts"
node --disable-warning=ExperimentalWarning proof/g3-03ce-contact-replay.cjs "$n/services/cash/effects.ts" "$n/services/effects/external.ts" "$n/services/cash/authority.ts" "$n/repos/cashMode.ts" "$n/services/cash/perform.ts" "$n/services/cash/outreach.ts" "$n/repos/cashPortfolio.ts"
node --disable-warning=ExperimentalWarning proof/retry-composed.cjs "$n/services/cash/operate.ts" "$n/repos/idempotency.ts" "$n/services/effects/external.ts" "$n/services/cash/effects.ts" "$n/services/cash/perform.ts" "$n/services/cash/authority.ts" "$n/repos/cashMode.ts" "$n/services/cash/outreach.ts" "$n/repos/cashPortfolio.ts"
```
50/50, 51/51, 21/21 (exit 0 each) respectively, JSON receipts `spend-green.json`, `contact-current.json`, `retry-current.json`. The changed authority/commitment helpers touch these paths; legacy scenarios preserved. Controlled exact native slices + SQLite/mocked non-target dependencies; not actual authorization, commercial execution, review acceptance, or PG serialization.

## Confirmed precise-clock blocker on current G2 projection
Independently extended only the existing controlled harness case list; no edits to source. On same projected exact sources, two future start clocks (+1 μs UTC and +999 μs offset) wrongly admit read/judge and persist one provisional hold and one audit row each; two equally close future expiry clocks wrongly refuse; newer actual created clock +2 μs offset loses to +1 μs UTC. Date.parse resolution truncates fractional precision in native authorityInstant; this is a direct joint safety blocker, not a new G2 defect or approval. Current G3 owner is already responsible; retain red proof and wait only on protected joint acceptance, not independently eligible work.
```sh
node --disable-warning=ExperimentalWarning proof/precise-read.cjs "$n/repos/cashAuthority.ts" "$n/services/cash/authority.ts"
node --disable-warning=ExperimentalWarning proof/precise-spend.cjs "$n/services/cash/opportunities.ts" "$n/repos/cashAuthority.ts" "$n/services/cash/authority.ts" "$n/repos/cashMode.ts" "$n/services/planning/contactAdmission.ts" "$n/repos/register.ts"
```
15/20 and 50/54, exit 1 each; `precise-read-red.json` and `precise-spend-red.json`. Independent G3 owner fix must be validated at changed exact head and through the composed G2 spend path again. No source patch provided here. The real verified GB2 packets, actual multiple objective/transaction cases, real outcomes, independent review and protected release gates remain unproven; not Goal2 or Goal3 completion.
