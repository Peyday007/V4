# G2-138 native cash composition (local, read-only remote)

Current G3 head: `04abfd31ef35b8ff4f6ecdd385964d7707233df6`. G2-91 canonical base: `0c902a05d1070aa0a0303f077faac36d2cbff28d`; exact G2-91 native patch from `../g2-137-revision-owned/direct.patch`. Fetched explicit V5 file refs through GitHub connector; decoded and verified full Git blob identities. The G2-91 six hunks apply to canonical base; five assigned current files equal that base; clean three-way merge for operate.ts preserves native G3 pre-provider published-plan contact hold and zero-attempt NOT_AUTHORIZED replan eligibility. Applied G2-92, 95–105 applicable cash-only hunks from existing goal branch exact patch receipts, and checked against checkpoint's known postimages. No new source or outcome records, branch writes, approvals, CI dispatch or live effects.

## Exact additive patches for parent integration against current G3
- cash-composition.patch · git blob e4e7b49b531c847916640e5ffbabc0b6644d616c · SHA256 b3849cabe899db46c8a66fcfc2f2532d8862d6ea28054dedc11a4402146f890a
- cash-extra-composition.patch · git blob 5e67b21adef854fdd6e0204096bcf4718f280f12 · SHA256 a0b27fed8083f924df54445bdd45831538f0c11b5d6fe8aeb79539aaf5f4a0a7

| Path | G3 preimage | composed postimage |
| --- | --- | --- |
| `server/repos/cashCardFacts.ts` | `aabb97da35f4c7b50f006f842e2bb48728c56d00` | `e82e6eb9dec7243c251d3039739dc44db0edc914` |
| `server/repos/cashPortfolio.ts` | `519dfeec5c1da9f6778db6c9b689258dbf6b0a01` | `17cad89138ea8147d0165e2c26d0b90abe58d439` |
| `server/services/cash/answers.ts` | `1880201879c36e70fe031eb4372400280999e63a` | `5b04c2376b1977276358261ef07fe0e17b867de8` |
| `server/services/cash/conditions.ts` | `0f0f0fa67db6bb1798d69bc9295612e34b038bca` | `1cc682e5b63acfa90f92641d73923d830249c74e` |
| `server/services/cash/needs.ts` | `310c98e69a24ce9897f944d4896cbe67e79e43ca` | `7bc5cf4245f3c94e57974e4e2f50e816b595ccc9` |
| `server/services/cash/operate.ts` | `5203e385d42c8bc508e84563a255587acb00b9a1` | `66ce179cd666944eac10672743b6af9893b45b09` |
| `server/services/cash/opportunities.ts` | `8cecb49bde0e291b45068d648bcd4a0e2f6a1ab2` | `3103776ae2ec4463be2b12e53d6c5eb9c566f557` |
| `server/services/cash/validation.ts` | `36a86515a267b52c4db0b7c1bfbbca1c393d57fc` | `ceab21db84e2935f0af79b03dc57bdc357799bad` |

The 2 extra modules are separate to preserve explicit scope. Validation chain `36a86515a267b52c4db0b7c1bfbbca1c393d57fc` → G2-97 `2f57b68435c33861deaa5252abd806fa75d9270e` → G2-102 `5bfdb0f0c46d7360bd9cec4cf04de0aafe8739bc` → G2-103 `ceab21db84e2935f0af79b03dc57bdc357799bad` is exact. G2-101 opportunities hunk clean direct on current G3. Prior G2-101 proof preserves native owner fill semantics. Current G3 additions in opportunities are retained unchanged.

## Verification

- Both patches applied without fuzz or fallback to fresh current byte-exact copies, compared to the projected finals, reverse-applied and compared to original current byte-exact.
- All 8 full TS source files passed Node v24.24.0 `stripTypeScriptTypes(mode: transform)` and `node --check`. Not a native project typecheck.
- Retrieved previous G2-98 engine harness `engine-replay.cjs` (Git blob below), reused all 35 assertions unchanged, substituting built-in Node 24 TS transform and exact native function extraction for unavailable typescript module. Red source is final composition with only G2-98 reversed; red 14/35 (21 failures), green 35/35. Logs `engine-red.log` and `engine-green.log`; controlled closure refusal, real slot cap, dedup and settlement unaffected. No new production incident, independent acceptance or finance claim.
- Previous source-specific controlled G2 cash writer/need/provenance tests may be cited only as historical evidence; comprehensive exact combined writer/need/producer replay, project typecheck, DB concurrency, real outcome/candidate evidence and review are not established by this component.

Cross-component dependencies: G2-95 shared ordinary numeric verdict and G2-99 revision forecast/model must be composed by planning owners; G2-105 shared revision-model visibility is required. No independent patch to those files from this worker. Parent must verify combined imports and native path; separate patches are not release-ready.

## Input receipt blobs
- engine original git blob 6d05c4ed1706a66ccbb1e17b92f8a0a0017092c9
- g2-100.patch · git blob c9f38e2d92e8f5442f970540768d16e1397ae9d8 · SHA256 05d50cc1e2e4d08d7ecf45dad373781ca401ee17cfbaaadb51f33d668520c5a3
- g2-101.patch · git blob a3bfaed713df1e4cf653e9cc7b14440c4a44e771 · SHA256 ec6a3cfb33110051333d7525e1e9bbe09a46147f46999cb521bf969c9005049e
- g2-102.patch · git blob fda384f9d1450a3c6ac9e54dc540c278925d2b92 · SHA256 b7d7877c8228fd176351d21850481ddad649723630fe51094e77cd812435742b
- g2-103.patch · git blob c143e28784206ba1279b831a4d900a66b6796bed · SHA256 32fbdb4d4b0b2c8e8735efdc4b014834453c175ff7d2122be141d2da453e9df7
- g2-105.patch · git blob 359ac1335e65d458e3db65bfe423e6cd3cfd09b9 · SHA256 984b37f14f1dc41e5d2c5daac0163af93fe7d6d75fd2e0dce4102d139715a04d
- g2-92.patch · git blob c847d5ff7f005c21798e4bb8efda16b7f7a04fba · SHA256 47db1160cf2eb45acea3e0432090345d540f1526b3287e63abd6a0c8890538d5
- g2-95.patch · git blob 1cad2771219b2a8d9e631f7bc37b8f5c2605daab · SHA256 3fb22a5e237052ca6d14387066d1a89d76639e9ddf4c73fb58b447bb5918e802
- g2-96.patch · git blob b55ea9baafaa9fcf901a32070e54569298a26142 · SHA256 57a5bb26855459d5f267fb883ff356f9aaf9ee4768e2490bab040948aa8844df
- g2-97.patch · git blob 851a10685919957fa571788ae37d5e89653a08cb · SHA256 5b9d64f9cb2e25a7b43836e4e66bb731d091cb0f96a09dc77765c4598fd56aa6
- g2-98.patch · git blob b8b47d7515074d8d06278ffe4472af78a99e586c · SHA256 a2abb5bd236e75ee6fae6ab0afd70643db5c3e630cfe6b62c4b125f2c0616897
- g2-99.patch · git blob 61fe74983cf977ae79b2d902583fe9885e26ad7d · SHA256 13b219c14d97ebbae7b4a982cce16a20acd3dfa47e570b9ebdc58c2a16c3b99c
