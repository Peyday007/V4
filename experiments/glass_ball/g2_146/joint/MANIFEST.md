# G2-146 independent joint composition and explicit withdrawal replay

Observation 2026-12-31 21:55–21:58 UTC. G2 owner parent is sole remote writer; this directory is a local independently executed projection. Source head: V4 Goal 2 `0deaa23916da8194b50519bca5cc82f12252b3c8` local exact `g2-145-native-owned/app`. G3 current V5 `8bf09e1124e333ad24916eacf01465d6c18e1e7d` handoffs 8265988005 / 8266035722 / 8266121665 / 8266146629 / 8266202422. Supervisor withdrawal finding 8265928974.

Applied following six verified remote G3 patch blobs once to existing G2 source, not entire native branch and no duplicate producer:

| Patch | Remote Git blob |
| --- | --- |
| g3-03cp-joint/g2-joint.patch | 9229a20169cab43f767049eb300130d13b77b842 |
| g3-03cp-joint/g2-joint-next.patch | 2dd6ba0d11412b9d55bf1f4cf3b1e5692038fa58 |
| g3-03cp-joint/finalize/composed.patch | 7cc790179481564581aa51115382b127531a26e7 |
| g3-03cp-payment/payment.patch | ddc14d98a8c21a22e873712d7e0ead1fba00ec5a |
| g3-03cp-payment-key/perform.patch | 518a98196deaa3e0ed0c14166ca1c31ab52ba521 |
| g3-03cp-payment-key/effects.patch | 22ad6ee66ca9c08aaeb893c9b4baab544c7a6014 |

Local patch copies hashed exactly; all incremental map rows verified; final identity map `final-identities.tsv`. Remote native effects, perform, forecast and ledger match final projected blobs. G2 sessionPlanning and conditions intentionally differ from native G3 to preserve prior G2 fixes (G3 remote file identity checked). Combined patch `cumulative.patch` SHA256 `7a91bf78bd0e9d32d372f3500c59bf1750b09eb93133d542aba20a4deec63524` passes forward/reverse git apply --check. Existing G3 regression receipts retained as G3-controlled engineering proof, not rerun unchanged; no independence or market qualification claimed. Existing stale G2 scaffold transaction adapter not used: independently verified native G3 driver 47342a8f9c7766ffd1f6a3012786ad6e9f59d867, SQLite adapter 0eb2f5c8b5046ad00292f41a6aa1e60afbca559e, transactions adapter 800e86a0c15b95ca844703abbaadb55ca3b9959f and cash lock 756d0978fcc3f7a59e30ef331749f32af9b85d07. Native G3 domain planReady d4c18fe82621e381d95f32d9a129a8441b16ed41 differs from exact projected G2 domain planReady 621ee5c1dfccc51828e659859adea1da2c5bc67b (reviewProblem verifies PASS, identity and valid dates more strictly). Focused withdrawal test below uses projected G2 helper, exact actual local DB supporting source and exact other projected source hashes (all 12 match G3 previous joint harness).

Concrete earliest withdrawal gap on composed sessionPlanning blob 5c07d858cb099aab78b43f74b47f152b85bdd472: revisionContractEpochProblem only checks contract generation + revision; planningState checks explicit invalidations only after a final row already exists; finalization ignores staleFinal and its late generation guard lacks a direct invalidation recheck. Same-contract withdrawal before publication, during finalization audit, and repeat publication after withdrawal each erroneously appended a final event and invoked continuation/artifact binding; qualifying each additionally invoked plan notice. Native planningState marked those publications historical afterwards, insufficient as a publication guard.

Focused `withdrawal/withdrawal-replay.cjs` tested exact current G2 projected source, native local SQLite event registry, controlled evidence and no external effects. Exit 1, 12/18 assertions; all six specifically reproduced publication errors; stable conditional and qualifying controls pass, retained generation/historical final assertions pass. No genuine market outcome/independent reviewer or native PG concurrency proof. Red receipt `withdrawal/red.json` SHA256 c23eedff498504eac5931a8f7a0cdda7204bb8cbf2b7fa21ec2f2902834dbab2; harness SHA256 3491d2dfae4d632475c2e59af528dda1b98a296079232c3bff3224709402bb8d. Parent alerted.

Next: G3 sole owner corrects shared sessionPlanning then G2 adopts after handoff; extend current revision eligibility and preappend check to explicit withdrawal events, malformed/unreadable history fail closed, unrelated revision unaffected, preserve late current generation check. Replay six focused failures/controls; do not declare PG serialization or G2 real-market acceptance. No remote write, live action, campaign/private record or spending.
