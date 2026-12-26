# Exact integration merge preview — Dec 25
This is **not** the unpublished Brain bundle or its reconstruction. It is an offline
preflight for the original executor that has the actual Git objects. As of issue #2
comments 8080819683, 8081161550 and 8081285320 the exact references are:

* integration: af2065b87367ebce484d5264ccdb46b384b7770c (not accessible in recovery)
* G1: 86c81c5c386e18e324aadfd360fbc88a6ccc5072
* G2 direct parent: 19d4a9b264a9b46bf3a30b300232f34cdca6d116
* G2 payer route: 8bc10cdb3a11e770207557f4960a2598202ceaad
* G4 superseding patch: d1885894c2b10637d38d9fe80edc724db308c5e6
* G1 metric-v2 and final explicit-other-payer scope handoffs: 5dfe7d87c526d653af3bff9f5b9dd3005c3dec41

Latest issue/head changes require rechecking pins before execution. Do not update the
pins from guesswork or infer the bundle tree from its result report.

## Original executor
1. Verify original bundle and its advertised refs via
   `git -C <local-V4> bundle verify /workspace/shared/brain-engineering-readiness.bundle`
   and `git bundle list-heads /workspace/shared/brain-engineering-readiness.bundle`.
   Recover exact integration commit into an authorized local clone/object store; verify
   exact af2065 SHA, check bundle receipt and guide. Fetch missing exact G1/G2/G4 and scope-handoff objects
   through approved repo access; no remote write or private receipt publication.
2. Create a new **local** isolated worktree at af2065, preserve original bundle/commit.
   Confirm clean status and head. After copying this helper to the original executor,
   run:
   ```sh
   python reconcile.py /path/to/local-V4 /tmp/brain-merge-preview-20261225
   ```
   New output directory must not exist and must be outside the input repository.
   Script verifies exact commit availability, direct G2 parent, changed file set and
   exact old/new blob IDs; G4 patch blob+SHA256, scope, exact old G1 blob and exact
   projection. It then projects exact metric-v2 followed by final explicit-other-payer
   handoffs on the disposable G4 projection, validating individual patch Git blob
   and SHA256, exact scope, stage investigation and both added test blobs. It never
   applies the combined stack to the already integrated file. It performs per-file
   three-way merge against exact original/ours/new, including the two new tests. A conflict or wrong pin
   emits only review.json; wholly or partly incorporated identical G4/scope changes are not applied twice.
   Competing content at an added scope test path also blocks the preview. A clean textual merge writes candidate.patch with exact Git
   blob IDs and a review.json manifest; this is not an approval.
3. If blocked, resolve conflicts deliberately against the actual integration, not by
   overwriting with either branch. Preserve newly-authenticated GB1 receipt lineage
   and G1 referral-commission-only refusal of implied cost waivers (captured calls
   64/92). Preserve fresh G2 direct / unreimbursed / reimbursed advance treatment;
   FIT v15, translation v12, response v8. Preserve G4 unknown costs and read-only
   automatic charges. Preserve G1 adverse source-span and explicit different-payer
   amount restrictions without blocking matched entrant receipt evidence or
   turning ambiguous roles into negative facts. Re-check current peers and scope. If no conflict, inspect
   review.json and candidate.patch and verify current checkout still exactly af2065.
   Apply only in new isolated worktree: `git apply --check /tmp/.../candidate.patch`;
   `git apply /tmp/.../candidate.patch`. If patch empty do not apply anything. Check
   resulting changed paths and exact preview blob hashes, and independently inspect
   every changed file. The preview does not cover later updates beyond the pinned
   heads or a semantic conflict that Git does not recognize.
