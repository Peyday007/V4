# G2-91 and Goal 3 shared files

The five-file patch adds the pinned Goal 3 changes to the exact G2-91 results. It targets those five files only. It does not carry the rest of Goal 3, replace the original sixteen-file G2-91 handoff, or authorize a release.

## Scope

At V5 canonical `0c902a05d1070aa0a0303f077faac36d2cbff28d`, the five shared files matched their contents at the G3 merge base. V4 commit `140e801b1df485d75cee595b9485df2f935e77bb` supplies G2-91. V5 commit `a42b361c6706a5b502907cf77c43eaf1e39b0e7f` supplies G3. The manifest identifies the Git blobs and patch digests.

- The changes to cash/operate, goals/plan, planning/sessionPlanning and planning/revisionForecast use the clean three-way results.
- Five conflicting regions of planning/revisionModel are resolved together. G2 keeps execution witnesses, quote validation, source eligibility and lineage checks. G3 reads actual cash after execution starts, holds unresolved recurring attribution, and uses workspace outreach solely for capacity. The model binds the financial position, recurring attribution and policy alongside G2 evidence. The evidence fingerprint includes the outreach policy.

## Reproduce without live operations

Use Python 3.10+, Git and Node 24. The replay was tested with Git 2.56.1 and Node 24.24.0. No package installation, external service, credentials, database or network is needed. Use the original G2 patch and local snapshots of V5 with the pinned contents. The script reads the five shared files from each snapshot, the original sessionPlanning domain file from canonical and the evidenceAuthority policy file from G3. It checks input bytes independently of branch names. Every write occurs in a disposable directory.

From this handoff directory, point the variables at a local V5 repository containing both commits and the V4 checkout with the G2-91 patch.

```bash
set -eu
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir "$tmp/canonical" "$tmp/goal3"
git -C "$V5" archive 0c902a05d1070aa0a0303f077faac36d2cbff28d server/domain/sessionPlanning.ts server/services/{cash/operate,goals/plan,planning/{revisionForecast,revisionModel,sessionPlanning}}.ts | tar -x -C "$tmp/canonical"
git -C "$V5" archive a42b361c6706a5b502907cf77c43eaf1e39b0e7f server/services/{cash/operate,goals/{plan,evidenceAuthority},planning/{revisionForecast,revisionModel,sessionPlanning}}.ts | tar -x -C "$tmp/goal3"
git -C "$V4" show 140e801b1df485d75cee595b9485df2f935e77bb:experiments/glass_ball/goal2_native_execution_direct_handoff/g2-91-direct.patch > "$tmp/g2.patch"
python3 replay.py "$tmp/canonical" "$tmp/goal3" "$tmp/g2.patch"
```

For an actual handoff, also pass `--check-target "$V5_AFTER_G2"` to check the five exact destination blobs after G2-91 and before this delta. Apply the patch only against those preimages in an isolated review tree. During integration, retain the rest of the G3 dependencies and use the five resulting blobs once. Do not apply G3 hunks twice. If any input differs, reconcile the current changes and produce a newly reviewed patch. An advanced branch with unchanged shared files still requires dependency review.

## Verification limits

The replay checked all five output blobs, verified four clean merges, parsed eight TypeScript files, exercised 26 assertions and verified exact reverse and reapplication. Negative checks rejected a wrong G2 patch, a wrong G3 snapshot and an already-integrated target. The controlled tests run the resolved revision model, forecast, G2 domain and transport, and G3 policy. They stub I/O, portfolio, quant and service dependencies. The other three shared service files have merge and parse evidence only. Full type checking, native PostgreSQL and concurrency tests, independent review, protected integration and production outcome verification remain open. A planning test cannot establish market evidence or authorize business actions.
