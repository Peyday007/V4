# G4-74: standing SCAN demand-query retention

**Status:** isolated proposal, focused offline red/green; not reviewed, released, or proof of retrieval improvement.

## Actual failure and causal boundary
Three authentic native packet observations (runs 52222310813, 52469326292, 52572060123), distinct standing quick-new-rule subjects, had MANDATORY market-signal coverage MISSING. Exact report title, round, demand lane, and ZIP/report SHA-256 in observations.json. In the newest Real estate packet, one accepted deliverability claim (report-local) was not accepted demand; packet NEEDS_HUMAN, no globally accepted opening. The raw historical worker questions, root paths, model search phrases, exact results and market labels are not in those reports. No causal claim that this selection defect caused those outcomes.

Exact canonical SCAN question producer `server/services/industry/questions.ts` blob 2e0aed7747c778a984af952c0b10528951d533d3, bucket `server/services/cash/discovery.ts` 145297cc6c4b8fe788d22b4d581131f3feec61de, `server/domain/discoveryDeepening.ts` 83abbb1438bdfc03292a20b5f425b932c6dd0b83, compile profile 2cd4f12e2b02454499af8d9a9aa77f1f6bdf448a and compiler 8b3a6f9cb2746ee02bdd1a6c1dc565b363320933. Worker asks for two or three focused model phrases but actual searchQueries prefers its first then an entire clipped template; a second, scope-bearing demand phrase is discarded given two distinct existing queries. Reproduced with actual report scope leaf and exact current builder, controlled root path/phrases, no invented historical data.

## Minimal proposal
Only system-commercial standing brief explicitly declaring REQUIRED demand_signal, native Within path: template, no quoted subject/gap and no explicit named market. Preserve first model query; replace generic fallback only when both model phrases contain all recognized terms of the named path and alternative is distinct, bounded, and includes a request/notice/solicitation/etc. lexical cue. This is lead-query prioritization, not semantic evidence or qualification. Uncertain/malformed/duplicate/off-scope/overlong/market/quoted/ordinary cases retain previous policy. At most two existing searches, no extra call, no provider changes, no new route, no new acceptance/authorization. Not a proof that the new query produces better sources; independent retrieval and recall validation required.

## Exact application
Canonical at 166055c10a7cc00b0dd85d27bd006e26f7eb5d4a worker e838c9b6c04147bd9ce927cbad54ebb94d06b7d7 -> e55b65b79025cdbb52b9399b3d732a93183bebe8. Alternatively apply the same incremental patch after the reviewed-base G4-73 composition worker 8ef7521919c5fb45d20ced9b69b5ecbc774ea162 -> 39411f30f93835a9b6443863a9ec90daec3b90f1. Apply once, not both. Normal supervisor review and native full TypeScript/PG/Vitest needed. Patch full index based on G4-73 projection; context applies to exact canonical as verified. Both checked forward/reverse byte parity; file parse/transpile 0/0 diagnostics.

## Replay
Place exact pinned questions.ts, discovery.ts, discoveryDeepening.ts alongside replay.cjs (source from the above canonical commit). Use authorized actual D9 ledger (run 51836815409, artifact 17868948686, public-research-state.json SHA256 d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295). No live network/model needed.
```bash
TYPESCRIPT_MODULE=<existing TypeScript module directory> node replay.cjs <worker-under-test.ts> <composed-original-worker.ts> <D9-public-research-state.json>
```
On original projection RED 688/695; changed canonical & projection GREEN 695/695. Seven corrected assertions, including three controlled model-phrase selections constructed around real missing-demand packet scopes; D9: 218 actual query rows, 49 historically nonempty; 218 grouped ordinary decisions, all unchanged. D9 is different V4 pipeline, not additional native observed sources. Named market and quoted buyer fallback retained, multi-axis scope, long/malformed/duplicate/ordinary controls. Prior G4-73 repair regression 200/200 and G4-72 route 140/140 on final composition. No actual wall time/cost savings, candidate quality or retrieval-recall proof.

Hashes:
- patch 2aafab971c45d2f7dbb2c9e77579bd3dfbdd5c7ab1b4bd03f3ba17430e56011d
- observations 3ff706781446b0a0ad3659df186e6e3457c7e2981790d6a3d63aafc1b5892446
- runner 89dddeb5c5f5a8fe28ed7bd45653f332a6b23efc6461e3e03e9323f6e5f6b89b
- red 46b7fd7b87da01f8afc2df7ec58ed3aa06a02e586633de6e9279acd49783d3bf
- green and canonical 2cc59127c9c0221faa5140cd15c70793d4a00247172bbef4fc1ba81490285cb1
- prior repair a904f425f12dee4d1aa0043e0b94d9e425f7e74bef39c02327217c51f4389dfb
- prior route eb388efd3504cd194d8e4b363cb6b6efbc203e5ed7b9e100bd0dfb093cc3e999
