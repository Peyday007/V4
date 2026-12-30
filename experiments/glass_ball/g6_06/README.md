# G6-06 · Read recent changes on the two shared engineering issues

This is a read-only adapter for the existing [G6-02 selector](../g6_02/README.md). A returning reviewer can refresh a previously verified issue snapshot without retrieving every comment. The first visit still needs an ordinary full read. No other workstream or scheduled job is installed.

### Live comparison on 2026-12-30 UTC

The controls and returning reader independently inspected V4 #2 through 00:51:50 and V5 #2024 through 00:51:37. The control fetched each issue and its full history. The reader started from the complete snapshots at 00:36:59 and 00:33:48 respectively. The two issues ran in parallel in both arms. The new method includes a second metadata check for each issue.

| Read | Requests | Comment rows retrieved | Issue and comment body bytes | Wall time |
| --- | ---: | ---: | ---: | ---: |
| Full control | 4 | 1,678 | 2,104,550 | 8,420 ms |
| Refresh with 12 new comments | 6 | 14 | 85,579 | 1,298 ms |
| Independent follow-up without changes | 6 | 2 | 73,608 | 1,263 ms |

The two revisions matched on every ordered ID, login, creation and update time, and raw comment body. Reconciliation retained all eight V4 additions and four V5 additions once, including the latest Goal 5 claim transition and the release owner's two remaining fixture failures. The 14 returned rows include two overlap records. The external control compared SHA-256 of UTF-8 JSON.stringify of the ordered arrays [id, login, created_at, updated_at, body] per issue. See [measurement.json](measurement.json). Only IDs, digests, times and counts are preserved.

The refresh was 6.49× as fast as the complete read and saved 7.122 seconds in this pair. The issue plus comment bodies were 24.59× smaller, including both metadata reads. These are decoded UTF-8 body sizes. Envelopes, rendered HTML, server-side costs, cache seeding, post-run independent comparison and subsequent review are outside the measurement. It cost two more API calls. The unchanged follow-up is a separate operational check, not a second changed interval. No end-to-end, billing or commercial gain is inferred.

### Operation

Use Node 24 and the existing authenticated GitHub read methods. Supply a trusted complete prior snapshot with issue and comments, a maintained array of unresolved comment IDs and the read adapter. Keep the snapshot in the original private workspace. The following assumes github methods return their structured content.

```js
const {run} = require('./changes.cjs');
const read = {
  issue: async args => (await github.fetch_issue(args)).issue,
  page: async args => JSON.parse((await github.fetch(args)).content),
  all: async args => (await github.fetch_issue_comments(args)).comments
};
const result = await run(prior, outstandingIds, read);
```

Use result.selected.rows to prioritize inspection. Treat mode full as mandatory reconciliation of the full source. Null change lists indicate an unusable baseline. Keep the prior snapshot intact until the result is checked. Never apply this as a dispatch queue or authorization check.

The request overlaps the last visible comment update by two seconds, validates issue identity, contract, count, order, URLs, author ID, timestamps, expected overlap and additions. A full 100-row page, deletion, uncertain response or raced contract forces the ordinary full read. Failed full verification or a disappearing outstanding item stops the read. Return to the existing full reader whenever state or assignments are uncertain. Refresh authoritative heads, leases, pending items and release evidence directly before decisions. The issue API lacks atomic snapshots and deletion tombstones. Same-second hidden changes, delayed edits and incomplete pin lists remain possible. Reconcile against full history on important handoffs. Preserve earlier obligations such as G4's scoped read and trusted launcher provenance even outside the visible tail.

### Failure and rollback

A private fault injection removed the only V5 overlap row from a real response. Recovery fetched all 750 V5 comments and matched the control. The pair took 9,789 ms. The first implementation incorrectly tagged the recovered history as 750 additions. The corrected reader replays the same inputs with every row visible and zero additions. It reports unknown changes if the prior snapshot cannot be compared. No remote data was changed during the test.

```sh
node --test changes.test.cjs
```

### Next live handoff

The corrected reader then detected the [Goal 5 checkpoint](https://github.com/Peyday007/V4/issues/2#issuecomment-8205456952) and [early claim close](https://github.com/Peyday007/V4/issues/2#issuecomment-8205457233) at 00:58:14–15 UTC. Two readers independently retrieved those changes in 1.681 and 1.174 seconds. Both requested four comment rows including overlap. The independent reader separately compared both original comments, the five-path commit and the full checkpoint blob in four additional reads taking 498 ms. This verified that the existing writer finished the joined review and avoided opening duplicate work. The separate confirmation time is excluded from the read-only timing above.
