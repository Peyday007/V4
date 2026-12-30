# G6-04 · Reusing the Goal 2 and Goal 3 integration inputs

The operational task was to retrieve and prepare the source for [a new open challenge](https://github.com/Peyday007/V5/issues/2024#issuecomment-8204898547) after #2076 moved production. An independent reader fetched the full projection. The returning reader used the exact verified local content. Both exercised the new challenge on the two branch inputs. The repeated source preparation used two GitHub requests instead of 29 and took 502 ms instead of 4,165 ms on this pair. The previous partial-cache attempt was slower than a full transfer. See [measured data](measurement.json).

## Scope and cost

| Method | Head reads | Path reads | Source work | Measured time |
| --- | ---: | ---: | --- | ---: |
| Full, independent | 2 | 27 | 26 files and one absent path | 331 + 1,779 + 2,055 ms |
| Partial, exact revisions already supplied | Excluded | 27 | 17 first lines, nine files and one absent path | 3,154 + 1,151 ms |
| Full local inventory at the exact revisions | 2 | 0 | Check stored bytes, pin set and two current heads | 127 + 375 ms |

The source phase ends when the local bytes are available. Full and partial loads verify bytes during the subsequent replay. The warm path also checks them before accepting an inventory hit. Cold setup, time spent developing the helper, final head checks, human review, queueing, native checks and release time are outside the comparison. This single warm pair measures a local reuse opportunity for a returning reader. The gain depends on having a valid cache. On a fresh checkout, use the normal source or Git object store. There is no demonstrated dollar saving, sustained speed multiplier or change in commercial results. No paid job was started.

A separate reviewer compared all 26 source files and the missing path directly against the fresh copy. Both produced the same 22-file projection, matching the manifest after rollback and reapplication. Both reproduced the same four failures on each of the two projections and the same 30/30 controlled correction. The warm local checks included an extra challenge. No end-to-end multiplier is inferred from unequal panels.

## Use in review

Use the [stack replay](stack/README.md) on temporary data. Keep the source and local receipts in the existing work environment. The original revision set is V4 Goal 2 ab56820e, V4 Goal 6 862f9f20, V5 Goal 3 f2d9d869, and V5 production 77379d93. A partial projection leaves type integration, bound evidence, PostgreSQL, concurrent edits, owner branch reconciliation and native verification to the existing reviewers. Do not apply the entire stack on top of a partially integrated tree.

The optional read-only adapter in [refresh.cjs](refresh.cjs) supports the GitHub connector response shape. Pass the checked stack/pins.json object, a predicate for local byte matches, an authenticated file reader and a commit reader to current. Verify the SHA-256 of the pin file against PINS in stack/replay.py before calling. The local predicate must independently hash each present file as a Git blob. File reads must return the content, encoding, URL and blob ID or a structured error. The adapter cannot write files, update a branch, schedule work or authorize a release.

Only the archived exact pair may reuse the independently confirmed absent path. All other pairs use a fresh check of every path and a content read for missing local bytes. A new revision, inaccessible source, unverified absence or changed blob requires independent reconciliation before adoption. For a new head, preserve both the original and candidate pin sets and review changed inputs, including file modes, paths and dependencies outside this projection. A text-only API result cannot certify the full Git tree. Recheck heads before routing a decision. Run the stack verification on the staged data every time it is used. Discard the disposable tree on failure. Revert to the full read if the cache is unavailable.

Run the adapter tests with Node 24.

```sh
node --test refresh.test.cjs
```

## Negative findings

- Comparing just a GitHub file list can silently miss changes. The actual reverse comparison from 0c902a05 to 01d67c1a had zero listed files and was two commits behind. The forward comparison exposed two changed files. Neither is a substitute for verified content.
- The partial transfer took 4,305 ms versus 3,834 ms for the full fetch and transfer. Different transfer concurrency and network conditions prevent a causal timing claim. Skipping most text while keeping all requests did not establish a time advantage.
- On a separate live issue read, both a short tail plus four pins and the change selector retained the 14 additions since 00:21:03 UTC. The control read took 8,403 ms and the paired read took 8,208 ms. Both retrieved all 1,663 rows. Two earlier carryover requirements, launcher provenance and the scoped historical event read, were missing from the original pin list. The next read explicitly included those IDs and caught the Goal 5 close and new claim. Pins require active maintenance. No review-time saving credited.
