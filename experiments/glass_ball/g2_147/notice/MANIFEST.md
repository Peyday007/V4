# Goal 2 G2-147 notice consumer correction (controlled replay)

Observed 2026-12-31 22:58:00 UTC, exact G2 starting commit ee139065e3f0747717233ecb153e23f314ae82c6 and retained notice projection from G2-139. No shared G3 register/session write. Supervisor issue #2 #8267048639 confirms native qualifying notice correctly held after committed withdrawal/dissent. This is a distinct read-side starvation defect and does not change that finding.

The actual source selects oldest 200 historical READY event rows before filtering delivered or currently stale/unbound notices. With 200 such rows, current independently qualifying 201st notice is never surfaced. Duplicates consume cap and a new undelivered notice remains hidden after old notices are delivered. Minimal correction: page within existing project/type scope, stable (created_at,id) keyset, fixed pass upper cursor, dedup notice keys, cap 200 valid offers, filter current qualifications as before. Preserve historic rows, unrelated notices and all permissions/PREPARE rules.

## Exact file identities
- server/services/ownerNotices.ts preimage 1e83efd316241aedfd996319aa71489245db9c11; postimage b31efe49fc5eef138088dd18343920cd7d71c1c7
- server/services/goals/planReady.ts a827cbb992eb716e3a47f2165961e385f28262c9; server/domain/planReady.ts 621ee5c1dfccc51828e659859adea1da2c5bc67b
- server/mcp/ownerNoticeTools.ts dc3f8d06fd5957591bb33505258739230a18f39d; server/mcp/tools.ts 21e88b8a9b27629ebd87f75fcedffc760c1a3cc1; server/repos/events.ts 0cbc7cfd05a51759eaf9ea7450bc330713d17a12
- notice-pagination.patch forward and reverse check passed; sha256 62cf475fecda533f093fb730fa0c114940102f9e3c7a5517b48afd1773d7d7de

## Receipts
- replay.cjs (sha256 69cbf8986032e0c98f49d900cd35ba22a14ccf2418cf677ace8349d996f782bb) executes exact source native SQL against controlled in-memory Node SQLite; actual recordEvent source, controlled plan authority.
- Red 2/6 (exit 1), green 6/6 (exit 0); old rows, delivered rows, duplicates/same-time page, capped actual offers, retained cross-project/stale binding and report behavior.
- retained.cjs (sha256 40692f7c7d2fc00e72e2780d9e2d5ced0ecf06f40c992b40a51d33d819cf0834) prior G2-139 exact consumer replay with only transition from ad hoc query mock to native SQLite event query (controlled row mutation seams preserved); 24/24, including actual prior 11 candidate-only negative tokens, native dedicated & legacy pointer, stale/drifting PREPARE/DELIVERED, identity mismatch, nonplan claims and no generic qualification.
- Partial repository tsc exit 2, 501 error lines / 533 normalized diagnostic output lines unchanged, normalized baseline byte-identical sha256 3a3dc7b4103ce2e1adc8e2c27f2710b904907d8d92828e307230312ba83340bb; zero direct ownerNotices.ts diagnostics.
- No PostgreSQL claim (server binaries not present on this worker's visible workspace); both current migrations use TEXT id/created_at/payload and this SQL uses portable comparison. Native PG validation remains useful if needed before protected adoption. No live data, external delivery, production actions, independent reviewer or genuine qualifying packet.

Next: retain patch as exact G2 owner projection, remote CAS/checkpoint by single G2 parent; continue independent end-to-end genuine qualification once available. G3 owns shared postcommit continuation/binding.
