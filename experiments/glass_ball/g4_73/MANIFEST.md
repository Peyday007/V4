# G4-73: standing source-bound extraction repair inherits bounded transport and trace

Exact V4 owned parent fd018008a01e5591bd1fe60be65f1f6c009d27f5. V5 2a99c0a9f3fedcd192c102f26451123fcf316b15 canonical; last independently verified serving 2a79131a2f70db8b09ee617e08ad270d80399119 (supervisor #2024 8196423665, 8196580243). No new native observation after terminal 52572060123. No model call, provider route, authorization, source threshold, lane acceptance or release change.

Causal defect: existing submitWithRepair used ordinary askFor for both locally dropped and tool-refused claim responses, losing standing extraction-specific bounded 413 and provider-outage early stop, strict JSON retry for matched empty-length metadata, and phase/receipt attribution. A successful submission repair should preserve all original citations and evidence and never gain a new attempt. Actual prior 29 empty-length metadata tuples in 22 matched lease events (run 52572060123/job162666471959, artifact18166880692 digest 58f9011b51dc7b7f4c76a562e5c7a711a6b7a13ddcc9111c85f995da88e92ebc); no actual historic repair prompt or complete physical call count, hence captured metadata replay on controlled repair path, not real avoided calls or a live cohort.

Explicit same extraction options reused for first and existing permitted repairs; distinct bounded DROPPED/REFUSED tag and source count, preserve native ordinary flow. Exclude repair from initial-pair-specific route preference even when malformed history appears contiguous. No additional attempt or evidence filtering. Red 125/200 -> green 200/200 (75 corrected assertions); previous G4-72 140/140 retained on actual 22 legacy rows and controlled guard witnesses. 6 controlled 413/outage scenarios (3 x 2 repair types) now make one instead of two logical asks; observed elapsed/cost savings and actual repair incidence unproven. Existing historical 22 summaries byte-for-field unchanged. No false claim of 29 new failed repair incidents. Full changed files parse/transpile; no native full typecheck/PG/independent review yet.

## Handoff
Apply ONE consolidated patch `combined-after-2070.patch` on exact #2070/post #2073 base. Includes G4-71 transport attribution, G4-70 ordinary checker route, G4-72 previous lease, G4-73 inherited repair (do not stack individual patches). Exact original -> proposed:
- server/services/cheap/lane.ts 096c7e44622f1a3b6af6f2d782f69ac2dce98a0c -> 0e27ff6b5ee12199257d4ce0318be0a3d95f6bc8
- server/services/freeLane/worker.ts e838c9b6c04147bd9ce927cbad54ebb94d06b7d7 -> 8ef7521919c5fb45d20ced9b69b5ecbc774ea162
- scripts/standing-completion-summary.ts c8717726e45e622cf7f8d25e16134c5a97f5cc02 -> b1dd1c45c251882c48e4773d4b9afe8a61570282
Increment G4-73 alone on G4-71/70/72 composition (worker d0d474bac6642af6b0c8fc4de364a3e65b4630cf; summary f367a9505f004264293dbcc5a16885c6f4db1f52). Exact forward and reverse byte comparison for incremental and combined.

Reproduce: TYPESCRIPT_MODULE=<installed typescript dir> node replay.cjs <exact worker.ts> <exact summary.ts> ; captured observations.json adjacent. Uses actual ask, askFor, submitWithRepair, trace, parser and report functions, controlled adapter/tool responses with classification inputs controlled; static check production fragment threads options, no network. Regression: previous g4_72/replay.cjs against proposed worker/summary. Do not delay unrelated authorized live standing observation or release; supervisor owns all protected integration. First good candidate and cost/verified yield remain NOT PROVEN.
26eb3dd86b550ee238f66cc178847d2f68e9bd57e1fc679db6820ab87afe8287  repair-attribution.patch
3ed03ff14f1a35fbb82c870e3dea5e3466ff673bcd5f12fa7a5a128347892731  combined-after-2070.patch
771baccd4eda0f489a667b3539dd19010c32495afb9459db605b17d117e9d9e1  observations.json
27d42f6c642a36258406471771a813616f5a1ae37502377966ec759a6692af88  replay.cjs
1c1ae9f692ff36fe8828e810ff2bcdd754f6b296574c10c3adb8f42e7cc35d26  red.json
a904f425f12dee4d1aa0043e0b94d9e425f7e74bef39c02327217c51f4389dfb  green.json
eb388efd3504cd194d8e4b363cb6b6efbc203e5ed7b9e100bd0dfb093cc3e999  regression.json
