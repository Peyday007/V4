# G2-127 — settlement bounds at native knowledge admission (isolated V5 projection)
Start V4 G2 601f6a54bd131f765bbcdb205d7c9771831a27b3. No changes to V5 or protected branch.
Apply g2-127.patch on exact prior projected files after G2-126 (cash figures) and G2-82 (knowledge); the dependency hashes are mandatory:
- server/services/cash/figures.ts 1fccd4383e74c622e7de285ca4dbe112856374a9 -> 318024da4450372c4ce7fc28028730eae7411978
- server/services/quant/knowledge.ts af333e8006c50a45cc63642401e8f1364e9a0cfb -> 7e6cc1eebd4b7db87ec79f540e70449fa241e3c6
- new tests/settlementKnowledgeScope.test.ts b2c42b05b7059773d4d6b9e21ba0e426df8ee636
- patch blob 59060705edaaf50529ca1cdad06a7090e481dfd6; forward/reverse apply and exact source hashes verified; Node 24 native TS strip + syntax and diff whitespace passed.
The scalar reader delegates to shared bounds; knowledge admits same complete bounded role-qualified clocks, preserves raw range including zero (upper-only within N has lower 0), unchanged provenance. Reject ambiguous numeric cadence and converted durations >3650 days. Generic readDayRange remains exported.
Replays (Node 24; paths refer to exact projected source files; source and projected G2-70 module hashes recorded in JSON):
- node producer-replay.mjs KNOWLEDGE FIGURES before|after: 8/29 -> 29/29.
- node role-challenge.mjs KNOWLEDGE FIGURES: 8/45 -> 45/45; knowledge 9/45 -> 45/45, direct 40/45 -> 45/45, provenance 45/45, generic duration 3/3.
- node scope-replay.mjs KNOWLEDGE FIGURES SCENARIO G2_70_AFTER before|after: 4/12 -> 12/12 primary checks.
- node replay.mjs KNOWLEDGE FIGURES SCENARIO G2_70_AFTER before|after: 6/18 -> 18/18. Exact prior scenario b95c78e78453d7456b4a2aa5499dcc79aa1d3841.
- prior-126.json: 116/116 prior scalar regression controls (G2-126 replay).
- Lead Smart, Lugg and weekly invoice historical source literals stay UNKNOWN, not inferred collections. Controlled negatives that reentered via own rejected row now remain UNKNOWN. Valid source interval/adverse direct check preserved; zero-inclusive raw observations preserved but existing positive-log pool cannot infer from zero, so held rather than fabricate.
Residual independently demonstrated: explicit rejected target clock plus two otherwise admissible comparable terms may yield COMPARABLE/EVIDENCE; same-buyer term can become DIRECT/EVIDENCE. Separate consumer guard required; relabeling or suppressing all valid comparable research is not appropriate. Exact-target complete admissible measured ledger should remain usable. Native Vitest file is proposed, not executed; native slices ran, not full app/db/CI. Controlled cases are not qualified market evidence, and independent worker challenge is not authenticated commercial review.
