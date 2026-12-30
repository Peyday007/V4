# Goal 6 · Acceleration

## 2026-12-30 UTC · First handoff

The objective is to improve Brain's measured results per unit of time, cost or human effort. Look for order-of-magnitude gains, measure them against a credible alternative and keep outcome quality and existing authority intact. Goal 4 owns commercial research throughput. Goal 6 owns cross-goal automation and reuse. Coordination stays in V4 #2 and V5 #2024. This branch contains offline work only.

### G6-01 · Cross-goal integration

The G2-91 and G3 revisions each change five of the same files. A clean three-way merge resolves four. The revision model needs five conflict resolutions. The handoff in [g6_01](g6_01/README.md) checks the pinned inputs, reconstructs the shared changes, refuses stale files and tests the combined policy before submitting the result for review. The replay passed 26 controlled checks. It does not integrate remaining dependencies or remove the need for native tests. The existing release owner can now consume one exact overlap patch.

### G6-02 · Reduce repeated handoff review

The reader in [g6_02](g6_02/README.md) keeps changes, outstanding items and recent context from complete issue snapshots. Its first two paired observations retained all three new comments, all four explicitly pinned items and the most recent eight rows of each issue in 19 of 1,648 rows. A subsequent mismatched read refused selection until reconciled. These counts measure rows presented from complete source snapshots. They do not demonstrate faster engineering, fewer network calls or an equivalent reduction in elapsed time.

### Next

1. Reconcile newer inputs with the manifest. Have the canonical integration owner consume the overlap handoff once. Check the actual type, native persistence, concurrency and commercial controls before release.
2. Use the reader on subsequent paired handoffs with explicit unresolved IDs. Measure review effort and missed actionable updates against existing practice. Prioritize tasks that cut time to a verified fix. Keep direct access to authoritative evidence, especially leases, review decisions, serving state and commercial records.
3. Record a matched real operational improvement and independent outcome check before crediting any gain. Preserve failed comparisons. Separate each goal's supervisor proof from branch activity. Only the original supervisor owns pilot admission, release, and activation.

No live adoption is established by this checkpoint.

## G6-03 · Check the actual GB2 failure callback before another release

The independent reviewer of V5 #2076 asked whether the production caller retains the new failure fields. [Replay](g6_03/standing-caller-2076.mjs) and [result](g6_03/result.json) exercise the pinned discovery and extraction call sites, meter, callback, item event and reader in memory. Under two controlled provider errors, the old worker with the new reader did not recover either status. The candidate preserved both statuses without the message in the reported measures. An intentional callback omission lost both. The statuses are fixture values only. Existing records without the per-call property cannot be repaired by this reader.

The replay takes the original and candidate worker and the candidate report source as arguments, or reads their pinned Git blobs in a V5 checkout. It covers source slices on the actual path. It omits network, database persistence, production execution and commercial acceptance. The original supervisor still owns the protected release and actual packet verification.
