# Exact integration merge preview — Dec 25
This is **not** the unpublished Brain bundle or its reconstruction. It is an offline
preflight for the original executor that has the actual Git objects. As of issue #2
comments 8080819683, 8081161550 and 8081285320 the exact references are:

* integration: af2065b87367ebce484d5264ccdb46b384b7770c (not accessible in recovery)
* G1: 86c81c5c386e18e324aadfd360fbc88a6ccc5072
* G2 direct parent: 19d4a9b264a9b46bf3a30b300232f34cdca6d116
* G2 payer route, predecessor of current owner adoption: 8bc10cdb3a11e770207557f4960a2598202ceaad
* G2 owner adoption of both review-set handoffs: 77a91738c85b9b981d1db1dca73be701e1e19fad
* G2 direct-owner fixed-pilot planning predecessor: d9fdead9e4a2477cc73d83eccaf2b8ecb5d1aee9
* G2 current direct-owner payer/receipt-role successor: 3921dc3a93ed195cdf9c13fee67851bdc70213dc
* G4 superseding patch: d1885894c2b10637d38d9fe80edc724db308c5e6
* G1 metric-v2 and final explicit-other-payer scope handoffs: 5dfe7d87c526d653af3bff9f5b9dd3005c3dec41
* G1 superseding v2 review-scope runtime handoff: 1e313038a9865a099b8799d50eea0c3f166939de
* G2 candidate-review set hold handoff: 6f282e141728d74d65f126886fb6bc03c2f60ae0
* G2 protected plan-review set hold handoff: a0a6a0ff68da5b5ed6911f59358b219a1b481ec8
* G1 superseding explicit focus-variant scope v2 handoff: c3e513199e7d895f111c5fd67ce19a79fc17483c
* G4 source-trace/cache owner integration handoff: 72510f63eff1ab714c7519ad62d3800dd0a3f5de
* G4 bounded preflight recovery integration handoff: b7d57ef7e2d145b81d94ad63ef7245bcc594250c
* G1/G2 common ancestor for existing acceptance-test update: dd92aca4d711da73dc53395804454f0f32230dc4

Latest issue/head changes require rechecking pins before execution. Do not update the
pins from guesswork or infer the bundle tree from its result report.

## Original executor
1. Verify original bundle and its advertised refs via
   `git -C <local-V4> bundle verify /workspace/shared/brain-engineering-readiness.bundle`
   and `git bundle list-heads /workspace/shared/brain-engineering-readiness.bundle`.
   Recover exact integration commit into an authorized local clone/object store; verify
   exact af2065 SHA, check bundle receipt and guide. Fetch missing exact G1/G2/G4, common ancestor and all scope/review-handoff objects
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
   applies the combined stack to the already integrated file. It separately projects
   the superseding review-scope runtime patch and new test onto exact G1 runtime
   (not the integrated runtime). The G2 candidate-review set hold patch, then the
   protected plan-review set hold patch, are applied in exact sequence to the pinned
   G2 head `plan_integration.py`; both new test files and the intermediate projected
   blob are checked, then merged as a combined delta from the original G2 direct
   parent. The current G2 owner head directly succeeds the pinned payer-route
   head and already owns both handoffs. Verify its precise four-file delta and
   actual plan and new owner test blobs against the pinned predecessor. Use
   authoritative owner files in the combined three-way, never apply either patch
   to the new owner plan. Prior worker projections are retained as lineage and
   potential test merge bases only; if integrated tests differ, retain compatible
   coverage in a real three-way or block on conflict. The next G2 stage directly advances
   the adopted owner head with the five-file fixed-pilot planning delta; verify
   its direct parent and all exact old/new blobs. Merge the resulting current
   owner planning and checkpoint files once, preserve the already-adopted plan
   integration and review tests, and add the exact fixed-pilot artifacts with
   conflict hold. The current payer-receipt successor directly follows that
   fixed-pilot head; separately verify all five exact old/new paths and preserve
   the existing G2 review-set and fixed-pilot lineage. Current owner plan
   receipt binding replaces the earlier exact upstream plan bytes as the merge
   target, with three newly added replay/receipt/test paths conflict-held if
   they compete with local content. No reapplication of adopted review patches.
   The existing G2 acceptance-test update
   predates that direct delta, so it uses the unique verified G1/G2 common ancestor,
   whose exact acceptance bytes equal G1's, as the merge base. It performs per-file
   three-way merge against exact original/ours/new, including the added tests. The G1
   focus-variant preflight guard is projected separately against exact G1
   `research_preflight.py`, then merged with the actual integrated preflight code;
   append the exact G4 bounded transport recovery handoff only to the pinned
   focus-v2 projection, then merge the combined preflight delta with actual
   af2065. Never overwrite source-search recovery from original af2065 or dilute
   the protected focus scope. Add exact G4 recovery regression and helper from
   the pinned G4 branch only if absent, retain equal existing bytes, and fail
   on competing additions. The independent
   seven-file G4 source trace/cache patch is projected only onto exact G1
   `gpu_session.py`, `market_sources.py`, `self_hosted.py` and four absent paths,
   pinning all outputs. Independently merge each existing file with its actual
   integrated counterpart, and hold conflicting additions; never overwrite
   protected focus or original source/payment semantics. A conflict or wrong pin
   emits only review.json; wholly or partly incorporated identical G4/scope changes are not applied twice.
   Competing content at an added scope/review test path or overlapping changed
   acceptance test also blocks the preview. Existing exact changes plus independent
   local receipt/CLI changes are preserved, subject to review. A clean textual merge writes candidate.patch with exact Git
   blob IDs and a review.json manifest; this is not an approval.
