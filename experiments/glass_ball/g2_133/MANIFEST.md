# G2-133 — native stage/collection scope, conditional reserve, exact strategy members
Isolated V4 codex/goal-2-plan-integration, parent 14a6e62a403c5703fd0561352f2f9bf41ba67d8e. Cumulative V5-native source projection patch only (no V5 branch write). Apply following G2-132.
- server/services/cash/goalScenario.ts ec864555c8fc1a717634b7916beafebe146b1e79 → 5185eb56c00d1f616107528d586f6a57702f38db
- server/services/goals/plan.ts 5821e0356f8cccb81af58f8803e71ebae612d8ed → c167c63d6dfa9550ba23dcfacbd285aea25ee05a
- server/services/goals/planSet.ts 1c6e5458712b3672920c667617dd48443a901d49 → 62f4d866cd40343f1e978117fe1ea12dfa0ed76d
- combined patch cb34dd0bd087a4738d5475593f37fc46918a4ebf, forward and reverse git apply checks, three whole TS strip/transform syntax checks.

Controlled source-slice diagnostics (native functions, controlled SQLite/model rows; never actual market outcomes):
1. Collection stage formerly read newest 2000 project-wide receipts without target currency/window/positive amount: foreign or old or zero receipt marked collected, current receipt hidden behind unrelated rows. Reuse one grouped scoped ledger read, preserve signed reversal and historical positive collection separately, booking not collection, ledger-read failure degraded, and historical execution not current permission. 14/26→26/26. Prior signed ledger 11/11 and 11/11 with native member shape.
2. Reconstructed execution fallback mislabeled all-member cash chronology from only partial member clocks; 15–20d known for 1/2 against 10d incorrectly excludes entire candidate. Unknown aggregate stays unknown, scoped clocks remain, fully known late/timely/mixed unchanged. 6/10→10/10.
3. Different opening / arrangement delivery and collection masked a missing transaction stage for a sold opening. Exact sale identity and scoped stage gaps preserved, setup not misclassified as selling, unscoped legacy aggregate retained. 7/15→15/15.
4. Adverse model-only screen zero omitted conditional candidates from existing reserve. 6/17→17/17; keep unused reserve slots only (max six, no duplicate or crowd-out of positive reserve); no higher cash or authority. Hard current sourced lower/upper impossibility and binding exposure still cut. All-conditional cohort without baseline remains held.
5. Native reconstruction produces display names in members and exact IDs in memberIds; prior planSet consumed names as IDs, or attached full distribution to partial/title-colliding lookup. 0/10→10/10 using actual native producer object and plan-set admission; exact feasible non-flagged complete membership only; duplicates, missing/malformed IDs, unresolved clone model and legacy title-only records withheld from planSet, raw reconstruction remains for research. No title inference, no borrowing commercial evidence. Clone-specific modeling still needs route-specific plan candidate.

Exact final runners:
- node collection.mjs PLAN TARGET PLAN_SET CASH_LEDGER
- node execution.mjs PLAN
- node transaction-scope.mjs PLAN ARRANGEMENT_STEPS
- node screen.mjs SCENARIO
- node strategy-members.mjs PLAN_SET RECONSTRUCTION
- node prior-ledger-native-members.mjs PLAN TARGET PLAN_SET CASH_LEDGER
Receipts include source hashes; unchanged dependencies target 6441d48af3e3864c24ae52ebdff5256c210cf562, cashLedger 36aa17ed9f29e4427236f8ac9e4a37a94a5d5f58, arrangementSteps 68fd3f478463f26985dac5ef78e0328264cd53ef, reconstruction 1c5207e984c167dc244288e2e460dd729aa6961d. Previous floor 47/47, offer 15/15, screen 15/15, signed ledger 11/11 (and corrected native member fixture 11/11). No full app semantic / protected CI, production or independent reviewer proof. Latest authentic GB2 still zero qualified; no commercial promotion.

Next: new qualified GB2 packet first. Otherwise prove target upper-bound/as-of consistency (target itself only lower-bound today), native clone-specific plan model and distinct source-bound probability or held all-conditional reserve research action; fix earliest exact demonstrated boundary only. Preserve G2/G3 joint 28/28 and separate G3 owner.
