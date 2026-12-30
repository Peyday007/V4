# G6-05 · Read-only forecast challenge

The [integration owner](https://github.com/Peyday007/V5/issues/2024#issuecomment-8205097683) found one remaining type mismatch in the joint review. The revision model passes a fifth argument to request a read-only arrangement lookup. The pinned plan implementation accepts four. The [controlled replay](chain.mjs) follows the real call expression through the original goal and construction functions with instrumented dependencies. It exposes a write below the two obvious persistence calls.

On a cold read, the construction library calls `resignArrangements` when a legacy capability has a new canonical signature. The original SQLite UPDATE changed one signature and its update timestamp in memory. The next cold construction logged zero additional updates. A test using an already-normalized row can pass even with the defect intact. A fresh outer cache bypassed construction and retained the one owner-matched row. Ordinary openings and expired objectives made no construction calls. [Results](chain.json).

The harness uses the G6-04 joint projection and three pinned cash-service sources shared by production 77379d93 and Goal 3 f2d9d869. The event graph is pinned to the Goal 3 source. It uses controlled page rows, rankings, event data and a synthetic clock. The two outer persistence calls are counted without executing them. The inner update uses the original statement on a disposable in-memory table. No live row, observed production mutation or complete production forecast is claimed.

## Review requirements

Use a first eligible legacy read with the canonical signature unoccupied. Require zero attempted writes and unchanged stored fields in read-only mode. Preserve owner filtering, canonical leader and verdict interpretation, and normal planner behavior. A held cache miss must keep missing evidence unresolved. If recomposing, check nested library writes and shared state on failure. The graph sync also runs before the construction memo lookup. It can advance process state even on a memo hit. This differs from the durable library update.

For the historical reproduction, use Node 24 and Python 3.10+ with the [existing cached inputs](../g6_04/stack/README.md). Set G3 to V5 f2d9d869. The runner checks all pinned inputs, uses a disposable joint tree and reverses the stack. A successful reproduction expects the original write and does not certify a correction.

```sh
python3 -B run.py "$SNAP" "$FIXTURES" "$G3/server/services/cash" "$G3/server/services/industry/eventGraph.ts"
```

The active canonical owner is implementing the integration. Carry the first-read case into native persistence and concurrent checks on the actual candidate. Avoid bypassing the read-only flag to silence a type error.