3. If blocked, resolve conflicts deliberately against the actual integration, not by
   overwriting with either branch. Preserve newly-authenticated GB1 receipt lineage
   and G1 referral-commission-only refusal of implied cost waivers (captured calls
   64/92). Preserve fresh G2 direct / unreimbursed / reimbursed advance treatment;
   FIT v15, translation v12, response v8. Preserve G4 unknown costs and read-only
   automatic charges. Preserve G1 adverse source-span and explicit different-payer
   amount restrictions without blocking matched entrant receipt evidence or
   turning ambiguous roles into negative facts. Preserve exact protected CLI flags,
   authenticated identity metadata, unique current packet references, and G2's atomic
   candidate review set; a supplied unresolved/misaddressed review reference invalidates
   active dispositions even if an individual PASS was authenticated. Preserve the
   analogous plan-review claim-set hold: unresolved supplied references prevent active
   partial claim routing while retaining valid individual claims as unresolved context.
   Neither hold means a candidate or plan was rejected, and review identity is not
   external receipt or funding proof. Preserve the updated G2 acceptance checks preventing first-order
   commitments from exceeding the declared preproof cap. Re-check current peers and scope. If no conflict, inspect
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
   Run new review scope/identity, candidate review set and plan review set alignment
   tests, the existing protected plan/candidate bridge tests, G2 acceptance, and relevant
   original retained-ledger actual tests. Confirm conflicting comments, wrong issue,
   invalid identity, misaddressed/invalid references are held without a favorable
   subset being admitted, while disjoint current valid references remain usable.
   These controls must not become actual funding, receipt or fit proof. Reproduce the
   actual G1 focus-scope mismatch on the immutable ledger, plus the held-role first
   profile migration and invalid migration lineage controls; preserve genuine same-scope
   preparation and do not treat a hold as candidate rejection.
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

## Review-boundary and acceptance extension
The G1 v2 runtime and G2 candidate-set patch pins are immutable and independent. The
exact local production projection confirms G1 runtime
`1f00bd3c845d7cce277099fe97ed2e09f30e6390`, its added test
`77bbb08e476493a652d2d7cbfd10918603035dc9`; G2 plan integration
`afed1eb15be2331a1da0c49d71d233672d757642` and its added test
`18ddf3a170d9cef356119f01c483fc0df290e1c1`. The prior investigation scope final
`47add4409e65394c98a1d6cfc3bdaf0287eba7db` and two test pins are unchanged.
The G2 acceptance update uses exact G1/common ancestor test blob
`9b928252da6b9df3d76f60493a19ad0e1c4c7993` and G2 head test blob
`0c5790beef0ca7c6d0c99374fec65da9066f3688`. The exact known local peer runtime
three-way preview also matched `6f9ab70960ddd22b63b992d486532e5d44446f95` without
losing protected peer CLI additions; this peer is NOT the missing original af2065.
See `actual-projection-receipt.json` for exact pinned blobs and this measured local
peer result. Neither the original canonical integration nor actual latest-run
commercial replay occurred in this helper environment.

