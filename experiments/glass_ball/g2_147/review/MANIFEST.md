# G2-147 independent late-review judgment-order correction (controlled native SQLite)

Observed 2026-12-31 22:54–22:59 UTC. Starting G2 own branch ee139065e3f0747717233ecb153e23f314ae82c6; local exact G2 composed G3 owner-ready 0458109fc50661ea8dd074ad17eac23f14475c0b (session) / 5a94617e613bb686be20f4859317150481775e5a (register), plus supervisor #8267048639 exact delta SHA256 f52283de83cc2426d5f025080a05a5ee91d21ea56033b418ed33ada79188a3d1. Baseline session eafb993ca33a26f8b5096d915959758e19923e38 / register 447a9410eacee010b442f561dcd49dcd017a86f6 / domain planReady 621ee5c1dfccc51828e659859adea1da2c5bc67b. No sibling or remote branch mutation. Supervisor's native PG 88/88 evidence remains distinct; this is an additional exact projection diagnostic.

**Causal defect:** recordReview assigns server review.at before asynchronous policy/referee awaits; independent-principal replay formerly chose last append, not latest submitted verdict. Native register sorting by created_at and id does not establish judgment chronology. Actual recordReview, current planningState, finalizePlan, current authority fence and actual SQLite register adapter exercised on exact composed source. Controlled fidelity gate delayed an earlier PASS from the same authenticated-principal grouping (distinct session suffixes), the later REVISE committed, then delayed PASS finished. Stable controlled chronology: PASS submitted 08:00:06, REVISE submitted and appended 08:00:07, delayed PASS appended 08:00:08; all append times >= submission times. In both conditional and qualifying cases baseline incorrectly wrote a FINAL, invoked continuation and PLAN binding, plus controlled notice for qualifying. Same-clock contradictory submissions also falsely publish. No external calls; source slices with controlled reviewer, financial and fidelity roles; not a real qualification, independent reviewer attestation, or PG result.

**G2-only change:** activeIndependentReviews compares server-stamped submission time per principal, retains the more cautious verdict where order cannot be established (REVISE > UNAVAILABLE > PASS). Strictly later valid PASS continues to resolve prior valid same-principal REVISE; other-principal PASS does not erase dissent. Conditional publication policy for strictly later UNAVAILABLE unchanged (other-principal PASS can publish conditional experiment); qualifying exact-check policy still retains dissent. Equal-clock UNAVAILABLE and unreadable-clock legacy dissent cannot establish later resolution. Only sessionPlanning changes: eafb993ca33a26f8b5096d915959758e19923e38 → c394fbc1667eeb9828fef6c5b65476d4d8e15417. Forward/reverse checks and exact postimage verified. Register unchanged; G3 owns its source. No altered locks/external effect locations.

**Receipts:** actual native SQLite focused judgment-order 8/12 exit1 → 12/12 exit0. Both delayed and tied cases on each path held with zero FINAL/continuation/PLAN bind/notice; genuinely newer PASS published once on both; unrelated dissent controls held. Additional policy 3/6 exit1 → 6/6 exit0; verified unchanged distinct conditional/qualifying later-UNAVAILABLE semantics, ambiguous same-clock unavailable held conditional, unreadable historical dissent held each path. Retained native fence 82/82 exit0 on corrected session. Original G3 fence harness exact SHA verified. The additional malformed legacy row is controlled imported ledger evidence only. All fixtures synthetic explicitly; no production, market or actual reviewer acceptance.

