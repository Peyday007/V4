# G2 receiving late planning read — V4 #2 comment 8269113931

Observed 2027-01-01T00:56Z (2026-12-31 Eastern); isolated receiving slice only, no remote write.

- Starting compatibility sessionPlanning.ts blob 87d06c314fb5352df42e158513a95400f7704cf4; contactAdmission.ts 22c4c68608ffe993df7bf744b6cecd4b9ba37ef1.
- Exact late patch result sessionPlanning.ts d74f1d6ed8205bb8c8de85c7924670e217a98ead. Original G2 publishedReviewExists predicate preserved, as was currentCheck nulling when latePlanningStateUnverified. Other source hashes unchanged (see full lists in JSON receipts).
- Native SQLite in-memory fixture with actual native adapter, exact register writer/reader and source-sliced planningState, finalizePlan, and contact/spend hold consumers. Controlled plan inputs, financial qualification inputs, author/reviewer identities, fidelity and notifier; no production, actual business action, independently authenticated review, or candidate proof. New check/dissent/withdrawal rows are committed via native register during awaited requiredProbabilityFor call after initial state reads. No external effects dispatched.
- 32 cases over conditional and qualifying publications: post-bind result, contact and spend, target withdrawal, REVISE, same payload distinct CHECK, unrelated withdrawal. Contact and spend also test REVISE followed by later invalid PASS (wrong exact check or wrong author role).
- Red exit 1, 86/104 (18 failures): conditional post-bind returned stale current withdrawal/REVISE (no replan), all three stale contact/spend variants leaked on conditional, both invalid PASS controls leaked on conditional, qualifying target withdrawal leaked at post-bind/contact/spend. Green exit 0, 104/104: those consume only late durable state; current result is marked historical with existing replan revisited for withdrawal/dissent (and qualifying recheck); stale contacts/spend held. Conditional identical CHECK retains nonqualifying history under newly read check and holds new action until corresponding current publication. Unrelated withdrawal retains current state and action-admission outcome. Each case retains exactly one FINAL and records no in-lock external action.
- Red and green used identical harness and all other source blobs. This validates receiving source semantics on SQLite only; not native PG or protected production adoption.

Files, SHA-256:
```
7e9fb46ec9651f199089a880f3d22582d2bcd7d4c882873363996d956b3a65a8  late.patch
089198fcd50e02f7cc4abdf3c5a7f155f3b8d9e546c9b87a269fe8cf46b823d8  late-replay.cjs
141fb5716c15c7042ad2acd55f213c20929e417d62ce9efbbb16961ba1ae9ef0  run.sh
ab31d2e4d59509e479a1a7ae1782e80fa7ad984aa4c1d3f088115b7db7c872ad  red.json
2c40f6610d42fb18ab0444c1f73f50ec7fd5337dbb365e69c05299ad2cb67c79  green.json
```

Run: `./run.sh before >red.json 2>red.err`; `./run.sh app >green.json 2>green.err`. Independent protected review and genuine GB2 admission remain separate gates. No remote mutation by receiving worker.
