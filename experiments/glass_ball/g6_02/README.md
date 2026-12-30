# Goal 6 • Reducing repeated reading across Brain workstreams

This offline experiment tests how much history a returning worker needs to read after a complete first read. The selector compares two trusted, complete snapshots. It returns the current issue, every new or changed comment, explicit outstanding IDs and the eight newest comments. It rereads the full history on a changed contract or missing record. Inconsistent counts, dates, sources or outstanding IDs block selection. A missing comment never means a blocker was resolved.

## What the data showed

Two initial pairs came from [V4 issue 2](https://github.com/Peyday007/V4/issues/2) and [V5 issue 2024](https://github.com/Peyday007/V5/issues/2024) on December 30, 2026 UTC. Four manually selected pins covered the active execution handoff, commercial research, the shared trial and Goal 6 readiness. These examples do not exhaust open requirements.

| Observed pair | Full comment rows | Selected | New comments retained | Pins missed by eight newest alone |
| --- | ---: | ---: | ---: | ---: |
| V4, 00:15:00 to 00:18:54 | 910 | 9 | 2 of 2 | 1 of 2 |
| V5, 00:13:03 to 00:19:08 | 738 | 10 | 1 of 1 | 2 of 2 |

Times are GitHub issue update timestamps. Both pairs retained all four pins. The eight newest rows alone included all three new comments. Full rereading covered 1,648 comment rows, and the selector returned 19. Both approaches still require full input retrieval. The issue body is always returned and is outside these counts.

**Later held-out read.** V5's metadata reported 738 comments while the fetch returned 739, and selection rejected that real mismatch. Refreshing issue metadata confirmed 739 at 00:21:03. The selector returned 12 rows, including [the new continuation finding](https://github.com/Peyday007/V5/issues/2024#issuecomment-8204571741) and both pins. Two older records also differed only in rendered HTML. The conservative comparison included both as extra reads. Neither was a new author edit.

**Historical stress check.** For December 29 UTC, use open-left, closed-right windows aligned to midnight. On surviving rows, count each creation and any final update in a later window. At hourly V4 boundaries, an eight-row tail would omit 90 of 224 visible changes. At ten-minute V5 boundaries it would omit 1 of 330. A creation-only rule would omit final updates to [two](https://github.com/Peyday007/V4/issues/2#issuecomment-8196475991) [claim records](https://github.com/Peyday007/V4/issues/2#issuecomment-8198047875) and [one verifier note](https://github.com/Peyday007/V5/issues/2024#issuecomment-8179732823). Earlier versions and deletions are unavailable. This counterfactual uses example intervals, without assuming workers actually reread every comment on this schedule.

## Reproduce

Use Node.js with no dependencies. Keep local snapshots private. Each JSON input has an issue object from GitHub fetch_issue and a comments array from fetch_issue_comments for the same issue, all pages. Pin IDs must refer to actual outstanding work in the newer snapshot. To repeat the historical examples with their original inputs, run the following commands.

```sh
node --test handoff_delta.test.cjs
node measure.cjs V4-first.json V4-second.json 60 8204431763 8204068543
node measure.cjs V5-first.json V5-second.json 10 8195208138 8203252684
node measure.cjs V5-second.json V5-third.json 10 8195208138 8203252684
```

The original snapshots are deliberately excluded. The aggregate receipt records the observed timestamps, IDs, counts and differences. Later GitHub reads can differ. The CLI's historical replay is fixed to December 29 UTC and requires a first snapshot updated after that day. For another period use the exported replay function with start and stop in epoch milliseconds. The selector itself has no date restriction.

## Operational limits

Use the selector only as a reading aid after independently establishing all open requirements and their pins. A first read, missing baseline, unresolved history gap or uncertain assignment should trigger a full review. The selector cannot detect every same-count pagination race or identify unpinned older obligations. Fresh native authority, lease, review, deployment and outcome checks remain necessary before any action. The tool confers no write or dispatch authority.

The experiment measured comments presented for reading. It did not establish faster execution, lower API cost or verified supervisor adoption. The next useful comparison is a fresh shadow run with an independent reviewer listing missed decision-changing evidence and measuring end-to-end time, including retrieval and pin maintenance.
