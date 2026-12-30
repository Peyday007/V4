# Offline replay of the combined G2, G6 and G3 changes

Run from this directory using Python 3.10+, Git and Node 24. The program reads two directories and never patches the original working trees. The cache contains selected source bytes under four groups. Use the paths in `pins.json` and keep their original case.

| Group | V5 revision | Inputs |
| --- | --- | --- |
| `canon` | `77379d9355595e231388398fec523163174434e6` | 15 source files plus one confirmed absent path |
| `g2deps` | same production revision | Three repository and mission dependencies |
| `g3over` | `f2d9d86949927b18c68f3424491e921a403650d1` | Five shared files on the Goal 3 branch, used only to verify provenance |
| `g3deps` | same Goal 3 revision | Ledger, target and evidence authority |

The fixtures directory is flat. Reuse the original files at these locations. Each input is checked against its pinned hash before use.

- V4 Goal 2, `experiments/glass_ball/g2_92/` supplies `g2-92-direct.patch`, `replay.mjs` and `sql-replay.py`.
- V4 Goal 6, `experiments/glass_ball/g6_01/` supplies `g2-91-g3-overlap.patch` and `verify.mjs`.
- V5 Goal 3, `docs/goal3/` supplies `g3-03r-held-target.patch` and `g3-03r-held-target.mjs`.

```bash
python3 -B replay.py "$SNAP" "$FIXTURES"
python3 -B negative.py "$SNAP" "$FIXTURES"
```

The first command runs the three patches in order in a temporary directory, checks every intermediate blob, parses the 22 TypeScript files and runs four controlled suites. It checks the reverse path back to the original 21 files and reapplies all three patches. Standard output carries one JSON result. The suite logs go to standard error. The expected final manifest digest is `622cc8350323b7bf27c78a50250a771c548ae0fe0125a80e18c09861d9556d32`. The second command checks eleven refusal paths, including a changed local projection at rollback.

The local absence check establishes only that the new path is missing in this cache. The refresh owner must verify remote absence and the current revisions separately. This exercise covers a partial source projection, without live effects. It leaves native type checking, PostgreSQL, independent review and production outcomes open.

### Current challenge

Use `python3 -B replay.py "$SNAP" "$FIXTURES" --challenge` to run the six added controls on each of the Goal 3 source and the joint projection. The wrapper verifies that the known bad inputs fail the four specific cases and that a temporary copy with the proposed guard passes all 30. A zero exit confirms reproduction of both outcomes. The proposed guard never changes either branch. Compare the structured output on standard error to [challenge.json](challenge.json).

The two controls isolate a moving clock with unchanged amounts and a settlement-only change at the same instant. Routine clock movement retains the reading. A changed unclassified settlement invalidates the reading even when credited progress remains zero. The other changes cover a rolling expiration, a payment and a revised ordinary start. This panel differs from the earlier Goal 3 review panel.
