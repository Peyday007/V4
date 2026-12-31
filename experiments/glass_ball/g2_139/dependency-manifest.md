# G2-139 native settlement dependency closure (local only)
Starting G2 V4 d07bd8498a5801f9ec0e1889fe1f985494fa9e11; native G3 V5 c49c3989808463b54ff6144bcb6d47cf488e3785. Connector exact path reads and local git blob rehash:
- server/services/cash/figures.ts 550b581bda62040046599dfbb5cccbd12bb07490 → 318024da4450372c4ce7fc28028730eae7411978 (exact G2-127 with prior G2-124–126 and occurrence-specific money figures).
- server/services/quant/knowledge.ts 2dd729ea1b0ab20e0945c551e87361a641e40282 → a4fb4512c92fab6ecefe59aa96d796baed60a395 (preserves native G3 learning admission and switched-path / response suppression; only settlement import and factObservations branch modified).
- dependency.patch f84047cc2161a79178f6a71015fc41460ed5b998; exact git apply check, byte compare, whitespace, full-source native TS transform + JS syntax pass.
Causal prerequisite: G2-137 scenario final 10f6fed0030fb1c77500ce31ab1de3eac0d81624 imports missing native readSettlementBounds and uses unsupported third readMoneyFigures argument. Module export probe one missing→none; '$30 per recipient and $30 per company' 1→2 role-scoped occurrences. Native knowledge broadly interpreted duration as collection, reintroducing explicitly rejected historical Lugg/Lead Smart/weekly invoice clocks.
Replays (Node 24.24.0; old harness imports exact current sources):
- g2-127-owned/producer-replay.mjs BASE_KNOWLEDGE BASE_FIGURES before 3/29 (red 3fc5f041e7422a315c958a0b4d3005ed7583ffc6); FINAL_KNOWLEDGE FINAL_FIGURES after 29/29 (green 14d4fa90e4050a181df08d9ecaed1d27a1cf7c8c).
- g2-126-owned/replay.mjs BASE_FIGURES 21/116 (055e0fd971c0e0074e8ed67276bb9a5419cf6201); FINAL_FIGURES 116/116 (f4c19c82c6e1be14af47bb744707d22553ef3a19).
- g2-127-owned/role-challenge.mjs FINAL_KNOWLEDGE FINAL_FIGURES 45/45, provenance 45/45, generic 3/3 (9ca383c4cb81372304781c49ad43d322107941d3).
Prior verified G2-127 scope and end-to-end receipts remain valid on their recorded old module identities; no claim latest scope harness reran. Full app/DB/CI and actual qualified opportunity not demonstrated. Scope held rather than commercially rejected. No remote writes or live effects.