Measured helper focused suite: 28/28 synthetic disposable-repo tests passed
(17 existing checks plus 11 review-runtime, G2-acceptance and candidate-set
composition checks). New controls include partial earlier application, full earlier
application with newer independent content, actual merge-base pin, overlapping
runtime/plan/acceptance conflicts, conflicting added tests, and wrong projected
bytes. No candidate patch is emitted on a conflict or pin failure. These verify
the helper, not actual canonical Brain integration or commercial outcomes.

## Protected plan-review set extension
G2 candidate-set projection `afed1eb15be2331a1da0c49d71d233672d757642` is the
required predecessor (not a substitute for original G2 head). The newly published
plan-review set patch has Git blob `7ce3623fe55cf567853d56ad38898e58385ac605`
and SHA256 `4e1527cc646298d65af2b00858621de8716c3a3edb678e40df1ab2a1a6f4dc11`.
Exact final projection reproduced through the helper:
`883131a80c2bd705a670d4ada091922c2c227cdd`; candidate-set test unchanged
`18ddf3a170d9cef356119f01c483fc0df290e1c1`, new plan-set test
`a0735e8cc320994f13a9e2c7efd678b025ee8be9`. Both stage receipts and final blobs
recorded in `actual-projection-receipt.json`. Five new focused synthetic tests
passed: partial prior candidate-set application, competing same-file claim guard,
competing new test, wrong stage order, and missing candidate predecessor. Prior
runtime, investigation, acceptance and immutable-ledger pins are unchanged.
Neither controlled plan-claim routing nor the local projection establishes actual
receipt proof, funding, plan qualification or permission; original af2065 remains
unavailable.

## Explicit focus-variant scope extension
The superseding focus-v2 G1 patch (not the earlier v1) preserves the explicit source
handoff variant and checks frozen migration origin/invalid lineage before staging
research against an existing commercial frame. Exact original G1
`research_preflight.py` blob `468956a550a49729ad3b69b99293c8b464ed54c2` projects
through patch blob `a2be2c59f2f15a9b8e66c972c99e66ded982cc98`, SHA256
`b2017f675f90027f99c897eb99468fd56206fdec340170c99f720c27720d3fcb`, to
`06a6bf15a54c3c63b0ee156b3fd996d81182268d`; new test blob
`376099f29e7e083150c5218ba2240d9b126a99cb`. Local exact projection reproduced.
Four new focused synthetic helper tests passed: preserve integrated admission recovery,
competing same-file focus guard, competing added test, and wrong projection pin.
The helper uses the exact original G1 preflight as the base and actual af2065 file as
ours for a three-way; no change to earlier G1/G4 projections. The remote handoff ref is pinned to `c3e513199e7d895f111c5fd67ce19a79fc17483c`;
its exact patch blob was independently confirmed. See combined projection receipt.
The final combined helper suite of 37/37 synthetic tests passed (28 prior, five
plan-set and four focus checks), no skips. This is helper behavior verification,
not original integration, actual commercial qualification or external receipt proof.


## Exact G4 source-trace/cache handoff and current G2 adoption

A direct comparison against exact G1/G4 runtime found a missing G4 delta in
the bounded peer: session-local coalesced guide snapshots and observed call and
retry attribution. The seven-file handoff at
`72510f63eff1ab714c7519ad62d3800dd0a3f5de` uses the exact G1 runtime as patch
base; patch Git blob `6f4da2a0595ee1b27d0ca2746025d7c88e015b36`,
SHA256 `4f3f7c98d03d9638b0a667bd3ff7a2084e27f689a055f41028f2c4e79c11e38f`.
Three projected existing files and four added analysis/test files match every
exact output pin. The controlled eight-fetch→one-fetch improvement is offline
and does not establish GPU wall-time, commercial proof or authorization.
Original af2065 may already have some or all changes; use the helper's per-file
merge, preserve independent protections, and fail closed on competing edits.
Nine focused synthetic helper tests covered partial/full application, overlapping
runtime/addition conflicts, wrong base/patch/output pins, overlap with previous
handoffs and absent publication. See combined projection receipt.

