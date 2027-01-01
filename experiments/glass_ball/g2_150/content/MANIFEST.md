# G2-150 exact current publication content and append-ID receive — controlled native SQLite
Observed 2027-01-01 01:55:27–01:56:06 UTC. Scope supervisor V4 #2 comment 8270186093; local G2 receiver only. Existing G2 50a365779896f4d1624f47f17c6011781b4ae27b → exact a0d48a11da2aafd4853ba6ca17704b12a1e66935 on supervisor patch (SHA256 below); contact 22c4c68608ffe993df7bf744b6cecd4b9ba37ef1, register 447a9410eacee010b442f561dcd49dcd017a86f6, domain a50361172ec98f96eb34baa1b679b6e0f5a5749e remain exact. Parent source trees copied into red/green and source hashes captured inside both output files. No remote write.

Native SQLite register appends original FINAL; controlled bindArtifact callback, outside authority lock, appends later native imported FINAL before original writer's post-bind planningState read. Both conditional and qualifying, 18 cases: stable, identical payload distinct event ID, distinct time valid publication, extra strategy opening, extra chain opening, changed cash, dropped opening basis, canonical-equivalent reordered plan keys, foreign goal with disjoint strategy and chain IDs. Check native durable witness IDs and exact row counts, original writer's returned qualification/publication, one original artifact bind and no in-lock effect, current and historical state on next read, actual negative contact/spend gate on newly inserted and original opening, payload/canonical equality for exact duplicate and reordered controls.

Red 78/126 (exit1), green 126/126 (exit0); all 48 assertion failures corrected. In red, unchanged revision/digest/check/review/time did not protect against changed plan/basis: both conditional and qualifying reported current original publication and cleared both effect holds for unchecked openings, changed economics, and removed basis. Even an identical/reordered later FINAL with new native ID incorrectly credited original writer. Green rejects credit for every replaced append while retaining exact valid newer publication on refresh; invalid strategy/chain/cash/basis copy is stale with both new and old opening holds, no new authority. Stable and foreign goal remain current with no false hold; native event identity retained, one binding, no in-lock effects.

Actual native source-sliced register, SQLite adapter, financial basis and gate code, but controlled goal/contract/reviewer/qualification/fidelity inputs, no authentic commercial reviewer, real outcome or actual action. Not new PG or full app verification. Supervisor independent PG was 42/80→80/80 and remains separate evidence. Root G2 owner alone may save branch receipt.

Reproduce from G2 native sliced projection with red/green exact inputs of the hashes listed in the JSON receipts; before adapter/helper symlink is inherited from the previously verified G2-148 consumer fixture (same native blobs across both):
- before/server/db/adapters/sqlite.ts 0eb2f5c8b5046ad00292f41a6aa1e60afbca559e
- before/server/db/adapters/transactions.ts 800e86a0c15b95ca844703abbaadb55ca3b9959f
- before/server/db/driver.ts 47342a8f9c7766ffd1f6a3012786ad6e9f59d867
- before/server/domain/planReady.ts 621ee5c1dfccc51828e659859adea1da2c5bc67b
- before/server/repos/cashLock.ts 756d0978fcc3f7a59e30ef331749f32af9b85d07

    ./run.sh red > red.json 2> red.err    # exit 1
    ./run.sh green > green.json 2> green.err # exit 0

SHA256:
- publication-content.patch da4790e692813c8e513e49365f2fbda336d481ea62dd833dcf0c89e44239c280
- content-replay.cjs dd9f1e6ed0ce601c0ae08c982316d1aa19a274241b8a832e6958c95ed24cf44e
- run.sh b15160ad863d8a62a5a234cd3947876744b37f6a83fc5d57a3a0da686aa9e93a
- red.json 1548c97544761faceb2b63713201ec2966be1d26ecefe32d003795619e5b5ebd
- green.json 312132c8e2f65eb968791cfcd0a2bf25602f6d57502d2fc3e869d53bdb0e58bf
