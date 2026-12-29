# G4-75: prevent a negative source cache from suppressing differently scoped work

Status: isolated proposal, offline source-reproduced defect, not reviewed/released or evidence of improved commercial yield.

## Failure register

- **Causal defect:** native free-lane fragment caches "read with no answer" URLs keyed only by normalized first 600 characters of question (discover.ts), then excludes them before fetch for six hours. A generic question can apply to different commercial mechanisms, project, jurisdiction, timeframe, packet, evidence rules or routes. A malformed parsed JSON object may also become zero listed claims and poison this memory. These are data-plane false negatives, not a reason to relax qualification.
- **Real input / limitation:** D9 real captured ledger run 51836815409/artifact 17868948686, SHA-256 d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295. Two exact recurring questions across 33 actual decision rows: "Which evidence-supported advantages or constraints change research priority?" (19 rows, 12 mechanisms); "What does one unit earn and cost, and which missing number decides it?" (14 rows, 11 mechanisms). Replay 231 ordered differing-mechanism pairs with actual destination model-map source URLs and 79 retained claim receipts eligible for these cases; actual decisions and excerpts preserved in ledger. The prior no-answer event is *controlled*, not recorded for those URLs; D9 is V4, not V5. No direct native original negative cache receipt is present. Native 52572060123 no-JSON length exhaustion remains a separate actual failure, not proof of this cache defect.
- **Regression / result:** use exact native worker key/guard/cache invocation statements and exact native discover cache functions; 248/498 RED -> 498/498 GREEN on both canonical standalone and G4-74 composition. All 231 cross-context cases were wrongly excluded before; all 231 exact same-context avoidance checks continue to pass. Controlled variants test project, route, packet, geographic/time/definition, lane and source rules, long question suffix, malformed reply, provider empty, explicit empty, same-scope repair/guidance and original six-hour TTL. Scope data projected to native brief schema, no live source/model, no claim admission. Full RED digest in red-summary.json; green output identical on both bases. Prior G4-74 query 695/695, G4-73 repair 200/200, G4-72 route 140/140 on composition; full worker parse/transpile 0/0. No observed time/cost gain or actual false-negative rate.
- **Correction:** digest complete project/route/question/packet/scope/evidence/source contract before existing cache normalization, with original cache TTL/limit. Do not add negative memory unless the last finalized answer is explicitly empty claims (and existing final failure reason confirms zero offered). Unknown/malformed/contradictory replies cannot suppress sources. Exact scoped retries retain avoidance; transient guidance/repair text not an identity input, no new retries or effects. Cache still a source-selection heuristic, not proof that a source is invalid nor a market conclusion. Route key is requested not independently authenticated concrete model; actual fallback and cache outcomes need native check.
- **Status / next:** review on protected integration via supervisor only. Run real paired retrieval/candidate comparisons when actual native descendant and raw allowed receipts exist; check source recall, cross-scope suppression and read counts; no rental. First qualified candidate and <=4h proof remain open.

## Exact application

At fresh V5 production source 01d67c1a466e4ee8a27a843ecaaf4c71e3d3f08c (#2061 merged, Deploy 52614892325 in progress as sampled), worker and discover blobs unchanged vs 166055c10a7cc00b0dd85d27bd006e26f7eb5d4a. Discover stays c07899b7e08d8c65000710f351ab808a9d1e3c5d.

Choose **one** patch:
- canonical standalone scoped-no-answer-cache-canonical.patch: worker e838c9b6c04147bd9ce927cbad54ebb94d06b7d7 -> 1c8d2d33e07cd41dccaaf428ed3dc6b2f7676da8;
- after G4-73 consolidated + G4-74, scoped-no-answer-cache.patch: worker 39411f30f93835a9b6443863a9ec90daec3b90f1 -> 6ff4ba6365ddba83b03c06a81932f8c949cca3d4.

Both exact forward/reverse verified byte-for-byte. Canonical variant required separate context due to prior repair options in composite. Normal supervisor review + native full TS/PG/Vitest and real replay required. This does not block unrelated authorized live observation.

## Reproduce

Use exact native discover.ts from above SHA; runner extracts declarations and actual fragment key/cache guard/write call expressions. Inputs are source-bound historical decision/map records translated to a controlled native brief, not actual V5 stored raw responses. No new external effect.

```bash
TYPESCRIPT_MODULE=<installed-typescript-dir> node replay.cjs <exact-worker.ts> <exact-discover.ts> <D9-public-research-state.json>
```

Hashes:
13fc00c65767253ee82450b62888567218a3fefb0e53773e5285034e58984632  scoped-no-answer-cache-canonical.patch
b23865a0c6ff11d32610e2be34f37abd23e3cbf966994c84fafea29c572d424a  scoped-no-answer-cache.patch
9f3aa002aa090cc76ba5a2d6963abc955547700220cceb0dbcc7468326cecabe  replay.cjs
df289c4d6510e4349324cf9a1bd69c3ac889207b48a269bc6c50979e4ae044a3  red-summary.json
5f5287fb337d03fcce6afd13188bb6ed43f24dbbed94866d70486fd7c2f0b8d0  after.json
2cc59127c9c0221faa5140cd15c70793d4a00247172bbef4fc1ba81490285cb1  prior-query.json
a904f425f12dee4d1aa0043e0b94d9e425f7e74bef39c02327217c51f4389dfb  prior-repair.json
f751221231a4c657792e8954ebab56b4e594b3e9d963e9b21c03e908cad2b409  prior-route.json