The current G2 owner directly adopted both review-set protections at
`77a91738c85b9b981d1db1dca73be701e1e19fad`; the exact plan runtime remains
`883131a80c2bd705a670d4ada091922c2c227cdd`, and exact current owner test blobs
are `e39b8150135dbc734918e80ff1dcf8d9a2e79664` and
`c69b276a32ddf81720cfa9a122fb60b3dfe71eb3`, with owner checkpoint
`b84f496d39c371f42bb032fa4566b44ec2d85efa`. The two prior worker test pins
remain only as protected evidence of earlier projection and possible merge
bases. If actual integration has no old test, adopt the authoritative new test.
If it has a prior variant, three-way preserve compatible coverage against the
exact worker test, or hold a content conflict. Do not reapply the worker patches
to the adopted owner head. Five focused synthetic helper cases verified exact
current owner adoption, compatible additional test coverage, conflict, wrong
test pin and unexpected runtime. Original af2065 and real outcomes remain
unavailable, no new business actions or paid compute.


## Bounded preflight recovery and latest G2 fixed-pilot owner delta

Exact G4 published recovery handoff `b7d57ef7e2d145b81d94ad63ef7245bcc594250c`
is a one-file incremental patch: Git blob
`107712a2e4248f396bdf007c8c0965d0b7cced87`, SHA256
`38c1e5be12e9dfd3a515b03ea091c829f21c19fcbcf55182f8d3ea8cb81a56de`.
Only apply it after exact focus-v2 projected `06a6bf15a54c3c63b0ee156b3fd996d81182268d`,
producing exact preflight blob `574afa3a6fadf7ab8f97ff7fa64e7e091406f51a`.
Earlier focus test remains unchanged; merge both preflight stages from the
original pinned G1 base into actual integration. The exact original G4
`test_goal4_preflight_recovery_handoff.py` and its import dependency
`goal4_review_scope_replay.py` exist at the pinned G4 head and are absent in
pinned G1. Add these exact two regression files separately; conflicting local
additions block. The original regression is opt-in; run it explicitly after
applying the independently reviewed preview:

```sh
cd /path/to/isolated-V4/experiments/glass_ball
GOAL4_PREFLIGHT_SOURCE="$PWD/research_preflight.py" python -m unittest -v test_goal4_preflight_recovery_handoff
python -m unittest -v test_payer_fixed_pilot test_payer_receipt_binding
```

The recovery regression is not proof of new buyer demand or authorization.
Five focused synthetic helper controls verified the combined preflight delta,
partial earlier application, conflicting preflight/added regression, wrong
predecessor and wrong G4 regression blob. Exact published patch projection and
both exact G4 regression/helper hashes reproduce locally.

G2 fixed-pilot owner predecessor `d9fdead9e4a2477cc73d83eccaf2b8ecb5d1aee9` directly
follows `77a91738c85b9b981d1db1dca73be701e1e19fad`. The fixed-pilot
`planning.py` advances `a70717e6303e16be5b8910495b068211253aa70c`
to `1621b73b57dd018e1e9b5726cd24cdd1e13a8eb6`; no plan-integration or
review-test delta in this direct step. Preserve the verified review-stage
ancestor and exact current owner plan/test variants. Pin all five direct delta
files (including checkpoint, replay, replay receipt and regression) and merge
compatible independent original content. Existing exact predecessor content
may be used as the merge base to avoid reapplying it. Three new focused
synthetic tests covered latest owner adoption with independent financial
control, conflicting fixed-pilot scope and wrong current file pin. The
current planning, replay and regression bytes were verified locally against
remote owner pins; the checkpoint and replay-receipt pins require the exact
Git objects in the original executor. No new spend, deployment or external
approval. Original af2065 remains required.

Predecessor combined helper regression: **59/59 passed**, 0 failures/errors/skips
(37 previous + 22 new focused cases), 92.250 seconds. This verifies offline
preview mechanics; actual original af2065 canonical integration is still not
accessible here.


## Current G2 exact payer-receipt-role direct-owner successor

