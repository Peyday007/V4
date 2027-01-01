# G2-148 exact published-opening admission (controlled native SQLite)

Observed 2026-12-31 23:55–23:59 UTC, G2 starting branch 337ed1a992d37deb542039d7fed0e995deb08dc5. Isolated combined owner-ready G3 continuation/binding and supervisor unresolved undated-dissent deltas; exact session df1af07357296e9377683fb44ff35d544540d0ca, register 447a9410eacee010b442f561dcd49dcd017a86f6, gate e7df664ee0afcb28ebbd4e7c4ba274fdb5979552. No remote writes or G3 source modification.

Distinct defect: after native conditional FINAL was published against CHECK event-00003, same-payload CHECK event-00006 replaced it, but existing publishedPlanContactHold and publishedPlanSpendHold cleared negative gate (null) because only revision/contract digests matched. New exact independent review without republication likewise falsely cleared it. Qualifying controls already correctly held. Native malformed review receipts (wrong actor, wrong check, missing legacy check) and controlled copied FINAL review identity/role/verdict/refusal substitutions also cleared negative admission on certain paths.

Correction only in G2 server/services/planning/contactAdmission.ts a800769b4ece9463911855afb8e363fecba396d9 → b9fe1ccb830b94f87aaf46a5c96206f11237206b. Require FINAL's exact currently checked and independently PASSed review receipt, matching recorded author and reviewer IDs/roles, checkId/time and current revision/contract/check via reviewCheckProblem, actorRef agreement via recordedReview, and no refusedPasses entry. Existing distinct conditional publication remains experimental history, not permission; exact review plus republication restores existing negative gate clearance, not permission itself. No new producer, authority, external effect, or sibling source change. Preliminary f99db3566a0681ee51ab7341193ba393ebd845d7 superseded; use only final exact-contact-check.patch (forward/reverse checks passed).

Receipts:
- Same-payload recheck after native FINAL: 20/22 RED exit1 → 22/22 GREEN exit0. Conditional both stale cases held, valid exact review and republish controls clear both contact/discretionary commitment negative gates.
- Initial native malformed or legacy review receipt: 10/13 RED exit1 → 13/13 GREEN exit0. Conditional wrong actor, wrong check, missing check now hold; qualifying malformed cases already prevented FINAL.
- Explicit controlled imported copied FINAL or refused-review receipt: 17/24 RED exit1 → 24/24 GREEN exit0. Conditional copied wrong reviewer/author kind, unknown reviewer principal, changed verdict, refused receipt all hold; qualifying copied roles now hold; exact valid controls unchanged.
- Exact-joint partial native repository compiler baseline and patched both exit2, 501 errors / 533 lines unchanged; normalized logs byte-identical SHA256 aad8546b0aff9f8ed12a68397afffbc7bfa7f2ec729758878f4bcb3f0f38bb25; zero direct contactAdmission.ts diagnostics. Not full repository build.

Harness reuses preceding G2-147 actual SQLite adapter, driver, cashLock and planReady domain dependencies under before/server, with controlled contract, financial, source and role/fidelity fixtures. Runs actual register append, planningState, finalizePlan and two admission readers. Native SQLite only: no genuine market outcome, reviewer acceptance, PostgreSQL, production, outreach, spend or protected adoption. G3 and existing supervisor independently consider corresponding V5 consumer and stale conditional reconstruction; G2 alone owns this receiving patch.

## Artifact SHA256
daf7292e6cb2734983e13855ef104d16191f21621409fc3dfb2e98c6bc029482  exact-contact-check.patch
3d36fcd218a3f72557c6be297cbb6a1d3cf45d8460fb54a36a444d70c2baeda2  admission-replay.cjs
869d9c06af83123ac60551de0cd3b33fa97fccc0d2bf3d9b3bcba29369880ca3  run-admission.sh
afa24d75ea0c1693e79d1c37e513f7cff5b81507b89b80323316bd278d8d6703  red.json
9a15961ce009bd745143a7d3c97fab5f1a31cfbe82e2e8b037aaedb7a422d4fd  green.json
80c8721922460f56c48b6f1f708780213d327ffdfbd10e99f904cb087c6ec794  admission-provenance-replay.cjs
2ee84548ee06b5027098e9c49d2d81e1223266633f83ded27ca2374c2d8c4a1f  run-provenance.sh
4d613be417374d7b2bcb0ba47b65a10ea1a53d3afe9b2f1c7c99bb65e2daf125  provenance-red.json
3f21b6a88ee7f6134500cfbdfea8fe1392dd803d73aa7444aa35face077591d9  provenance-green.json
54808696db7d52c3d965bfc3a53263b71df5ba7ae6ac48b8693ab14246466e4f  admission-substitution-replay.cjs
19de1e71e7995332b5008ae5be6f16a7927e3895334bfcd9f753aa4952b63b96  run-substitution.sh
d3f657c1b2a941409a63fea2ff8bdd7872c3a9b4630d86e6b4cca1526c0a5913  substitute-red.json
2e8a697168c34ca6807ac2cf788b12e0b0601fda2287e8bcbf150eada2240218  substitute-green.json
aad8546b0aff9f8ed12a68397afffbc7bfa7f2ec729758878f4bcb3f0f38bb25  tsc-red-normalized.log
aad8546b0aff9f8ed12a68397afffbc7bfa7f2ec729758878f4bcb3f0f38bb25  tsc-green-normalized.log