Artifacts SHA256:
- review-order.patch 1e2af3074be052b0cec3fc7e2e5b8209b6e6f871495b364f6d4a49f3ff42fbd7
- review-order-replay.cjs 884221bb183aa8ac7c1d618a25de9d56ba051bea4286b650cf1a74a3740d39f8
- red.json 04120a9cb1144ff520845eb347dc7a83a7e96baf96669fab3dc500852a36d739
- green.json ea52757819753be24d539eee0921018900bca7cc08af9c5041c57ecab2a5176b
- review-policy-replay.cjs 5e0705a0fdde4443ab69f0d9a4939cc7ada8948b5b48ed3dcdf456e37d49f432
- policy-red.json 714f7f9afb5bd178babac471d74bf115c7010d24357aea9edd369b9734e21bd4
- policy-green.json ecdc5b855843894bc544425d436f307efc623fbc93b4821bbf2ad1b0a72a8a53
- fence-replay.cjs edc1df9fb17e885bde9315c2d626b147c25e5caf369c3b4d702d019cb4bfeb3b (unchanged from G3 owner receipt)
- retained-fence.json 295c45313f0bae4aec7ea10a57f7727880619a70e15e21fee5730ef8afeed3d5
- run-order.sh 38b3954f8d51e8bccac25775d46e3b7da52a8d55fc4add30d38aa2d5c13258b0
- run-policy.sh f1fb4a0dcfea2f21921e7fe8d8c40659aa5b565ed70925cddefbc9502eae3f97
- run-fence.sh ce21d4de06903e308a6ea3c99288a4211e6aa90d22699f32437774607b1613b5

Run the supplied scripts from prepared exact composition, with native SQLite support and original adapter, cashLock, domain/planReady copied as in preceding G3 fence receipt. The red runs use explicit baseline session path, green corrected; receipt sources list pinned relevant app path blobs. This adds no native schema, provider, live queue, paid work, or rights. Next: G2 owner apply on exact supervisor-session preimage and verify combined identity; coordinate register only through G3/single supervisor. Real qualified GB2 packet, authentic review, independently verified application/protected adoption and actual outcomes remain required. No full compile claimed by this slice.

## Follow-through: earlier pre-stamp await (final receiving identity)

Observed 2026-12-31 23:00–23:01 UTC. Parent independently noticed the earliest await at recordReview entry precedes even the prior corrected submitted-time stamp. Direct native recordReview held an earlier PASS at latestBrainSummary, before the old new Date() call. Later same-principal REVISE submitted and committed at 08:00:07, prior implementation c394 stamped delayed PASS at 08:00:08 despite submission at 08:00:06. Both conditional and qualifying published one FINAL and emitted continuation/PLAN binding (qualifying notice too). Direct controlled **4/8 exit1 → 8/8 exit0**. Captured server timestamp at function entry before any read/gate; now older PASS at 08:00:06 with actual append 08:00:08 remains older than REVISE, denies both paths with zero FINAL or downstream effects; genuinely later PASS and different principal dissent unchanged.

Final exact receiving session e40dd83a81b4030560cad4c03f370a5c123c3eba, supervisor session eafb993ca33a26f8b5096d915959758e19923e38 directly via review-entry-combined.patch; register 447a9410 unchanged. Forward/reverse and both exact identities reverified. Earlier c394 intermediate artifacts retained, but **adopt only combined final patch** (or sequential c394 then incremental entry patch; do not apply both paths). Affected order, policy and retained fence checks run once on distinct new exact source: 12/12, 6/6, 82/82 all exit0. Same limits as above; this is controlled native SQLite application-source diagnostics, not real reviewer qualification or protected activation. Superseding final receipt SHA256:
- review-entry-combined.patch 5772391b14386a45c4dc62ee495b9598e3600aae43e8fca79b46dfb9c038c5aa (eafb → e40)
- review-entry.patch 8892e58bce544ab54c6ac6c1daae3bb4b9da37162fb47000a0658beb6b28eda9 (c394 → e40 only)
- review-entry-replay.cjs ee3fb8f638ad438e9c3a1a90279c7f06049728524cbfee4969c0ecfcfda7ee89
- entry-red.json aa55b3de42842c7eb8c29feb4f9b72c3552f7b8602ad3036bfe87652ba61d13a (exact c394 source)
- entry-green.json facdef2749fa571cb549734c390f6b365989bf4427246c8ec66f59644cf58920 (exact e40)
- run-entry.sh 64e54ac429811773865aecde2c74bb01e11c57652e4f7cb04e9c503765974465
- green-final.json 625e888b60632753adcbf4e6de94b8fc6285634e2b19c6118b0772150179f756
- policy-green-final.json 84ba813b723f21a780828061a419d4083ca15d2ef8a31a1427676f08ac7e6411
- retained-fence-final.json 9d3487a6f48823fc10abc1eccaeef512ce55699cebf6a4eec15d9adada070e3b