4. Re-run original reproduction guide, original 19 focused integration tests and
   original 774-test actual-ledger regression in full if warranted by changed core;
   counts may change with added tests, record actual result. For the **latest actual
   ledger replay**, obtain retained action run 51836815409 artifact 17868948686
   through approved access and place its exact ledger in scratch (no in-place
   ledger edit or automatic promotion). Verify `sha256sum` of the extracted ledger
   file equals `d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295`
   (140 candidate rows, 110 investigated, 433 dossiers). The pinned G1 branch's
   `public-research-state.json`, digest
   `7424295dc5f62c7606e71f67f3a66b25dea55aeb9ce740f931769969b91777a8`
   (140 candidate rows, 109 investigated, 404 dossiers), is a different older
   snapshot; use it only to reproduce its historical baseline. Do not substitute
   that branch copy for the latest immutable run artifact. Record exact ledger and
   source-catalog digests and replay outcomes; absence or mismatch of the artifact
   leaves latest actual replay unverified. Re-test captured referral
   commission-only calls 64/92; prove unknown costs stay unknown. Run latest G2 payer
   route focused tests and replay (test blob 4e3e35a..., replay blob 84516c9...,
   original replay receipt SHA256 1b61d2133482bc1224685b3c445d83ddb5a08a370c159ffe97cc9e1314e2efca).
   Confirm real three retained candidates remain held without fee/terms proof and
   protected GB1 exact request/response/original receipt gates remain intact. Run G4
   87 captured patches and focused test from pinned G4 commit (test blob
   4f9b2b495d312dbd52e10147596d977ea52e1c36; replay blob
   3371835e1a5e4b2240e9c8603dd8048f578d1967). Reconcile with integrated changes
   rather than expect pre-integration outputs byte-identical. The superseding G4
   combined patch also binds existing explicit unknown acquisition/payment-cost
   references to their coverage diagnostics without resolving unknown costs. Its
   449 upstream offline tests and 87-patch repeat receipt are not integrated results.
   Run both new G1 scope tests and reproduce the original adverse source and explicit
   other payee evidence, genuine entrant positive controls, ambiguity and mixed
   source controls, preserving complete original quote text. Previous 96-test exact
   stack results (issue #2 comment 8081285320) are not integrated results.
   Exercise a held-out
   control with all prerequisites and adversarial cases excluding real authorization.
   Verify root acceptance register and exact resulting commit/tree, reviewable diff,
   no fixture promotion, no private receipts/secrets, no spend/contact/deployment.
   Publish only a normal isolated branch/PR with verified expected head and actual
   applicable approvals; never mark controlled success as market success.
5. If an owner-only review/receipt/objective requirement remains for real work,
   preserve it as a separate external gate. First independently qualified opportunity
   proceeds directly to GB1 rather than awaiting broad engineering perfection.

## Measured helper tests
`python -m unittest -v test_reconcile.py`: seven synthetic disposable repos,
covering safe non-overlapping textual guard preservation, no repeated integrated
patch (wholly and partially applied), overlapping conflict, competing added file, wrong projection hash and wrong
patch hash. Input repo head and working tree/status unchanged in each. This is
strictly helper behavior evidence, not actual Brain integration.

Independent adversarial follow-up: Git replace refs previously allowed an alternate
integration tree to resolve even while the requested commit SHA matched. All helper
Git calls now disable replace refs; the eighth synthetic test asserts the genuine
integration blob and preview result are used, not replacement content. The exact
original integration bundle is still required for real execution.

Second independent adversarial follow-up: inherited GIT_OBJECT_DIRECTORY sent
preview objects into the original input repository. Strip this variable and
GIT_ALTERNATE_OBJECT_DIRECTORIES from Git subprocesses. The ninth synthetic
regression verifies the preview blob does not appear in the original object
store; working-tree/status checks alone could not detect that side effect.

## Exact scope-stack preflight extension
The 17-test focused helper suite passed: prior nine regressions plus eight new
cases covering the full metric-v2/payer stack, complete and partial prior application,
content conflict, competing added test, wrong patch SHA256, wrong projection/test
blob, and wrong order. The original untouched evidence remains separate.

The exact production bytes were projected independently through the helper. The
stages and both new test outputs matched all Git blob/SHA256 pins. Final investigation:
`47add4409e65394c98a1d6cfc3bdaf0287eba7db`, Roadie scope test:
`1b13405b6a0e6d9afd27086fe3d2d34dbe30ea8b`, explicit payer-role scope test:
`226925990c1caa077d507b7692ea64363e056d88`. See `actual-projection-receipt.json`.
This proves ordered exact local projection; actual integration and real-ledger replay
remain unperformed here because the original af2065 bundle is unavailable.

## Bounded actual peer compatibility (not a substitute for the bundle)
The G1 and G2 published branches diverged 39/62 commits from common ancestor
`dd92aca4d711da73dc53395804454f0f32230dc4`. The direct-parent G2 delta against
older G1 alone correctly conflicts (planning.py and missing plan_integration.py).
A disposable **peer-only** composition using exact common ancestor and G2 runtime
files retained both G1 and G2 review CLI flags with one additive parser-line
resolution; it preserved the exact G1/G4/scope investigation projection. See
`peer-composition-verified-receipt.json` for the actual source and result blobs,
65 worker and 68 root focused checks against the immutable latest run ledger,
and byte-identical published payer-route replay. This does not reconstruct or
replace af2065. The actual original integration still needs exact access, review
of the real three-way result, clean-checkout reproduction and real evidence gates.
