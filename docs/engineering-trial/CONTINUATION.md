# Brain supervisor on V4

This is the V4 port of the recovery, finish, evidence, judge and independent label paths from Peyday007/V5 at 63515aad14ac5a2fa40a9b55f3544b6167cf998d. V4 issue 2 coordinates work. Preserve the existing assignment and acceptance requirements in V5 issue 2024. The private records repository stays in place. Never create a replacement intake, copy private records into this checkout, or report rollout from test results.

Use Node 24, Git and authenticated gh. Run the isolated regression with
`node --test tests/v4-supervisor.test.mjs`. No V5 service, GPU or deployment is needed for this test.
The V4 CLI is `node scripts/engineering-trial.mts`. For the finish checker use `node .claude/hooks/finish-job.mjs`.
The legacy hook directory is a library used by Codex. No Claude service is required.

## Live recovery

1. Use one reviewed, trusted V4 checkout. Use either the existing scheduled launcher or the authorized native launch below to start a fresh session with native project hooks trusted, its real CODEX_THREAD_ID, ENGINEERING_TRIAL_CHECKPOINTS=1 and the original ENGINEERING_TRIAL_PRIVATE_REPO and ENGINEERING_TRIAL_PRIVATE_REPO_ID. Never set a test store, replay a prompt as an event or assign an identity yourself. Ordinary sessions leave this hook inactive.
2. Run the CLI with status in private. Confirm the original registered assignment is still interrupted and unheld. Run continue with its explicit origin only from the untouched scheduled ledger or the bound native start. Do not publish the output. If restoration fails after acquisition, retry the finish checker with init --continuation only in the actual holder session. Independently read back the lease, checkpoint version and restored requirements before acting. If a different holder appears, stop.
3. Verify the original target and existing actions before resuming. Keep any production action on its own protected release path. Never substitute the V4 checkout for proof of a different target. Require the actual failed verification, reopening, reviewed correction, independent live replay, no duplicate effects and next assignment evidence.
4. Use due and packet --for judge with the claim ID in a separate eligible session. Use the existing verdict and readings rules. A third eligible blind adjudicator handles packet --for adjudicator and label only when due at least 24 hours from claim. Keep six individual adoption checks open until independently demonstrated.

A schedule timestamp, hook installation, or local test alone proves no live recovery.

## Direct native recovery

On the existing trusted, persistent host, run the following once outside an agent session, only after independent safety review and explicit launch authorization. Use the original private configuration above and a clean checkout of the approved protected baseline. Verify persisted trust for the actual project hooks, the same subscription login with only included usage, and working shell and private Git access inside the configured sandbox first. Do not supply a thread ID, trust override, API key or test store.

```sh
node scripts/v4-native-launch.mjs "$ORIGINAL_ASSIGNMENT" "$REVIEWED_V4_SHA"
```

Use a single host account with a stable home directory on a local filesystem supporting util-linux flock. All checkouts under that account share the same launch lock before any private read or child start. A busy or unavailable lock refuses startup. Never remove or replace the lock file to retry. The kernel releases the lock when the last holding descriptor closes. After interruption reconcile the private grant and lease before retrying. This local exclusion cannot coordinate different hosts or replace the private conditional write.

The host starts one foreground Codex process and reads its actual thread ID. A matching, untouched hook ledger must appear before the host can issue a five-minute grant in the existing private record. The private writer remains the authority. The CLI consumes the grant in the same conditional write as the lease. The restoration hook checks it again. A prompt alone confers no native authority.

If the command fails, inspect private status before any retry. An unused grant expires without acquiring a lease. For a live holder with failed restoration, retry only in that same session within the authorization window. Otherwise stop and reconcile. Do not launch a second worker. The command does not install a daemon or change any schedule. Confirm later durable progress after the initiating caller exits and a duplicate-free repeat wake separately. Keep the existing fallback until that evidence exists.

## Target verification during capture

Keep the launcher, native ledger and private store in the reviewed V4 carrier.
For the registered pilot, point ENGINEERING_TRIAL_TARGET_ROOT to the absolute
root of a separate, clean target checkout on the saved symbolic branch at the
original pinned commit. Use a GitHub HTTPS or SSH origin. The CLI reads Git
directly there and rechecks the checkout during conditional publication.
The ledger's Git fields cannot redirect this capture.

For a correction following a real independent rejection, set
ENGINEERING_TRIAL_CORRECTION_PR to the number of the existing reviewed
correction. Its production merge must postdate that verdict. Use the clean
production checkout at that exact merge while it is the protected tip.
The number only selects GitHub evidence. The verifier requires the registered
base, ancestry, same-repository PR, exact merge and second parent, and the
existing independent judge's approval on the PR head. Missing or ambiguous
review evidence fails closed. Nothing here changes the saved assignment,
grants a lease or attests to the relevance or outcome of the correction.
The independent judge must still verify the original operation and its effects.

## Evidence scope

On a supervised check, keep relative files, commands, pull requests and
workflow evidence in the assigned target. A matching file or pull request
number in the carrier cannot prove the target outcome. The carrier owns
the ledger, lease and private record reads. The writer checks the observed
revision against the clean checkout again before acknowledging any claim.
Run both isolated suites on a reviewed revision with Node 24
`node --test tests/v4-supervisor.test.mjs tests/v4-supervisor-terminal.test.mjs`.
