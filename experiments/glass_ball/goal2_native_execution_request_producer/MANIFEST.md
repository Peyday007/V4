# G2-85 — native execution request producer, allocation, and unstarted scope recovery

Start V4 Goal2 afa2511441a8fc6500ac422efdd6122e16bac933, CP cb082267fc3a6979863cb94a7ec502b2f6c72cd7. V5 source 2a99c0a9f3fedcd192c102f26451123fcf316b15 (verified release at 19:45Z by supervisor); at commit check canonical 166055c10a7cc00b0dd85d27bd006e26f7eb5d4a changed only two scripts for legacy replacement, no touched source changed. Apply on the **G2-84 projection** after prior reviewed seams, not directly to V5 canonical. Goal2 owns this isolated patch, supervisor owns V5 integration and Goal3 overlaps forecast/loader interfaces. No spend, deployment, outreach, or producer dispatch.

## Causal failure / correction
- G2-84's transport correctly refuses questions without four original dimensions. Actual forecast and pathway producers never supplied them, and launchers still created/reused unscoped candidate records that could not compile. The forecast also described quantities by generic prose, and open-need dedup stranded a clarification even when exact scope became available.
- Use only the exact current, retrieved, accepted, uncontradicted originating opening claim and its exact project/fragment/orchestration/source/statement identity, with equal explicit geography/timeframe/population/definition metadata and verifier scope basis. The source's stated cohort is a *research constraint*, not an assertion that its figures apply to the proposed operation; request the field-specific quantity definition separately, and include source/fragment/opening digest. No assumption from source date, payer names, allowed envelope, or desired plan values. Historical cohort and proposed schedule are distinct. Refuse missing/invalid scopes and injected marker text.
- Forecast requests contain the exact field-specific proposed delivery, contact, fee and outcome windows, not market observations. Reject malformed/duplicate legs and unknown currency. Both existing need launchers refuse incomplete scope before allocating/reusing a candidate; recheck current originating scope and actual candidate question at race readback and current execution witness. Pathway dry-run and actual launch share the same preflight; ordinary routes unchanged.
- A newly source-scoped forecaster-owned request may supersede an unallocated prior unscoped clarification only if exact prior raised-event provenance matches uniquely (legacy receipt matched by exact content/time); atomic guarded withdrawal and next occurrence through existing raiseNeed. No overwrite, no resolving evidence, no replacement of people/active/ambiguous/currently scoped needs. Failed receipt rolls back; no new schema, external action or research owner. New raised events record needId.
- Scope inference is deliberately conservative: exact original source text and explicit verified scope required. Real native scope-positive packet not available; this may hold promising questions until their exact scope is clarified, does not itself establish evidence relevance/qualification. Already-scoped older request with changed schedule (or stale originating claim), and legacy *allocated* terminal need re-occurrence remain open; do not manufacture a new authorization or duplicate worker.

## Actual observation and regression receipts
- Latest actual read-only GB2 closeout run 52600840071 artifact 18179286246, ZIP hash 990b3a908b0a072940f264011041bb4293b0d5eb18cf376fc1367f97e4082dd3 and report SHA256 af4bfc7c7da684ae1f93c2b1b889d74e301d37efa570b0023102ad66a44512fc. Serving revision 2a99c0a9..., SCAN queued / mission null / READY dry read, earlier bootstrap DONE COMPLETE_WITH_GAPS; no fresh demand or qualifying packet. This was an observation, not a producer invocation. The controlled test maps its missing source/fragment into the actual launcher, not a claimed historical plan transition.
- Latest prior complete native packet 52572060123 artifact 18166880692 hash 58f9011b51dc7b7f4c76a562e5c7a711a6b7a13ddcc9111c85f995da88e92ebc: NEEDS_HUMAN, zero accepted demand, 2 stored/0 globally accepted. Actual old native REDO report SHA256 e857ac1d160f746bc107bfd107036b8704bb8f29e2ff82d8658e73dfcd67d4a8; D9 458 source rows, 2 native displays, 3,220 real literal attempts per writer/readback refusal. Same verified earlier corpus, not fresh outcomes.
- Producer controlled exact actual extracted functions: RED 1/65 -> GREEN 65/65 (64 failed checks corrected) across seven fields/actual forecast, capture, compiler, placement, rendered fragment and identity witness; source revised after original ask invalidates current fragment witness. Negative actual display/queued observation controls have no supported origin. Need recovery RED 7/11 -> GREEN 11/11 (4 checks corrected), exact raiseNeed/createNeedOnce/settleNeed SQL and actual wrapper through controlled SQLite, receipt rollback, concurrent pointer guard simulation. Existing reask 213/213 updated with explicit original scope; transport 37/37; writer 1318/1318; readback 786/786; loader 252/252. Total 2,682 assertions pass, 68 corrected new checks. No actual PostgreSQL concurrency or whole native typecheck/Vitest/independent review. Positive cases explicitly controlled source metadata and evaluator IO.
- Exact command (Node 24, installed typescript on NODE_PATH): node producer.cjs before|after NATIVE_REDO_REPORT LATEST_CLOSEOUT_REPORT; node need-replay.cjs before|after; node reask.cjs after D9_LEDGER NATIVE_REDO_REPORT; node replay.cjs/readback.cjs/loader.cjs after D9_LEDGER NATIVE_REDO_REPORT; node transport-replay.cjs after NATIVE_REDO_REPORT. Earlier real D9 ledger SHA256 d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295; REDO SHA256 e857ac1d160f746bc107bfd107036b8704bb8f29e2ff82d8658e73dfcd67d4a8.
- Full 7 changed TS files parse/transpile; git apply --check + forward/reverse byte parity; no V5 source write.

