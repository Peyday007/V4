# V4 independent review

The permanent entrypoint is the protected V4 target branch. GitHub's
pull_request_target event reads the workflow from the PR base. This workflow
only checks event scope. It requests read access, checks out no code, and
receives no reviewer credential. The default branch stays unchanged. GitHub's
server-side approval requirement remains the gate.

The eligible independent human manually reviews the proposed diff and runs the
following command from their verified protected-base checkout, using their
own authenticated GitHub CLI session on a reviewer-controlled host.

```sh
node scripts/v4-independent-review.mjs PR_NUMBER FULL_HEAD_SHA APPROVE "Exact-head review evidence"
```

Use REQUEST_CHANGES with a concrete defect to reject. Never run this command
using a PR checkout. Serialize invocations per PR. The runner checks
repository, base, actor, permissions, author, changed paths, and head, and
pins the GitHub review to the inspected SHA. No credential belongs in Actions,
the repository, the bridge, or the author runtime. Reviewer write access is
required by the current GitHub rule. Maintain it only for the eligible reviewer
and apply the organization's credential controls. If the independent account
cannot obtain an acceptable credential, use its authenticated GitHub UI for
human review until that boundary can be met.

Oversight requires separate owner-controlled review. The runner refuses
policy and workflow changes including renames out of those paths. The
repository owner must enforce required code-owner review for these paths on
the protected target, and arrange eligible independent review of the bootstrap
and PR #4 themselves. The bootstrap grants no reviewer role and cannot
approve itself or PR #4.

After installation, record an eligible exact-head approval that satisfies
branch protection on a harmless routine PR, a REQUEST_CHANGES decision for
a seeded defect, and approval invalidation after a new push. Verify the trusted
base workflow fires and that the runner refuses a stale SHA and oversight
change. Preserve PR #4 and the original supervisor checkpoint.
