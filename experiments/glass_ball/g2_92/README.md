## G2-92 · Rechecking earlier attempts after the buyer changes

The pinned G2-91 projection could hide a previously accepted fee contradiction as soon as the earlier candidate's latest mission was running, failed or cancelled. This happened on write and on later reads and settlement. The narrow change uses every recorded orchestration for conflict checks. A positive witness still requires a completed current mission with the correct scope, identity and receipt. Unproved scope changes remain on hold.

### Apply one version

- Use `g2-92.patch` once on the original G2-91 projection. It changes only `server/services/cash/answers.ts`, from Git blob `1ffcf4b9ee5df97d52366cf1deaa30a4aa230092` to `73670f99779cb940f9bfd6326a2a1df4836f6b71`.
- For a clean V5 snapshot at `0c902a05d1070aa0a0303f077faac36d2cbff28d`, use `g2-92-direct.patch` instead. Its other fifteen file sections are unchanged from G2-91. The changed section applied and reversed exactly from blob `1880201879c36e70fe031eb4372400280999e63a`. The other sections retain their existing G2-91 verification. Reconcile independently if the current integration owner already adjusted the same source.
- Keep the separate G2/G3 shared changes, including the subsequent G3 cache repair. This handoff changes none of those five files relative to G2-91.

### Reproduce the controlled cases

Use a disposable local V5 checkout at the above canonical SHA. Set HANDOFF to the absolute path of this directory and V4 to the V4 repository. Node 24, Python 3 and Git are sufficient.

```bash
set -eu
git -C "$V4" show 140e801b1df485d75cee595b9485df2f935e77bb:experiments/glass_ball/goal2_native_execution_direct_handoff/g2-91-direct.patch | git apply -
node --no-warnings "$HANDOFF/replay.mjs" . || echo "Inspect six expected baseline failures"
python3 "$HANDOFF/sql-replay.py" . server/repos || echo "Inspect seven expected baseline failures"
git apply --check "$HANDOFF/g2-92.patch"
git apply "$HANDOFF/g2-92.patch"
node --no-warnings "$HANDOFF/replay.mjs" .
python3 "$HANDOFF/sql-replay.py" . server/repos
```

The first run exercises actual extracted writer, scope, conflict, mission and reader functions with controlled I/O and an ordinary need. The second replays the same cases through two real repository SELECT statements on temporary SQLite tables and adds four controls. A citable accepted claim from a BLOCKED fragment can veto conflicting evidence. A rejected fragment, cancelled fragment or unaccepted claim cannot. The tests also cover corrupted replacement receipts, divergent histories, expired evidence and pending current missions. Logs retain case outcomes and totals. The two suites overlap. Do not sum them as distinct cases.

The fixtures cannot establish real market data, concurrency correctness, native PostgreSQL behavior, commercial readiness or production deployment. Extra historical reads are possible when an attempt is unfinished. The release owner still needs to resolve native types, fixture and concurrency checks and independent review.
