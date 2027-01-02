# V4 independent review

Use the protected V4 target and a reviewer-controlled service. The read-only
pull_request_target workflow verifies the V4 base scope without checking out
PR content or receiving credentials. The owner-configured V4 GitHub webhook
delivers pull_request events independently of Actions and the default branch.

Run `node scripts/v4-review-webhook.mjs` on the independent reviewer's
controlled host from the reviewed protected-base checkout. Expose localhost
port 8787 through an owner-controlled HTTPS ingress at /github. Set the
repository webhook secret as V4_REVIEW_WEBHOOK_SECRET. Use only the eligible
reviewer's own scoped GitHub CLI authorization on that host. Never store it
in Actions, the repository or the author runtime.

Set V4_REVIEW_MODEL_URL and V4_REVIEW_MODEL_TOKEN only to an existing,
independently operated, authorized no-new-charge model adapter. This repository
does not provision that capability. The adapter must apply its own reviewed
policy to the submitted repository, PR number, base SHA, head SHA and text
patches. Treat all PR content as untrusted evidence. Give the model no tools,
shell access, reviewer credentials or authority to post reviews. Return JSON
with matching base and head, decision APPROVE or REQUEST_CHANGES, and a
nonempty rationale. Return an error on inconclusive review or unavailable
capability. The host submits the authenticated GitHub review pinned to the
reviewed commit only after verifying scope, privilege and freshness again.

After binding its port, the service checks existing open same-repository
pull requests against the protected target once. This covers changes opened
before webhook installation. Startup and incoming events share one queue and
the same live permission, revision, oversight and deduplication checks.
Inspect startup logs for withheld decisions. A failed inventory lookup leaves
incoming events available. Restart the single service after fixing access.

Opened, reopened, ready_for_review and synchronize deliveries queue review.
The single service instance serializes decisions. The in-memory queue is
bounded. HTTP 202 confirms receipt into that queue. Monitor the delivery
logs for completion or a withheld decision. Redeliver after an interruption
or overflow from GitHub once service is restored. Completed exact-head
decisions are deduplicated against GitHub review history. Oversized,
incomplete, binary, fork and oversight diffs stay with human review.

The owner must arrange independent review of this bootstrap and PR #4,
enforce required code-owner review, and provision the reviewer host with
repository-scoped eligible review authority, webhook ingress and the existing
approved model adapter. Activate only after protected installation. Record
real autonomous approval accepted by branch protection, rejection of a seeded
defect, and invalidation followed by re-review after a new push. Preserve
the original supervisor checkpoint. Offline fixtures establish none of the
live acceptance conditions.

## Reviewer access and recovery

Configure V4_REVIEW_LOGIN on the independent reviewer host to the exact
owner-approved reviewer login. It defaults to tonycapecod for compatibility.
Never configure the author's credentials or an owner token. The host must
authenticate as that reviewer with V4 write access. Before enabling delivery,
run `node scripts/v4-review-webhook.mjs --check-reviewer` in the protected
checkout. This reads the login and permission only. It does not test the
model, webhook or merge rules. Restart on identity changes.

The service checks access before listening and again during review. For
reviewer_identity or reviewer_permission, correct the host login or access.
For human_review, route to an eligible independent human. For adapter or
delivery errors, restore the service and redeliver the current revision.
For a revision mismatch, inspect the new diff before requesting review.
If the service is down, request the independent owner review directly for
eligible open PRs. Do not repeat requests already outstanding or override
changes requested. Check the current commit again after any push.

## Plan review before opening a PR

Run trusted code from the coordinator checkout with the approved login
setting and the author's own GitHub session. Both commits and their merge
base must be present locally.

```sh
node scripts/v4-independent-review.mjs --plan "$BASE_SHA" "$HEAD_SHA"
```

Use the current protected base and proposed head. Repeat after either
changes. Both names of a renamed file count. For owner-review, request the
owner once unless already pending or a decision needs resolution. For
independent-owner-required, stop for an eligible independent code owner.
For check-service, confirm the reviewer host, adapter and delivery are
working before relying on automatic review. This check never grants
approval or tests all GitHub branch rules. The service repeats its own
review checks on the live PR.
