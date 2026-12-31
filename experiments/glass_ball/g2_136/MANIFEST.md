# G2-135 direct-card price role — isolated offline patch proposal

Starting G2 remote head supplied by current pass: `b70bcdda99e4056c6e73d31ed0f3d1272019770d`. The projected source has Git blob `82a3e07cdc64938a9265b6f4e36217ac6ca49453` (before.ts); proposed after.ts blob `a05e53b654a0b066af681a2802411278a699a13c`. Patch blob `a327b4e509784b0c03468c1b063cb05c5694985e`. No ref changes or remote writes.

Earliest isolated defect: `modelOpportunity` rejected price source roles (such as seller-paid fees or price of another service) while retaining the raw number as both an unsupported price low/high. The native `bestCaseReach` reads the high endpoint, leading to spurious conditional reach. Raw twin card differences could additionally repopulate the bounds for rejected aggregate/award observations. The existing range-only G2-113 path already refuses such bounds. Reuse same rule for direct column; retain a same-scope explicit unobserved assumption only as unsupported stress input, retain valid same-role card conflicts as contested, and do not let twin differences restore rejection or erase its explanation.

Historical source provenance: `server/domain/paymentNature.ts` blob `b9cf9aa9438e573d3c0181222b14839a1bef033a`, lines 249–253 report independent live-plan audit categories of bidder document fee assigned as price and unrelated broker service charge assigned as price. Lines 496–498 also record asking-price error. Replay reconstructs *the defect category*, not actual transaction values; dollar values are controlled examples. It does not access private rows, run a campaign, or prove any commercial candidate. The pricing and reach code is extracted directly from the native source, with source readers and toward-target functions loaded from their saved projections; this is a focused pure decision replay, not a complete production model execution or independent reviewer approval. Dependency local Git blobs: figures.ts `318024da4450372c4ce7fc28028730eae7411978`; towardTarget.ts `ec9ecf8a5bf8e243bbaf9341dc053e0b921c3e0c`.

Command:
```bash
cd g2-135-operator-owned
node replay.mjs before.ts     # exit 1; 6 wrong-basis cases
node replay.mjs after.ts      # exit 0; 13 focused cases
```
Before→after conditional reach for six inadmissible bases: bidder document fee $250→0; unrelated broker charge $250→0; intermediary retained cut $20→0; listed asking price $250→0; evidence without buyer exchange $200→0; aggregate raw twin $100000→0. The underlying conditions remain UNKNOWN and unsupported. Controls retain purchase, missing price-fact hypothesis, explicit proposal (never supported), valid price twin conflict, positive and negative G2-113 no-column behavior and valid buyer-as-seller evidence. Entire after.ts also stripped and passed node syntax checking. Source bindings in fixtures are controlled; no private evidence. Logs red.txt, green.txt; no claim of production validation or acceptance.

Next: existing G2 writer can combine patch with independent transaction-clock change, verify exact remote current head and native source before integration; repeat focused tests on combined patch if applicable and retain residual commercial gates.