## Exact projection blob identities (before -> after)
server/domain/executionAskTransport.ts 419b4f454e4b2fe88aed916f6d05524af50a2431 -> 08de8b42c6eeb52b4eaaa499fccc3d9f494d1789
server/repos/cashPortfolio.ts c2931c342d6b367e33840ae33d629232925a910d -> 8193452c88cb5a36147d9ac721481423632fc01b
server/services/cash/needs.ts 80e320ba9db22ff19573bb4ee36dd9cf6db13259 -> 1380f9a02e81109e28b6be5349f8afca178f3c87
server/services/cash/operate.ts ceee6ea2ca9e70c87eaeb661b0d6b523bc476bc0 -> 3276231060081e979e51318d5e0a68cab33a8b41
server/services/goals/plan.ts af3559346bdf560a588e058dcb844fdc89825591 -> e16502c5ebf9a0dbfbf8c57fdef9d76b90339330
server/services/planning/revisionForecast.ts 4d52d28510b63071d6eb284b66a74173db767773 -> b1d145482ce7bcfb3f7f306063483826a71c9d5e
server/services/planning/revisionModel.ts 96e30925c36bc96cbbf8696f1fbd6f4f51446169 -> 84ea45212710b99581a8357cfeb7c56b050cf3ae

## Reproducibility checksums
3f5f99b4d62868a2e309ac4ba43d95ec20d627d69c290c74d0e7c0f53319b282  g2-85.patch
24e41320e9abc55dd7c57c16b942fd532122a31d7a842e024edc6977b66d301b  producer.cjs
0087c1ab58faa9393fc7add9d9280a1435f476f9a1a19fb7b682913d37f42fa3  need-replay.cjs
4a1a843b44f6b658011c0f42bb36d4c85435f1b4a2eb7e8a1bdcf7fd1b3f892d  reask.cjs
7e33dcb69d55631a9762ccd52054564e76cf5db81a72e748bb71af1055ab9a16  transport-replay.cjs
0300664f6811d421e5c50dd17c3a4cdad6890b4e3628ef2b4f5ca2d05bc1d37c  replay.cjs
33a0a551d95f875e46ba4a731e0931e35bd714c47b11b7c68539d3ce01485f80  readback.cjs
576bcff00510e9c13df07251485153dace75ae28d887bf05a69ee4eec64b57be  loader.cjs
bd7d37fbfddd67276392ebe562b8ee3fb21e923ba0e09337ea82e47367c968a6  capacity-fixture.cjs
f269f38950788600387bb5d29cffc2bba510deb0cf0fab5c1cc987323074a3ee  fee-fixture.cjs
ea543b58ca69e336192f6985624fd8fd0c40edb0b6ac123ce9a4b69467e7d2c3  lineage-fixture.cjs
8b40dc7f37b575c98921de33f1dc1a5e5286040b3bab303c09e0766a3cb7c14b  outcome-fixture.cjs
812d184cc105db80de698534cf2fe42f7bcd802ec40dc3786ac1be2f79170e58  red.log
957b68557825b797236ea345079380ec727e895f40964b4df86ba411422a3080  green.log
d729cf6ce1705d8d6f93069924f1998de317e1f2745ac8f48f08eff02b50d9fe  need-red.log
5202613bf1a5ffd17f68be8d43c04bce67cb1199dbaf395a8e6c7011894faa49  need-green.log
54d1f09f3e5b318f3d6826b0cc9fb702cdc5ae81896e991f213da878143b4459  replay-final.log
b25cdc6adc2fc07cfc1d861fe50a7828d85851ea848565c37f7b6ba4b3e6106f  readback-final.log
205d40a5151e5462a09df38b24f1d72ab00655277bf3674c5a39235a1c99637d  loader-final.log
dcebcc0481bf1140c89b6a6be6ca87b9cab9fefcd1fc172ab15cedb0ef5cbc64  transport-final.log
b146fb97dd4ae041a1a9b942f9904b32b808f2fd5228e045b6fdcdff99372a51  reask-final.log
f78502fb09352729743f35a7fdd8b345dca817c72bf7f1a251315bfaae62a403  native-latest.json