Issue #2 comment 8082184973 identifies current G2 owner head
`3921dc3a93ed195cdf9c13fee67851bdc70213dc`, exact direct successor of the
previous fixed-pilot head `d9fdead9e4a2477cc73d83eccaf2b8ecb5d1aee9`. Runtime
`plan_integration.py` advances `883131a80c2bd705a670d4ada091922c2c227cdd`
to `3bbb1e662d06f62f6dd23bf44645054acbb58d42`. It preserves the adopted
candidate/plan review-set controls and binds distinct own fee, declared vendor
payer/amount, ordinary operator costs, principal disbursement and separate
principal clearance, with delivery, timing and exact scope requirements.
Unresolved payer amount/timing/scope prevents complete local reconciliation;
this is not evidence of actual cleared cash or approval.

The helper's second exact current-owner rollforward verifies the direct parent
and the five-file change set, unchanged predecessor and exact new blob pins.
It merges the current owner receipt binding once into actual af2065, while
retaining the earlier current fixed-pilot planning and review-set lineage. If
the prior exact upstream file is already present it is a safe merge base; if
independent integrated content differs, use three-way and hold overlapping
conflict. If a fresh replay/test/receipt path already exists, retain identical
bytes and hold competing content. The exact new test, replay and plan bytes
match known local owner file copies; checkpoint and replay-receipt hashes are
exact remote Git object pins required when the original executor runs the
helper. No new artifact was reconstructed from unavailable private material.
Seven new focused synthetic helper tests passed: disjoint original lineage,
exact previous owner plan, wholly existing current changes, competing runtime
guard and added test, wrong current blob and missing fixed-pilot predecessor.
The original bundle still remains required.

Final combined helper suite: **66/66 passed**, 0 failures/errors/skips, 122.323
seconds (59 predecessor + 7 new). Tests prove offline exact-pin and three-way
preview behavior, not canonical integration or commercial evidence.

## Exact G1 task-stage replay projection (owner handoff v3)
The four-file v3 patch at `ca39bd4d78ca2f58d1ba29c96091dd1eb1260bb8`
supersedes both earlier v1/v2 task replay patches; do not stack them.
Apply only to pinned G1 `86c81c5c…`. The offline helper projects the exact
new task-stage/replay tests and code on a disposable copy, pins all four
input/output blobs, and three-way compares against the original integration
rather than overwriting local changes. It checks the exact unchanged
`reviewed_source_priority.py` dependency in BOTH G1 and the restored original:
unproved dependency drift/overlap holds the entire candidate merge. This is
a proposed owner-review patch, not a claim that the G1 branch has adopted it.
Previously integrated identical files are not replayed; divergent additions
and conflicting scope edits hold the candidate patch.

The protected source gate normalizes quote whitespace and authenticates
the raw complete original response separately. v3 binds normalized span
and preserves original digest, uses 64 MiB for source-request transport
only (32 MiB raw quote index expands under base64), 16 MiB other roles,
96 MiB aggregate. A larger source request must be split/reissued *before*
independent review on the normal owner workflow, not truncated after review.
Fingerprints of the potentially large request are reused per scope.
The exact retained replay still has 30 focused / 110 outside / zero
proposed or paid-ready. Actual original `af2065…` bundle remains absent;
the projection cannot establish canonical integration, authorization or
commercial proof. See the new task-stack projection receipt and v3 handoff
receipt. V5 coordinator/authorization is a separate protected owner path.

The matching private protected coordinator owner CLI handoff is at
`09491905dae7d222dabc976c4fdded1494feb1be`. It is separate from the
V4 projection. On an isolated exact V5 owner tree at `f68dc288…`,
apply prior adapter from `2af1e5c7…` then incremental CLI from
`09491905…` only. Both are owner-review handoffs; never touch the
protected workflow without normal approvals. Root strict-applied both
and ran 36 checks; actual G1 CLI plus controlled V5 CLI produced no
request or traffic when all deferred. Exact source-review conflict
reassertion and private receipt boundaries were independently exercised.
The nominal 300-minute job cannot simply absorb a second full review
window; require actual remaining protected deadline and hard outer cap,
including the rental/cleanup reservation. Paid-ready always zero here.

Helper 74/74 passed. The bounded composed peer suite discovered 605;
589 passed initially, 16 skipped without the actual ledger variable.
Only those 16 were rerun against the exact unchanged retained ledger
SHA256 d9ebcc1e… and all passed. No unresolved skips; report these as
two invocations, not a single complete actual original-bundle run.
No independently qualified opportunity or production authority created.
