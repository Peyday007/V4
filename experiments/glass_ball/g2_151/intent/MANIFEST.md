# G2-151 — exact governing intent drift receiving replay
Observed by 2027-01-01 02:55:42 UTC, isolated G2 receiver. Trigger: V4 #2 comment [8271199186](https://github.com/Peyday007/V4/issues/2#issuecomment-8271199186) updated 02:36, independent supervisor PG16.16 14/24→24/24 on each G2/G3 target. G2 checkpoint head 3c7f98f2360470adbbe8cca3fac8e8f455253e15, prior G2-150 composed native input exactly a0d48a11da2aafd4853ba6ca17704b12a1e66935. Downloaded its existing receiving content-patch blob 6b434f9c604cde50db7943cea04bd47480b959f1. Supervisor patch forward and reverse check yields exact 3b97e4cdd4b9a7d4df03933c7de06e938a5fb88c, no additional source changes. Contact 22c4c68608ffe993df7bf744b6cecd4b9ba37ef1, register 447a9410eacee010b442f561dcd49dcd017a86f6, domain a50361172ec98f96eb34baa1b679b6e0f5a5749e unchanged. All native sliced source blobs recorded in each raw receipt. No remote write.

Actual native planningState, finalizePlan, register and contactAdmission/spend hold plus native SQLite and funding/evidence readers. Controlled governing provider reads a separate fresh SQLite header store after an independent committed rewrite during the awaited requiredProbabilityFor callback. Header read and committed-write witness shows old version/digest first, next row committed outside publication authority lock before returning probability. Each of 24 controlled cases crosses conditional/qualifying × three race targets (post-bind writer return, in-flight negative new-contact read, in-flight negative discretionary-spend read) × stable/equivalent/new digest/unavailable header. Exact equivalent version-only changes keep same canonical digest; unavailable throws from controlled header provider after prior valid read, not evidence that actual producer status is unknown.

Red 150/162 assertions (exit 1), green 162/162 (exit 0), 12 corrected assertions. Of these, 10 primary decisions: changed digest in both post-bind returns and both contact/spend cases (6); unreadable header in both contact/spend cases (4). Two auxiliary assertions show historical original append retained and existing continuation rerun in post-bind changed-digest cases. One native FINAL, one original bind, no in-lock external effect across all 24. Green late header recheck flags real digest change as stale; unreadable header preserves experimental or qualifying publication history but nulls action identity. Stable and equivalent controls retain negative-gate clearance, not actual permission. Fresh subsequent reread recognizes changed/unavailable header on both versions, confirming original defect was isolated to interleaving within a read. No genuine customer, independent commercial reviewer, actual authorization or business outcomes. Separate supervisor PG proof retained, not rerun here. No full app or protected release proof.

Reproduce using the preceding G2-150 native sliced tree copied into red and green, exact source hashes in receipts; apply governing-intent.patch from green via git apply --unidiff-zero, and use prior G2-148 before helper input hashes:
- before/server/db/adapters/sqlite.ts 0eb2f5c8b5046ad00292f41a6aa1e60afbca559e
- before/server/db/adapters/transactions.ts 800e86a0c15b95ca844703abbaadb55ca3b9959f
- before/server/db/driver.ts 47342a8f9c7766ffd1f6a3012786ad6e9f59d867
- before/server/domain/planReady.ts 621ee5c1dfccc51828e659859adea1da2c5bc67b
- before/server/repos/cashLock.ts 756d0978fcc3f7a59e30ef331749f32af9b85d07

Node v24.24.0.
    ./run.sh red > red.json 2> red.err    # exit 1
    ./run.sh green > green.json 2> green.err # exit 0

SHA256:
- 80cc0e58245927813c2eac15973ff623dc0cd78cd7e8fdbba2a1463cff00c3e4  governing-intent.patch
- 2362d3e21b14128ead5cdce2f2eac8591556cdf72c2f79d5152a7419ae0f4696  intent-replay.cjs
- ab95c364e6781cbacabff2fabe871bde51607a6e8e776b831ba20a0421865f77  run.sh
- 3ce7d3bc763e9d80ba6fa30e44d6192a701a9d152b996da5368572cc2c24f988  red.json
- f12c931c2600de6d55f73e6e71db2efb0effb95214490fd1c23ee81e22365767  green.json
